
import logging

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self.active_connections: dict[int, set[WebSocket]] = {}

    async def connect(
        self,
        user_id: int,
        websocket: WebSocket,
    ) -> None:
        await websocket.accept()

        self.active_connections.setdefault(
            user_id, set()
        ).add(websocket)

        logger.info("WebSocket connected: user_id=%s", user_id)

    def disconnect(
        self,
        user_id: int,
        websocket: WebSocket,
    ) -> None:
        connections = self.active_connections.get(user_id)

        if connections is None:
            return

        connections.discard(websocket)

        if not connections:
            self.active_connections.pop(user_id, None)

        logger.info("WebSocket disconnected: user_id=%s", user_id)

    async def send_personal_message(
        self,
        message: str,
        websocket: WebSocket,
    ) -> None:
        await websocket.send_text(message)

    async def send_to_user(
        self,
        user_id: int,
        message: dict,
    ) -> None:
        connections = self.active_connections.get(user_id)

        if not connections:
            return

        for websocket in list(connections):
            try:
                await websocket.send_json(message)

            except (
                WebSocketDisconnect,
                OSError,
                RuntimeError,
            ):
                self.disconnect(user_id, websocket)

    async def broadcast(self, message: str) -> None:
        for user_id, connections in list(
            self.active_connections.items()
        ):
            for websocket in list(connections):
                try:
                    await websocket.send_text(message)

                except (
                    WebSocketDisconnect,
                    OSError,
                    RuntimeError,
                ):
                    self.disconnect(user_id, websocket)


manager = ConnectionManager()
