# =============================================================================
# Monitoring Resolver
# =============================================================================

from datetime import datetime, timedelta
from typing import Optional
from strawberry.types import Info
import random


async def get_system_status(info: Info):
    """시스템 상태"""
    from ..schema import SystemStatus, TrendDirection

    return SystemStatus(
        health="healthy",
        current_moisture=35.2,
        target_moisture=25.0,
        drying_temperature=85.5,
        energy_consumption=42.8,
        moisture_trend=TrendDirection.DECREASING,
        temperature_trend=TrendDirection.STABLE,
        energy_trend=TrendDirection.DECREASING,
        active_alerts_count=2,
        uptime_hours=168.5
    )


async def get_alerts(info: Info, severity=None, acknowledged=None, limit: int = 50):
    """알림 목록"""
    from ..schema import Alert, AlertSeverity

    alerts = [
        Alert(
            id="alert-001",
            severity=AlertSeverity.WARNING,
            title="송풍 압력 상승",
            message="송풍 압력이 설정값보다 15% 높습니다. 필터 점검이 필요할 수 있습니다.",
            timestamp=datetime.now() - timedelta(minutes=5),
            acknowledged=False,
            source="pressure_monitor",
            metadata={"sensor_id": "P-001", "value": 1.38, "threshold": 1.2}
        ),
        Alert(
            id="alert-002",
            severity=AlertSeverity.INFO,
            title="모델 업데이트 완료",
            message="LSTM 모델이 v2.1.1로 업데이트되었습니다.",
            timestamp=datetime.now() - timedelta(minutes=15),
            acknowledged=True,
            acknowledged_by="operator@kaist.ac.kr",
            acknowledged_at=datetime.now() - timedelta(minutes=10),
            source="model_manager"
        ),
        Alert(
            id="alert-003",
            severity=AlertSeverity.ERROR,
            title="센서 연결 끊김",
            message="온도 센서 T-05의 연결이 끊어졌습니다.",
            timestamp=datetime.now() - timedelta(hours=2),
            acknowledged=False,
            source="sensor_monitor",
            metadata={"sensor_id": "T-005", "last_seen": (datetime.now() - timedelta(hours=2)).isoformat()}
        ),
    ]

    # 필터링
    if severity:
        alerts = [a for a in alerts if a.severity == severity]
    if acknowledged is not None:
        alerts = [a for a in alerts if a.acknowledged == acknowledged]

    return alerts[:limit]


async def get_anomaly_detection(info: Info):
    """이상 탐지 상태"""
    from ..schema import AnomalyDetection

    return AnomalyDetection(
        has_anomaly=False,
        overall_score=0.12,
        temperature_score=0.08,
        pressure_score=0.35,
        energy_score=0.15,
        last_check=datetime.now(),
        threshold=0.5
    )


async def acknowledge_alert(info: Info, alert_id: str, comment: Optional[str] = None):
    """알림 확인"""
    from ..schema import Alert, AlertSeverity

    # 실제로는 DB 업데이트
    return Alert(
        id=alert_id,
        severity=AlertSeverity.WARNING,
        title="송풍 압력 상승",
        message="송풍 압력이 설정값보다 15% 높습니다.",
        timestamp=datetime.now() - timedelta(minutes=5),
        acknowledged=True,
        acknowledged_by="operator@kaist.ac.kr",
        acknowledged_at=datetime.now(),
        source="pressure_monitor"
    )


async def acknowledge_all_alerts(info: Info, severity=None):
    """모든 알림 확인"""
    alerts = await get_alerts(info, severity=severity, acknowledged=False)
    return len(alerts)


async def get_energy_stats(info: Info, date_range=None):
    """에너지 통계"""
    from ..schema import EnergyStats

    return EnergyStats(
        total_consumption_kwh=1250.5,
        average_consumption_kwh=52.1,
        peak_consumption_kwh=78.3,
        off_peak_consumption_kwh=42.5,
        cost_estimate=125050.0,  # KRW
        savings_vs_baseline=15.2,
        carbon_footprint_kg=562.7
    )


async def get_operational_stats(info: Info, date_range=None):
    """운영 통계"""
    from ..schema import OperationalStats

    period_start = datetime.now() - timedelta(days=7)
    period_end = datetime.now()

    if date_range:
        period_start = date_range.start
        period_end = date_range.end

    return OperationalStats(
        period_start=period_start,
        period_end=period_end,
        total_batches=45,
        completed_batches=42,
        average_drying_time_hours=3.5,
        target_achievement_rate=92.5,
        total_energy_kwh=1250.5,
        energy_efficiency=0.85,
        downtime_hours=2.5,
        anomaly_count=3
    )


async def get_current_batch(info: Info):
    """현재 배치"""
    from ..schema import BatchInfo

    return BatchInfo(
        id="BATCH-2024-001",
        start_time=datetime.now() - timedelta(hours=2),
        end_time=None,
        initial_moisture=75.5,
        current_moisture=35.2,
        target_moisture=25.0,
        status="in_progress",
        energy_consumed=85.6,
        estimated_completion=datetime.now() + timedelta(hours=2, minutes=35)
    )


async def get_batches(info: Info, date_range=None, limit: int = 20):
    """배치 목록"""
    from ..schema import BatchInfo

    batches = []
    for i in range(limit):
        start = datetime.now() - timedelta(days=i, hours=random.randint(0, 23))
        duration = random.uniform(2.5, 4.5)

        batches.append(BatchInfo(
            id=f"BATCH-2024-{limit - i:03d}",
            start_time=start,
            end_time=start + timedelta(hours=duration) if i > 0 else None,
            initial_moisture=random.uniform(70, 80),
            current_moisture=random.uniform(23, 27) if i > 0 else 35.2,
            target_moisture=25.0,
            status="completed" if i > 0 else "in_progress",
            energy_consumed=random.uniform(80, 120)
        ))

    return batches
