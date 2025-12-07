# =============================================================================
# WebSocket Real-time Dashboard - KAIST Sludge AI Platform
# 실시간 데이터 스트리밍 및 양방향 통신
# =============================================================================

import asyncio
import json
import logging
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Set
from weakref import WeakSet

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from starlette.websockets import WebSocketState


# =============================================================================
# Enums & Types
# =============================================================================

class MessageType(Enum):
    """메시지 유형"""
    # 서버 -> 클라이언트
    SENSOR_UPDATE = "sensor_update"
    PREDICTION_UPDATE = "prediction_update"
    ALERT = "alert"
    SYSTEM_STATUS = "system_status"
    BATCH_UPDATE = "batch_update"
    CONTROL_UPDATE = "control_update"

    # 클라이언트 -> 서버
    SUBSCRIBE = "subscribe"
    UNSUBSCRIBE = "unsubscribe"
    COMMAND = "command"
    PING = "ping"
    PONG = "pong"


class Room(Enum):
    """웹소켓 룸 (토픽)"""
    ALL = "all"
    SENSORS = "sensors"
    PREDICTIONS = "predictions"
    ALERTS = "alerts"
    CONTROL = "control"
    BATCHES = "batches"


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class WebSocketMessage:
    """웹소켓 메시지"""
    type: str
    data: dict
    timestamp: str
    room: str = "all"

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, data: str) -> "WebSocketMessage":
        parsed = json.loads(data)
        return cls(**parsed)


@dataclass
class ClientInfo:
    """클라이언트 정보"""
    client_id: str
    connected_at: datetime
    subscribed_rooms: set
    user_agent: str | None = None
    ip_address: str | None = None

    def to_dict(self) -> dict:
        return {
            "client_id": self.client_id,
            "connected_at": self.connected_at.isoformat(),
            "subscribed_rooms": list(self.subscribed_rooms),
            "user_agent": self.user_agent,
            "ip_address": self.ip_address
        }


# =============================================================================
# Connection Manager
# =============================================================================

class ConnectionManager:
    """WebSocket 연결 관리자"""

    def __init__(self):
        # 활성 연결
        self.active_connections: dict[str, WebSocket] = {}
        # 클라이언트 정보
        self.clients: dict[str, ClientInfo] = {}
        # 룸별 클라이언트
        self.rooms: dict[str, Set[str]] = {room.value: set() for room in Room}
        # 로거
        self.logger = logging.getLogger(__name__)
        # 메시지 핸들러
        self._handlers: dict[str, Callable] = {}

    async def connect(
        self,
        websocket: WebSocket,
        client_id: str,
        initial_rooms: list[str] | None = None
    ) -> None:
        """클라이언트 연결"""
        await websocket.accept()

        self.active_connections[client_id] = websocket

        # 클라이언트 정보 저장
        client_info = ClientInfo(
            client_id=client_id,
            connected_at=datetime.now(),
            subscribed_rooms={Room.ALL.value},
            user_agent=websocket.headers.get("user-agent"),
            ip_address=websocket.client.host if websocket.client else None
        )

        # 초기 룸 구독
        if initial_rooms:
            for room in initial_rooms:
                if room in [r.value for r in Room]:
                    client_info.subscribed_rooms.add(room)
                    self.rooms[room].add(client_id)

        self.rooms[Room.ALL.value].add(client_id)
        self.clients[client_id] = client_info

        self.logger.info(f"Client connected: {client_id}")

        # 연결 확인 메시지
        await self.send_personal(client_id, WebSocketMessage(
            type="connected",
            data={"client_id": client_id, "rooms": list(client_info.subscribed_rooms)},
            timestamp=datetime.now().isoformat()
        ))

    def disconnect(self, client_id: str) -> None:
        """클라이언트 연결 해제"""
        if client_id in self.active_connections:
            del self.active_connections[client_id]

        if client_id in self.clients:
            # 모든 룸에서 제거
            for room in self.clients[client_id].subscribed_rooms:
                if room in self.rooms:
                    self.rooms[room].discard(client_id)
            del self.clients[client_id]

        self.logger.info(f"Client disconnected: {client_id}")

    async def subscribe(self, client_id: str, room: str) -> bool:
        """룸 구독"""
        if room not in [r.value for r in Room]:
            return False

        if client_id in self.clients:
            self.clients[client_id].subscribed_rooms.add(room)
            self.rooms[room].add(client_id)
            return True
        return False

    async def unsubscribe(self, client_id: str, room: str) -> bool:
        """룸 구독 해제"""
        if client_id in self.clients and room in self.clients[client_id].subscribed_rooms:
            self.clients[client_id].subscribed_rooms.discard(room)
            self.rooms[room].discard(client_id)
            return True
        return False

    async def send_personal(self, client_id: str, message: WebSocketMessage) -> None:
        """개인 메시지 전송"""
        if client_id in self.active_connections:
            websocket = self.active_connections[client_id]
            try:
                if websocket.client_state == WebSocketState.CONNECTED:
                    await websocket.send_text(message.to_json())
            except Exception as e:
                self.logger.error(f"Failed to send message to {client_id}: {e}")
                self.disconnect(client_id)

    async def broadcast(self, message: WebSocketMessage, room: str = "all") -> None:
        """룸에 브로드캐스트"""
        if room not in self.rooms:
            return

        disconnected = []
        for client_id in self.rooms[room]:
            try:
                await self.send_personal(client_id, message)
            except Exception:
                disconnected.append(client_id)

        # 연결 끊긴 클라이언트 정리
        for client_id in disconnected:
            self.disconnect(client_id)

    async def broadcast_to_all(self, message: WebSocketMessage) -> None:
        """모든 클라이언트에 브로드캐스트"""
        await self.broadcast(message, Room.ALL.value)

    def register_handler(self, message_type: str, handler: Callable) -> None:
        """메시지 핸들러 등록"""
        self._handlers[message_type] = handler

    async def handle_message(self, client_id: str, raw_message: str) -> None:
        """메시지 처리"""
        try:
            message = WebSocketMessage.from_json(raw_message)

            # 내장 핸들러
            if message.type == MessageType.SUBSCRIBE.value:
                room = message.data.get("room", "all")
                await self.subscribe(client_id, room)
                await self.send_personal(client_id, WebSocketMessage(
                    type="subscribed",
                    data={"room": room},
                    timestamp=datetime.now().isoformat()
                ))

            elif message.type == MessageType.UNSUBSCRIBE.value:
                room = message.data.get("room", "all")
                await self.unsubscribe(client_id, room)
                await self.send_personal(client_id, WebSocketMessage(
                    type="unsubscribed",
                    data={"room": room},
                    timestamp=datetime.now().isoformat()
                ))

            elif message.type == MessageType.PING.value:
                await self.send_personal(client_id, WebSocketMessage(
                    type=MessageType.PONG.value,
                    data={},
                    timestamp=datetime.now().isoformat()
                ))

            # 커스텀 핸들러
            elif message.type in self._handlers:
                await self._handlers[message.type](client_id, message)

        except Exception as e:
            self.logger.error(f"Error handling message from {client_id}: {e}")

    def get_stats(self) -> dict:
        """통계 조회"""
        return {
            "total_connections": len(self.active_connections),
            "rooms": {
                room: len(clients)
                for room, clients in self.rooms.items()
            },
            "clients": [
                client.to_dict()
                for client in self.clients.values()
            ]
        }


# =============================================================================
# Real-time Data Publisher
# =============================================================================

class RealtimePublisher:
    """실시간 데이터 발행자"""

    def __init__(self, manager: ConnectionManager):
        self.manager = manager
        self.running = False
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        """발행 시작"""
        self.running = True

        # 백그라운드 태스크 시작
        self._tasks = [
            asyncio.create_task(self._publish_sensor_data()),
            asyncio.create_task(self._publish_predictions()),
            asyncio.create_task(self._publish_system_status()),
        ]

    async def stop(self) -> None:
        """발행 중지"""
        self.running = False
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _publish_sensor_data(self) -> None:
        """센서 데이터 발행"""
        import random

        while self.running:
            sensors = [
                {"id": "T-001", "name": "건조기 온도", "value": 85 + random.uniform(-2, 2), "unit": "°C"},
                {"id": "M-001", "name": "입구 수분", "value": 75 + random.uniform(-3, 3), "unit": "%"},
                {"id": "M-002", "name": "출구 수분", "value": 32 + random.uniform(-2, 2), "unit": "%"},
                {"id": "E-001", "name": "전력", "value": 42 + random.uniform(-5, 5), "unit": "kW"},
            ]

            message = WebSocketMessage(
                type=MessageType.SENSOR_UPDATE.value,
                data={"sensors": sensors},
                timestamp=datetime.now().isoformat(),
                room=Room.SENSORS.value
            )

            await self.manager.broadcast(message, Room.SENSORS.value)
            await asyncio.sleep(1)

    async def _publish_predictions(self) -> None:
        """예측 데이터 발행"""
        import random

        moisture = 35.0

        while self.running:
            moisture = max(25.0, moisture - random.uniform(0.1, 0.3))

            prediction = {
                "moisture_prediction": round(moisture, 1),
                "energy_prediction": round(40 - (35 - moisture) * 0.5, 1),
                "confidence": round(0.95 - random.uniform(0, 0.05), 3),
                "estimated_completion_minutes": int((moisture - 25) / 0.2 * 60)
            }

            message = WebSocketMessage(
                type=MessageType.PREDICTION_UPDATE.value,
                data=prediction,
                timestamp=datetime.now().isoformat(),
                room=Room.PREDICTIONS.value
            )

            await self.manager.broadcast(message, Room.PREDICTIONS.value)
            await asyncio.sleep(5)

    async def _publish_system_status(self) -> None:
        """시스템 상태 발행"""
        import random

        while self.running:
            status = {
                "health": "healthy",
                "current_moisture": round(35 + random.uniform(-2, 2), 1),
                "drying_temperature": round(85 + random.uniform(-1, 1), 1),
                "energy_consumption": round(42 + random.uniform(-3, 3), 1),
                "active_alerts": random.randint(0, 3),
                "batch_status": "in_progress"
            }

            message = WebSocketMessage(
                type=MessageType.SYSTEM_STATUS.value,
                data=status,
                timestamp=datetime.now().isoformat(),
                room=Room.ALL.value
            )

            await self.manager.broadcast_to_all(message)
            await asyncio.sleep(5)

    async def publish_alert(
        self,
        severity: str,
        title: str,
        message_text: str
    ) -> None:
        """알림 발행"""
        message = WebSocketMessage(
            type=MessageType.ALERT.value,
            data={
                "id": f"alert-{datetime.now().timestamp()}",
                "severity": severity,
                "title": title,
                "message": message_text
            },
            timestamp=datetime.now().isoformat(),
            room=Room.ALERTS.value
        )

        await self.manager.broadcast(message, Room.ALERTS.value)
        # critical 알림은 모든 클라이언트에게
        if severity in ["error", "critical"]:
            await self.manager.broadcast_to_all(message)


# =============================================================================
# FastAPI Router
# =============================================================================

router = APIRouter(prefix="/ws", tags=["WebSocket"])

# 글로벌 인스턴스
manager = ConnectionManager()
publisher = RealtimePublisher(manager)


@router.on_event("startup")
async def startup():
    await publisher.start()


@router.on_event("shutdown")
async def shutdown():
    await publisher.stop()


def generate_client_id() -> str:
    """클라이언트 ID 생성"""
    import uuid
    return str(uuid.uuid4())[:8]


@router.websocket("/realtime")
async def websocket_endpoint(
    websocket: WebSocket,
    client_id: str = Query(default=None),
    rooms: str = Query(default="all")
):
    """실시간 웹소켓 엔드포인트"""
    if not client_id:
        client_id = generate_client_id()

    initial_rooms = rooms.split(",") if rooms else ["all"]

    await manager.connect(websocket, client_id, initial_rooms)

    try:
        while True:
            data = await websocket.receive_text()
            await manager.handle_message(client_id, data)
    except WebSocketDisconnect:
        manager.disconnect(client_id)
    except Exception as e:
        logging.error(f"WebSocket error: {e}")
        manager.disconnect(client_id)


@router.websocket("/sensors")
async def sensors_endpoint(websocket: WebSocket):
    """센서 전용 웹소켓"""
    client_id = generate_client_id()
    await manager.connect(websocket, client_id, [Room.SENSORS.value])

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(client_id)


@router.websocket("/alerts")
async def alerts_endpoint(websocket: WebSocket):
    """알림 전용 웹소켓"""
    client_id = generate_client_id()
    await manager.connect(websocket, client_id, [Room.ALERTS.value])

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(client_id)


# REST API for WebSocket management
rest_router = APIRouter(prefix="/api/v1/websocket", tags=["WebSocket Management"])


@rest_router.get("/stats")
async def get_stats():
    """WebSocket 통계"""
    return manager.get_stats()


@rest_router.post("/broadcast")
async def broadcast_message(room: str, message_type: str, data: dict):
    """메시지 브로드캐스트"""
    message = WebSocketMessage(
        type=message_type,
        data=data,
        timestamp=datetime.now().isoformat(),
        room=room
    )
    await manager.broadcast(message, room)
    return {"status": "sent", "room": room}


@rest_router.post("/alert")
async def send_alert(severity: str, title: str, message: str):
    """알림 발송"""
    await publisher.publish_alert(severity, title, message)
    return {"status": "sent"}


if __name__ == "__main__":
    import uvicorn
    from fastapi import FastAPI

    app = FastAPI(title="WebSocket Test")
    app.include_router(router)
    app.include_router(rest_router)

    uvicorn.run(app, host="0.0.0.0", port=8000)
