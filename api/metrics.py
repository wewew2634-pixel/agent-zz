"""
Prometheus 메트릭 수집기

API 및 AI 모델 메트릭을 Prometheus 형식으로 노출합니다.
"""

from __future__ import annotations

from prometheus_client import (
    Counter,
    Gauge,
    Histogram,
    Info,
    generate_latest,
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    multiprocess,
)
from fastapi import APIRouter, Response
from typing import Optional
import time


# ============================================================
# 커스텀 레지스트리 (멀티프로세스 지원)
# ============================================================

REGISTRY = CollectorRegistry()


# ============================================================
# HTTP 메트릭
# ============================================================

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total number of HTTP requests",
    ["method", "endpoint", "status"],
    registry=REGISTRY,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint"],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
    registry=REGISTRY,
)

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "Number of HTTP requests in progress",
    ["method", "endpoint"],
    registry=REGISTRY,
)


# ============================================================
# AI 모델 메트릭
# ============================================================

# 예측 메트릭
PREDICTIONS_TOTAL = Counter(
    "sludge_ai_predictions_total",
    "Total number of predictions made",
    ["model", "horizon"],
    registry=REGISTRY,
)

PREDICTION_DURATION_SECONDS = Histogram(
    "sludge_ai_prediction_duration_seconds",
    "Prediction inference duration in seconds",
    ["model"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
    registry=REGISTRY,
)

PREDICTION_ACCURACY = Gauge(
    "sludge_ai_prediction_accuracy",
    "Current prediction accuracy (1 - MAPE)",
    ["model"],
    registry=REGISTRY,
)

PREDICTION_MAPE = Gauge(
    "sludge_ai_prediction_mape",
    "Mean Absolute Percentage Error",
    ["model"],
    registry=REGISTRY,
)


# 제어 메트릭
CONTROL_ACTIONS_TOTAL = Counter(
    "sludge_ai_control_actions_total",
    "Total number of control actions taken",
    ["action_type"],
    registry=REGISTRY,
)

CONTROL_REWARD = Gauge(
    "sludge_ai_control_reward",
    "Current control reward value",
    registry=REGISTRY,
)


# 이상 탐지 메트릭
ANOMALIES_DETECTED_TOTAL = Counter(
    "sludge_ai_anomalies_detected_total",
    "Total number of anomalies detected",
    ["severity"],
    registry=REGISTRY,
)

ANOMALY_SCORE = Gauge(
    "sludge_ai_anomaly_score",
    "Current anomaly score (0-1)",
    registry=REGISTRY,
)


# ============================================================
# 슬러지 공정 메트릭
# ============================================================

MOISTURE_LEVEL = Gauge(
    "sludge_ai_moisture_level_percent",
    "Current sludge moisture level in percent",
    registry=REGISTRY,
)

DRYER_TEMPERATURE = Gauge(
    "sludge_ai_dryer_temperature_celsius",
    "Current dryer temperature in Celsius",
    registry=REGISTRY,
)

AIR_FLOW_RATE = Gauge(
    "sludge_ai_air_flow_rate_m3_per_min",
    "Current air flow rate in m3/min",
    registry=REGISTRY,
)

PADDLE_SPEED = Gauge(
    "sludge_ai_paddle_speed_rpm",
    "Current paddle speed in RPM",
    registry=REGISTRY,
)

ENERGY_CONSUMPTION = Gauge(
    "sludge_ai_energy_consumption_kwh",
    "Total energy consumption in kWh",
    registry=REGISTRY,
)

BATCH_PROGRESS = Gauge(
    "sludge_ai_batch_progress_percent",
    "Current batch progress in percent",
    registry=REGISTRY,
)


# ============================================================
# 시스템 메트릭
# ============================================================

AGENT_STATUS = Gauge(
    "sludge_ai_agent_status",
    "Agent status (1=ready, 0=not ready)",
    ["agent_name"],
    registry=REGISTRY,
)

MODEL_LOADED = Gauge(
    "sludge_ai_model_loaded",
    "Whether the model is loaded (1=yes, 0=no)",
    ["model_name"],
    registry=REGISTRY,
)

WEBSOCKET_CONNECTIONS = Gauge(
    "sludge_ai_websocket_connections",
    "Number of active WebSocket connections",
    registry=REGISTRY,
)


# 빌드 정보
BUILD_INFO = Info(
    "sludge_ai_build",
    "Build information",
    registry=REGISTRY,
)


# ============================================================
# 메트릭 엔드포인트
# ============================================================

router = APIRouter()


@router.get("/metrics")
async def get_metrics():
    """Prometheus 메트릭 엔드포인트"""
    return Response(
        content=generate_latest(REGISTRY),
        media_type=CONTENT_TYPE_LATEST,
    )


# ============================================================
# 메트릭 헬퍼 함수
# ============================================================

def record_request(method: str, endpoint: str, status: int, duration: float):
    """HTTP 요청 메트릭 기록"""
    HTTP_REQUESTS_TOTAL.labels(
        method=method,
        endpoint=endpoint,
        status=str(status),
    ).inc()

    HTTP_REQUEST_DURATION_SECONDS.labels(
        method=method,
        endpoint=endpoint,
    ).observe(duration)


def record_prediction(model: str, horizon: int, duration: float):
    """예측 메트릭 기록"""
    PREDICTIONS_TOTAL.labels(model=model, horizon=str(horizon)).inc()
    PREDICTION_DURATION_SECONDS.labels(model=model).observe(duration)


def update_process_metrics(
    moisture: float,
    temperature: float,
    air_flow: float,
    paddle_speed: float,
    energy: float,
):
    """공정 메트릭 업데이트"""
    MOISTURE_LEVEL.set(moisture)
    DRYER_TEMPERATURE.set(temperature)
    AIR_FLOW_RATE.set(air_flow)
    PADDLE_SPEED.set(paddle_speed)
    ENERGY_CONSUMPTION.set(energy)


def update_anomaly_score(score: float):
    """이상 점수 업데이트"""
    ANOMALY_SCORE.set(score)


def record_anomaly(severity: str):
    """이상 탐지 기록"""
    ANOMALIES_DETECTED_TOTAL.labels(severity=severity).inc()


def record_control_action(action_type: str, reward: float):
    """제어 행동 기록"""
    CONTROL_ACTIONS_TOTAL.labels(action_type=action_type).inc()
    CONTROL_REWARD.set(reward)


def set_agent_status(agent_name: str, is_ready: bool):
    """에이전트 상태 설정"""
    AGENT_STATUS.labels(agent_name=agent_name).set(1 if is_ready else 0)


def set_model_loaded(model_name: str, is_loaded: bool):
    """모델 로드 상태 설정"""
    MODEL_LOADED.labels(model_name=model_name).set(1 if is_loaded else 0)


def update_websocket_connections(count: int):
    """WebSocket 연결 수 업데이트"""
    WEBSOCKET_CONNECTIONS.set(count)


def set_build_info(version: str, commit: str, build_time: str):
    """빌드 정보 설정"""
    BUILD_INFO.info({
        "version": version,
        "commit": commit,
        "build_time": build_time,
    })


# ============================================================
# 컨텍스트 매니저
# ============================================================

class track_request_duration:
    """요청 처리 시간 추적 컨텍스트 매니저"""

    def __init__(self, method: str, endpoint: str):
        self.method = method
        self.endpoint = endpoint
        self.start_time: Optional[float] = None

    def __enter__(self):
        self.start_time = time.time()
        HTTP_REQUESTS_IN_PROGRESS.labels(
            method=self.method,
            endpoint=self.endpoint,
        ).inc()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time
        HTTP_REQUESTS_IN_PROGRESS.labels(
            method=self.method,
            endpoint=self.endpoint,
        ).dec()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=self.method,
            endpoint=self.endpoint,
        ).observe(duration)


class track_inference_duration:
    """추론 시간 추적 컨텍스트 매니저"""

    def __init__(self, model: str):
        self.model = model
        self.start_time: Optional[float] = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time
        PREDICTION_DURATION_SECONDS.labels(model=self.model).observe(duration)
