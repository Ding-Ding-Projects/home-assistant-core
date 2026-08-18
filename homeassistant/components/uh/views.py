"""HTTP views for the UH Status Hub."""

import time
from typing import Any

from aiohttp import web
from yarl import URL

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DATA_HUB, DELETE_CONFIRM_TEMPLATE, SESSION_COOKIE, SESSION_TTL
from .hub import UhError, UhHub
from .pages import APP_PAGE, LOGIN_PAGE


def _hub(request: web.Request) -> UhHub:
    hass: HomeAssistant = request.app[KEY_HASS]
    return hass.data[DATA_HUB]


def _current_user(request: web.Request) -> dict[str, Any] | None:
    return _hub(request).user_from_session(request.cookies.get(SESSION_COOKIE))


def _require_user(request: web.Request) -> dict[str, Any]:
    _check_origin(request)
    user = _current_user(request)
    if user is None:
        raise web.HTTPUnauthorized(
            text='{"error": "Authentication required"}',
            content_type="application/json",
        )
    return user


def _check_origin(request: web.Request) -> None:
    """Reject cross-site unsafe requests; cookie auth needs CSRF protection."""
    if request.method in ("GET", "HEAD"):
        return
    origin = request.headers.get("Origin")
    if origin and URL(origin).host not in (request.url.host, None):
        raise web.HTTPForbidden(
            text='{"error": "Cross-origin request rejected"}',
            content_type="application/json",
        )


def _error(err: Exception, status: int = 400) -> web.Response:
    return web.json_response({"error": str(err)}, status=status)


class UhPageView(HomeAssistantView):
    """Serve the authentication-gated shell for every /uh page."""

    url = "/uh"
    extra_urls = ["/uh/{page}"]
    name = "uh:page"
    requires_auth = False

    async def get(self, request: web.Request, page: str = "") -> web.Response:
        """Serve the app shell, or the sign-in shell when unauthenticated."""
        html = APP_PAGE if _current_user(request) else LOGIN_PAGE
        return web.Response(text=html, content_type="text/html")


class UhStateView(HomeAssistantView):
    """Expose only whether first-visitor registration is open."""

    url = "/api/uh/state"
    name = "api:uh:state"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        """Return the public bootstrap state."""
        return web.json_response({"registration_open": _hub(request).registration_open})


class UhRegisterBeginView(HomeAssistantView):
    """Issue a registration challenge."""

    url = "/api/uh/webauthn/register/begin"
    name = "api:uh:register:begin"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Return a fresh challenge."""
        _check_origin(request)
        return web.json_response({"challenge": _hub(request).new_challenge("register")})


class UhRegisterFinishView(HomeAssistantView):
    """Complete registration with a new credential."""

    url = "/api/uh/webauthn/register/finish"
    name = "api:uh:register:finish"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Store the credential and sign the visitor in."""
        _check_origin(request)
        hub = _hub(request)
        body = await request.json()
        try:
            user = hub.register_user(
                str(body.get("name", "")), body.get("invite"), body["credential"]
            )
        except (UhError, KeyError, ValueError) as err:
            return _error(err)
        token = hub.create_http_session(user["id"])
        await hub.async_save()
        return _session_response(request, token)


class UhLoginBeginView(HomeAssistantView):
    """Issue a login challenge and known credential ids."""

    url = "/api/uh/webauthn/login/begin"
    name = "api:uh:login:begin"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Return a challenge plus registered credential ids."""
        _check_origin(request)
        hub = _hub(request)
        credentials = [
            cred["id"] for user in hub.data["users"] for cred in user["credentials"]
        ]
        return web.json_response(
            {"challenge": hub.new_challenge("login"), "credentials": credentials}
        )


class UhLoginFinishView(HomeAssistantView):
    """Verify a login assertion."""

    url = "/api/uh/webauthn/login/finish"
    name = "api:uh:login:finish"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Verify the assertion and set the session cookie."""
        _check_origin(request)
        hub = _hub(request)
        body = await request.json()
        try:
            user = hub.verify_assertion(request.url.host or "", body)
        except (UhError, KeyError, ValueError) as err:
            hub.audit("login_failed", str(err))
            return _error(err, status=401)
        hub.audit("login", user["name"])
        token = hub.create_http_session(user["id"])
        await hub.async_save()
        return _session_response(request, token)


def _session_response(request: web.Request, token: str) -> web.Response:
    response = web.json_response({"ok": True})
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_TTL,
        httponly=True,
        samesite="Strict",
        secure=request.secure,
        path="/",
    )
    return response


class UhLogoutView(HomeAssistantView):
    """End the current browser session."""

    url = "/api/uh/logout"
    name = "api:uh:logout"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Drop the session and clear the cookie."""
        _check_origin(request)
        hub = _hub(request)
        hub.drop_http_session(request.cookies.get(SESSION_COOKIE))
        await hub.async_save()
        response = web.json_response({"ok": True})
        response.del_cookie(SESSION_COOKIE, path="/")
        return response


class UhMeView(HomeAssistantView):
    """Return the signed-in user's profile and settings."""

    url = "/api/uh/me"
    name = "api:uh:me"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Return profile data."""
        user = _require_user(request)
        return web.json_response(
            {
                "name": user["name"],
                "is_owner": user["is_owner"],
                "settings": user["settings"],
            }
        )


class UhSettingsView(HomeAssistantView):
    """Update the signed-in user's own view preferences."""

    url = "/api/uh/settings"
    name = "api:uh:settings"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Merge allowed settings keys."""
        user = _require_user(request)
        body = await request.json()
        for key in ("appearance", "funny_level", "language"):
            if key in body:
                user["settings"][key] = body[key]
        await _hub(request).async_save()
        return web.json_response({"ok": True})


class UhOverviewView(HomeAssistantView):
    """Aggregate data for every authenticated area."""

    url = "/api/uh/overview"
    name = "api:uh:overview"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Return sessions, docs, downloads, changelog and machines."""
        _require_user(request)
        hub = _hub(request)
        sessions = [
            {
                "id": s["id"],
                "title": s["title"],
                "pc": s["pc"],
                "updated": s["updated"],
                "entries": len(s["record"]),
            }
            for s in hub.data["agent_sessions"]
        ]
        machines: dict[str, Any] = {}
        for session in hub.data["agent_sessions"]:
            if session["machine"]:
                machines[session["machine"]["pc"]] = session["machine"]
        return web.json_response(
            {
                "sessions": sessions,
                "docs": hub.data["docs"],
                "downloads": hub.data["downloads"],
                "changelog": hub.data["changelog"],
                "machines": list(machines.values()),
            }
        )


class UhSessionView(HomeAssistantView):
    """Serve one agent session's searchable record."""

    url = "/api/uh/sessions/{session_id}"
    name = "api:uh:session"
    requires_auth = False

    async def post(self, request: web.Request, session_id: str) -> web.Response:
        """Return the record, filtered by the q search parameter."""
        _require_user(request)
        try:
            session = _hub(request).agent_session(session_id)
        except UhError as err:
            return _error(err, status=404)
        query = request.query.get("q", "").lower()
        record = [
            entry
            for entry in session["record"]
            if query in entry["text"].lower() or query in entry["kind"]
        ]
        return web.json_response(
            {"id": session["id"], "title": session["title"], "record": record}
        )


class UhSessionMessageView(HomeAssistantView):
    """Deliver authenticated user requests and replies to a session inbox."""

    url = "/api/uh/sessions/{session_id}/message"
    name = "api:uh:session:message"
    requires_auth = False

    async def post(self, request: web.Request, session_id: str) -> web.Response:
        """Queue a request, reply, or super-confirmed deletion request."""
        user = _require_user(request)
        hub = _hub(request)
        body = await request.json()
        kind = body.get("kind")
        if kind not in ("request", "reply", "delete_request"):
            return _error(UhError("Unknown message kind"))
        try:
            session = hub.agent_session(session_id)
        except UhError as err:
            return _error(err, status=404)
        if kind == "delete_request":
            expected = DELETE_CONFIRM_TEMPLATE.format(session_id=session_id)
            if body.get("confirm") != expected:
                return _error(
                    UhError(
                        "Deletion requires the exact destructive "
                        f"confirmation phrase: {expected}"
                    )
                )
            hub.audit("delete_requested", session_id)
        item = {
            "id": hub.add_record(
                session, kind, str(body.get("text", "")), user["name"]
            )["id"],
            "ts": time.time(),
            "kind": kind,
            "text": str(body.get("text", ""))[:4000],
            "by": user["name"],
            "question_id": body.get("question_id"),
            "delivered": False,
        }
        session["inbox"].append(item)
        await hub.async_save()
        return web.json_response({"ok": True})


class UhUsersView(HomeAssistantView):
    """Owner-only user listing."""

    url = "/api/uh/users"
    name = "api:uh:users"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Return all users to the owner."""
        user = _require_user(request)
        if not user["is_owner"]:
            return _error(UhError("Owner only"), status=403)
        return web.json_response(
            {
                "users": [
                    {"id": u["id"], "name": u["name"], "is_owner": u["is_owner"]}
                    for u in _hub(request).data["users"]
                ]
            }
        )


class UhUserRemoveView(HomeAssistantView):
    """Owner-only user removal."""

    url = "/api/uh/users/{user_id}/remove"
    name = "api:uh:users:remove"
    requires_auth = False

    async def post(self, request: web.Request, user_id: str) -> web.Response:
        """Remove a reader's access."""
        user = _require_user(request)
        if not user["is_owner"]:
            return _error(UhError("Owner only"), status=403)
        hub = _hub(request)
        try:
            hub.remove_user(user_id)
        except UhError as err:
            return _error(err)
        await hub.async_save()
        return web.json_response({"ok": True})


class UhInviteView(HomeAssistantView):
    """Owner-only single-use expiring invitations."""

    url = "/api/uh/invite"
    name = "api:uh:invite"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Create an invitation."""
        user = _require_user(request)
        if not user["is_owner"]:
            return _error(UhError("Owner only"), status=403)
        hub = _hub(request)
        invite = hub.create_invite()
        await hub.async_save()
        return web.json_response(
            {"token": invite["token"], "expires": invite["expires"]}
        )


def _agent_session(request: web.Request, session_id: str) -> dict[str, Any]:
    key = request.headers.get("X-UH-Agent-Key", "")
    return _hub(request).agent_session_by_key(session_id, key)


class UhAgentSessionView(HomeAssistantView):
    """Agents open their own independently keyed live session."""

    url = "/api/uh/agent/session"
    name = "api:uh:agent:session"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Open a session and return its private key."""
        hub = _hub(request)
        body = await request.json()
        session = hub.open_agent_session(
            str(body.get("title", "")), str(body.get("pc", ""))
        )
        await hub.async_save()
        return web.json_response({"session_id": session["id"], "key": session["key"]})


class UhAgentEventView(HomeAssistantView):
    """Agents append updates, evidence, gates and ❓ questions."""

    url = "/api/uh/agent/session/{session_id}/event"
    name = "api:uh:agent:event"
    requires_auth = False

    async def post(self, request: web.Request, session_id: str) -> web.Response:
        """Append a record entry."""
        hub = _hub(request)
        try:
            session = _agent_session(request, session_id)
        except UhError as err:
            return _error(err, status=401)
        body = await request.json()
        kind = body.get("kind", "update")
        if kind not in ("update", "evidence", "gate", "question", "huipoint"):
            return _error(UhError("Unknown event kind"))
        hub.add_record(session, kind, str(body.get("text", "")), "agent")
        await hub.async_save()
        return web.json_response({"ok": True})


class UhAgentMachineView(HomeAssistantView):
    """Agents report the PC and every local repository with disk usage."""

    url = "/api/uh/agent/session/{session_id}/machine"
    name = "api:uh:agent:machine"
    requires_auth = False

    async def post(self, request: web.Request, session_id: str) -> web.Response:
        """Store the machine capacity report."""
        hub = _hub(request)
        try:
            session = _agent_session(request, session_id)
        except UhError as err:
            return _error(err, status=401)
        body = await request.json()
        session["machine"] = {
            "pc": str(body.get("pc", session["pc"]))[:120],
            "repos": [
                {
                    "path": str(r.get("path", ""))[:300],
                    "jer": str(r.get("jer", ""))[:100],
                    "commit": str(r.get("commit", ""))[:64],
                    "dirty": bool(r.get("dirty")),
                    "disk_bytes": int(r.get("disk_bytes", 0)),
                }
                for r in body.get("repos", [])
            ],
        }
        await hub.async_save()
        return web.json_response({"ok": True})


class UhAgentInboxView(HomeAssistantView):
    """Bounded-interval inbox polling endpoint for agents."""

    url = "/api/uh/agent/session/{session_id}/inbox"
    name = "api:uh:agent:inbox"
    requires_auth = False

    async def post(self, request: web.Request, session_id: str) -> web.Response:
        """Return undelivered items and mark them delivered."""
        hub = _hub(request)
        try:
            session = _agent_session(request, session_id)
        except UhError as err:
            return _error(err, status=401)
        pending = [item for item in session["inbox"] if not item["delivered"]]
        for item in pending:
            item["delivered"] = True
        if pending:
            await hub.async_save()
        return web.json_response({"items": pending})


class UhAgentPublishView(HomeAssistantView):
    """Agents publish docs, downloads and changelog entries."""

    url = "/api/uh/agent/session/{session_id}/publish"
    name = "api:uh:agent:publish"
    requires_auth = False

    async def post(self, request: web.Request, session_id: str) -> web.Response:
        """Append a published item to the requested area."""
        hub = _hub(request)
        try:
            _agent_session(request, session_id)
        except UhError as err:
            return _error(err, status=401)
        body = await request.json()
        area = body.get("area")
        if area not in ("docs", "downloads", "changelog"):
            return _error(UhError("Unknown publish area"))
        hub.data[area].append(
            {
                "title": str(body.get("title", ""))[:200],
                "body": str(body.get("body", ""))[:8000],
                "text": str(body.get("text", ""))[:8000],
                "url": str(body.get("url", ""))[:500],
                "ts": time.time(),
                "updated": time.time(),
            }
        )
        await hub.async_save()
        return web.json_response({"ok": True})


VIEWS = [
    UhPageView,
    UhStateView,
    UhRegisterBeginView,
    UhRegisterFinishView,
    UhLoginBeginView,
    UhLoginFinishView,
    UhLogoutView,
    UhMeView,
    UhSettingsView,
    UhOverviewView,
    UhSessionView,
    UhSessionMessageView,
    UhUsersView,
    UhUserRemoveView,
    UhInviteView,
    UhAgentSessionView,
    UhAgentEventView,
    UhAgentMachineView,
    UhAgentInboxView,
    UhAgentPublishView,
]
