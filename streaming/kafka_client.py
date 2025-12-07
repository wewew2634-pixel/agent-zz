# =============================================================================
# Apache Kafka Client - KAIST Sludge AI Platform
# 이벤트 스트리밍 및 실시간 데이터 처리
# =============================================================================

import asyncio
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Callable, TypeVar

from aiokafka import AIOKafkaProducer, AIOKafkaConsumer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class KafkaConfig:
    """Kafka 설정"""
    bootstrap_servers: str = "localhost:9092"
    client_id: str = "sludge-ai"
    group_id: str = "sludge-ai-consumer-group"

    # Producer settings
    acks: str = "all"
    retries: int = 3
    max_batch_size: int = 16384
    linger_ms: int = 5

    # Consumer settings
    auto_offset_reset: str = "earliest"
    enable_auto_commit: bool = True
    auto_commit_interval_ms: int = 5000
    max_poll_records: int = 500

    # Security (optional)
    security_protocol: str = "PLAINTEXT"
    sasl_mechanism: str | None = None
    sasl_username: str | None = None
    sasl_password: str | None = None


# =============================================================================
# Topics
# =============================================================================

class Topic(Enum):
    """Kafka 토픽"""
    # 센서 데이터
    SENSOR_RAW = "sludge.sensors.raw"
    SENSOR_PROCESSED = "sludge.sensors.processed"

    # 예측
    PREDICTIONS = "sludge.predictions"
    PREDICTIONS_BATCH = "sludge.predictions.batch"

    # 제어
    CONTROL_COMMANDS = "sludge.control.commands"
    CONTROL_FEEDBACK = "sludge.control.feedback"

    # 알림
    ALERTS = "sludge.alerts"
    ALERTS_CRITICAL = "sludge.alerts.critical"

    # 모델
    MODEL_UPDATES = "sludge.models.updates"
    MODEL_METRICS = "sludge.models.metrics"

    # 배치
    BATCH_EVENTS = "sludge.batches.events"

    # Dead Letter Queue
    DLQ = "sludge.dlq"


# =============================================================================
# Events
# =============================================================================

@dataclass
class Event:
    """기본 이벤트"""
    event_id: str
    event_type: str
    timestamp: str
    source: str
    data: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)

    def to_json(self) -> bytes:
        return json.dumps(asdict(self), ensure_ascii=False).encode('utf-8')

    @classmethod
    def from_json(cls, data: bytes) -> "Event":
        return cls(**json.loads(data.decode('utf-8')))


@dataclass
class SensorEvent(Event):
    """센서 이벤트"""
    sensor_id: str = ""
    sensor_type: str = ""
    value: float = 0.0
    unit: str = ""


@dataclass
class PredictionEvent(Event):
    """예측 이벤트"""
    model_name: str = ""
    model_version: str = ""
    prediction_type: str = ""
    value: float = 0.0
    confidence: float = 0.0


@dataclass
class ControlEvent(Event):
    """제어 이벤트"""
    command_type: str = ""
    target: str = ""
    value: float = 0.0
    previous_value: float | None = None


@dataclass
class AlertEvent(Event):
    """알림 이벤트"""
    severity: str = "info"
    title: str = ""
    message: str = ""
    acknowledged: bool = False


# =============================================================================
# Producer
# =============================================================================

class KafkaEventProducer:
    """Kafka 이벤트 프로듀서"""

    def __init__(self, config: KafkaConfig):
        self.config = config
        self.producer: AIOKafkaProducer | None = None
        self.logger = logging.getLogger(__name__)

    async def start(self) -> None:
        """프로듀서 시작"""
        self.producer = AIOKafkaProducer(
            bootstrap_servers=self.config.bootstrap_servers,
            client_id=self.config.client_id,
            acks=self.config.acks,
            max_batch_size=self.config.max_batch_size,
            linger_ms=self.config.linger_ms,
            value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode('utf-8'),
            key_serializer=lambda k: k.encode('utf-8') if k else None
        )
        await self.producer.start()
        self.logger.info("Kafka producer started")

    async def stop(self) -> None:
        """프로듀서 중지"""
        if self.producer:
            await self.producer.stop()
            self.logger.info("Kafka producer stopped")

    async def send(
        self,
        topic: Topic,
        event: Event,
        key: str | None = None,
        partition: int | None = None
    ) -> None:
        """이벤트 전송"""
        if not self.producer:
            raise RuntimeError("Producer not started")

        try:
            await self.producer.send_and_wait(
                topic.value,
                value=asdict(event),
                key=key,
                partition=partition
            )
            self.logger.debug(f"Sent event to {topic.value}: {event.event_id}")
        except Exception as e:
            self.logger.error(f"Failed to send event: {e}")
            # Dead Letter Queue로 전송
            await self.send_to_dlq(topic, event, str(e))
            raise

    async def send_batch(
        self,
        topic: Topic,
        events: list[Event],
        key: str | None = None
    ) -> None:
        """배치 이벤트 전송"""
        for event in events:
            await self.send(topic, event, key)

    async def send_to_dlq(
        self,
        original_topic: Topic,
        event: Event,
        error: str
    ) -> None:
        """Dead Letter Queue로 전송"""
        dlq_event = Event(
            event_id=f"dlq-{event.event_id}",
            event_type="dlq",
            timestamp=datetime.now().isoformat(),
            source="dlq_handler",
            data=asdict(event),
            metadata={
                "original_topic": original_topic.value,
                "error": error,
                "retry_count": 0
            }
        )
        await self.producer.send_and_wait(
            Topic.DLQ.value,
            value=asdict(dlq_event)
        )


# =============================================================================
# Consumer
# =============================================================================

EventHandler = Callable[[Event], None]


class KafkaEventConsumer:
    """Kafka 이벤트 컨슈머"""

    def __init__(self, config: KafkaConfig, topics: list[Topic]):
        self.config = config
        self.topics = [t.value for t in topics]
        self.consumer: AIOKafkaConsumer | None = None
        self.handlers: dict[str, list[EventHandler]] = {}
        self.running = False
        self.logger = logging.getLogger(__name__)

    def register_handler(self, event_type: str, handler: EventHandler) -> None:
        """이벤트 핸들러 등록"""
        if event_type not in self.handlers:
            self.handlers[event_type] = []
        self.handlers[event_type].append(handler)

    async def start(self) -> None:
        """컨슈머 시작"""
        self.consumer = AIOKafkaConsumer(
            *self.topics,
            bootstrap_servers=self.config.bootstrap_servers,
            group_id=self.config.group_id,
            auto_offset_reset=self.config.auto_offset_reset,
            enable_auto_commit=self.config.enable_auto_commit,
            auto_commit_interval_ms=self.config.auto_commit_interval_ms,
            max_poll_records=self.config.max_poll_records,
            value_deserializer=lambda v: json.loads(v.decode('utf-8'))
        )
        await self.consumer.start()
        self.running = True
        self.logger.info(f"Kafka consumer started for topics: {self.topics}")

    async def stop(self) -> None:
        """컨슈머 중지"""
        self.running = False
        if self.consumer:
            await self.consumer.stop()
            self.logger.info("Kafka consumer stopped")

    async def consume(self) -> None:
        """메시지 소비 루프"""
        if not self.consumer:
            raise RuntimeError("Consumer not started")

        try:
            async for message in self.consumer:
                if not self.running:
                    break

                try:
                    event = Event(**message.value)
                    await self._dispatch_event(event)
                except Exception as e:
                    self.logger.error(f"Error processing message: {e}")
        except Exception as e:
            self.logger.error(f"Consumer error: {e}")

    async def _dispatch_event(self, event: Event) -> None:
        """이벤트 디스패치"""
        handlers = self.handlers.get(event.event_type, [])
        handlers.extend(self.handlers.get("*", []))  # 와일드카드 핸들러

        for handler in handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(event)
                else:
                    handler(event)
            except Exception as e:
                self.logger.error(f"Handler error for {event.event_type}: {e}")


# =============================================================================
# Stream Processor
# =============================================================================

class StreamProcessor:
    """Kafka Streams 스타일 스트림 프로세서"""

    def __init__(
        self,
        config: KafkaConfig,
        input_topic: Topic,
        output_topic: Topic
    ):
        self.config = config
        self.input_topic = input_topic
        self.output_topic = output_topic
        self.consumer: AIOKafkaConsumer | None = None
        self.producer: AIOKafkaProducer | None = None
        self.running = False
        self.logger = logging.getLogger(__name__)

        # 처리 함수들
        self._mapper: Callable[[Event], Event] | None = None
        self._filter: Callable[[Event], bool] | None = None
        self._aggregator: Callable[[list[Event]], Event] | None = None
        self._window_size: int = 0
        self._window_buffer: list[Event] = []

    def map(self, mapper: Callable[[Event], Event]) -> "StreamProcessor":
        """매핑 함수 설정"""
        self._mapper = mapper
        return self

    def filter(self, predicate: Callable[[Event], bool]) -> "StreamProcessor":
        """필터 함수 설정"""
        self._filter = predicate
        return self

    def window(
        self,
        size: int,
        aggregator: Callable[[list[Event]], Event]
    ) -> "StreamProcessor":
        """윈도우 집계 설정"""
        self._window_size = size
        self._aggregator = aggregator
        return self

    async def start(self) -> None:
        """스트림 프로세서 시작"""
        self.consumer = AIOKafkaConsumer(
            self.input_topic.value,
            bootstrap_servers=self.config.bootstrap_servers,
            group_id=f"{self.config.group_id}-stream",
            value_deserializer=lambda v: json.loads(v.decode('utf-8'))
        )

        self.producer = AIOKafkaProducer(
            bootstrap_servers=self.config.bootstrap_servers,
            value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode('utf-8')
        )

        await self.consumer.start()
        await self.producer.start()
        self.running = True
        self.logger.info(f"Stream processor started: {self.input_topic.value} -> {self.output_topic.value}")

    async def stop(self) -> None:
        """스트림 프로세서 중지"""
        self.running = False
        if self.consumer:
            await self.consumer.stop()
        if self.producer:
            await self.producer.stop()
        self.logger.info("Stream processor stopped")

    async def process(self) -> None:
        """스트림 처리 루프"""
        if not self.consumer or not self.producer:
            raise RuntimeError("Stream processor not started")

        async for message in self.consumer:
            if not self.running:
                break

            try:
                event = Event(**message.value)

                # 필터링
                if self._filter and not self._filter(event):
                    continue

                # 윈도우 집계
                if self._window_size > 0:
                    self._window_buffer.append(event)
                    if len(self._window_buffer) >= self._window_size:
                        if self._aggregator:
                            event = self._aggregator(self._window_buffer)
                        self._window_buffer = []
                    else:
                        continue

                # 매핑
                if self._mapper:
                    event = self._mapper(event)

                # 출력
                await self.producer.send_and_wait(
                    self.output_topic.value,
                    value=asdict(event)
                )

            except Exception as e:
                self.logger.error(f"Stream processing error: {e}")


# =============================================================================
# Sensor Data Stream
# =============================================================================

class SensorDataStream:
    """센서 데이터 스트림 처리"""

    def __init__(self, config: KafkaConfig):
        self.config = config
        self.producer = KafkaEventProducer(config)
        self.logger = logging.getLogger(__name__)

    async def start(self) -> None:
        await self.producer.start()

    async def stop(self) -> None:
        await self.producer.stop()

    async def publish_sensor_reading(
        self,
        sensor_id: str,
        sensor_type: str,
        value: float,
        unit: str
    ) -> None:
        """센서 데이터 발행"""
        event = SensorEvent(
            event_id=f"sensor-{sensor_id}-{datetime.now().timestamp()}",
            event_type="sensor_reading",
            timestamp=datetime.now().isoformat(),
            source=f"sensor_{sensor_id}",
            sensor_id=sensor_id,
            sensor_type=sensor_type,
            value=value,
            unit=unit
        )
        await self.producer.send(Topic.SENSOR_RAW, event, key=sensor_id)


class SensorDataProcessor:
    """센서 데이터 처리 프로세서"""

    def __init__(self, config: KafkaConfig):
        self.processor = StreamProcessor(
            config,
            Topic.SENSOR_RAW,
            Topic.SENSOR_PROCESSED
        )

        # 처리 파이프라인 설정
        self.processor.filter(self._validate_reading)
        self.processor.map(self._enrich_reading)
        self.processor.window(10, self._aggregate_readings)

    def _validate_reading(self, event: Event) -> bool:
        """유효한 센서 데이터인지 확인"""
        if "value" not in event.data:
            return False
        value = event.data.get("value", 0)
        # 범위 체크
        if event.data.get("sensor_type") == "temperature":
            return 0 <= value <= 200
        elif event.data.get("sensor_type") == "moisture":
            return 0 <= value <= 100
        return True

    def _enrich_reading(self, event: Event) -> Event:
        """데이터 보강"""
        event.metadata["processed_at"] = datetime.now().isoformat()
        event.metadata["processor"] = "sensor_data_processor"
        return event

    def _aggregate_readings(self, events: list[Event]) -> Event:
        """윈도우 집계"""
        values = [e.data.get("value", 0) for e in events]
        avg_value = sum(values) / len(values) if values else 0

        return Event(
            event_id=f"agg-{datetime.now().timestamp()}",
            event_type="sensor_aggregate",
            timestamp=datetime.now().isoformat(),
            source="aggregator",
            data={
                "sensor_id": events[0].data.get("sensor_id") if events else "",
                "average_value": avg_value,
                "min_value": min(values) if values else 0,
                "max_value": max(values) if values else 0,
                "count": len(values)
            }
        )

    async def start(self) -> None:
        await self.processor.start()

    async def stop(self) -> None:
        await self.processor.stop()

    async def process(self) -> None:
        await self.processor.process()


# =============================================================================
# Alert Stream
# =============================================================================

class AlertStream:
    """알림 스트림"""

    def __init__(self, config: KafkaConfig):
        self.producer = KafkaEventProducer(config)
        self.consumer = KafkaEventConsumer(config, [Topic.ALERTS])

    async def publish_alert(
        self,
        severity: str,
        title: str,
        message: str,
        source: str
    ) -> None:
        """알림 발행"""
        event = AlertEvent(
            event_id=f"alert-{datetime.now().timestamp()}",
            event_type="alert",
            timestamp=datetime.now().isoformat(),
            source=source,
            severity=severity,
            title=title,
            message=message
        )

        topic = Topic.ALERTS_CRITICAL if severity in ["error", "critical"] else Topic.ALERTS
        await self.producer.send(topic, event)


# =============================================================================
# Admin Client
# =============================================================================

class KafkaAdmin:
    """Kafka 관리 클라이언트"""

    def __init__(self, config: KafkaConfig):
        self.config = config
        self.logger = logging.getLogger(__name__)

    async def create_topics(self, topics: list[Topic]) -> None:
        """토픽 생성"""
        admin = AIOKafkaAdminClient(
            bootstrap_servers=self.config.bootstrap_servers
        )

        try:
            await admin.start()

            new_topics = [
                NewTopic(
                    name=topic.value,
                    num_partitions=3,
                    replication_factor=1
                )
                for topic in topics
            ]

            await admin.create_topics(new_topics)
            self.logger.info(f"Created topics: {[t.value for t in topics]}")

        except Exception as e:
            self.logger.warning(f"Topic creation failed (may already exist): {e}")
        finally:
            await admin.close()

    async def delete_topics(self, topics: list[Topic]) -> None:
        """토픽 삭제"""
        admin = AIOKafkaAdminClient(
            bootstrap_servers=self.config.bootstrap_servers
        )

        try:
            await admin.start()
            await admin.delete_topics([t.value for t in topics])
            self.logger.info(f"Deleted topics: {[t.value for t in topics]}")
        finally:
            await admin.close()


# =============================================================================
# FastAPI Integration
# =============================================================================

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/streaming", tags=["Kafka Streaming"])

# 글로벌 인스턴스
kafka_config = KafkaConfig()
sensor_stream: SensorDataStream | None = None
alert_stream: AlertStream | None = None


class SensorReadingRequest(BaseModel):
    sensor_id: str
    sensor_type: str
    value: float
    unit: str


class AlertRequest(BaseModel):
    severity: str
    title: str
    message: str
    source: str


@router.on_event("startup")
async def startup():
    global sensor_stream, alert_stream
    sensor_stream = SensorDataStream(kafka_config)
    alert_stream = AlertStream(kafka_config)
    try:
        await sensor_stream.start()
        await alert_stream.producer.start()
    except Exception as e:
        print(f"Kafka connection failed: {e}")


@router.on_event("shutdown")
async def shutdown():
    if sensor_stream:
        await sensor_stream.stop()
    if alert_stream:
        await alert_stream.producer.stop()


@router.post("/sensors/publish")
async def publish_sensor_reading(request: SensorReadingRequest):
    """센서 데이터 발행"""
    if not sensor_stream:
        raise HTTPException(status_code=503, detail="Kafka not connected")

    try:
        await sensor_stream.publish_sensor_reading(
            sensor_id=request.sensor_id,
            sensor_type=request.sensor_type,
            value=request.value,
            unit=request.unit
        )
        return {"status": "published"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/alerts/publish")
async def publish_alert(request: AlertRequest):
    """알림 발행"""
    if not alert_stream:
        raise HTTPException(status_code=503, detail="Kafka not connected")

    try:
        await alert_stream.publish_alert(
            severity=request.severity,
            title=request.title,
            message=request.message,
            source=request.source
        )
        return {"status": "published"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/topics")
async def list_topics():
    """토픽 목록"""
    return {
        "topics": [
            {"name": t.value, "description": t.name}
            for t in Topic
        ]
    }


if __name__ == "__main__":
    import asyncio

    async def main():
        config = KafkaConfig()

        # 토픽 생성
        admin = KafkaAdmin(config)
        await admin.create_topics(list(Topic))

        # 센서 스트림 테스트
        sensor_stream = SensorDataStream(config)
        await sensor_stream.start()

        for i in range(10):
            await sensor_stream.publish_sensor_reading(
                sensor_id="T-001",
                sensor_type="temperature",
                value=85.0 + i * 0.5,
                unit="°C"
            )
            await asyncio.sleep(0.1)

        await sensor_stream.stop()
        print("Test completed")

    asyncio.run(main())
