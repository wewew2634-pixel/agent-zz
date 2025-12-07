# =============================================================================
# SludgeAI Edge Computing - ONNX Runtime Inference Engine
# Ultra-Low Latency Edge Inference (< 10ms)
# =============================================================================

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import numpy as np
import onnxruntime as ort
from onnxruntime import InferenceSession, SessionOptions, GraphOptimizationLevel


# =============================================================================
# Configuration
# =============================================================================

class ExecutionProvider(Enum):
    """실행 공급자"""
    CPU = "CPUExecutionProvider"
    CUDA = "CUDAExecutionProvider"
    TENSORRT = "TensorrtExecutionProvider"
    OPENVINO = "OpenVINOExecutionProvider"
    DIRECTML = "DmlExecutionProvider"
    ARM = "ArmExecutionProvider"


@dataclass
class EdgeInferenceConfig:
    """엣지 추론 설정"""
    # 모델 경로
    model_dir: str = "/models"

    # 실행 공급자 우선순위
    providers: List[str] = field(default_factory=lambda: [
        "TensorrtExecutionProvider",
        "CUDAExecutionProvider",
        "CPUExecutionProvider"
    ])

    # 최적화 설정
    graph_optimization_level: int = 99  # ORT_ENABLE_ALL
    intra_op_threads: int = 4
    inter_op_threads: int = 2

    # 메모리 설정
    enable_memory_pattern: bool = True
    enable_cpu_arena: bool = True

    # 배치 설정
    max_batch_size: int = 32
    dynamic_batching: bool = True
    batch_timeout_ms: int = 10

    # 캐싱
    enable_model_cache: bool = True
    cache_dir: str = "/tmp/onnx_cache"

    # 성능 목표
    target_latency_ms: float = 10.0


@dataclass
class ModelMetadata:
    """모델 메타데이터"""
    name: str
    version: str
    input_names: List[str]
    output_names: List[str]
    input_shapes: Dict[str, List[int]]
    output_shapes: Dict[str, List[int]]
    loaded_at: datetime = field(default_factory=datetime.now)
    provider: str = ""


@dataclass
class InferenceResult:
    """추론 결과"""
    outputs: Dict[str, np.ndarray]
    latency_ms: float
    model_name: str
    batch_size: int
    timestamp: datetime = field(default_factory=datetime.now)


# =============================================================================
# ONNX Runtime Engine
# =============================================================================

class ONNXRuntimeEngine:
    """ONNX Runtime 추론 엔진"""

    def __init__(self, config: EdgeInferenceConfig = None):
        self.config = config or EdgeInferenceConfig()
        self.logger = logging.getLogger(__name__)

        # 로드된 모델
        self._sessions: Dict[str, InferenceSession] = {}
        self._metadata: Dict[str, ModelMetadata] = {}

        # 성능 모니터링
        self._inference_count = 0
        self._total_latency = 0.0

        # 세션 옵션 설정
        self._session_options = self._create_session_options()

    def _create_session_options(self) -> SessionOptions:
        """세션 옵션 생성"""
        options = SessionOptions()

        # 그래프 최적화
        options.graph_optimization_level = GraphOptimizationLevel.ORT_ENABLE_ALL

        # 스레드 설정
        options.intra_op_num_threads = self.config.intra_op_threads
        options.inter_op_num_threads = self.config.inter_op_threads

        # 메모리 최적화
        options.enable_mem_pattern = self.config.enable_memory_pattern
        options.enable_cpu_mem_arena = self.config.enable_cpu_arena

        # 프로파일링 (디버그용)
        # options.enable_profiling = True

        return options

    def load_model(
        self,
        model_path: str,
        model_name: str = None,
        providers: List[str] = None
    ) -> ModelMetadata:
        """모델 로드"""
        if model_name is None:
            model_name = Path(model_path).stem

        if model_name in self._sessions:
            self.logger.info(f"Model {model_name} already loaded")
            return self._metadata[model_name]

        providers = providers or self.config.providers

        # 사용 가능한 공급자 확인
        available_providers = ort.get_available_providers()
        valid_providers = [p for p in providers if p in available_providers]

        self.logger.info(f"Loading model {model_name} with providers: {valid_providers}")

        # 세션 생성
        session = InferenceSession(
            model_path,
            sess_options=self._session_options,
            providers=valid_providers
        )

        # 메타데이터 추출
        input_names = [i.name for i in session.get_inputs()]
        output_names = [o.name for o in session.get_outputs()]

        input_shapes = {
            i.name: list(i.shape) for i in session.get_inputs()
        }
        output_shapes = {
            o.name: list(o.shape) for o in session.get_outputs()
        }

        metadata = ModelMetadata(
            name=model_name,
            version="1.0",
            input_names=input_names,
            output_names=output_names,
            input_shapes=input_shapes,
            output_shapes=output_shapes,
            provider=session.get_providers()[0]
        )

        self._sessions[model_name] = session
        self._metadata[model_name] = metadata

        self.logger.info(f"Model {model_name} loaded successfully")
        return metadata

    def unload_model(self, model_name: str):
        """모델 언로드"""
        if model_name in self._sessions:
            del self._sessions[model_name]
            del self._metadata[model_name]
            self.logger.info(f"Model {model_name} unloaded")

    def infer(
        self,
        model_name: str,
        inputs: Dict[str, np.ndarray],
        output_names: List[str] = None
    ) -> InferenceResult:
        """동기 추론"""
        if model_name not in self._sessions:
            raise ValueError(f"Model {model_name} not loaded")

        session = self._sessions[model_name]
        metadata = self._metadata[model_name]

        # 입력 검증
        self._validate_inputs(inputs, metadata)

        # 출력 이름
        if output_names is None:
            output_names = metadata.output_names

        # 추론 실행
        start_time = time.perf_counter()
        outputs = session.run(output_names, inputs)
        latency_ms = (time.perf_counter() - start_time) * 1000

        # 결과 구성
        output_dict = {name: out for name, out in zip(output_names, outputs)}
        batch_size = next(iter(inputs.values())).shape[0]

        # 통계 업데이트
        self._inference_count += 1
        self._total_latency += latency_ms

        # SLA 체크
        if latency_ms > self.config.target_latency_ms:
            self.logger.warning(
                f"Inference latency {latency_ms:.2f}ms exceeds target "
                f"{self.config.target_latency_ms}ms"
            )

        return InferenceResult(
            outputs=output_dict,
            latency_ms=latency_ms,
            model_name=model_name,
            batch_size=batch_size
        )

    async def infer_async(
        self,
        model_name: str,
        inputs: Dict[str, np.ndarray],
        output_names: List[str] = None
    ) -> InferenceResult:
        """비동기 추론"""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            lambda: self.infer(model_name, inputs, output_names)
        )

    def infer_batch(
        self,
        model_name: str,
        batch_inputs: List[Dict[str, np.ndarray]]
    ) -> List[InferenceResult]:
        """배치 추론"""
        results = []

        # 배치 크기 제한
        max_batch = self.config.max_batch_size

        for i in range(0, len(batch_inputs), max_batch):
            batch = batch_inputs[i:i+max_batch]

            # 배치 결합
            combined = {}
            for key in batch[0].keys():
                combined[key] = np.concatenate([b[key] for b in batch])

            result = self.infer(model_name, combined)
            results.append(result)

        return results

    def _validate_inputs(
        self,
        inputs: Dict[str, np.ndarray],
        metadata: ModelMetadata
    ):
        """입력 검증"""
        for name in metadata.input_names:
            if name not in inputs:
                raise ValueError(f"Missing input: {name}")

            expected_shape = metadata.input_shapes[name]
            actual_shape = list(inputs[name].shape)

            # 동적 차원 무시 (batch dimension)
            for i, (exp, act) in enumerate(zip(expected_shape, actual_shape)):
                if exp != -1 and exp != "batch" and exp != act:
                    raise ValueError(
                        f"Shape mismatch for {name}: "
                        f"expected {expected_shape}, got {actual_shape}"
                    )

    def get_stats(self) -> Dict:
        """통계 조회"""
        avg_latency = (
            self._total_latency / self._inference_count
            if self._inference_count > 0 else 0
        )

        return {
            "inference_count": self._inference_count,
            "total_latency_ms": self._total_latency,
            "average_latency_ms": avg_latency,
            "loaded_models": list(self._sessions.keys()),
            "providers": ort.get_available_providers()
        }


# =============================================================================
# Model Manager
# =============================================================================

class EdgeModelManager:
    """엣지 모델 관리자"""

    def __init__(self, config: EdgeInferenceConfig = None):
        self.config = config or EdgeInferenceConfig()
        self.engine = ONNXRuntimeEngine(config)
        self.logger = logging.getLogger(__name__)

        # 모델 레지스트리
        self._registry: Dict[str, Dict] = {}

    def register_model(
        self,
        model_name: str,
        model_path: str,
        metadata: Dict = None
    ):
        """모델 등록"""
        self._registry[model_name] = {
            "path": model_path,
            "metadata": metadata or {},
            "registered_at": datetime.now()
        }
        self.logger.info(f"Registered model: {model_name}")

    def load_all_models(self):
        """모든 등록 모델 로드"""
        for model_name, info in self._registry.items():
            try:
                self.engine.load_model(info["path"], model_name)
            except Exception as e:
                self.logger.error(f"Failed to load {model_name}: {e}")

    def auto_discover_models(self, model_dir: str = None):
        """모델 자동 발견"""
        model_dir = model_dir or self.config.model_dir

        for path in Path(model_dir).glob("**/*.onnx"):
            model_name = path.stem
            self.register_model(model_name, str(path))
            self.logger.info(f"Discovered model: {model_name}")

    def update_model(
        self,
        model_name: str,
        new_model_path: str
    ):
        """모델 업데이트 (무중단)"""
        # 새 모델 로드
        temp_name = f"{model_name}_new"
        self.engine.load_model(new_model_path, temp_name)

        # 기존 모델 언로드
        if model_name in self.engine._sessions:
            self.engine.unload_model(model_name)

        # 이름 변경
        self.engine._sessions[model_name] = self.engine._sessions.pop(temp_name)
        self.engine._metadata[model_name] = self.engine._metadata.pop(temp_name)
        self.engine._metadata[model_name].name = model_name

        self.logger.info(f"Updated model: {model_name}")


# =============================================================================
# Specialized Inference Engines
# =============================================================================

class MoisturePredictionEngine:
    """수분함량 예측 전용 엔진"""

    def __init__(self, engine: ONNXRuntimeEngine):
        self.engine = engine
        self.model_name = "moisture_predictor"
        self.logger = logging.getLogger(__name__)

    def predict(
        self,
        temperature: float,
        humidity: float,
        moisture_in: float,
        airflow: float,
        energy: float,
        sequence_length: int = 24
    ) -> Dict:
        """수분함량 예측"""
        # 입력 구성
        inputs = {
            "input": np.array([[
                temperature, humidity, moisture_in, airflow, energy
            ]], dtype=np.float32)
        }

        result = self.engine.infer(self.model_name, inputs)

        return {
            "predicted_moisture": float(result.outputs["output"][0]),
            "confidence": float(result.outputs.get("confidence", [0.95])[0]),
            "latency_ms": result.latency_ms
        }

    async def predict_async(self, **kwargs) -> Dict:
        """비동기 예측"""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: self.predict(**kwargs))


class ControllerEngine:
    """RL 컨트롤러 전용 엔진"""

    def __init__(self, engine: ONNXRuntimeEngine):
        self.engine = engine
        self.model_name = "rl_controller"
        self.logger = logging.getLogger(__name__)

    def get_action(
        self,
        state: np.ndarray
    ) -> Dict:
        """최적 제어 액션 획득"""
        if state.ndim == 1:
            state = state.reshape(1, -1)

        inputs = {"observation": state.astype(np.float32)}

        result = self.engine.infer(self.model_name, inputs)

        action = result.outputs["action"][0]

        return {
            "temperature_setpoint": float(action[0]),
            "airflow_setpoint": float(action[1]),
            "latency_ms": result.latency_ms
        }


class AnomalyDetectionEngine:
    """이상탐지 전용 엔진"""

    def __init__(self, engine: ONNXRuntimeEngine):
        self.engine = engine
        self.model_name = "anomaly_detector"
        self.threshold = 0.1
        self.logger = logging.getLogger(__name__)

    def detect(
        self,
        sensor_data: np.ndarray
    ) -> Dict:
        """이상탐지"""
        if sensor_data.ndim == 1:
            sensor_data = sensor_data.reshape(1, -1)

        inputs = {"input": sensor_data.astype(np.float32)}

        result = self.engine.infer(self.model_name, inputs)

        reconstruction = result.outputs["reconstruction"][0]
        mse = np.mean((sensor_data[0] - reconstruction) ** 2)
        is_anomaly = mse > self.threshold

        return {
            "is_anomaly": bool(is_anomaly),
            "anomaly_score": float(mse),
            "threshold": self.threshold,
            "latency_ms": result.latency_ms
        }


# =============================================================================
# Edge Inference Server
# =============================================================================

class EdgeInferenceServer:
    """엣지 추론 서버"""

    def __init__(self, config: EdgeInferenceConfig = None):
        self.config = config or EdgeInferenceConfig()
        self.model_manager = EdgeModelManager(config)
        self.logger = logging.getLogger(__name__)

        # 전문 엔진
        self.moisture_engine: Optional[MoisturePredictionEngine] = None
        self.controller_engine: Optional[ControllerEngine] = None
        self.anomaly_engine: Optional[AnomalyDetectionEngine] = None

    async def start(self):
        """서버 시작"""
        self.logger.info("Starting Edge Inference Server...")

        # 모델 자동 발견 및 로드
        self.model_manager.auto_discover_models()
        self.model_manager.load_all_models()

        # 전문 엔진 초기화
        engine = self.model_manager.engine

        if "moisture_predictor" in engine._sessions:
            self.moisture_engine = MoisturePredictionEngine(engine)

        if "rl_controller" in engine._sessions:
            self.controller_engine = ControllerEngine(engine)

        if "anomaly_detector" in engine._sessions:
            self.anomaly_engine = AnomalyDetectionEngine(engine)

        self.logger.info("Edge Inference Server started")

    async def stop(self):
        """서버 중지"""
        self.logger.info("Stopping Edge Inference Server...")

    def get_health(self) -> Dict:
        """헬스 체크"""
        stats = self.model_manager.engine.get_stats()

        return {
            "status": "healthy",
            "models_loaded": len(stats["loaded_models"]),
            "inference_count": stats["inference_count"],
            "average_latency_ms": stats["average_latency_ms"],
            "providers": stats["providers"]
        }


# =============================================================================
# FastAPI Integration
# =============================================================================

def create_edge_api():
    """FastAPI 앱 생성"""
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel

    app = FastAPI(title="SludgeAI Edge Inference API")
    server = EdgeInferenceServer()

    class PredictionRequest(BaseModel):
        temperature: float
        humidity: float
        moisture_in: float
        airflow: float
        energy: float

    class ControlRequest(BaseModel):
        state: List[float]

    @app.on_event("startup")
    async def startup():
        await server.start()

    @app.on_event("shutdown")
    async def shutdown():
        await server.stop()

    @app.get("/health")
    async def health():
        return server.get_health()

    @app.post("/predict/moisture")
    async def predict_moisture(request: PredictionRequest):
        if not server.moisture_engine:
            raise HTTPException(503, "Moisture model not loaded")

        return await server.moisture_engine.predict_async(
            temperature=request.temperature,
            humidity=request.humidity,
            moisture_in=request.moisture_in,
            airflow=request.airflow,
            energy=request.energy
        )

    @app.post("/control/action")
    async def get_control_action(request: ControlRequest):
        if not server.controller_engine:
            raise HTTPException(503, "Controller model not loaded")

        return server.controller_engine.get_action(
            np.array(request.state)
        )

    @app.get("/stats")
    async def get_stats():
        return server.model_manager.engine.get_stats()

    return app


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    import uvicorn

    app = create_edge_api()
    uvicorn.run(app, host="0.0.0.0", port=8080)
