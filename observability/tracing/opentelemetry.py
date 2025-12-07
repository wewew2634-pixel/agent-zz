# =============================================================================
# OpenTelemetry Instrumentation for SludgeAI Platform
# Distributed Tracing, Metrics, and Logging
# =============================================================================

import logging
import os
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from functools import wraps
from typing import Any, Callable, Dict, Optional

from opentelemetry import trace, metrics, baggage
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.jaeger.thrift import JaegerExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.aiohttp_client import AioHttpClientInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.propagate import set_global_textmap, inject, extract
from opentelemetry.propagators.b3 import B3MultiFormat
from opentelemetry.sdk.resources import Resource, SERVICE_NAME, SERVICE_VERSION
from opentelemetry.sdk.trace import TracerProvider, Span
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.sdk.trace.sampling import TraceIdRatioBased, ParentBased
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.trace import Status, StatusCode, SpanKind
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.semconv.trace import SpanAttributes


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class TracingConfig:
    """OpenTelemetry 설정"""
    service_name: str = "sludge-ai"
    service_version: str = "1.0.0"
    environment: str = "production"

    # OTLP Collector
    otlp_endpoint: str = "http://otel-collector:4317"

    # Jaeger Direct (fallback)
    jaeger_agent_host: str = "jaeger-agent"
    jaeger_agent_port: int = 6831

    # Sampling
    sampling_rate: float = 0.1  # 10%
    always_sample_errors: bool = True

    # Export
    export_console: bool = False
    batch_size: int = 512
    export_timeout_millis: int = 30000


# =============================================================================
# Custom Sampler for ML Inference
# =============================================================================

class MLInferenceSampler:
    """ML 추론 요청용 커스텀 샘플러"""

    def __init__(self, base_rate: float = 0.1, error_rate: float = 1.0):
        self.base_rate = base_rate
        self.error_rate = error_rate
        self.base_sampler = TraceIdRatioBased(base_rate)

    def should_sample(
        self,
        parent_context: Optional[Context],
        trace_id: int,
        name: str,
        kind: SpanKind = None,
        attributes: Dict = None,
        links: list = None
    ):
        # Always sample control operations
        if attributes and attributes.get("operation.type") == "control":
            return True

        # Always sample errors
        if attributes and attributes.get("error"):
            return True

        # Sample slow operations
        if attributes and attributes.get("duration_ms", 0) > 100:
            return True

        # Base sampling
        return self.base_sampler.should_sample(
            parent_context, trace_id, name, kind, attributes, links
        ).decision.is_sampled()


# =============================================================================
# Tracer Manager
# =============================================================================

class TracerManager:
    """OpenTelemetry 트레이서 관리자"""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self.config = TracingConfig(
            service_name=os.getenv("OTEL_SERVICE_NAME", "sludge-ai"),
            otlp_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317"),
            sampling_rate=float(os.getenv("OTEL_SAMPLING_RATE", "0.1")),
            environment=os.getenv("ENVIRONMENT", "production")
        )

        self.tracer_provider: Optional[TracerProvider] = None
        self.meter_provider: Optional[MeterProvider] = None
        self.logger = logging.getLogger(__name__)
        self._initialized = True

    def initialize(self, app=None):
        """트레이싱 초기화"""
        # Resource 설정
        resource = Resource.create({
            SERVICE_NAME: self.config.service_name,
            SERVICE_VERSION: self.config.service_version,
            "deployment.environment": self.config.environment,
            "host.name": os.getenv("HOSTNAME", "unknown"),
        })

        # Sampler 설정
        sampler = ParentBased(
            root=TraceIdRatioBased(self.config.sampling_rate)
        )

        # TracerProvider 생성
        self.tracer_provider = TracerProvider(
            resource=resource,
            sampler=sampler
        )

        # Exporters 추가
        self._setup_exporters()

        # Global TracerProvider 설정
        trace.set_tracer_provider(self.tracer_provider)

        # Propagator 설정 (B3 + W3C TraceContext)
        set_global_textmap(TraceContextTextMapPropagator())

        # Metrics Provider 설정
        self._setup_metrics()

        # Auto-instrumentation
        self._auto_instrument(app)

        self.logger.info(f"OpenTelemetry initialized for {self.config.service_name}")

    def _setup_exporters(self):
        """Exporter 설정"""
        # OTLP Exporter (Primary)
        try:
            otlp_exporter = OTLPSpanExporter(
                endpoint=self.config.otlp_endpoint,
                insecure=True
            )
            self.tracer_provider.add_span_processor(
                BatchSpanProcessor(
                    otlp_exporter,
                    max_queue_size=2048,
                    max_export_batch_size=self.config.batch_size,
                    export_timeout_millis=self.config.export_timeout_millis
                )
            )
        except Exception as e:
            self.logger.warning(f"Failed to setup OTLP exporter: {e}")

        # Jaeger Exporter (Fallback)
        try:
            jaeger_exporter = JaegerExporter(
                agent_host_name=self.config.jaeger_agent_host,
                agent_port=self.config.jaeger_agent_port,
            )
            self.tracer_provider.add_span_processor(
                BatchSpanProcessor(jaeger_exporter)
            )
        except Exception as e:
            self.logger.warning(f"Failed to setup Jaeger exporter: {e}")

        # Console Exporter (Development)
        if self.config.export_console:
            self.tracer_provider.add_span_processor(
                BatchSpanProcessor(ConsoleSpanExporter())
            )

    def _setup_metrics(self):
        """Metrics 설정"""
        try:
            metric_exporter = OTLPMetricExporter(
                endpoint=self.config.otlp_endpoint,
                insecure=True
            )
            reader = PeriodicExportingMetricReader(
                metric_exporter,
                export_interval_millis=60000  # 1 minute
            )
            self.meter_provider = MeterProvider(
                resource=Resource.create({
                    SERVICE_NAME: self.config.service_name
                }),
                metric_readers=[reader]
            )
            metrics.set_meter_provider(self.meter_provider)
        except Exception as e:
            self.logger.warning(f"Failed to setup metrics: {e}")

    def _auto_instrument(self, app=None):
        """자동 계측 설정"""
        # FastAPI
        if app:
            FastAPIInstrumentor.instrument_app(app)

        # HTTP Clients
        HTTPXClientInstrumentor().instrument()
        AioHttpClientInstrumentor().instrument()

        # Database
        try:
            SQLAlchemyInstrumentor().instrument()
        except Exception:
            pass

        # Redis
        try:
            RedisInstrumentor().instrument()
        except Exception:
            pass

        # Logging
        LoggingInstrumentor().instrument(set_logging_format=True)

    def get_tracer(self, name: str = None) -> trace.Tracer:
        """Tracer 획득"""
        return trace.get_tracer(
            name or self.config.service_name,
            self.config.service_version
        )

    def get_meter(self, name: str = None):
        """Meter 획득"""
        return metrics.get_meter(
            name or self.config.service_name,
            self.config.service_version
        )


# =============================================================================
# Tracing Decorators
# =============================================================================

def traced(
    name: str = None,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: Dict[str, Any] = None
):
    """함수 트레이싱 데코레이터"""
    def decorator(func: Callable):
        span_name = name or f"{func.__module__}.{func.__name__}"

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            tracer = trace.get_tracer(__name__)
            with tracer.start_as_current_span(
                span_name,
                kind=kind,
                attributes=attributes or {}
            ) as span:
                try:
                    # 함수 파라미터 기록
                    if args:
                        span.set_attribute("function.args_count", len(args))
                    if kwargs:
                        for key, value in kwargs.items():
                            if isinstance(value, (str, int, float, bool)):
                                span.set_attribute(f"function.arg.{key}", str(value)[:100])

                    result = await func(*args, **kwargs)
                    span.set_status(Status(StatusCode.OK))
                    return result

                except Exception as e:
                    span.set_status(Status(StatusCode.ERROR, str(e)))
                    span.record_exception(e)
                    raise

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            tracer = trace.get_tracer(__name__)
            with tracer.start_as_current_span(
                span_name,
                kind=kind,
                attributes=attributes or {}
            ) as span:
                try:
                    result = func(*args, **kwargs)
                    span.set_status(Status(StatusCode.OK))
                    return result
                except Exception as e:
                    span.set_status(Status(StatusCode.ERROR, str(e)))
                    span.record_exception(e)
                    raise

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def trace_ml_inference(model_name: str, model_version: str = None):
    """ML 추론 트레이싱 데코레이터"""
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            tracer = trace.get_tracer("sludge-ai.ml")

            with tracer.start_as_current_span(
                f"ml.inference.{model_name}",
                kind=SpanKind.INTERNAL,
                attributes={
                    "ml.model.name": model_name,
                    "ml.model.version": model_version or "latest",
                    "ml.framework": "pytorch"
                }
            ) as span:
                start_time = datetime.now()

                try:
                    # Input shape 기록
                    if args and hasattr(args[0], 'shape'):
                        span.set_attribute("ml.input.shape", str(args[0].shape))

                    result = await func(*args, **kwargs)

                    # Output 기록
                    if hasattr(result, 'shape'):
                        span.set_attribute("ml.output.shape", str(result.shape))

                    # Duration 기록
                    duration_ms = (datetime.now() - start_time).total_seconds() * 1000
                    span.set_attribute("ml.inference.duration_ms", duration_ms)

                    span.set_status(Status(StatusCode.OK))
                    return result

                except Exception as e:
                    span.set_status(Status(StatusCode.ERROR, str(e)))
                    span.set_attribute("ml.inference.error", str(e))
                    span.record_exception(e)
                    raise

        return wrapper
    return decorator


# =============================================================================
# Context Managers
# =============================================================================

@contextmanager
def create_span(
    name: str,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: Dict = None
):
    """Span 생성 컨텍스트 매니저"""
    tracer = trace.get_tracer(__name__)
    with tracer.start_as_current_span(name, kind=kind) as span:
        if attributes:
            for key, value in attributes.items():
                span.set_attribute(key, value)
        try:
            yield span
        except Exception as e:
            span.set_status(Status(StatusCode.ERROR, str(e)))
            span.record_exception(e)
            raise


class SpanBuilder:
    """Span 빌더"""

    def __init__(self, name: str):
        self.name = name
        self.kind = SpanKind.INTERNAL
        self.attributes = {}
        self.links = []

    def with_kind(self, kind: SpanKind) -> "SpanBuilder":
        self.kind = kind
        return self

    def with_attribute(self, key: str, value: Any) -> "SpanBuilder":
        self.attributes[key] = value
        return self

    def with_attributes(self, attributes: Dict[str, Any]) -> "SpanBuilder":
        self.attributes.update(attributes)
        return self

    def as_client(self) -> "SpanBuilder":
        self.kind = SpanKind.CLIENT
        return self

    def as_server(self) -> "SpanBuilder":
        self.kind = SpanKind.SERVER
        return self

    def as_producer(self) -> "SpanBuilder":
        self.kind = SpanKind.PRODUCER
        return self

    def as_consumer(self) -> "SpanBuilder":
        self.kind = SpanKind.CONSUMER
        return self

    @contextmanager
    def start(self):
        tracer = trace.get_tracer(__name__)
        with tracer.start_as_current_span(
            self.name,
            kind=self.kind,
            attributes=self.attributes
        ) as span:
            yield span


# =============================================================================
# ML Specific Instrumentation
# =============================================================================

class MLTracingMiddleware:
    """ML 추론 트레이싱 미들웨어"""

    def __init__(self):
        self.tracer = trace.get_tracer("sludge-ai.ml")
        self.meter = metrics.get_meter("sludge-ai.ml")

        # Metrics
        self.inference_counter = self.meter.create_counter(
            "ml.inference.count",
            description="Number of ML inferences"
        )
        self.inference_duration = self.meter.create_histogram(
            "ml.inference.duration_ms",
            description="ML inference duration in milliseconds"
        )
        self.batch_size_histogram = self.meter.create_histogram(
            "ml.inference.batch_size",
            description="Batch size distribution"
        )

    async def trace_prediction(
        self,
        model_name: str,
        model_version: str,
        input_data: Any,
        prediction_func: Callable
    ):
        """예측 요청 트레이싱"""
        with self.tracer.start_as_current_span(
            f"prediction.{model_name}",
            kind=SpanKind.INTERNAL
        ) as span:
            span.set_attributes({
                "ml.model.name": model_name,
                "ml.model.version": model_version,
                "ml.operation": "predict"
            })

            start_time = datetime.now()

            try:
                result = await prediction_func(input_data)

                duration_ms = (datetime.now() - start_time).total_seconds() * 1000

                # Metrics 기록
                self.inference_counter.add(1, {"model": model_name})
                self.inference_duration.record(duration_ms, {"model": model_name})

                span.set_attribute("ml.inference.duration_ms", duration_ms)
                span.set_status(Status(StatusCode.OK))

                return result

            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                raise


# =============================================================================
# Baggage Propagation
# =============================================================================

def set_baggage_item(key: str, value: str):
    """Baggage 아이템 설정"""
    ctx = baggage.set_baggage(key, value)
    return ctx


def get_baggage_item(key: str) -> Optional[str]:
    """Baggage 아이템 조회"""
    return baggage.get_baggage(key)


# =============================================================================
# FastAPI Integration
# =============================================================================

def setup_tracing(app):
    """FastAPI 앱에 트레이싱 설정"""
    tracer_manager = TracerManager()
    tracer_manager.initialize(app)

    @app.middleware("http")
    async def tracing_middleware(request, call_next):
        tracer = trace.get_tracer(__name__)

        # Request attributes
        attributes = {
            SpanAttributes.HTTP_METHOD: request.method,
            SpanAttributes.HTTP_URL: str(request.url),
            SpanAttributes.HTTP_HOST: request.headers.get("host", ""),
            SpanAttributes.HTTP_USER_AGENT: request.headers.get("user-agent", ""),
        }

        with tracer.start_as_current_span(
            f"{request.method} {request.url.path}",
            kind=SpanKind.SERVER,
            attributes=attributes
        ) as span:
            # Inject trace context
            span.set_attribute("http.request_id", request.headers.get("x-request-id", ""))

            response = await call_next(request)

            span.set_attribute(SpanAttributes.HTTP_STATUS_CODE, response.status_code)

            if response.status_code >= 400:
                span.set_status(Status(StatusCode.ERROR))
            else:
                span.set_status(Status(StatusCode.OK))

            return response

    return tracer_manager


# =============================================================================
# Singleton Instance
# =============================================================================

tracer_manager = TracerManager()


def get_tracer(name: str = None) -> trace.Tracer:
    """글로벌 Tracer 획득"""
    return tracer_manager.get_tracer(name)


def get_meter(name: str = None):
    """글로벌 Meter 획득"""
    return tracer_manager.get_meter(name)
