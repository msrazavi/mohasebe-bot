import json

import httpx
import pytest

from app.bale import Bale, BaleError, ConfigError, button, message, parse, valid_token


def test_token_shape_validation():
    assert valid_token("123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw")
    assert valid_token("0:MOCK_ONLY_NOT_USED_NETWORK")
    for bad in ("", "123456789", ":abc", "abc:def", "123:abc def", "123:abc\n", " 123:abc"):
        assert not valid_token(bad)
    with pytest.raises(ConfigError):
        Bale("not-a-token")


def test_official_payloads():
    token = "12:mock-only"
    keyboard = message("درود", [[button("ثبت", "1:entry:42")]])
    expected = [
        ("getMe", {}, {"id": 2**40}),
        ("getWebhookInfo", {}, {"url": ""}),
        ("getUpdates", {"offset": 567, "limit": 50, "timeout": 20}, []),
        ("answerCallbackQuery", {"callback_query_id": "abc"}, True),
        ("sendMessage", {"chat_id": 2**42, **keyboard}, {"message_id": 3}),
    ]

    def respond(request):
        method, args, result = expected.pop(0)
        assert request.method == "POST"
        assert request.url.path == f"/bot{token}/{method}"
        assert json.loads(request.content) == args
        return httpx.Response(200, json={"ok": True, "result": result})

    bale = Bale(token, httpx.MockTransport(respond))
    try:
        assert bale.get_me()["id"] == 2**40
        assert not bale.webhook_active()
        assert bale.updates(567) == []
        bale.ack("abc")
        bale.send(2**42, keyboard)
        assert not expected
    finally:
        bale.close()


def test_error_parsing_and_token_redaction(caplog):
    token = "12:mock-only"

    def timeout(request):
        raise httpx.ReadTimeout(str(request.url), request=request)

    for handler, code, delay, retryable in [
        (timeout, 0, 0, True),
        (
            lambda request: httpx.Response(
                401, json={"ok": False, "error_code": 401, "description": token}
            ),
            401,
            0,
            False,
        ),
        (
            lambda request: httpx.Response(
                429, json={"ok": False, "error_code": 429, "parameters": {"retry_after": 42}}
            ),
            429,
            42,
            True,
        ),
    ]:
        bale = Bale(token, httpx.MockTransport(handler))
        with pytest.raises(BaleError) as raised:
            bale.get_me()
        assert (raised.value.code, raised.value.retry_after, raised.value.retryable) == (
            code,
            delay,
            retryable,
        )
        assert token not in str(raised.value) + caplog.text
        bale.close()


def test_callback_identity_and_group_rejection():
    item = {
        "callback_query": {
            "id": "abc",
            "from": {"id": 2**42, "is_bot": False},
            "message": {"chat": {"type": "private", "id": 2**42}},
            "data": "1:done:3",
        }
    }
    event = parse(item)
    assert event and event.user == 2**42
    item["callback_query"]["message"]["chat"]["type"] = "group"
    assert parse(item) is None
