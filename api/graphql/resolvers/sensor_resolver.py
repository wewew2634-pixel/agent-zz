# =============================================================================
# Sensor Resolver
# =============================================================================

from datetime import datetime, timedelta
from typing import Optional
from strawberry.types import Info


async def get_sensors(info: Info, status=None, sensor_type=None):
    """센서 목록 조회"""
    from ..schema import Sensor, SensorStatus

    # 샘플 데이터 (실제로는 DB 조회)
    sensors = [
        Sensor(
            id="T-001",
            name="건조기 온도 센서",
            type="temperature",
            value=85.2,
            unit="°C",
            status=SensorStatus.NORMAL,
            last_updated=datetime.now(),
            location="건조기 내부"
        ),
        Sensor(
            id="M-001",
            name="입구 수분 센서",
            type="moisture",
            value=75.5,
            unit="%",
            status=SensorStatus.NORMAL,
            last_updated=datetime.now(),
            location="입구 컨베이어"
        ),
        Sensor(
            id="M-002",
            name="출구 수분 센서",
            type="moisture",
            value=32.1,
            unit="%",
            status=SensorStatus.NORMAL,
            last_updated=datetime.now(),
            location="출구 컨베이어"
        ),
        Sensor(
            id="P-001",
            name="송풍 압력 센서",
            type="pressure",
            value=1.2,
            unit="bar",
            status=SensorStatus.WARNING,
            last_updated=datetime.now(),
            location="송풍기"
        ),
        Sensor(
            id="E-001",
            name="전력 센서",
            type="power",
            value=42.8,
            unit="kW",
            status=SensorStatus.NORMAL,
            last_updated=datetime.now(),
            location="메인 패널"
        ),
        Sensor(
            id="T-002",
            name="배기 온도 센서",
            type="temperature",
            value=65.3,
            unit="°C",
            status=SensorStatus.NORMAL,
            last_updated=datetime.now(),
            location="배기 덕트"
        ),
    ]

    # 필터링
    if status:
        sensors = [s for s in sensors if s.status == status]
    if sensor_type:
        sensors = [s for s in sensors if s.type == sensor_type]

    return sensors


async def get_sensor(info: Info, sensor_id: str):
    """특정 센서 조회"""
    sensors = await get_sensors(info)
    for sensor in sensors:
        if sensor.id == sensor_id:
            return sensor
    return None


async def get_sensor_history(sensor_id: str, hours: int, interval_minutes: int):
    """센서 히스토리 데이터"""
    from ..schema import SensorReading
    import random

    readings = []
    now = datetime.now()
    points = (hours * 60) // interval_minutes

    base_value = 85.0 if "T" in sensor_id else 35.0

    for i in range(points):
        timestamp = now - timedelta(minutes=i * interval_minutes)
        value = base_value + random.uniform(-5, 5)
        readings.append(SensorReading(
            timestamp=timestamp,
            value=round(value, 2),
            sensor_id=sensor_id
        ))

    return readings[::-1]  # 시간순 정렬
