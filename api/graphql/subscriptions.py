# =============================================================================
# GraphQL Subscriptions - 실시간 데이터
# =============================================================================

import asyncio
from datetime import datetime
from typing import AsyncGenerator
import random

import strawberry


@strawberry.type
class SensorUpdate:
    sensor_id: str
    name: str
    value: float
    unit: str
    timestamp: datetime


@strawberry.type
class AlertNotification:
    id: str
    severity: str
    title: str
    message: str
    timestamp: datetime


@strawberry.type
class SystemHealthUpdate:
    health: str
    current_moisture: float
    temperature: float
    energy_consumption: float
    timestamp: datetime


@strawberry.type
class PredictionUpdate:
    moisture_prediction: float
    energy_prediction: float
    confidence: float
    timestamp: datetime


@strawberry.type
class Subscription:
    @strawberry.subscription
    async def sensor_updates(
        self,
        sensor_ids: list[str] | None = None,
        interval_seconds: float = 1.0
    ) -> AsyncGenerator[SensorUpdate, None]:
        """실시간 센서 데이터 스트림"""
        sensors = [
            ("T-001", "건조기 온도", 85.0, "°C"),
            ("M-001", "입구 수분", 75.0, "%"),
            ("M-002", "출구 수분", 32.0, "%"),
            ("P-001", "송풍 압력", 1.2, "bar"),
            ("E-001", "전력", 42.0, "kW"),
        ]

        if sensor_ids:
            sensors = [s for s in sensors if s[0] in sensor_ids]

        while True:
            for sensor_id, name, base_value, unit in sensors:
                value = base_value + random.uniform(-2, 2)
                yield SensorUpdate(
                    sensor_id=sensor_id,
                    name=name,
                    value=round(value, 2),
                    unit=unit,
                    timestamp=datetime.now()
                )
            await asyncio.sleep(interval_seconds)

    @strawberry.subscription
    async def alerts(self) -> AsyncGenerator[AlertNotification, None]:
        """실시간 알림 스트림"""
        alert_types = [
            ("warning", "압력 상승 감지", "송풍 압력이 설정값을 초과했습니다."),
            ("info", "배치 완료", "BATCH-001 건조가 완료되었습니다."),
            ("error", "센서 오류", "온도 센서 T-003 응답 없음"),
        ]

        while True:
            # 랜덤 간격으로 알림 발생
            await asyncio.sleep(random.uniform(30, 120))

            severity, title, message = random.choice(alert_types)
            yield AlertNotification(
                id=f"alert-{datetime.now().strftime('%H%M%S')}",
                severity=severity,
                title=title,
                message=message,
                timestamp=datetime.now()
            )

    @strawberry.subscription
    async def system_health(
        self,
        interval_seconds: float = 5.0
    ) -> AsyncGenerator[SystemHealthUpdate, None]:
        """시스템 상태 스트림"""
        moisture = 35.0

        while True:
            moisture = max(25.0, moisture - random.uniform(0.1, 0.5))

            yield SystemHealthUpdate(
                health="healthy" if moisture < 40 else "warning",
                current_moisture=round(moisture, 1),
                temperature=round(85 + random.uniform(-2, 2), 1),
                energy_consumption=round(42 + random.uniform(-5, 5), 1),
                timestamp=datetime.now()
            )
            await asyncio.sleep(interval_seconds)

    @strawberry.subscription
    async def predictions(
        self,
        interval_seconds: float = 30.0
    ) -> AsyncGenerator[PredictionUpdate, None]:
        """예측 업데이트 스트림"""
        moisture = 35.0

        while True:
            moisture = max(23.0, moisture - random.uniform(0.5, 1.5))

            yield PredictionUpdate(
                moisture_prediction=round(moisture, 1),
                energy_prediction=round(40 - (35 - moisture) * 0.5, 1),
                confidence=round(0.95 - random.uniform(0, 0.1), 3),
                timestamp=datetime.now()
            )
            await asyncio.sleep(interval_seconds)
