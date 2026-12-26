import { createInterface } from "node:readline";
import { officeFor } from "./office.mjs";

// This worker performs file operations only. Its parent supplies the staged workspace.
const lines = createInterface({ input: process.stdin, crlfDelay: Infinity });
let workspace;

for await (const line of lines) {
    let packet;
    try {
        packet = JSON.parse(line);
        if (packet.workspace && !workspace) {
            workspace = await officeFor(packet.workspace);
            const tools = workspace.tools.map(({ name, description, parameters }) =>
                ({ name, description, inputSchema: parameters }));
            process.stdout.write(JSON.stringify({ id: packet.id, skill: workspace.skill, tools }) + "\n");
            continue;
        }
        const tool = workspace?.tools.find(({ name }) => name === packet.name);
        if (!tool) throw Error("本轮没有开放这个办公工具。");
        const result = await tool.execute(packet.id, packet.arguments);
        process.stdout.write(JSON.stringify({
            id: packet.id,
            text: result.content[0].text,
            ...result.details,
            files: [...workspace.created.values()],
        }) + "\n");
    } catch {
        process.stdout.write(JSON.stringify({
            id: packet?.id, error: "办公工具未能完成操作，请检查文件和运行依赖。",
        }) + "\n");
    }
}
