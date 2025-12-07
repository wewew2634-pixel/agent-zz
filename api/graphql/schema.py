# =============================================================================
# GraphQL Schema - KAIST Sludge AI Platform
# Strawberry GraphQL Implementation
# =============================================================================

import strawberry
from strawberry.types import Info
from strawberry.scalars import JSON
from strawberry.fastapi import GraphQLRouter
from datetime import datetime, timedelta
from typing import Optional
from enum import Enum
from dataclasses import dataclass

from .resolvers import (
    sensor_resolver,
    prediction_resolver,
    control_resolver,
    monitoring_resolver,
    report_resolver,
)
from .dataloaders import DataLoaderContext
from .subscriptions import Subscription


# =============================================================================
# Enums
# =============================================================================

@strawberry.enum
class SensorStatus(Enum):
    NORMAL = "normal"
    WARNING = "warning"
    ERROR = "error"
    OFFLINE = "offline"


@strawberry.enum
class AlertSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@strawberry.enum
class ControlMode(Enum):
    AUTO = "auto"
    SEMI_AUTO = "semi_auto"
    MANUAL = "manual"


@strawberry.enum
class TrendDirection(Enum):
    INCREASING = "increasing"
    DECREASING = "decreasing"
    STABLE = "stable"


@strawberry.enum
class ReportType(Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    ANOMALY = "anomaly"
    CUSTOM = "custom"


# =============================================================================
# Types
# =============================================================================

@strawberry.type
class Sensor:
    id: str
    name: str
    type: str
    value: float
    unit: str
    status: SensorStatus
    last_updated: datetime
    location: Optional[str] = None

    @strawberry.field
    async def history(
        self,
        info: Info,
        hours: int = 24,
        interval_minutes: int = 5
    ) -> list["SensorReading"]:
        """센서 히스토리 데이터"""
        loader = info.context.sensor_history_loader
        return await loader.load((self.id, hours, interval_minutes))


@strawberry.type
class SensorReading:
    timestamp: datetime
    value: float
    sensor_id: str


@strawberry.type
class SystemStatus:
    health: str
    current_moisture: float
    target_moisture: float
    drying_temperature: float
    energy_consumption: float
    moisture_trend: TrendDirection
    temperature_trend: TrendDirection
    energy_trend: TrendDirection
    active_alerts_count: int
    uptime_hours: float


@strawberry.type
class Prediction:
    id: str
    timestamp: datetime
    moisture_prediction: float
    moisture_upper_bound: float
    moisture_lower_bound: float
    energy_prediction: float
    confidence: float
    model_version: str


@strawberry.type
class PredictionTimeline:
    current_moisture: float
    target_moisture: float
    estimated_completion_time: datetime
    estimated_duration_hours: float
    predictions: list[Prediction]
    energy_forecast_total: float


@strawberry.type
class ControlSettings:
    mode: ControlMode
    temperature: float
    airflow: float
    humidity: float
    energy_saving_mode: bool
    auto_optimize: bool
    last_updated: datetime
    updated_by: Optional[str] = None


@strawberry.type
class AIRecommendation:
    temperature: float
    airflow: float
    humidity: float
    expected_energy_savings: float
    confidence: float
    reasoning: str


@strawberry.type
class Alert:
    id: str
    severity: AlertSeverity
    title: str
    message: str
    timestamp: datetime
    acknowledged: bool
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[datetime] = None
    source: str
    metadata: Optional[JSON] = None


@strawberry.type
class AnomalyDetection:
    has_anomaly: bool
    overall_score: float
    temperature_score: float
    pressure_score: float
    energy_score: float
    last_check: datetime
    threshold: float


@strawberry.type
class Report:
    id: str
    type: ReportType
    title: str
    summary: str
    content: str
    generated_at: datetime
    format: str


@strawberry.type
class ModelMetrics:
    model_name: str
    version: str
    mape: float
    rmse: float
    inference_time_ms: float
    last_trained: datetime
    samples_trained: int


@strawberry.type
class EnergyStats:
    total_consumption_kwh: float
    average_consumption_kwh: float
    peak_consumption_kwh: float
    off_peak_consumption_kwh: float
    cost_estimate: float
    savings_vs_baseline: float
    carbon_footprint_kg: float


@strawberry.type
class BatchInfo:
    id: str
    start_time: datetime
    end_time: Optional[datetime]
    initial_moisture: float
    current_moisture: float
    target_moisture: float
    status: str
    energy_consumed: float
    estimated_completion: Optional[datetime] = None


@strawberry.type
class OperationalStats:
    period_start: datetime
    period_end: datetime
    total_batches: int
    completed_batches: int
    average_drying_time_hours: float
    target_achievement_rate: float
    total_energy_kwh: float
    energy_efficiency: float
    downtime_hours: float
    anomaly_count: int


# =============================================================================
# Input Types
# =============================================================================

@strawberry.input
class ControlSettingsInput:
    mode: Optional[ControlMode] = None
    temperature: Optional[float] = None
    airflow: Optional[float] = None
    humidity: Optional[float] = None
    energy_saving_mode: Optional[bool] = None
    auto_optimize: Optional[bool] = None


@strawberry.input
class DateRangeInput:
    start: datetime
    end: datetime


@strawberry.input
class GenerateReportInput:
    type: ReportType
    date_range: Optional[DateRangeInput] = None
    custom_query: Optional[str] = None


@strawberry.input
class PredictionRequestInput:
    hours_ahead: int = 6
    include_confidence_intervals: bool = True


# =============================================================================
# Query
# =============================================================================

@strawberry.type
class Query:
    # System Status
    @strawberry.field
    async def system_status(self, info: Info) -> SystemStatus:
        """시스템 전체 상태 조회"""
        return await monitoring_resolver.get_system_status(info)

    # Sensors
    @strawberry.field
    async def sensors(
        self,
        info: Info,
        status: Optional[SensorStatus] = None,
        type: Optional[str] = None
    ) -> list[Sensor]:
        """센서 목록 조회"""
        return await sensor_resolver.get_sensors(info, status, type)

    @strawberry.field
    async def sensor(self, info: Info, id: str) -> Optional[Sensor]:
        """특정 센서 조회"""
        return await sensor_resolver.get_sensor(info, id)

    # Predictions
    @strawberry.field
    async def predictions(
        self,
        info: Info,
        hours_ahead: int = 6
    ) -> PredictionTimeline:
        """예측 타임라인 조회"""
        return await prediction_resolver.get_predictions(info, hours_ahead)

    @strawberry.field
    async def model_metrics(self, info: Info) -> list[ModelMetrics]:
        """AI 모델 성능 지표"""
        return await prediction_resolver.get_model_metrics(info)

    # Control
    @strawberry.field
    async def control_settings(self, info: Info) -> ControlSettings:
        """현재 제어 설정"""
        return await control_resolver.get_control_settings(info)

    @strawberry.field
    async def ai_recommendation(self, info: Info) -> AIRecommendation:
        """AI 최적 설정 권장"""
        return await control_resolver.get_ai_recommendation(info)

    # Monitoring
    @strawberry.field
    async def alerts(
        self,
        info: Info,
        severity: Optional[AlertSeverity] = None,
        acknowledged: Optional[bool] = None,
        limit: int = 50
    ) -> list[Alert]:
        """알림 목록 조회"""
        return await monitoring_resolver.get_alerts(info, severity, acknowledged, limit)

    @strawberry.field
    async def anomaly_detection(self, info: Info) -> AnomalyDetection:
        """이상 탐지 상태"""
        return await monitoring_resolver.get_anomaly_detection(info)

    # Reports
    @strawberry.field
    async def reports(
        self,
        info: Info,
        type: Optional[ReportType] = None,
        limit: int = 10
    ) -> list[Report]:
        """리포트 목록"""
        return await report_resolver.get_reports(info, type, limit)

    @strawberry.field
    async def report(self, info: Info, id: str) -> Optional[Report]:
        """특정 리포트 조회"""
        return await report_resolver.get_report(info, id)

    # Statistics
    @strawberry.field
    async def energy_stats(
        self,
        info: Info,
        date_range: Optional[DateRangeInput] = None
    ) -> EnergyStats:
        """에너지 통계"""
        return await monitoring_resolver.get_energy_stats(info, date_range)

    @strawberry.field
    async def operational_stats(
        self,
        info: Info,
        date_range: Optional[DateRangeInput] = None
    ) -> OperationalStats:
        """운영 통계"""
        return await monitoring_resolver.get_operational_stats(info, date_range)

    # Batches
    @strawberry.field
    async def current_batch(self, info: Info) -> Optional[BatchInfo]:
        """현재 진행 중인 배치"""
        return await monitoring_resolver.get_current_batch(info)

    @strawberry.field
    async def batches(
        self,
        info: Info,
        date_range: Optional[DateRangeInput] = None,
        limit: int = 20
    ) -> list[BatchInfo]:
        """배치 목록"""
        return await monitoring_resolver.get_batches(info, date_range, limit)


# =============================================================================
# Mutation
# =============================================================================

@strawberry.type
class Mutation:
    # Control
    @strawberry.mutation
    async def update_control_settings(
        self,
        info: Info,
        settings: ControlSettingsInput
    ) -> ControlSettings:
        """제어 설정 변경"""
        return await control_resolver.update_control_settings(info, settings)

    @strawberry.mutation
    async def apply_ai_recommendation(self, info: Info) -> ControlSettings:
        """AI 권장 설정 적용"""
        return await control_resolver.apply_ai_recommendation(info)

    @strawberry.mutation
    async def emergency_stop(self, info: Info, reason: str) -> bool:
        """비상 정지"""
        return await control_resolver.emergency_stop(info, reason)

    # Alerts
    @strawberry.mutation
    async def acknowledge_alert(
        self,
        info: Info,
        alert_id: str,
        comment: Optional[str] = None
    ) -> Alert:
        """알림 확인 처리"""
        return await monitoring_resolver.acknowledge_alert(info, alert_id, comment)

    @strawberry.mutation
    async def acknowledge_all_alerts(
        self,
        info: Info,
        severity: Optional[AlertSeverity] = None
    ) -> int:
        """모든 알림 확인 처리 (개수 반환)"""
        return await monitoring_resolver.acknowledge_all_alerts(info, severity)

    # Reports
    @strawberry.mutation
    async def generate_report(
        self,
        info: Info,
        input: GenerateReportInput
    ) -> Report:
        """리포트 생성"""
        return await report_resolver.generate_report(info, input)

    # Optimization
    @strawberry.mutation
    async def run_optimization(
        self,
        info: Info,
        target_metric: str = "energy"
    ) -> AIRecommendation:
        """최적화 실행"""
        return await control_resolver.run_optimization(info, target_metric)


# =============================================================================
# Subscription (imported from subscriptions.py)
# =============================================================================

# Subscription 클래스는 별도 파일에서 정의


# =============================================================================
# Schema
# =============================================================================

schema = strawberry.Schema(
    query=Query,
    mutation=Mutation,
    subscription=Subscription,
)


# =============================================================================
# FastAPI Integration
# =============================================================================

def get_context(request) -> DataLoaderContext:
    """GraphQL 컨텍스트 생성"""
    return DataLoaderContext()


graphql_router = GraphQLRouter(
    schema,
    context_getter=get_context,
    graphiql=True,  # GraphiQL IDE 활성화
)
