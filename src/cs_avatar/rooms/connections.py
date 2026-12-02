import asyncio
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from uuid import UUID

from starlette.websockets import WebSocket, WebSocketDisconnect

MAX_CONNECTIONS_PER_MEMBER = 10
logger = logging.getLogger(__name__)


@dataclass(slots=True)
class RoomConnection:
    room_id: UUID
    steam_id: str
    session_digest: bytes
    websocket: WebSocket
    ready: bool = False
    pending_messages: list[dict[str, object]] = field(default_factory=list)
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)


class RoomConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[tuple[UUID, str], list[RoomConnection]] = defaultdict(list)
        self._lock = asyncio.Lock()

    async def register(
        self,
        room_id: UUID,
        steam_id: str,
        session_digest: bytes,
        websocket: WebSocket,
    ) -> RoomConnection | None:
        key = (room_id, steam_id)
        async with self._lock:
            connections = self._connections[key]
            if len(connections) >= MAX_CONNECTIONS_PER_MEMBER:
                return None
            connection = RoomConnection(
                room_id=room_id,
                steam_id=steam_id,
                session_digest=session_digest,
                websocket=websocket,
            )
            connections.append(connection)
            return connection

    async def activate(
        self,
        connection: RoomConnection,
        snapshot: dict[str, object],
    ) -> bool:
        async with connection.send_lock:
            await connection.websocket.send_json(snapshot)
            while True:
                async with self._lock:
                    peers = self._connections.get(
                        (connection.room_id, connection.steam_id),
                        [],
                    )
                    if not any(peer is connection for peer in peers):
                        return False
                    if not connection.pending_messages:
                        connection.ready = True
                        return True
                    pending = connection.pending_messages[:]
                    connection.pending_messages.clear()
                for message in pending:
                    await connection.websocket.send_json(message)

    async def remove(self, connection: RoomConnection) -> bool:
        key = (connection.room_id, connection.steam_id)
        async with self._lock:
            connections = self._connections.get(key)
            if connections is None:
                return True
            self._connections[key] = [
                peer for peer in connections if peer is not connection
            ]
            if self._connections[key]:
                return False
            del self._connections[key]
            return True

    async def broadcast(
        self,
        room_id: UUID,
        message: dict[str, object],
        *,
        exclude_steam_id: str | None = None,
    ) -> None:
        targets: list[RoomConnection] = []
        async with self._lock:
            for (candidate_room, steam_id), connections in self._connections.items():
                if candidate_room != room_id or steam_id == exclude_steam_id:
                    continue
                for connection in connections:
                    if connection.ready:
                        targets.append(connection)
                    else:
                        connection.pending_messages.append(message)

        for connection in targets:
            try:
                async with connection.send_lock:
                    await connection.websocket.send_json(message)
            except (OSError, RuntimeError, WebSocketDisconnect):
                logger.debug("A room WebSocket disconnected during event delivery")
                await self.remove(connection)

    async def close_member(self, room_id: UUID, steam_id: str) -> None:
        async with self._lock:
            connections = self._connections.pop((room_id, steam_id), [])
        await self._close_connections(connections)

    async def close_for_session(self, session_digest: bytes) -> list[tuple[UUID, str]]:
        async with self._lock:
            closing: list[RoomConnection] = []
            affected_keys: set[tuple[UUID, str]] = set()
            for key, connections in list(self._connections.items()):
                retained = []
                for connection in connections:
                    if connection.session_digest == session_digest:
                        closing.append(connection)
                        affected_keys.add(key)
                    else:
                        retained.append(connection)
                if retained:
                    self._connections[key] = retained
                else:
                    self._connections.pop(key, None)

            final_members = [
                key for key in affected_keys if key not in self._connections
            ]
        await self._close_connections(closing)
        return final_members

    async def close_all(self) -> None:
        async with self._lock:
            connections = [
                connection
                for peers in self._connections.values()
                for connection in peers
            ]
            self._connections.clear()
        await self._close_connections(connections)

    @staticmethod
    async def _close_connections(connections: list[RoomConnection]) -> None:
        for connection in connections:
            try:
                await connection.websocket.close(code=1000)
            except (OSError, RuntimeError, WebSocketDisconnect):
                logger.debug("A room WebSocket was already closed during cleanup")
