"""In-process WebSocket connection manager for real-time notifications."""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict

from fastapi import WebSocket
from starlette.concurrency import run_in_threadpool

from .auth import resolve_session
from .database import SessionLocal


def lookup_session(token: str) -> tuple[int, str] | None:
    with SessionLocal() as db:
        login = resolve_session(db, token)
        return (login.user_id, login.id) if login else None


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: int, ws: WebSocket) -> None:
        async with self._lock:
            self._connections[user_id].add(ws)

    async def disconnect(self, user_id: int, ws: WebSocket) -> None:
        async with self._lock:
            self._connections[user_id].discard(ws)
            if not self._connections[user_id]:
                self._connections.pop(user_id, None)

    async def close_sessions(self, user_id: int, ids: list[str]) -> None:
        targets = set(ids)
        for ws in list(self._connections.get(user_id, ())):
            if ws.state.sid in targets:
                await self.disconnect(user_id, ws)
                try:
                    await ws.close(code=4401)
                except (RuntimeError, OSError):
                    pass

    async def send_to_user(self, user_id: int, message: dict) -> None:
        payload = json.dumps(message, default=str)
        dead: list[WebSocket] = []
        for ws in list(self._connections.get(user_id, set())):
            try:
                # Another process may have revoked this sign-in since the last heartbeat.
                if not await run_in_threadpool(lookup_session, ws.state.token):
                    await self.close_sessions(user_id, [ws.state.sid])
                    continue
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(user_id, ws)


manager = ConnectionManager()
