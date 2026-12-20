"""Mentor's local provider preferences. Only public() goes to the webview."""
import base64
import json
import os
import re
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True, slots=True)
class _Provider:
    label: str
    endpoint: str
    models: tuple[str, ...]
    variables: tuple[str, ...]


_PROVIDERS = {
    "deepseek": _Provider(
        "DeepSeek", "https://api.deepseek.com/chat/completions",
        ("deepseek-flash", "deepseek-v4-pro"), ("DEEPSEEK_API_KEY", "DSKEY")),
    "aliyun": _Provider(
        "阿里云百炼", "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        ("qwen-plus", "qwen-flash"), ("DASHSCOPE_API_KEY",)),
}
_LOCK = threading.RLock()
_BAD_FILE = "无法读取模型配置。已暂停在线调用，请检查本机设置文件。"
_BAD_KEY = "无法解密此服务的密钥，请重新填写或清除。"


class ModelRequestError(ValueError):
    """A provider failure with a fixed message safe for the interface."""


@dataclass(frozen=True, slots=True)
class ActiveModel:
    """Backend only. Never return an ActiveModel through the JS bridge."""
    provider: str
    model: str
    endpoint: str
    key: str = field(repr=False)


def _key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[!-~]{1,2048}", value.strip(" ")):
        raise ValueError("请填写有效的 API Key，不能包含换行符或空格。")
    return value.strip(" ")


def _model(value):
    if (not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}", value)
            or value.lower().startswith(("sk-", "sk_")) or re.fullmatch(r"[A-Za-z0-9]{24,}", value)):
        raise ValueError("请填写正确的模型名称，不要填写网址或 API Key。")
    return value


def _entropy(provider):
    # Provider separation: copying an encrypted entry cannot redirect it
    # from one service to another. DPAPI supplies the per-user secret.
    return ("Mentor-dots/provider/v1/" + provider).encode("ascii")


def _protect(provider, key):
    try:
        import win32crypt
        import win32cryptcon
        encrypted = win32crypt.CryptProtectData(
            key.encode("ascii"), "Mentor-dots", _entropy(provider), None, None,
            win32cryptcon.CRYPTPROTECT_UI_FORBIDDEN)
        return base64.b64encode(encrypted).decode("ascii")
    except Exception:
        raise ValueError("无法使用 Windows 当前账户加密保存密钥，原配置未更改。") from None


def _unprotect(provider, blob):
    import win32crypt
    import win32cryptcon
    encrypted = base64.b64decode(blob, validate=True)
    _, plain = win32crypt.CryptUnprotectData(
        encrypted, _entropy(provider), None, None, win32cryptcon.CRYPTPROTECT_UI_FORBIDDEN)
    return _key(plain.decode("ascii"))


def _defaults():
    # null = allow environment, empty = explicitly cleared. Never copy an
    # inherited environment key into settings when editing another field.
    return {"version": 1, "provider": "deepseek", "enabled": False, "providers": {
        name: {"model": spec.models[0], "secret": None} for name, spec in _PROVIDERS.items()
    }}


class ModelSettings:
    def __init__(self, home, enable=True, *, environ=None):
        self._file = Path(home) / "model-settings.json"
        self._isolated = not enable
        self._env = os.environ if environ is None else environ

    def _environment_key(self, name):
        for variable in _PROVIDERS[name].variables:
            value = self._env.get(variable)
            if value:
                try:
                    return _key(value)
                except ValueError:
                    continue
        return ""

    def _read(self):
        if self._isolated:
            return _defaults(), ""
        try:
            with self._file.open("rb") as source:
                raw = source.read(65537)
            if len(raw) > 65536:
                raise ValueError()
            state = json.loads(raw)
            if (set(state) - {"teachers"} != {"version", "enabled", "provider", "providers"}
                    or type(state.get("teachers", False)) is not bool
                    or state["version"] != 1 or type(state["enabled"]) is not bool
                    or state["provider"] not in _PROVIDERS
                    or set(state["providers"]) != set(_PROVIDERS)):
                raise ValueError()
            for record in state["providers"].values():
                if set(record) != {"model", "secret"}:
                    raise ValueError()
                _model(record["model"])
                if record["secret"] is not None and not isinstance(record["secret"], str):
                    raise ValueError()
            return state, ""
        except FileNotFoundError:
            state = _defaults()
            for name in _PROVIDERS:
                if self._environment_key(name):
                    state.update(provider=name, enabled=True)
                    break
            return state, ""
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            return _defaults(), _BAD_FILE

    def _resolve(self, name, record):
        if self._isolated:
            return "", "none", ""
        blob = record["secret"]
        if blob is None:
            key = self._environment_key(name)
            return key, "env" if key else "none", ""
        if not blob:
            return "", "none", ""
        try:
            return _unprotect(name, blob), "saved", ""
        except Exception:
            # Never silently fall back to another account on decrypt failure.
            return "", "none", _BAD_KEY

    def public(self):
        with _LOCK:
            data, error = self._read()
            selected = data["provider"]
            providers = {}
            for name, spec in _PROVIDERS.items():
                record = data["providers"][name]
                key, source, warning = ("", "none", "") if error else self._resolve(name, record)
                providers[name] = dict(label=spec.label, model=record["model"], models=list(spec.models),
                                       configured=bool(key), source=source, error=warning)
            current = providers[selected]
            return dict(teachers=data.get("teachers", False), enabled=data["enabled"], provider=selected, model=current["model"],
                        configured=current["configured"], isolated=self._isolated,
                        error=error or current["error"], providers=providers)

    def active(self):
        with _LOCK:
            data, error = self._read()
            if error or not data["enabled"]:
                return None
            name = data["provider"]
            record = data["providers"][name]
            key, _, _ = self._resolve(name, record)
            if not key:
                return None
            return ActiveModel(name, record["model"], _PROVIDERS[name].endpoint, key)

    def vision(self):
        """Single-image capability. Never reuse the text provider's key or URL."""
        with _LOCK:
            data, error = self._read()
            if error or not data["enabled"]:
                return None
            key, _, _ = self._resolve("aliyun", data["providers"]["aliyun"])
            if key:
                return ActiveModel("aliyun", "qwen3-vl-plus", _PROVIDERS["aliyun"].endpoint, key)

    def update(self, payload):
        if self._isolated:
            raise ValueError("示例窗口仅供离线体验，不能修改模型配置。")
        fields = {"provider", "model", "enabled", "apiKey", "clearKey", "useEnv", "teachers"}
        if (not isinstance(payload, dict) or not payload or not payload.keys() <= fields
                or any(type(payload[k]) is not bool for k in ("enabled", "clearKey", "useEnv", "teachers") if k in payload)):
            raise ValueError("模型设置格式不正确。")
        with _LOCK:
            data, error = self._read()
            if error:
                raise ValueError(error)
            name = payload.get("provider", data["provider"])
            if not isinstance(name, str) or name not in _PROVIDERS:
                raise ValueError("请选择 DeepSeek 或阿里云百炼。")
            record = data["providers"][name]
            model = _model(payload.get("model", record["model"]))
            key = payload.get("apiKey", "")
            clear, restore = payload.get("clearKey", False), payload.get("useEnv", False)
            if not isinstance(key, str) or sum((bool(key), clear, restore)) > 1:
                raise ValueError("请只选择填写密钥、清除密钥或使用环境变量中的一项。")
            if key:
                key = _key(key)
            # A paste into the wrong field must not turn an existing credential
            # into a public label, even after switching providers.
            if "model" in payload:
                for other, saved in data["providers"].items():
                    # Check shadowed aliases as well, e.g. DSKEY when a saved
                    # DeepSeek key takes precedence over both environment names.
                    aliases = _PROVIDERS[other].variables
                    if (model == self._resolve(other, saved)[0]
                            or any(model == (self._env.get(alias) or "").strip() for alias in aliases)):
                        raise ValueError("模型名称不能填写 API Key。")
            if key:
                if model == key or any(item["model"] == key for item in data["providers"].values()):
                    raise ValueError("模型名称和 API Key 不能相同。")
                record["secret"] = _protect(name, key)
            elif clear:
                record["secret"] = ""
            elif restore:
                if not self._environment_key(name):
                    raise ValueError("未找到该服务的有效环境变量，已有密钥保持不变。")
                record["secret"] = None
            record["model"] = model
            # Forgetting an inactive account must not disable the selected service.
            if not clear or name == data["provider"]:
                if name != data["provider"] or key or clear or restore or not payload.get("enabled", data["enabled"]):
                    data["teachers"] = False
                if "teachers" in payload:
                    data["teachers"] = payload["teachers"] and not clear
                data.update(provider=name, enabled=payload.get("enabled", data["enabled"]))
            self._write(data)
            return self.public()

    def _write(self, data):
        pending = None
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self._file.parent,
                                             prefix=".model-", delete=False) as target:
                pending = Path(target.name)
                json.dump(data, target, ensure_ascii=False)
                target.flush()
                os.fsync(target.fileno())
            os.replace(pending, self._file)
        except OSError:
            raise ValueError("无法保存模型设置，原配置未更改。请检查存储空间与写入权限。") from None
        finally:
            if pending is not None:
                try:
                    pending.unlink(missing_ok=True)
                except OSError:
                    pass  # Encrypted temporary file may still be held by Windows.
