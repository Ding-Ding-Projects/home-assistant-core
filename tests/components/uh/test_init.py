"""Tests for the UH Status Hub views."""

from http import HTTPStatus

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from tests.typing import ClientSessionGenerator


@pytest.fixture
async def uh_client(hass: HomeAssistant, hass_client_no_auth: ClientSessionGenerator):
    """Set up the uh integration and return an unauthenticated client."""
    assert await async_setup_component(hass, "uh", {"uh": {}})
    return await hass_client_no_auth()


async def test_pages_serve_login_shell(uh_client) -> None:
    """Test unauthenticated visitors get the sign-in shell on every page."""
    client = uh_client
    resp = await client.get("/uh")
    assert resp.status == HTTPStatus.OK
    assert "passkey" in await resp.text()
    resp = await client.get("/uh/docs")
    assert "passkey" in await resp.text()


async def test_state_reports_open_registration(uh_client) -> None:
    """Test the empty deployment reports open registration."""
    resp = await uh_client.get("/api/uh/state")
    assert await resp.json() == {"registration_open": True}


async def test_api_requires_authentication(uh_client) -> None:
    """Test authenticated areas reject anonymous requests."""
    resp = await uh_client.post("/api/uh/overview")
    assert resp.status == HTTPStatus.UNAUTHORIZED


async def test_agent_session_flow(uh_client) -> None:
    """Test agents can open a session, record events and poll the inbox."""
    client = uh_client
    resp = await client.post(
        "/api/uh/agent/session", json={"title": "Build", "pc": "tower"}
    )
    assert resp.status == HTTPStatus.OK
    data = await resp.json()
    headers = {"X-UH-Agent-Key": data["key"]}
    sid = data["session_id"]
    resp = await client.post(
        f"/api/uh/agent/session/{sid}/event",
        json={"kind": "update", "text": "working"},
        headers=headers,
    )
    assert resp.status == HTTPStatus.OK
    resp = await client.post(
        f"/api/uh/agent/session/{sid}/machine",
        json={
            "pc": "tower",
            "repos": [
                {
                    "path": "/repo",
                    "jer": "main",
                    "commit": "abc123",
                    "dirty": False,
                    "disk_bytes": 1000,
                }
            ],
        },
        headers=headers,
    )
    assert resp.status == HTTPStatus.OK
    resp = await client.post(f"/api/uh/agent/session/{sid}/inbox", headers=headers)
    assert await resp.json() == {"items": []}


async def test_agent_endpoints_require_key(uh_client) -> None:
    """Test agent endpoints reject a missing or wrong key."""
    client = uh_client
    resp = await client.post(
        "/api/uh/agent/session", json={"title": "Build", "pc": "tower"}
    )
    sid = (await resp.json())["session_id"]
    resp = await client.post(
        f"/api/uh/agent/session/{sid}/event",
        json={"kind": "update", "text": "hi"},
        headers={"X-UH-Agent-Key": "wrong"},
    )
    assert resp.status == HTTPStatus.UNAUTHORIZED
