"""Storage, user, WebAuthn huikey and agent-session logic for UH Status Hub."""

import base64
import hashlib
import json
import logging
import secrets
import time
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.serialization import load_der_public_key

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import (
    ALG_ES256,
    ALG_RS256,
    CHALLENGE_TTL,
    INVITE_TTL,
    SESSION_TTL,
    STORAGE_KEY,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)


def _b64url_decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def b64url_encode(data: bytes) -> str:
    """Encode bytes as unpadded base64url."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class UhError(Exception):
    """Error raised for invalid UH requests."""


class UhHub:
    """Owns all persisted UH state and authentication rules."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the hub."""
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.data: dict[str, Any] = {}
        self._challenges: dict[str, tuple[str, float]] = {}

    async def async_load(self) -> None:
        """Load persisted state."""
        self.data = await self._store.async_load() or {
            "users": [],
            "invites": [],
            "http_sessions": [],
            "agent_sessions": [],
            "docs": [],
            "downloads": [],
            "changelog": [],
            "audit": [],
        }

    async def async_save(self) -> None:
        """Persist state."""
        await self._store.async_save(self.data)

    def audit(self, event: str, detail: str) -> None:
        """Append an audit record. Recovery is SSH-side only, so keep a trail."""
        self.data["audit"].append({"ts": time.time(), "event": event, "detail": detail})
        self.data["audit"] = self.data["audit"][-500:]

    @property
    def registration_open(self) -> bool:
        """First visitor may claim ownership only while no user exists."""
        return not self.data["users"]

    def new_challenge(self, purpose: str) -> str:
        """Issue a short-lived WebAuthn challenge."""
        challenge = b64url_encode(secrets.token_bytes(32))
        self._challenges[challenge] = (purpose, time.time() + CHALLENGE_TTL)
        return challenge

    def consume_challenge(self, challenge: str, purpose: str) -> None:
        """Validate and invalidate a previously issued challenge."""
        entry = self._challenges.pop(challenge, None)
        if entry is None or entry[0] != purpose or entry[1] < time.time():
            raise UhError("Unknown or expired challenge")

    def _check_client_data(
        self, client_data_b64: str, expected_type: str, purpose: str
    ) -> None:
        client_data = json.loads(_b64url_decode(client_data_b64))
        if client_data.get("type") != expected_type:
            raise UhError("Unexpected client data type")
        self.consume_challenge(client_data.get("challenge", ""), purpose)

    def register_user(
        self,
        name: str,
        invite_token: str | None,
        credential: dict[str, Any],
    ) -> dict[str, Any]:
        """Register a user with a new huikey credential."""
        is_owner = self.registration_open
        if not is_owner:
            invite = self._take_invite(invite_token)
            self.audit("invite_used", invite["token"][:8])
        self._check_client_data(
            credential["clientDataJSON"], "webauthn.create", "register"
        )
        alg = int(credential["alg"])
        if alg not in (ALG_ES256, ALG_RS256):
            raise UhError("Unsupported credential algorithm")
        user: dict[str, Any] = {
            "id": secrets.token_hex(8),
            "name": name[:64] or "Reader",
            "is_owner": is_owner,
            "created": time.time(),
            "settings": {"appearance": "auto", "funny_level": 1, "language": "en"},
            "credentials": [
                {
                    "id": credential["id"],
                    "public_key": credential["publicKey"],
                    "alg": alg,
                }
            ],
        }
        self.data["users"].append(user)
        self.audit("register", f"{user['name']} owner={is_owner}")
        return user

    def _take_invite(self, token: str | None) -> dict[str, Any]:
        now = time.time()
        for invite in self.data["invites"]:
            if (
                token
                and secrets.compare_digest(invite["token"], token)
                and invite["used_by"] is None
                and invite["expires"] > now
            ):
                invite["used_by"] = "pending"
                return invite
        raise UhError("Registration is closed; a valid invitation is required")

    def create_invite(self) -> dict[str, Any]:
        """Create a single-use expiring invitation."""
        invite: dict[str, Any] = {
            "token": secrets.token_urlsafe(24),
            "expires": time.time() + INVITE_TTL,
            "used_by": None,
        }
        self.data["invites"].append(invite)
        self.audit("invite_created", invite["token"][:8])
        return invite

    def remove_user(self, user_id: str) -> None:
        """Remove a non-owner user and their sessions."""
        user = self.get_user(user_id)
        if user is None:
            raise UhError("Unknown user")
        if user["is_owner"]:
            raise UhError(
                "The owner cannot be removed from the site; owner recovery is "
                "an audited operator-side operation"
            )
        self.data["users"].remove(user)
        self.data["http_sessions"] = [
            s for s in self.data["http_sessions"] if s["user_id"] != user_id
        ]
        self.audit("user_removed", user["name"])

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        """Return a user by id."""
        return next((u for u in self.data["users"] if u["id"] == user_id), None)

    def verify_assertion(self, rp_id: str, assertion: dict[str, Any]) -> dict[str, Any]:
        """Verify a WebAuthn login assertion and return the matching user."""
        cred_id = assertion["id"]
        user = credential = None
        for candidate in self.data["users"]:
            for cred in candidate["credentials"]:
                if cred["id"] == cred_id:
                    user, credential = candidate, cred
        if user is None or credential is None:
            raise UhError("Unknown credential")
        self._check_client_data(assertion["clientDataJSON"], "webauthn.get", "login")
        auth_data = _b64url_decode(assertion["authenticatorData"])
        if len(auth_data) < 37:
            raise UhError("Malformed authenticator data")
        if auth_data[:32] != hashlib.sha256(rp_id.encode()).digest():
            raise UhError("Relying party mismatch")
        if not auth_data[32] & 1:
            raise UhError("User presence not asserted")
        signed = (
            auth_data
            + hashlib.sha256(_b64url_decode(assertion["clientDataJSON"])).digest()
        )
        signature = _b64url_decode(assertion["signature"])
        public_key = load_der_public_key(_b64url_decode(credential["public_key"]))
        try:
            if credential["alg"] == ALG_ES256:
                if not isinstance(public_key, ec.EllipticCurvePublicKey):
                    raise UhError("Stored key does not match its algorithm")
                public_key.verify(signature, signed, ec.ECDSA(hashes.SHA256()))
            else:
                if not isinstance(public_key, rsa.RSAPublicKey):
                    raise UhError("Stored key does not match its algorithm")
                public_key.verify(
                    signature, signed, padding.PKCS1v15(), hashes.SHA256()
                )
        except InvalidSignature as err:
            raise UhError("Signature verification failed") from err
        return user

    def create_http_session(self, user_id: str) -> str:
        """Create a browser session token."""
        token = secrets.token_urlsafe(32)
        now = time.time()
        self.data["http_sessions"] = [
            s for s in self.data["http_sessions"] if s["expires"] > now
        ]
        self.data["http_sessions"].append(
            {"token": token, "user_id": user_id, "expires": now + SESSION_TTL}
        )
        return token

    def user_from_session(self, token: str | None) -> dict[str, Any] | None:
        """Resolve a session cookie to its user."""
        if not token:
            return None
        now = time.time()
        for session in self.data["http_sessions"]:
            if secrets.compare_digest(session["token"], token):
                if session["expires"] < now:
                    return None
                return self.get_user(session["user_id"])
        return None

    def drop_http_session(self, token: str | None) -> None:
        """End a browser session."""
        if token:
            self.data["http_sessions"] = [
                s
                for s in self.data["http_sessions"]
                if not secrets.compare_digest(s["token"], token)
            ]

    def open_agent_session(self, title: str, pc: str) -> dict[str, Any]:
        """Open an independently keyed live agent session."""
        session: dict[str, Any] = {
            "id": secrets.token_hex(6),
            "key": secrets.token_urlsafe(24),
            "title": title[:120] or "Agent session",
            "pc": pc[:120],
            "created": time.time(),
            "updated": time.time(),
            "record": [],
            "inbox": [],
            "machine": None,
        }
        self.data["agent_sessions"].append(session)
        self.audit("agent_session_opened", session["id"])
        return session

    def agent_session(self, session_id: str) -> dict[str, Any]:
        """Return an agent session by id."""
        session = next(
            (s for s in self.data["agent_sessions"] if s["id"] == session_id), None
        )
        if session is None:
            raise UhError("Unknown session")
        return session

    def agent_session_by_key(self, session_id: str, key: str) -> dict[str, Any]:
        """Return an agent session, checking its private key."""
        session = self.agent_session(session_id)
        if not secrets.compare_digest(session["key"], key):
            raise UhError("Invalid agent key")
        return session

    def add_record(
        self, session: dict[str, Any], kind: str, text: str, by: str, **extra: Any
    ) -> dict[str, Any]:
        """Append an entry to a session record."""
        entry: dict[str, Any] = {
            "id": secrets.token_hex(4),
            "ts": time.time(),
            "kind": kind,
            "text": text[:4000],
            "by": by,
            **extra,
        }
        session["record"].append(entry)
        session["updated"] = time.time()
        return entry
