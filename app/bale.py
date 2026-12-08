import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

TOKEN_PATTERN = r"[0-9]+:[A-Za-z0-9_-]+"

for logger_name in ("httpx", "httpcore"):
    logging.getLogger(logger_name).disabled = True
    logging.getLogger(logger_name).propagate = False


def valid_token(token: str) -> bool:
    """Shape check only; it never proves the token is accepted by Bale."""
    return re.fullmatch(TOKEN_PATTERN, token) is not None


class ConfigError(ValueError):
    """Deployment configuration is wrong; the message is safe to show to an operator."""


class BaleError(Exception):
    def __init__(self, code: int = 0, retry_after: int = 0):
        self.code = code
        self.retry_after = retry_after
        super().__init__(f"Bale API error [{code}]")

    @property
    def retryable(self):
        return self.code in {0, 408, 429} or 500 <= self.code <= 599


class Bale:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None):
        if not valid_token(token):
            raise ConfigError(
                "BALE_TOKEN is missing or malformed; set the token issued by @botfather"
            )
        self._path = f"https://tapi.bale.ai/bot{quote(token, safe=':')}/"
        self._http = httpx.Client(transport=transport, trust_env=False, follow_redirects=False)

    def close(self):
        self._http.close()

    def _call(self, method: str, params: dict[str, Any], timeout: float = 8) -> Any:
        try:
            res = self._http.post(self._path + method, json=params, timeout=timeout)
        except httpx.HTTPError:
            raise BaleError() from None
        try:
            data = res.json()
        except ValueError:
            raise BaleError(res.status_code if res.is_error else 502) from None
        if isinstance(data, dict):
            if data.get("ok") is True and "result" in data and res.is_success:
                return data["result"]
            parameters = data.get("parameters")
            retry = parameters.get("retry_after", 0) if isinstance(parameters, dict) else 0
            code = data.get("error_code")
            raise BaleError(
                code if type(code) is int else res.status_code if res.is_error else 502,
                retry if type(retry) is int and retry > 0 else 0,
            )
        raise BaleError(res.status_code if res.is_error else 502)

    def get_me(self) -> dict:
        result = self._call("getMe", {})
        if not isinstance(result, dict) or type(result.get("id")) is not int:
            raise BaleError(502)
        return result

    def webhook_active(self) -> bool:
        result = self._call("getWebhookInfo", {})
        if not isinstance(result, dict) or not isinstance(result.get("url"), str):
            raise BaleError(502)
        return bool(result["url"])

    def delete_webhook(self):
        if self._call("deleteWebhook", {}) is not True:
            raise BaleError(502)

    def updates(self, offset: int, wait: int = 20) -> list:
        result = self._call(
            "getUpdates", {"offset": offset, "limit": 50, "timeout": wait}, wait + 8
        )
        if not isinstance(result, list):
            raise BaleError(502)
        return result

    def send(self, chat_id: int, body: dict):
        self._call("sendMessage", {"chat_id": chat_id, **body})

    def ack(self, callback_id: str):
        self._call("answerCallbackQuery", {"callback_query_id": callback_id}, 3)

    def commands(self):
        if (
            self._call(
                "setMyCommands",
                {
                    "commands": [
                        {"command": "start", "description": "شروع یا بازگشت به خانه"},
                        {"command": "help", "description": "راهنما"},
                    ]
                },
            )
            is not True
        ):
            raise BaleError(502)


@dataclass(frozen=True)
class Event:
    user: int
    chat: int
    name: str
    username: str | None = None
    text: str | None = None
    callback: str | None = None
    data: str | None = None


def parse(raw: dict) -> Event | None:
    candidate = raw.get("callback_query")
    cb = candidate if isinstance(candidate, dict) else {}
    is_callback = isinstance(candidate, dict)
    message = cb.get("message") if is_callback else raw.get("message")
    chat = message.get("chat") if isinstance(message, dict) else None
    user = (
        cb.get("from")
        if is_callback
        else message.get("from")
        if isinstance(message, dict)
        else None
    )
    if (
        not isinstance(chat, dict)
        or chat.get("type") != "private"
        or not isinstance(user, dict)
        or user.get("is_bot") is not False
    ):
        return None
    uid, cid = user.get("id"), chat.get("id")
    if type(uid) is not int or type(cid) is not int or not (0 < uid < 2**63 and 0 < cid < 2**63):
        return None
    name = user.get("first_name")
    username = user.get("username")
    if is_callback:
        callback, data = cb.get("id"), cb.get("data")
        if not isinstance(callback, str) or not 0 < len(callback) <= 200:
            return None
        text = None
    else:
        callback, data = None, None
        assert isinstance(message, dict)
        text = message.get("text")
        if not isinstance(text, str):
            return None

    def clean(value: str) -> str:
        return value.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")

    return Event(
        uid,
        cid,
        clean(name)[:80] if isinstance(name, str) else "همراه",
        clean(username)[:80] if isinstance(username, str) else None,
        clean(text)[:1000] if isinstance(text, str) else None,
        clean(callback) if callback else None,
        clean(data)[:64] if isinstance(data, str) else None,
    )


def button(label: str, data: str) -> dict:
    if not 1 <= len(data.encode("utf-8")) <= 64:
        raise ValueError("invalid callback size")
    return {"text": label, "callback_data": data}


def message(text: str, rows: list[list[dict]] | None = None) -> dict:
    result: dict[str, Any] = {"text": text}
    if rows:
        result["reply_markup"] = {"inline_keyboard": rows}
    return result


def split_text(text: str, limit=3900):
    while len(text) > limit:
        point = text.rfind("\n", 0, limit)
        if point < 1:
            point = limit
        yield text[:point]
        text = text[point:].lstrip("\n")
    yield text
