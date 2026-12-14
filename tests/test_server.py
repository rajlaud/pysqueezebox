"""
The following tests check the pysqueezebox.Server module while mocking I/O.
"""

import asyncio
from unittest.mock import AsyncMock, Mock, patch

import pytest
from aiohttp import ClientSession, web
from pysqueezebox import Server

# pylint: disable=C0103
# All test coroutines will be treated as marked.
pytestmark = pytest.mark.asyncio


async def test_get_players() -> None:
    """Test async_get_players() method."""
    with patch.object(Server, "async_query", AsyncMock(return_value=None)):
        mock_lms = Server(ClientSession(), "fake-server.internal")
        await mock_lms.async_get_players()
        assert await mock_lms.async_get_player() is None


async def test_async_query() -> None:
    """Test async_query failure modes (successful queries tested by test_integration.py)."""
    lms = Server(None, "fake-server.internal")
    with pytest.raises(ValueError):
        assert await lms.async_query("serverstatus") is None

    response = Mock(status="404", text="could not find page")
    with patch.object(ClientSession, "post", AsyncMock(return_value=response)):
        mock_lms = Server(ClientSession(), "fake-server.internal")
        assert not await mock_lms.async_query("serverstatus")

    with patch.object(
        ClientSession, "post", AsyncMock(side_effect=asyncio.TimeoutError)
    ):
        mock_lms = Server(ClientSession(), "fake-server.internal")
        assert not await mock_lms.async_query("serverstatus")

    data = {"bogus_key": "bogus_value"}
    response = Mock(status=200, json=AsyncMock(return_value=data))
    with patch.object(ClientSession, "post", AsyncMock(return_value=response)):
        mock_lms = Server(ClientSession(), "fake-server.internal")
        assert not await mock_lms.async_query("serverstatus")


@pytest.mark.parametrize(
    ("username", "password", "expected_headers"),
    [
        ("user", "pass", {"Authorization": "Basic dXNlcjpwYXNz"}),
        ("caf\xe9", "ol\xe9", {"Authorization": "Basic Y2Fm6TpvbOk="}),
        ("", "", {"Authorization": "Basic Og=="}),
        (None, None, None),
        ("user", None, None),
        (None, "pass", None),
    ],
)
async def test_async_query_authorization(
    username: str | None,
    password: str | None,
    expected_headers: dict[str, str] | None,
) -> None:
    """Send credentials only when both are supplied, using the existing encoding."""
    response = Mock(status=200, json=AsyncMock(return_value={"result": {}}))
    with patch.object(ClientSession, "post", AsyncMock(return_value=response)) as post:
        async with ClientSession() as session:
            lms = Server(
                session, "fake-server.internal", username=username, password=password
            )
            assert await lms.async_query("serverstatus") == {}
    post.assert_awaited_once_with(
        "http://fake-server.internal:9000/jsonrpc.js",
        data='{"id": "1", "method": "slim.request", "params": ["", ["serverstatus"]]}',
        headers=expected_headers,
    )


@pytest.mark.filterwarnings("error::DeprecationWarning")
async def test_async_query_with_real_session() -> None:
    """Send an authenticated request without aiohttp deprecation warnings."""
    received_headers: list[str | None] = []

    async def handle_request(request: web.Request) -> web.Response:
        received_headers.append(request.headers.get("Authorization"))
        return web.json_response({"result": {}})

    app = web.Application()
    app.router.add_post("/jsonrpc.js", handle_request)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        address = runner.addresses[0]
        assert isinstance(address, tuple)
        port = address[1]
        async with ClientSession() as session:
            lms = Server(session, "127.0.0.1", port, username="user", password="pass")
            assert await lms.async_query("serverstatus") == {}
        assert received_headers == ["Basic dXNlcjpwYXNz"]
    finally:
        await runner.cleanup()
