from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol
from urllib.parse import urlsplit


@dataclass(frozen=True)
class MeetingRoomDetails:
    provider: str
    room_name: str
    public_url: str
    created: bool


class MeetingProvider(Protocol):
    name: str

    async def create_room(self, room_name: str, *, max_participants: int, metadata: dict) -> MeetingRoomDetails:
        ...

    def create_participant_token(
        self, room_name: str, *, identity: str, display_name: str,
        ttl_minutes: int = 15, can_publish: bool = True, room_admin: bool = False,
    ) -> str:
        ...

    async def list_participants(self, room_name: str) -> list[dict]:
        ...

    async def delete_room(self, room_name: str) -> None:
        ...


def _valid_endpoint(value: str, allowed: set[str], *, production: bool) -> bool:
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in allowed or not parsed.hostname or parsed.username or parsed.password:
            return False
        if production and parsed.scheme not in {"https", "wss"}:
            return False
        return True
    except ValueError:
        return False


class LiveKitMeetingProvider:
    """Self-hosted LiveKit adapter. API secrets never leave this server process."""

    name = "livekit"

    def __init__(
        self,
        api_url: str | None = None,
        public_url: str | None = None,
        api_key: str | None = None,
        api_secret: str | None = None,
    ) -> None:
        self.api_url = (api_url or os.getenv("LIVEKIT_API_URL") or "").strip().rstrip("/")
        self.public_url = (public_url or os.getenv("LIVEKIT_PUBLIC_URL") or "").strip().rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("LIVEKIT_API_KEY", "")
        self.api_secret = api_secret if api_secret is not None else os.getenv("LIVEKIT_API_SECRET", "")
        self.production = os.getenv("APP_ENV", "development").lower() == "production"

    @property
    def configured(self) -> bool:
        return bool(
            self.api_key and self.api_secret
            and _valid_endpoint(self.api_url, {"https", "http"}, production=self.production)
            and _valid_endpoint(self.public_url, {"wss", "ws"}, production=self.production)
        )

    def _require_configured(self) -> None:
        if not self.configured:
            raise RuntimeError(
                "Self-hosted LiveKit is not configured. Set LIVEKIT_API_URL, "
                "LIVEKIT_PUBLIC_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET on the server."
            )

    async def create_room(
        self, room_name: str, *, max_participants: int = 6, metadata: dict | None = None
    ) -> MeetingRoomDetails:
        self._require_configured()
        from livekit import api

        client = api.LiveKitAPI(
            url=self.api_url, api_key=self.api_key, api_secret=self.api_secret
        )
        try:
            await client.room.create_room(api.proto_room.CreateRoomRequest(
                name=room_name,
                empty_timeout=300,
                max_participants=max(2, min(max_participants, 20)),
                metadata=json.dumps(metadata or {}, ensure_ascii=False),
            ))
        finally:
            await client.aclose()
        return MeetingRoomDetails(
            provider=self.name, room_name=room_name, public_url=self.public_url, created=True
        )

    def create_participant_token(
        self,
        room_name: str,
        *,
        identity: str,
        display_name: str,
        ttl_minutes: int = 15,
        can_publish: bool = True,
        room_admin: bool = False,
    ) -> str:
        self._require_configured()
        from livekit import api

        token = api.AccessToken(self.api_key, self.api_secret)
        token.with_identity(identity)
        token.with_name(display_name[:120])
        token.with_ttl(timedelta(minutes=max(1, min(ttl_minutes, 60))))
        token.with_grants(api.VideoGrants(
            room_join=True,
            room_admin=bool(room_admin),
            room=room_name,
            can_publish=bool(can_publish),
            can_subscribe=True,
            can_publish_data=True,
        ))
        return token.to_jwt()

    async def list_participants(self, room_name: str) -> list[dict]:
        self._require_configured()
        from livekit import api

        client = api.LiveKitAPI(
            url=self.api_url, api_key=self.api_key, api_secret=self.api_secret
        )
        try:
            result = await client.room.list_participants(
                api.proto_room.ListParticipantsRequest(room=room_name)
            )
            return [
                {
                    "identity": participant.identity,
                    "name": participant.name,
                    "sid": participant.sid,
                    "state": int(participant.state),
                    "joined_at": int(participant.joined_at) if participant.joined_at else None,
                }
                for participant in result.participants
            ]
        finally:
            await client.aclose()

    async def delete_room(self, room_name: str) -> None:
        self._require_configured()
        from livekit import api

        client = api.LiveKitAPI(
            url=self.api_url, api_key=self.api_key, api_secret=self.api_secret
        )
        try:
            await client.room.delete_room(api.proto_room.DeleteRoomRequest(room=room_name))
        finally:
            await client.aclose()


def get_meeting_provider() -> MeetingProvider | None:
    name = os.getenv("MEETING_PROVIDER", "none").strip().lower()
    if name in {"", "none", "disabled"}:
        return None
    if name == "livekit":
        return LiveKitMeetingProvider()
    if name == "jitsi":
        # Jitsi support is deliberately not faked: a separate adapter must implement
        # JWT issuer and Prosody/Jicofo room configuration before it can be selected.
        raise RuntimeError("Jitsi is not wired yet. Select LiveKit or leave meetings disabled.")
    raise RuntimeError(f"Unsupported meeting provider: {name}")
