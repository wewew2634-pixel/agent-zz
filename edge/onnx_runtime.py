"""
Edge AI ONNX Runtime 추론 엔진

ONNX Runtime을 활용한 10ms 이내 실시간 추론
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass
import time
import numpy as np
from loguru import logger

try:
    import onnxruntime as ort
    import onnx
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False
    logger.warning("ONNX Runtime not available. Install with: pip install onnxruntime")


@dataclass
class InferenceConfig:
    """추론 설정"""
    model_path: str
    providers: List[str] = None
    intra_threads: int = 4
    inter_threads: int = 2
    enable_profiling: bool = False
    memory_limit_mb: int = 512

    def __post_init__(self):
        if self.providers is None:
            self.providers = ['CUDAExecutionProvider', 'CPUExecutionProvider']


class ONNXInferenceEngine:
    """
    ONNX 추론 엔진

    - 10ms 이내 실시간 추론
    - GPU/CPU 자동 선택
    - 배치 추론 지원
    - 성능 프로파일링
    """

    def __init__(self, config: InferenceConfig):
        if not ONNX_AVAILABLE:
            raise RuntimeError("ONNX Runtime is not installed")

        self.config = config
        self.session: Optional[ort.InferenceSession] = None
        self.input_names: List[str] = []
        self.output_names: List[str] = []
        self.input_shapes: Dict[str, Tuple] = {}

        self._initialize()

    def _initialize(self):
        """세션 초기화"""
        # 세션 옵션 설정
        sess_options = ort.SessionOptions()
        sess_options.intra_op_num_threads = self.config.intra_threads
        sess_options.inter_op_num_threads = self.config.inter_threads
        sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        if self.config.enable_profiling:
            sess_options.enable_profiling = True

        # 메모리 설정
        sess_options.enable_mem_pattern = True
        sess_options.enable_cpu_mem_arena = True

        # 가용 프로바이더 확인
        available_providers = ort.get_available_providers()
        providers = [p for p in self.config.providers if p in available_providers]

        if not providers:
            providers = ['CPUExecutionProvider']

        logger.info(f"Using execution providers: {providers}")

        # 세션 생성
        self.session = ort.InferenceSession(
            self.config.model_path,
            sess_options,
            providers=providers,
        )

        # 입출력 정보
        self.input_names = [inp.name for inp in self.session.get_inputs()]
        self.output_names = [out.name for out in self.session.get_outputs()]

        for inp in self.session.get_inputs():
            self.input_shapes[inp.name] = inp.shape

        logger.info(
            f"ONNX model loaded: inputs={self.input_names}, "
            f"outputs={self.output_names}"
        )

    def infer(
        self,
        inputs: Dict[str, np.ndarray],
        return_timing: bool = False
    ) -> Dict[str, np.ndarray] | Tuple[Dict[str, np.ndarray], float]:
        """
        추론 실행

        Args:
            inputs: 입력 딕셔너리 {name: array}
            return_timing: 추론 시간 반환 여부

        Returns:
            outputs: 출력 딕셔너리
            inference_time_ms: (optional) 추론 시간 (ms)
        """
        start_time = time.perf_counter()

        # 추론 실행
        outputs = self.session.run(self.output_names, inputs)

        inference_time = (time.perf_counter() - start_time) * 1000  # ms

        result = {name: out for name, out in zip(self.output_names, outputs)}

        if return_timing:
            return result, inference_time
        return result

    def batch_infer(
        self,
        batch_inputs: List[Dict[str, np.ndarray]],
        max_batch_size: int = 32
    ) -> List[Dict[str, np.ndarray]]:
        """배치 추론"""
        results = []

        for i in range(0, len(batch_inputs), max_batch_size):
            batch = batch_inputs[i:i + max_batch_size]

            # 배치로 합치기
            batched = {}
            for key in batch[0].keys():
                batched[key] = np.concatenate([b[key] for b in batch], axis=0)

            # 추론
            outputs = self.infer(batched)

            # 분리
            batch_size = len(batch)
            for j in range(batch_size):
                result = {}
                for name, arr in outputs.items():
                    result[name] = arr[j:j+1]
                results.append(result)

        return results

    def get_model_info(self) -> Dict[str, Any]:
        """모델 정보"""
        return {
            "inputs": {
                name: {
                    "shape": self.input_shapes[name],
                    "dtype": str(self.session.get_inputs()[i].type),
                }
                for i, name in enumerate(self.input_names)
            },
            "outputs": {
                name: str(self.session.get_outputs()[i].type)
                for i, name in enumerate(self.output_names)
            },
            "providers": self.session.get_providers(),
        }

    def benchmark(self, warmup: int = 10, iterations: int = 100) -> Dict[str, float]:
        """성능 벤치마크"""
        # 더미 입력 생성
        dummy_inputs = {}
        for name in self.input_names:
            shape = self.input_shapes[name]
            # 동적 차원 처리
            concrete_shape = [s if isinstance(s, int) and s > 0 else 1 for s in shape]
            dummy_inputs[name] = np.random.randn(*concrete_shape).astype(np.float32)

        # 워밍업
        for _ in range(warmup):
            self.infer(dummy_inputs)

        # 벤치마크
        times = []
        for _ in range(iterations):
            _, inference_time = self.infer(dummy_inputs, return_timing=True)
            times.append(inference_time)

        return {
            "mean_ms": np.mean(times),
            "std_ms": np.std(times),
            "min_ms": np.min(times),
            "max_ms": np.max(times),
            "p50_ms": np.percentile(times, 50),
            "p95_ms": np.percentile(times, 95),
            "p99_ms": np.percentile(times, 99),
            "iterations": iterations,
        }


class EdgeController:
    """
    Edge 제어기

    실시간 제어 루프 관리
    """

    def __init__(
        self,
        predictor_engine: ONNXInferenceEngine,
        controller_engine: ONNXInferenceEngine,
        anomaly_engine: Optional[ONNXInferenceEngine] = None,
    ):
        self.predictor = predictor_engine
        self.controller = controller_engine
        self.anomaly = anomaly_engine

        # 상태
        self.control_history: List[Dict] = []
        self.is_running = False
        self._latency_target_ms = 10.0

    def step(
        self,
        sensor_data: np.ndarray,
        return_full: bool = False
    ) -> Dict[str, Any]:
        """
        제어 스텝 실행

        Args:
            sensor_data: (seq_len, features) 센서 데이터
            return_full: 전체 결과 반환 여부

        Returns:
            control_output: 제어 출력
        """
        start_time = time.perf_counter()

        # 1. 수분함량 예측
        pred_input = {"sensor_data": sensor_data[np.newaxis, ...].astype(np.float32)}
        pred_output = self.predictor.infer(pred_input)
        predicted_moisture = pred_output[list(pred_output.keys())[0]]

        # 2. 최적 제어값 계산
        # 상태 벡터 구성 (간소화)
        state = np.concatenate([
            sensor_data[-1, :12],  # 최신 센서값
            np.array([200, 250, 1500, 500])  # 현재 제어값 (예시)
        ]).reshape(1, -1).astype(np.float32)

        ctrl_input = {"state": state}
        ctrl_output = self.controller.infer(ctrl_input)
        action = ctrl_output[list(ctrl_output.keys())[0]]

        # 3. 이상 탐지 (선택적)
        is_anomaly = False
        anomaly_score = 0.0
        if self.anomaly is not None:
            anomaly_input = {"sensor_data": sensor_data[-1:, :].astype(np.float32)}
            anomaly_output = self.anomaly.infer(anomaly_input)
            anomaly_score = float(anomaly_output[list(anomaly_output.keys())[0]][0, 0])
            is_anomaly = anomaly_score > 0.5

        total_time = (time.perf_counter() - start_time) * 1000

        # 결과 구성
        result = {
            "action": self._denormalize_action(action[0]),
            "predicted_moisture": float(predicted_moisture[0, 0]),
            "is_anomaly": is_anomaly,
            "latency_ms": total_time,
            "within_target": total_time < self._latency_target_ms,
        }

        # 이력 저장
        self.control_history.append({
            "timestamp": time.time(),
            **result,
        })

        # 최근 1000개만 유지
        if len(self.control_history) > 1000:
            self.control_history = self.control_history[-500:]

        if return_full:
            result["raw_action"] = action[0].tolist()
            result["anomaly_score"] = anomaly_score

        return result

    def _denormalize_action(self, action: np.ndarray) -> Dict[str, float]:
        """행동 역정규화"""
        bounds = {
            'dryer_temp': (100.0, 300.0),
            'hot_air_temp': (150.0, 400.0),
            'air_flow': (500.0, 3000.0),
            'feed_rate': (100.0, 1000.0),
        }

        denorm = {}
        for i, (name, (low, high)) in enumerate(bounds.items()):
            if i < len(action):
                # tanh 출력 [-1, 1] → 실제 범위
                normalized = (action[i] + 1) / 2
                denorm[name] = low + normalized * (high - low)
            else:
                denorm[name] = (low + high) / 2

        return denorm

    def get_statistics(self) -> Dict[str, Any]:
        """통계 조회"""
        if not self.control_history:
            return {"message": "No data yet"}

        latencies = [h["latency_ms"] for h in self.control_history]
        within_target = sum(1 for h in self.control_history if h["within_target"])

        return {
            "total_steps": len(self.control_history),
            "avg_latency_ms": np.mean(latencies),
            "max_latency_ms": np.max(latencies),
            "target_achievement_rate": within_target / len(self.control_history) * 100,
            "latency_target_ms": self._latency_target_ms,
        }


def export_to_onnx(
    model: Any,
    input_shape: Tuple[int, ...],
    output_path: str,
    input_names: List[str] = None,
    output_names: List[str] = None,
    dynamic_axes: Dict[str, Dict[int, str]] = None,
):
    """
    PyTorch 모델을 ONNX로 내보내기

    Args:
        model: PyTorch 모델
        input_shape: 입력 shape
        output_path: 저장 경로
        input_names: 입력 이름
        output_names: 출력 이름
        dynamic_axes: 동적 축
    """
    import torch

    model.eval()

    dummy_input = torch.randn(*input_shape)

    if input_names is None:
        input_names = ["input"]
    if output_names is None:
        output_names = ["output"]
    if dynamic_axes is None:
        dynamic_axes = {input_names[0]: {0: "batch_size"}}

    torch.onnx.export(
        model,
        dummy_input,
        output_path,
        export_params=True,
        opset_version=17,
        do_constant_folding=True,
        input_names=input_names,
        output_names=output_names,
        dynamic_axes=dynamic_axes,
    )

    logger.info(f"Model exported to {output_path}")

    # 검증
    if ONNX_AVAILABLE:
        onnx_model = onnx.load(output_path)
        onnx.checker.check_model(onnx_model)
        logger.info("ONNX model validation passed")


if __name__ == "__main__":
    # 테스트
    if ONNX_AVAILABLE:
        print("ONNX Runtime available")
        print(f"Providers: {ort.get_available_providers()}")
    else:
        print("ONNX Runtime not installed")
