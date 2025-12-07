"""
ONNX 모델 최적화기

PyTorch 모델을 ONNX로 변환하고 최적화하여 Edge 디바이스에서 실행합니다.

주요 기능:
1. PyTorch → ONNX 변환
2. 동적/정적 양자화 (INT8)
3. 그래프 최적화 (연산 융합, 상수 접기)
4. ONNX Runtime 추론
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import torch
import torch.nn as nn

logger = logging.getLogger(__name__)


# ============================================================
# ONNX 변환기
# ============================================================

class ONNXConverter:
    """
    PyTorch 모델을 ONNX로 변환

    사용법:
        converter = ONNXConverter()
        converter.convert(
            model=lstm_model,
            dummy_input=torch.randn(1, 24, 8),
            output_path="models/lstm.onnx"
        )
    """

    def __init__(
        self,
        opset_version: int = 17,
        dynamic_axes: Optional[Dict[str, Dict[int, str]]] = None
    ):
        self.opset_version = opset_version
        self.dynamic_axes = dynamic_axes or {
            "input": {0: "batch_size"},
            "output": {0: "batch_size"},
        }

    def convert(
        self,
        model: nn.Module,
        dummy_input: Union[torch.Tensor, Tuple[torch.Tensor, ...]],
        output_path: str,
        input_names: Optional[List[str]] = None,
        output_names: Optional[List[str]] = None,
        dynamic_axes: Optional[Dict] = None,
    ) -> str:
        """
        PyTorch 모델을 ONNX로 변환

        Args:
            model: PyTorch 모델
            dummy_input: 더미 입력 텐서
            output_path: 출력 경로
            input_names: 입력 이름
            output_names: 출력 이름
            dynamic_axes: 동적 축 설정

        Returns:
            ONNX 파일 경로
        """
        model.eval()

        input_names = input_names or ["input"]
        output_names = output_names or ["output"]
        dynamic_axes = dynamic_axes or self.dynamic_axes

        # 출력 디렉토리 생성
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        # ONNX 변환
        torch.onnx.export(
            model,
            dummy_input,
            output_path,
            opset_version=self.opset_version,
            input_names=input_names,
            output_names=output_names,
            dynamic_axes=dynamic_axes,
            do_constant_folding=True,
            export_params=True,
        )

        logger.info(f"Model exported to {output_path}")
        return output_path

    def verify(
        self,
        model: nn.Module,
        onnx_path: str,
        dummy_input: torch.Tensor,
        rtol: float = 1e-3,
        atol: float = 1e-5,
    ) -> bool:
        """
        ONNX 모델 검증

        PyTorch 모델과 ONNX 모델의 출력을 비교
        """
        try:
            import onnxruntime as ort
        except ImportError:
            logger.warning("onnxruntime not installed, skipping verification")
            return True

        model.eval()

        # PyTorch 추론
        with torch.no_grad():
            pt_output = model(dummy_input)
            if isinstance(pt_output, tuple):
                pt_output = pt_output[0]
            pt_output = pt_output.numpy()

        # ONNX 추론
        session = ort.InferenceSession(
            onnx_path,
            providers=["CPUExecutionProvider"]
        )
        input_name = session.get_inputs()[0].name
        onnx_output = session.run(
            None,
            {input_name: dummy_input.numpy()}
        )[0]

        # 비교
        is_close = np.allclose(pt_output, onnx_output, rtol=rtol, atol=atol)

        if is_close:
            logger.info("ONNX model verification passed")
        else:
            max_diff = np.max(np.abs(pt_output - onnx_output))
            logger.warning(f"ONNX model verification failed. Max diff: {max_diff}")

        return is_close


# ============================================================
# ONNX 최적화기
# ============================================================

class ONNXOptimizer:
    """
    ONNX 모델 그래프 최적화

    최적화 기법:
    1. 상수 접기 (Constant Folding)
    2. 연산 융합 (Operator Fusion)
    3. 중복 노드 제거
    4. 불필요한 노드 제거
    """

    def __init__(self):
        try:
            import onnx
            from onnxruntime.transformers import optimizer
            self.onnx = onnx
            self.optimizer = optimizer
        except ImportError:
            logger.warning("onnx or onnxruntime not installed")
            self.onnx = None
            self.optimizer = None

    def optimize(
        self,
        input_path: str,
        output_path: str,
        optimization_level: str = "all",
    ) -> str:
        """
        ONNX 모델 최적화

        Args:
            input_path: 입력 ONNX 경로
            output_path: 출력 ONNX 경로
            optimization_level: 최적화 수준 (basic, extended, all)

        Returns:
            최적화된 ONNX 파일 경로
        """
        if self.onnx is None:
            logger.warning("onnx not installed, skipping optimization")
            return input_path

        from onnxruntime.transformers.optimizer import optimize_model

        # 모델 로드 및 최적화
        optimized = optimize_model(
            input_path,
            model_type="bert",  # 일반 최적화
            optimization_options=None,
        )

        # 저장
        optimized.save_model_to_file(output_path)

        # 크기 비교
        original_size = os.path.getsize(input_path) / (1024 * 1024)
        optimized_size = os.path.getsize(output_path) / (1024 * 1024)

        logger.info(
            f"Model optimized: {original_size:.2f}MB -> {optimized_size:.2f}MB "
            f"({(1 - optimized_size/original_size) * 100:.1f}% reduction)"
        )

        return output_path

    def simplify(self, input_path: str, output_path: str) -> str:
        """
        ONNX Simplifier를 사용한 모델 단순화
        """
        try:
            import onnxsim
            import onnx

            model = onnx.load(input_path)
            simplified, check = onnxsim.simplify(model)

            if check:
                onnx.save(simplified, output_path)
                logger.info(f"Model simplified and saved to {output_path}")
            else:
                logger.warning("Simplification check failed, using original")
                output_path = input_path

        except ImportError:
            logger.warning("onnxsim not installed, skipping simplification")
            output_path = input_path

        return output_path


# ============================================================
# 양자화기
# ============================================================

class ONNXQuantizer:
    """
    ONNX 모델 양자화

    지원 모드:
    1. 동적 양자화: 런타임에 가중치 양자화
    2. 정적 양자화: 캘리브레이션 데이터로 사전 양자화
    """

    def __init__(self):
        try:
            from onnxruntime.quantization import (
                quantize_dynamic,
                quantize_static,
                QuantType,
                CalibrationDataReader,
            )
            self.quantize_dynamic = quantize_dynamic
            self.quantize_static = quantize_static
            self.QuantType = QuantType
        except ImportError:
            logger.warning("onnxruntime.quantization not installed")
            self.quantize_dynamic = None

    def dynamic_quantize(
        self,
        input_path: str,
        output_path: str,
        weight_type: str = "int8",
    ) -> str:
        """
        동적 양자화

        Args:
            input_path: 입력 ONNX 경로
            output_path: 출력 ONNX 경로
            weight_type: 가중치 타입 (int8, uint8)

        Returns:
            양자화된 ONNX 파일 경로
        """
        if self.quantize_dynamic is None:
            logger.warning("quantization not available")
            return input_path

        quant_type = (
            self.QuantType.QInt8 if weight_type == "int8"
            else self.QuantType.QUInt8
        )

        self.quantize_dynamic(
            input_path,
            output_path,
            weight_type=quant_type,
        )

        # 크기 비교
        original_size = os.path.getsize(input_path) / (1024 * 1024)
        quantized_size = os.path.getsize(output_path) / (1024 * 1024)

        logger.info(
            f"Dynamic quantization: {original_size:.2f}MB -> {quantized_size:.2f}MB "
            f"({(1 - quantized_size/original_size) * 100:.1f}% reduction)"
        )

        return output_path

    def static_quantize(
        self,
        input_path: str,
        output_path: str,
        calibration_data: np.ndarray,
    ) -> str:
        """
        정적 양자화 (캘리브레이션 필요)
        """
        if self.quantize_static is None:
            return self.dynamic_quantize(input_path, output_path)

        # 캘리브레이션 데이터 리더
        class CalibrationReader:
            def __init__(self, data: np.ndarray):
                self.data = data
                self.index = 0

            def get_next(self) -> Dict[str, np.ndarray]:
                if self.index >= len(self.data):
                    return None
                batch = self.data[self.index:self.index + 1]
                self.index += 1
                return {"input": batch}

        reader = CalibrationReader(calibration_data)

        self.quantize_static(
            input_path,
            output_path,
            reader,
        )

        logger.info(f"Static quantization completed: {output_path}")
        return output_path


# ============================================================
# ONNX Runtime 추론 엔진
# ============================================================

class ONNXInferenceEngine:
    """
    ONNX Runtime 기반 추론 엔진

    특징:
    1. CPU/GPU/NPU 지원
    2. 배치 추론
    3. 스트리밍 추론
    4. 성능 프로파일링
    """

    def __init__(
        self,
        model_path: str,
        providers: Optional[List[str]] = None,
        session_options: Optional[Dict] = None,
    ):
        import onnxruntime as ort

        self.model_path = model_path

        # 프로바이더 설정
        if providers is None:
            providers = self._get_available_providers()

        # 세션 옵션
        sess_options = ort.SessionOptions()
        sess_options.graph_optimization_level = (
            ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        )

        if session_options:
            if session_options.get("intra_op_threads"):
                sess_options.intra_op_num_threads = session_options["intra_op_threads"]
            if session_options.get("inter_op_threads"):
                sess_options.inter_op_num_threads = session_options["inter_op_threads"]

        # 세션 생성
        self.session = ort.InferenceSession(
            model_path,
            sess_options=sess_options,
            providers=providers,
        )

        # 입출력 정보
        self.input_info = self.session.get_inputs()
        self.output_info = self.session.get_outputs()

        logger.info(
            f"Loaded ONNX model: {model_path}, "
            f"Provider: {self.session.get_providers()}"
        )

    def _get_available_providers(self) -> List[str]:
        """사용 가능한 프로바이더 확인"""
        import onnxruntime as ort

        available = ort.get_available_providers()

        # 우선순위: CUDA > TensorRT > DirectML > CPU
        priority = [
            "TensorrtExecutionProvider",
            "CUDAExecutionProvider",
            "DmlExecutionProvider",
            "CPUExecutionProvider",
        ]

        return [p for p in priority if p in available]

    def predict(
        self,
        inputs: Union[np.ndarray, Dict[str, np.ndarray]],
    ) -> np.ndarray:
        """
        단일 추론

        Args:
            inputs: 입력 데이터

        Returns:
            출력 배열
        """
        if isinstance(inputs, np.ndarray):
            input_name = self.input_info[0].name
            inputs = {input_name: inputs.astype(np.float32)}

        outputs = self.session.run(None, inputs)
        return outputs[0]

    def predict_batch(
        self,
        inputs: np.ndarray,
        batch_size: int = 32,
    ) -> np.ndarray:
        """
        배치 추론

        Args:
            inputs: 입력 데이터 (N, ...)
            batch_size: 배치 크기

        Returns:
            출력 배열
        """
        results = []
        n_samples = len(inputs)

        for i in range(0, n_samples, batch_size):
            batch = inputs[i:i + batch_size]
            output = self.predict(batch)
            results.append(output)

        return np.concatenate(results, axis=0)

    async def predict_async(
        self,
        inputs: np.ndarray,
    ) -> np.ndarray:
        """비동기 추론"""
        import asyncio

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, self.predict, inputs)
        return result

    def benchmark(
        self,
        input_shape: Tuple[int, ...],
        n_runs: int = 100,
        warmup_runs: int = 10,
    ) -> Dict[str, float]:
        """
        성능 벤치마크

        Args:
            input_shape: 입력 형태
            n_runs: 테스트 횟수
            warmup_runs: 워밍업 횟수

        Returns:
            벤치마크 결과
        """
        import time

        dummy_input = np.random.randn(*input_shape).astype(np.float32)

        # 워밍업
        for _ in range(warmup_runs):
            self.predict(dummy_input)

        # 벤치마크
        latencies = []
        for _ in range(n_runs):
            start = time.perf_counter()
            self.predict(dummy_input)
            latencies.append((time.perf_counter() - start) * 1000)

        return {
            "mean_latency_ms": np.mean(latencies),
            "std_latency_ms": np.std(latencies),
            "min_latency_ms": np.min(latencies),
            "max_latency_ms": np.max(latencies),
            "p50_latency_ms": np.percentile(latencies, 50),
            "p95_latency_ms": np.percentile(latencies, 95),
            "p99_latency_ms": np.percentile(latencies, 99),
            "throughput_fps": 1000 / np.mean(latencies),
        }

    def get_model_info(self) -> Dict[str, Any]:
        """모델 정보 조회"""
        return {
            "model_path": self.model_path,
            "providers": self.session.get_providers(),
            "inputs": [
                {
                    "name": inp.name,
                    "shape": inp.shape,
                    "type": inp.type,
                }
                for inp in self.input_info
            ],
            "outputs": [
                {
                    "name": out.name,
                    "shape": out.shape,
                    "type": out.type,
                }
                for out in self.output_info
            ],
        }


# ============================================================
# Edge 배포 파이프라인
# ============================================================

class EdgeDeploymentPipeline:
    """
    Edge 디바이스 배포 파이프라인

    1. 모델 변환
    2. 최적화
    3. 양자화
    4. 검증
    5. 패키징
    """

    def __init__(self, output_dir: str = "models/edge"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.converter = ONNXConverter()
        self.optimizer = ONNXOptimizer()
        self.quantizer = ONNXQuantizer()

    def deploy(
        self,
        model: nn.Module,
        model_name: str,
        dummy_input: torch.Tensor,
        quantize: bool = True,
        optimize: bool = True,
        verify: bool = True,
    ) -> Dict[str, str]:
        """
        전체 배포 파이프라인

        Args:
            model: PyTorch 모델
            model_name: 모델 이름
            dummy_input: 더미 입력
            quantize: 양자화 여부
            optimize: 최적화 여부
            verify: 검증 여부

        Returns:
            생성된 파일 경로들
        """
        results = {}

        # 1. ONNX 변환
        onnx_path = str(self.output_dir / f"{model_name}.onnx")
        self.converter.convert(model, dummy_input, onnx_path)
        results["original"] = onnx_path

        # 2. 검증
        if verify:
            self.converter.verify(model, onnx_path, dummy_input)

        # 3. 최적화
        if optimize:
            opt_path = str(self.output_dir / f"{model_name}_optimized.onnx")
            self.optimizer.simplify(onnx_path, opt_path)
            results["optimized"] = opt_path
            current_path = opt_path
        else:
            current_path = onnx_path

        # 4. 양자화
        if quantize:
            quant_path = str(self.output_dir / f"{model_name}_int8.onnx")
            self.quantizer.dynamic_quantize(current_path, quant_path)
            results["quantized"] = quant_path

        logger.info(f"Edge deployment completed: {results}")
        return results


# ============================================================
# CLI
# ============================================================

def main():
    """CLI 진입점"""
    import argparse

    parser = argparse.ArgumentParser(description="ONNX Model Optimizer")
    parser.add_argument("--input", required=True, help="Input model path")
    parser.add_argument("--output", required=True, help="Output path")
    parser.add_argument("--optimize", action="store_true", help="Optimize model")
    parser.add_argument("--quantize", action="store_true", help="Quantize model")
    parser.add_argument("--benchmark", action="store_true", help="Run benchmark")

    args = parser.parse_args()

    if args.optimize:
        optimizer = ONNXOptimizer()
        optimizer.optimize(args.input, args.output)

    if args.quantize:
        quantizer = ONNXQuantizer()
        quantizer.dynamic_quantize(args.input, args.output)

    if args.benchmark:
        engine = ONNXInferenceEngine(args.input)
        results = engine.benchmark((1, 24, 8))
        print(f"Benchmark results: {results}")


if __name__ == "__main__":
    main()
