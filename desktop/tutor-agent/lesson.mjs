// One worker per desktop. Committed transcripts live in SQLite, never in the worker alone.
import { createInterface } from "node:readline";
import { Agent } from "@mariozechner/pi-agent-core";
import { streamSimple } from "@mariozechner/pi-ai";

const pool = new Map();
function toolsFor(input, actions) {
    const tools = [];
    function tool(name, description, fields, callback) {
        tools.push({
            name, label: name, description,
            parameters: { type: "object", properties: fields, required: Object.keys(fields), additionalProperties: false },
            execute: async (_id, args) => ({
                content: [{ type: "text", text: JSON.stringify(callback(args)) }], details: {}
            })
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
    const key=input.session;
    let slot=pool.get(key);
    if (!slot) {
        slot={agent:new Agent({sessionId:key,initialState:{model}})};
        pool.set(key,slot);
    }
    if (slot.busy) throw Error("busy");
    slot.busy=true;
    const {agent}=slot;
    const actions=Object.create(null);
    let calls=0;
    const timer=setTimeout(()=>agent.abort(),65000);
    try {
        agent.streamFn=(selected,context,options)=>{
            if (++calls>4) throw Error("budget");
            return streamSimple(selected,calls===4?{...context,tools:[]}:context,
                {...options,apiKey:input.key,maxTokens:1500});
        };
        Object.assign(agent.state,{model,systemPrompt:input.prompt,tools:toolsFor(input,actions),
            messages:input.history.flatMap(({question,reply})=>[
                {role:"user",content:question,timestamp:Date.now()},
                {role:"assistant",content:[{type:"text",text:reply}],api:model.api,provider:model.provider,
                 model:model.id,stopReason:"stop",timestamp:Date.now(),usage:{input:0,output:0,totalTokens:0}}
            ])});
        await agent.prompt(JSON.stringify(input.lesson));
        const last=agent.state.messages.at(-1);
        const reply=last?.role==="assistant" && ["stop","length"].includes(last.stopReason) &&
            last.content.filter(b=>b.type==="text").map(b=>b.text).join("\n").trim();
        if (!reply || last.stopReason==="length") throw Error("incomplete");
        return {reply,actions,calls};
    } finally {
        clearTimeout(timer);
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
        const result=await run(data);
        process.stdout.write(JSON.stringify({id,...result})+"\n");
    } catch {
        process.stdout.write(JSON.stringify({id,error:true})+"\n");
    }
});
lines.on("close",()=>process.exit(0));
