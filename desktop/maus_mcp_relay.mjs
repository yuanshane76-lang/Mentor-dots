import { createInterface } from "node:readline";

// OpenMausBot runs this process over stdio. Only the bound Python turn can
// service this lease. No authorization or file selection comes from the model.
const url = new URL(process.argv[2]);
if (url.protocol !== "http:" || url.hostname !== "127.0.0.1") process.exit(2);
const lines = createInterface({input:process.stdin, crlfDelay:Infinity});
for await (const line of lines) {
    let request;
    try {
        request = JSON.parse(line);
        const response = await fetch(url, {
            method:"POST", headers:{"Content-Type":"application/json"}, body:line,
            redirect:"error", signal:AbortSignal.timeout(240_000),
        });
        if (response.status === 204) continue;
        if (!response.ok) throw Error("Lease ended");
        process.stdout.write(JSON.stringify(await response.json()) + "\n");
    } catch {
        if (request?.id !== undefined) {
            process.stdout.write(JSON.stringify({jsonrpc:"2.0", id:request.id,
                error:{code:-32000,message:"学习工具当前不可用。"}}) + "\n");
        }
    }
}
