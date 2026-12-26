"""The JSON-RPC/MCP surface for one scoped task."""
import json


class ValidationError(ValueError):
    pass


class ToolUnavailable(ValidationError):
    """No further attempts with this tool are useful in the current turn."""


class TurnStopped(ValueError):
    pass


class TaskTools:
    started = False

    def request(self, request):
        method = request.get("method")
        if method == "notifications/initialized":
            return None
        response = {"jsonrpc": "2.0", "id": request.get("id")}
        if method == "initialize":
            self.started = True
            response["result"] = dict(protocolVersion="2025-11-25", capabilities={"tools": {}},
                                      serverInfo={"name": self.name, "version": "1"})
        elif not self.started:
            response["error"] = {"code": -32000, "message": "请先初始化工具。"}
        elif method == "tools/list":
            response["result"] = {"tools": self.list_tools()}
        elif method == "tools/call":
            params = request.get("params") or {}
            try:
                if not isinstance(params, dict) or not isinstance(params.get("name"), str) or not isinstance(
                        params.get("arguments", {}), dict):
                    raise ValidationError("工具参数无效。")
                result = self.call(params["name"], params.get("arguments", {}))
                response["result"] = {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                                      "structuredContent": result}
            except ValidationError as error:
                response["result"] = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
                if isinstance(error, ToolUnavailable):
                    response["result"]["_meta"] = {"unavailable": True}
        else:
            response["error"] = {"code": -32601, "message": "此任务未提供该方法。"}
        return response
