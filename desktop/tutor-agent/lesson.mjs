import { pathToFileURL } from "node:url";
import { Agent } from "@mariozechner/pi-agent-core";
import { streamSimple } from "@mariozechner/pi-ai";

export async function explain(input, stream = streamSimple) {
    const model = {
        id: input.model,
        name: input.model,
        provider: input.provider,
        api: "openai-completions",
        baseUrl: input.baseUrl,
        reasoning: input.provider==="deepseek" || input.provider==="aliyun" && input.model.startsWith("qwen"),
        input: ["text"],
        cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
        contextWindow: 32768,
        maxTokens: 1500,
        compat: {
            supportsDeveloperRole: false,
            supportsStore: false,
            supportsReasoningEffort: false,
            maxTokensField: "max_tokens",
            thinkingFormat: input.provider==="deepseek" ? "deepseek" : "qwen",
        },
    };

    let calls = 0;
    const agent = new Agent({
        initialState: {
            systemPrompt: input.prompt,
            model,
            tools: [{
                name: "read_study_context",
                label: "查阅学习上下文",
                description: "读取这门课当前点的前一页摘录或最近经过核验的作答记录。",
                parameters: {
                    type: "object",
                    properties: { section: { enum: ["previous_page", "learning_evidence"] } },
                    required: ["section"],
                    additionalProperties: false,
                },
                execute: async (_id, { section }) => ({
                    content: [{ type: "text", text: JSON.stringify(input.supplement[section] || "") }],
                    details: {},
                }),
            }],
        },
        streamFn: (selected, context, options) => {
            if (++calls > 3) throw new Error("Lesson turn exceeded the request limit");
            const messages = calls === 3 ? { ...context, tools: [] } : context;
            return stream(selected, messages, { ...options, apiKey: input.key, maxTokens: 1500 });
        },
    });
    await agent.prompt(JSON.stringify(input.lesson));
    if (agent.state.error) throw new Error("Provider could not complete the lesson");
    const message = agent.state.messages.at(-1);
    const text = message?.role === "assistant" && message.stopReason !== "error" &&
        message.content.filter(block => block.type === "text").map(block => block.text).join("\n").trim();
    if (!text) throw new Error("Missing tutor reply");
    return text;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
    try {
        let input = "";
        process.stdin.setEncoding("utf8");
        for await (const chunk of process.stdin) input += chunk;
        process.stdout.write(JSON.stringify({ reply: await explain(JSON.parse(input)) }));
    } catch {
        process.stdout.write("{}");
        process.exitCode = 1;
    }
}
