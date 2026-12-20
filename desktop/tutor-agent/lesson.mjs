// One worker per desktop. Committed transcripts live in SQLite, never in the worker alone.
import { createInterface } from "node:readline";
import { Agent } from "@mariozechner/pi-agent-core";
import { streamSimple } from "@mariozechner/pi-ai";

const pool = new Map();
const running = new Map();
const send = packet => process.stdout.write(JSON.stringify(packet)+"\n");

function mcpClient(input, pending) {
    let sequence = 0;
    return (method, params, notification=false) => {
        const request = {jsonrpc:"2.0", method, params};
        if (notification) {
            send({id:input.id,mcp:request});
            return;
        }
        request.id = ++sequence;
        return new Promise((resolve,reject) => {
            pending.set(request.id, {resolve,reject});
            send({id:input.id,mcp:request});
        });
    };
}

async function preparationTools(input, pending) {
    const mcp = mcpClient(input, pending);
    await mcp("initialize", {protocolVersion:"2025-11-25", capabilities:{}, clientInfo:{name:"Mentor-dots Pi",version:"1"}});
    mcp("notifications/initialized", {}, true);
    const {tools} = await mcp("tools/list", {});
    return tools.map(tool => ({
        name:tool.name, label:tool.title, description:tool.description, parameters:tool.inputSchema,
        execute:async (_id,args) => {
            const result = await mcp("tools/call", {name:tool.name,arguments:args});
            return {content:result.content,details:{isError:!!result.isError}};
        }
    }));
}
function toolsFor(input, actions, trace) {
    const tools = [];
    function tool(name, description, fields, callback) {
        tools.push({
            name, label: name, description,
            parameters: { type: "object", properties: fields, required: Object.keys(fields), additionalProperties: false },
            execute: async (_id, args) => {
                const detail=name==="read_study_context"?args.section:name==="load_skill"?args.skill:null;
                const label=detail?name+":"+detail:name;
                const result=callback(args);
                trace.push(label);
                process.stdout.write(JSON.stringify({id:input.id,progress:label})+"\n");
                return {content:[{type:"text",text:JSON.stringify(result)}],details:{}};
            }
        });
    }
    const names = xs => ({type:"string", enum:Object.keys(xs)});
    if (Object.keys(input.supplement).length)
        tool("read_study_context", "按需查阅材料、学习证据或各科上报。", {section:names(input.supplement)},
            ({section}) => input.supplement[section]);
    tool("load_skill", "查阅与本轮教学任务匹配的 Mentor Skill。", {skill:names(input.skills)},
        ({skill}) => input.skills[skill]);
    for (const [name, spec] of Object.entries(input.actions)) {
        tool(name, spec.description, spec.fields, args => {
            if (Object.hasOwn(actions, name)) return "本轮已登记，无需重复。";
            actions[name] = args;
            return spec.result || "已登记，回复成功后由本机核验。";
        });
    }
    return tools;
}
async function run(input) {
    const model = {
        id:input.model, name:input.model, provider:input.provider,
        api:"openai-completions", baseUrl:input.baseUrl,
        reasoning:input.provider==="deepseek" || input.provider==="aliyun" && input.model.startsWith("qwen"),
        input:["text"], cost:{input:0,output:0,cacheRead:0,cacheWrite:0},
        contextWindow:32768, maxTokens:1500,
        compat:{supportsDeveloperRole:false, supportsStore:false, supportsReasoningEffort:false,
            maxTokensField:"max_tokens", thinkingFormat:input.provider==="deepseek"?"deepseek":"qwen"}
    };
    const isPreparation = input.kind === "preparation";
    const key=input.session;
    let slot=isPreparation ? null : pool.get(key);
    if (!slot) {
        slot={agent:new Agent({sessionId:key,initialState:{model}})};
        if (!isPreparation) pool.set(key,slot);
    }
    if (slot.busy) throw Error("busy");
    slot.busy=true;
    const {agent}=slot;
    const actions=Object.create(null);
    const trace=[];
    let calls=0;
    const limit = isPreparation ? 24 : 4;
    const pending = new Map();
    const cancel = () => {
        agent.abort();
        for (const item of pending.values()) item.reject(Error("cancelled"));
        pending.clear();
    };
    running.set(input.id,{pending,cancel});
    const timer=setTimeout(cancel,isPreparation ? 30*60*1000 : 65000);
    let nextTextIsNew = true;
    const unsubscribe = agent.subscribe(event => {
        if (event.type === "message_start" && event.message.role === "assistant") {
            nextTextIsNew = true;
        }
        if (event.type !== "message_update" || event.assistantMessageEvent.type !== "text_delta") return;
        const {delta} = event.assistantMessageEvent;
        if (!delta) return;
        process.stdout.write(JSON.stringify({id: input.id, delta, replace: nextTextIsNew}) + "\n");
        nextTextIsNew = false;
    });
    try {
        agent.streamFn=(selected,context,options)=>{
            if (++calls>limit) throw Error("budget");
            return streamSimple(selected,calls===limit?{...context,tools:[]}:context,
                {...options,apiKey:input.key,maxTokens:1500});
        };
        const tools = isPreparation ? await preparationTools(input,pending) : toolsFor(input,actions,trace);
        Object.assign(agent.state,{model,systemPrompt:input.prompt,tools,
            messages:input.history.flatMap(({question,reply})=>[
                {role:"user",content:question,timestamp:Date.now()},
                {role:"assistant",content:[{type:"text",text:reply}],api:model.api,provider:model.provider,
                 model:model.id,stopReason:"stop",timestamp:Date.now(),usage:{input:0,output:0,totalTokens:0}}
            ])});
        await agent.prompt(JSON.stringify(input.lesson));
        function answer(){
            const last=agent.state.messages.at(-1);
            const reply=last?.role==="assistant" && last.stopReason==="stop" &&
                last.content.filter(b=>b.type==="text").map(b=>b.text).join("\n").trim();
            if (!reply) throw Error("incomplete");
            return reply;
        }
        let reply=answer();
        function revision(text) {
            if (/班主任.{0,5}(确认|批准|审批|同意)|课表已(经)?(生效|调整|更新)/.test(text))
                return "调课只能由学生本人批准，班主任只拟草案。不要代替界面报告执行状态。";
            if (input.review==="exercise" && ((text.match(/[?？]/g)||[]).length>1 ||
                /(^|\n)\s*[(（]?2[）).、]/.test(text))) return "只留一个独立问题，不分小问，不给答案。";
            if (input.review==="hint" && (text.length>65 || !/[?？]$/.test(text) || /答案是|所以|也就是|因此/.test(text)))
                return "只保留一个能让学生自行发现关键差异的短问题，不下结论，最多60字。";
            if (input.review==="explanation" && text.length>240)
                return "减到160字内，用一个具体的前后对照说明卡点，核对变化是否正确。";
            return "";
        }
        const fix=revision(reply);
        if(fix && calls<limit){
            agent.state.tools=[];
            await agent.prompt("仅重写上一条回复。"+fix+" 不重复执行任何工具。");
            reply=answer();
        }
        const remaining=revision(reply);
        if (remaining && !remaining.startsWith("减到")) throw Error("unresolved-teaching-check");
        const usage={calls,input:0,output:0};
        for (const msg of agent.state.messages.slice(input.history.length*2)) {
            if (msg.role!=="assistant" || !msg.usage) continue;
            usage.input+=(msg.usage.input||0)+(msg.usage.cacheRead||0)+(msg.usage.cacheWrite||0);
            usage.output+=msg.usage.output||0;
        }
        return {reply,actions,calls,tools:trace,usage};
    } finally {
        clearTimeout(timer);
        running.delete(input.id);
        pending.clear();
        unsubscribe();
        // Drop closures over the API key and uncommitted tool results.
        agent.streamFn=streamSimple;
        agent.state.tools=[];
        agent.state.messages=[];
        slot.busy=false;
        slot.last=Date.now();
    }
}
setInterval(()=>{
    for (const [id,slot] of pool) if (!slot.busy && Date.now()-slot.last>900000) pool.delete(id);
},60000).unref();
const lines=createInterface({input:process.stdin,crlfDelay:Infinity});
lines.on("line",async line=>{
    let id;
    try {
        const data=JSON.parse(line);
        id=data.id;
        if (data.cancel) {
            running.get(id)?.cancel();
            return;
        }
        if (data.mcpResult) {
            const response=data.mcpResult;
            const pending=running.get(id)?.pending;
            const item=pending?.get(response.id);
            if(item) {
                pending.delete(response.id);
                if (response.error) item.reject(Error(response.error.message));
                else item.resolve(response.result);
            }
            return;
        }
        const result=await run(data);
        process.stdout.write(JSON.stringify({id,...result})+"\n");
    } catch (error) {
        const quality=error?.message==="unresolved-teaching-check";
        process.stdout.write(JSON.stringify({id,error:true,quality})+"\n");
    }
});
lines.on("close",()=>process.exit(0));
