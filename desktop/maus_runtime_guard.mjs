import { Server } from "node:http";
import { Socket } from "node:net";

// Only the launcher and its model/MCP bridge can reach this source checkout.
const token = process.env.MENTOR_OMB_HOST_TOKEN;
const port = Number(process.env.OMB_PORT);
const bridgePort = Number(process.env.MENTOR_OMB_BRIDGE_PORT);
if (!token || !port || !bridgePort) throw Error("Missing Mentor runtime configuration");
delete process.env.MENTOR_OMB_HOST_TOKEN;
process.stdin.resume();
process.stdin.on("end", () => process.exit(0));

const emit = Server.prototype.emit;
Server.prototype.emit = function (kind, ...args) {
    if ((kind === "request" || kind === "upgrade") && this.address()?.port === port) {
        const [request, response] = args;
        if (request.headers["x-mentor-host"] !== token) {
            if (kind === "upgrade") response.destroy();
            else {
                response.writeHead(403);
                response.end();
            }
            return true;
        }
    }
    return emit.call(this, kind, ...args);
};

const connect = Socket.prototype.connect;
Socket.prototype.connect = function (...args) {
    const values = Array.isArray(args[0]) ? args[0] : args;
    const option = typeof values[0] === "object" ? values[0] : {port: values[0], host: values[1]};
    if (!option || option.path || option.host !== "127.0.0.1" || ![bridgePort, port].includes(Number(option.port))) {
        // Keep the normal async error contract of net.connect.
        queueMicrotask(() => this.destroy(Object.assign(Error("Connection outside the Mentor runtime"), {code:"EACCES"})));
        return this;
    }
    return connect.apply(this, args);
};
