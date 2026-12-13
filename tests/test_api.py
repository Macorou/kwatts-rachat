"""Connexion et reconnexion au compte kWatts."""

import asyncio

import aiohttp
import pytest

from custom_components.kwatts_rachat.api import (
    KWattsAuthError,
    KWattsClient,
    KWattsConnectionError,
    KWattsError,
)


class Response:
    def __init__(self, status, payload):
        self.status = status
        self.payload = payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        return self.payload


class Session:
    """Rejoue des réponses dans l'ordre et note les requêtes."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.requests.append((url.split("/api_front/")[1], json, headers or {}))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return Response(*reply)


LOGIN_OK = (200, {"STATUS": "Success", "SESSION_TOKEN": "jeton-1"})
LOGIN_OK_2 = (200, {"STATUS": "Success", "SESSION_TOKEN": "jeton-2"})
UNAUTHORIZED = (401, {"message": "unauthorized"})


async def run(session, path="account/globalInfos/"):
    client = KWattsClient(session, "a@example.test", "secret-de-test")
    return await client.call(path)


async def test_logs_in_then_sends_the_token():
    session = Session(LOGIN_OK, (200, {"STATUS": "Success", "DATA": 1}))
    assert (await run(session))["DATA"] == 1
    assert session.requests[0][0] == "login/"
    assert session.requests[0][1]["email"] == "a@example.test"
    assert session.requests[1][2]["Authorization"] == "Bearer jeton-1"


async def test_expired_token_triggers_one_new_login():
    session = Session(LOGIN_OK, UNAUTHORIZED, LOGIN_OK_2, (200, {"ok": True}))
    assert await run(session) == {"ok": True}
    assert session.requests[3][2]["Authorization"] == "Bearer jeton-2"


async def test_still_unauthorized_after_new_login_is_not_a_password_problem():
    session = Session(LOGIN_OK, UNAUTHORIZED, LOGIN_OK_2, UNAUTHORIZED)
    with pytest.raises(KWattsError) as error:
        await run(session)
    assert not isinstance(error.value, KWattsAuthError)


async def test_refused_login_is_an_auth_error():
    with pytest.raises(KWattsAuthError):
        await run(Session((200, {"STATUS": "Failed"})))


@pytest.mark.parametrize(
    "reply",
    [(429, {}), (503, {}), aiohttp.ClientError("coupure"), asyncio.TimeoutError()],
)
async def test_server_trouble_is_a_connection_error(reply):
    with pytest.raises(KWattsConnectionError):
        await run(Session(reply))


async def test_error_messages_never_contain_credentials():
    with pytest.raises(KWattsAuthError) as error:
        await run(Session((200, {"STATUS": "Failed", "INFO": "secret-de-test"})))
    assert "secret-de-test" not in str(error.value)
    assert "a@example.test" not in str(error.value)


@pytest.mark.parametrize(
    "path",
    ["account/withdrawRequest/", "account/addIban/", "contract/sign/step1/"],
)
async def test_refuses_any_path_that_is_not_a_known_read(path):
    session = Session()
    with pytest.raises(ValueError):
        await run(session, path)
    assert session.requests == []
