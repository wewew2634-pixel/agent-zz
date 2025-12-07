# =============================================================================
# Service-Specific Instrumentation for SludgeAI
# Custom Spans, Metrics, and Context Propagation
# =============================================================================

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, TypeVar, Union

from opentelemetry import trace, metrics, baggage
from opentelemetry.context import Context
from opentelemetry.propagate import inject, extract
from opentelemetry.trace import Status, StatusCode, SpanKind, Span
from opentelemetry.semconv.trace import SpanAttributes


# =============================================================================
# Types & Enums
# =============================================================================

class OperationType(Enum):
    """작업 유형"""
    PREDICTION = "prediction"
    CONTROL = "control"
    MONITORING = "monitoring"
    SIMULATION = "simulation"
    TRAINING = "training"
    INFERENCE = "inference"
    DATA_INGESTION = "data_ingestion"
    ANOMALY_DETECTION = "anomaly_detection"


class SeverityLevel(Enum):
    """심각도 레벨"""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class TraceContext:
    """트레이스 컨텍스트"""
    trace_id: str
    span_id: str
    parent_span_id: Optional[str] = None
    baggage: Dict[str, str] = None


# =============================================================================
# Service Instrumentors
# =============================================================================

class PredictionInstrumentor:
    """예측 서비스 계측기"""

    def __init__(self):
        self.tracer = trace.get_tracer("sludge-ai.prediction")
        self.meter = metrics.get_meter("sludge-ai.prediction")
        self.logger = logging.getLogger(__name__)

        # Metrics
        self.prediction_counter = self.meter.create_counter(
            "prediction.requests.total",
            description="Total prediction requests",
            unit="1"
        )
        self.prediction_duration = self.meter.create_histogram(
            "prediction.duration.ms",
            description="Prediction duration in milliseconds",
            unit="ms"
        )
        self.prediction_accuracy = self.meter.create_histogram(
            "prediction.mape",
            description="Mean Absolute Percentage Error",
            unit="%"
        )
        self.batch_size = self.meter.create_histogram(
            "prediction.batch_size",
            description="Prediction batch size"
        )

    @asynccontextmanager
    async def trace_moisture_prediction(
        self,
        batch_id: str,
        input_features: Dict[str, Any],
        model_name: str = "lstm",
        model_version: str = "latest"
    ):
        """수분함량 예측 트레이싱"""
        with self.tracer.start_as_current_span(
            "prediction.moisture",
            kind=SpanKind.INTERNAL,
            attributes={
                "prediction.type": "moisture",
                "prediction.batch_id": batch_id,
                "model.name": model_name,
                "model.version": model_version,
                "operation.type": OperationType.PREDICTION.value
            }
        ) as span:
            start_time = time.time()

            try:
                # 입력 특성 기록
                for key, value in input_features.items():
                    if isinstance(value, (int, float)):
                        span.set_attribute(f"input.{key}", value)

                yield span

                # Duration 기록
                duration_ms = (time.time() - start_time) * 1000
                span.set_attribute("prediction.duration_ms", duration_ms)

                # Metrics
                self.prediction_counter.add(1, {"type": "moisture", "model": model_name})
                self.prediction_duration.record(duration_ms, {"type": "moisture"})

                span.set_status(Status(StatusCode.OK))

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                self.prediction_counter.add(1, {"type": "moisture", "status": "error"})
                raise

    @asynccontextmanager
    async def trace_energy_prediction(
        self,
        batch_id: str,
        prediction_horizon_minutes: int = 60
    ):
        """에너지 소비 예측 트레이싱"""
        with self.tracer.start_as_current_span(
            "prediction.energy",
            kind=SpanKind.INTERNAL,
            attributes={
                "prediction.type": "energy",
                "prediction.batch_id": batch_id,
                "prediction.horizon_minutes": prediction_horizon_minutes
            }
        ) as span:
            start_time = time.time()

            try:
                yield span

                duration_ms = (time.time() - start_time) * 1000
                span.set_attribute("prediction.duration_ms", duration_ms)
                self.prediction_counter.add(1, {"type": "energy"})
                self.prediction_duration.record(duration_ms, {"type": "energy"})

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                raise


class ControlInstrumentor:
    """제어 서비스 계측기"""

    def __init__(self):
        self.tracer = trace.get_tracer("sludge-ai.control")
        self.meter = metrics.get_meter("sludge-ai.control")
        self.logger = logging.getLogger(__name__)

        # Metrics
        self.control_commands = self.meter.create_counter(
            "control.commands.total",
            description="Total control commands issued"
        )
        self.control_latency = self.meter.create_histogram(
            "control.latency.ms",
            description="Control command latency"
        )
        self.temperature_setpoint = self.meter.create_gauge(
            "control.temperature.setpoint",
            description="Current temperature setpoint"
        )
        self.airflow_setpoint = self.meter.create_gauge(
            "control.airflow.setpoint",
            description="Current airflow setpoint"
        )

    @asynccontextmanager
    async def trace_control_action(
        self,
        action_type: str,
        parameters: Dict[str, Any],
        priority: str = "normal"
    ):
        """제어 액션 트레이싱"""
        with self.tracer.start_as_current_span(
            f"control.{action_type}",
            kind=SpanKind.INTERNAL,
            attributes={
                "control.action_type": action_type,
                "control.priority": priority,
                "operation.type": OperationType.CONTROL.value
            }
        ) as span:
            start_time = time.time()

            # 파라미터 기록
            for key, value in parameters.items():
                if isinstance(value, (int, float)):
                    span.set_attribute(f"control.param.{key}", value)

            try:
                yield span

                latency_ms = (time.time() - start_time) * 1000
                span.set_attribute("control.latency_ms", latency_ms)

                self.control_commands.add(1, {"action": action_type, "priority": priority})
                self.control_latency.record(latency_ms, {"action": action_type})

                # 10ms SLA 체크
                if latency_ms > 10:
                    span.add_event("sla_violation", {
                        "threshold_ms": 10,
                        "actual_ms": latency_ms
                    })
                    self.logger.warning(f"Control SLA violated: {latency_ms}ms > 10ms")

                span.set_status(Status(StatusCode.OK))

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                self.control_commands.add(1, {"action": action_type, "status": "error"})
                raise

    @asynccontextmanager
    async def trace_rl_decision(
        self,
        state: Dict[str, float],
        action_space: List[str]
    ):
        """RL 의사결정 트레이싱"""
        with self.tracer.start_as_current_span(
            "control.rl_decision",
            kind=SpanKind.INTERNAL,
            attributes={
                "rl.algorithm": "ppo",
                "rl.action_space_size": len(action_space)
            }
        ) as span:
            # 상태 기록
            for key, value in state.items():
                span.set_attribute(f"rl.state.{key}", value)

            try:
                yield span
                span.set_status(Status(StatusCode.OK))

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                raise


class MonitoringInstrumentor:
    """모니터링 서비스 계측기"""

    def __init__(self):
        self.tracer = trace.get_tracer("sludge-ai.monitoring")
        self.meter = metrics.get_meter("sludge-ai.monitoring")

        # Metrics
        self.sensor_readings = self.meter.create_counter(
            "monitoring.sensor.readings",
            description="Total sensor readings processed"
        )
        self.anomaly_detections = self.meter.create_counter(
            "monitoring.anomalies.detected",
            description="Total anomalies detected"
        )
        self.alert_counter = self.meter.create_counter(
            "monitoring.alerts.total",
            description="Total alerts generated"
        )

    @asynccontextmanager
    async def trace_sensor_ingestion(
        self,
        sensor_id: str,
        sensor_type: str,
        timestamp: datetime
    ):
        """센서 데이터 수집 트레이싱"""
        with self.tracer.start_as_current_span(
            "monitoring.sensor_ingestion",
            kind=SpanKind.CONSUMER,
            attributes={
                "sensor.id": sensor_id,
                "sensor.type": sensor_type,
                "sensor.timestamp": timestamp.isoformat(),
                "operation.type": OperationType.DATA_INGESTION.value
            }
        ) as span:
            try:
                yield span
                self.sensor_readings.add(1, {"sensor_type": sensor_type})
                span.set_status(Status(StatusCode.OK))

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                raise

    @asynccontextmanager
    async def trace_anomaly_detection(
        self,
        detector_type: str,
        input_window_size: int
    ):
        """이상탐지 트레이싱"""
        with self.tracer.start_as_current_span(
            "monitoring.anomaly_detection",
            kind=SpanKind.INTERNAL,
            attributes={
                "detector.type": detector_type,
                "detector.window_size": input_window_size,
                "operation.type": OperationType.ANOMALY_DETECTION.value
            }
        ) as span:
            start_time = time.time()

            try:
                yield span

                duration_ms = (time.time() - start_time) * 1000
                span.set_attribute("detection.duration_ms", duration_ms)
                span.set_status(Status(StatusCode.OK))

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                raise

    def record_anomaly(
        self,
        anomaly_type: str,
        severity: str,
        sensor_id: str,
        details: Dict[str, Any]
    ):
        """이상 기록"""
        span = trace.get_current_span()

        span.add_event("anomaly_detected", {
            "anomaly.type": anomaly_type,
            "anomaly.severity": severity,
            "anomaly.sensor_id": sensor_id,
            **{f"anomaly.{k}": str(v) for k, v in details.items()}
        })

        self.anomaly_detections.add(1, {
            "type": anomaly_type,
            "severity": severity
        })


class SimulationInstrumentor:
    """시뮬레이션 서비스 계측기"""

    def __init__(self):
        self.tracer = trace.get_tracer("sludge-ai.simulation")
        self.meter = metrics.get_meter("sludge-ai.simulation")

        self.simulation_runs = self.meter.create_counter(
            "simulation.runs.total",
            description="Total simulation runs"
        )
        self.simulation_duration = self.meter.create_histogram(
            "simulation.duration.seconds",
            description="Simulation duration in seconds"
        )

    @asynccontextmanager
    async def trace_simulation_run(
        self,
        scenario_name: str,
        time_horizon_hours: float,
        parameters: Dict[str, Any]
    ):
        """시뮬레이션 실행 트레이싱"""
        with self.tracer.start_as_current_span(
            "simulation.run",
            kind=SpanKind.INTERNAL,
            attributes={
                "simulation.scenario": scenario_name,
                "simulation.horizon_hours": time_horizon_hours,
                "operation.type": OperationType.SIMULATION.value
            }
        ) as span:
            start_time = time.time()

            # 파라미터 기록
            for key, value in parameters.items():
                if isinstance(value, (int, float, str, bool)):
                    span.set_attribute(f"simulation.param.{key}", value)

            try:
                yield span

                duration_sec = time.time() - start_time
                span.set_attribute("simulation.duration_seconds", duration_sec)

                self.simulation_runs.add(1, {"scenario": scenario_name})
                self.simulation_duration.record(duration_sec, {"scenario": scenario_name})

                span.set_status(Status(StatusCode.OK))

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                self.simulation_runs.add(1, {"scenario": scenario_name, "status": "error"})
                raise


# =============================================================================
# Database Instrumentation
# =============================================================================

class DatabaseInstrumentor:
    """데이터베이스 계측기"""

    def __init__(self):
        self.tracer = trace.get_tracer("sludge-ai.database")
        self.meter = metrics.get_meter("sludge-ai.database")

        self.query_counter = self.meter.create_counter(
            "database.queries.total",
            description="Total database queries"
        )
        self.query_duration = self.meter.create_histogram(
            "database.query.duration.ms",
            description="Query duration in milliseconds"
        )

    @asynccontextmanager
    async def trace_query(
        self,
        operation: str,
        table: str,
        db_name: str = "sludgeai"
    ):
        """쿼리 트레이싱"""
        with self.tracer.start_as_current_span(
            f"db.{operation}",
            kind=SpanKind.CLIENT,
            attributes={
                SpanAttributes.DB_SYSTEM: "postgresql",
                SpanAttributes.DB_NAME: db_name,
                SpanAttributes.DB_OPERATION: operation,
                "db.table": table
            }
        ) as span:
            start_time = time.time()

            try:
                yield span

                duration_ms = (time.time() - start_time) * 1000
                span.set_attribute("db.duration_ms", duration_ms)

                self.query_counter.add(1, {"operation": operation, "table": table})
                self.query_duration.record(duration_ms, {"operation": operation})

                span.set_status(Status(StatusCode.OK))

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                self.query_counter.add(1, {"operation": operation, "status": "error"})
                raise


# =============================================================================
# Kafka Instrumentation
# =============================================================================

class KafkaInstrumentor:
    """Kafka 계측기"""

    def __init__(self):
        self.tracer = trace.get_tracer("sludge-ai.kafka")
        self.meter = metrics.get_meter("sludge-ai.kafka")

        self.messages_produced = self.meter.create_counter(
            "kafka.messages.produced",
            description="Messages produced to Kafka"
        )
        self.messages_consumed = self.meter.create_counter(
            "kafka.messages.consumed",
            description="Messages consumed from Kafka"
        )
        self.consumer_lag = self.meter.create_gauge(
            "kafka.consumer.lag",
            description="Consumer lag"
        )

    @asynccontextmanager
    async def trace_produce(
        self,
        topic: str,
        partition: Optional[int] = None
    ):
        """메시지 발행 트레이싱"""
        with self.tracer.start_as_current_span(
            f"kafka.produce.{topic}",
            kind=SpanKind.PRODUCER,
            attributes={
                "messaging.system": "kafka",
                "messaging.destination": topic,
                "messaging.destination_kind": "topic"
            }
        ) as span:
            if partition is not None:
                span.set_attribute("messaging.kafka.partition", partition)

            # 컨텍스트 전파를 위한 헤더
            headers = {}
            inject(headers)

            try:
                yield span, headers

                self.messages_produced.add(1, {"topic": topic})
                span.set_status(Status(StatusCode.OK))

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                raise

    @asynccontextmanager
    async def trace_consume(
        self,
        topic: str,
        partition: int,
        offset: int,
        headers: Dict[str, str] = None
    ):
        """메시지 소비 트레이싱"""
        # 컨텍스트 추출
        ctx = extract(headers or {})

        with self.tracer.start_as_current_span(
            f"kafka.consume.{topic}",
            context=ctx,
            kind=SpanKind.CONSUMER,
            attributes={
                "messaging.system": "kafka",
                "messaging.destination": topic,
                "messaging.kafka.partition": partition,
                "messaging.kafka.offset": offset
            }
        ) as span:
            try:
                yield span

                self.messages_consumed.add(1, {"topic": topic})
                span.set_status(Status(StatusCode.OK))

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                raise


# =============================================================================
# Global Instances
# =============================================================================

prediction_instrumentor = PredictionInstrumentor()
control_instrumentor = ControlInstrumentor()
monitoring_instrumentor = MonitoringInstrumentor()
simulation_instrumentor = SimulationInstrumentor()
database_instrumentor = DatabaseInstrumentor()
kafka_instrumentor = KafkaInstrumentor()


# =============================================================================
# Convenience Functions
# =============================================================================

def get_current_trace_context() -> Optional[TraceContext]:
    """현재 트레이스 컨텍스트 획득"""
    span = trace.get_current_span()
    if span is None:
        return None

    ctx = span.get_span_context()
    return TraceContext(
        trace_id=format(ctx.trace_id, '032x'),
        span_id=format(ctx.span_id, '016x'),
        parent_span_id=None,
        baggage=dict(baggage.get_all())
    )


def inject_trace_headers(headers: Dict[str, str]) -> Dict[str, str]:
    """트레이스 헤더 주입"""
    inject(headers)
    return headers


def extract_trace_context(headers: Dict[str, str]) -> Context:
    """헤더에서 트레이스 컨텍스트 추출"""
    return extract(headers)
