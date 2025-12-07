"""
ONNX 모델 내보내기

PyTorch 모델을 ONNX 포맷으로 변환
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import torch
import torch.nn as nn
from loguru import logger

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ai.models import (
    MoisturePredictorLSTM,
    LSTMConfig,
    PPOController,
    RLConfig,
    SludgeVAE,
    VAEConfig,
)

try:
    import onnx
    import onnxruntime as ort
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False
    logger.warning("ONNX not installed. Run: pip install onnx onnxruntime")


class ONNXExporter:
    """ONNX 모델 내보내기"""

    def __init__(self, output_dir: str = "data/models"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export_lstm(
        self,
        model: Optional[MoisturePredictorLSTM] = None,
        checkpoint_path: Optional[str] = None,
        output_name: str = "lstm_predictor.onnx",
        batch_size: int = 1,
        seq_length: int = 24,
        input_features: int = 12,
    ) -> str:
        """
        LSTM 예측 모델 내보내기

        Args:
            model: PyTorch 모델 (없으면 새로 생성)
            checkpoint_path: 체크포인트 경로
            output_name: 출력 파일명
            batch_size: 배치 크기
            seq_length: 시퀀스 길이
            input_features: 입력 특성 수

        Returns:
            output_path: ONNX 파일 경로
        """
        if not ONNX_AVAILABLE:
            raise RuntimeError("ONNX not available")

        # 모델 로드
        if model is None:
            config = LSTMConfig(input_size=input_features, seq_length=seq_length)
            model = MoisturePredictorLSTM(config)

        if checkpoint_path:
            state_dict = torch.load(checkpoint_path, map_location='cpu')
            if 'model_state_dict' in state_dict:
                model.load_state_dict(state_dict['model_state_dict'])
            else:
                model.load_state_dict(state_dict)
            logger.info(f"Loaded checkpoint from {checkpoint_path}")

        model.eval()

        # 더미 입력
        dummy_input = torch.randn(batch_size, seq_length, input_features)

        # 내보내기
        output_path = self.output_dir / output_name

        torch.onnx.export(
            model,
            dummy_input,
            str(output_path),
            export_params=True,
            opset_version=17,
            do_constant_folding=True,
            input_names=['sensor_data'],
            output_names=['moisture'],
            dynamic_axes={
                'sensor_data': {0: 'batch_size'},
                'moisture': {0: 'batch_size'},
            },
        )

        logger.info(f"LSTM model exported to {output_path}")

        # 검증
        self._validate_onnx(str(output_path), dummy_input, model(dummy_input))

        return str(output_path)

    def export_controller(
        self,
        controller: Optional[PPOController] = None,
        checkpoint_path: Optional[str] = None,
        output_name: str = "rl_controller.onnx",
        state_dim: int = 16,
    ) -> str:
        """
        RL 컨트롤러 Actor 네트워크 내보내기

        Args:
            controller: PPO 컨트롤러
            checkpoint_path: 체크포인트 경로
            output_name: 출력 파일명
            state_dim: 상태 차원

        Returns:
            output_path: ONNX 파일 경로
        """
        if not ONNX_AVAILABLE:
            raise RuntimeError("ONNX not available")

        # 모델 로드
        if controller is None:
            config = RLConfig(state_dim=state_dim)
            controller = PPOController(config)

        if checkpoint_path:
            controller.load(checkpoint_path)
            logger.info(f"Loaded checkpoint from {checkpoint_path}")

        # Actor만 내보내기 (추론용)
        actor = controller.actor
        actor.eval()

        # Actor를 래핑하여 mean만 출력
        class ActorWrapper(nn.Module):
            def __init__(self, actor):
                super().__init__()
                self.actor = actor

            def forward(self, x):
                mean, _ = self.actor(x)
                return torch.tanh(mean)

        wrapped_actor = ActorWrapper(actor)

        # 더미 입력
        dummy_input = torch.randn(1, state_dim)

        # 내보내기
        output_path = self.output_dir / output_name

        torch.onnx.export(
            wrapped_actor,
            dummy_input,
            str(output_path),
            export_params=True,
            opset_version=17,
            do_constant_folding=True,
            input_names=['state'],
            output_names=['action'],
            dynamic_axes={
                'state': {0: 'batch_size'},
                'action': {0: 'batch_size'},
            },
        )

        logger.info(f"Controller exported to {output_path}")

        # 검증
        expected = wrapped_actor(dummy_input)
        self._validate_onnx(str(output_path), dummy_input, expected)

        return str(output_path)

    def export_vae(
        self,
        model: Optional[SludgeVAE] = None,
        checkpoint_path: Optional[str] = None,
        output_name: str = "vae_anomaly.onnx",
        input_dim: int = 12,
    ) -> str:
        """
        VAE 인코더 내보내기 (이상탐지용)

        Args:
            model: VAE 모델
            checkpoint_path: 체크포인트 경로
            output_name: 출력 파일명
            input_dim: 입력 차원

        Returns:
            output_path: ONNX 파일 경로
        """
        if not ONNX_AVAILABLE:
            raise RuntimeError("ONNX not available")

        # 모델 로드
        if model is None:
            config = VAEConfig(input_dim=input_dim)
            model = SludgeVAE(config)

        if checkpoint_path:
            state_dict = torch.load(checkpoint_path, map_location='cpu')
            if 'model_state_dict' in state_dict:
                model.load_state_dict(state_dict['model_state_dict'])
            else:
                model.load_state_dict(state_dict)
            logger.info(f"Loaded checkpoint from {checkpoint_path}")

        model.eval()

        # 재구성 오차 계산 래퍼
        class VAEAnomalyWrapper(nn.Module):
            def __init__(self, vae):
                super().__init__()
                self.encoder = vae.encoder
                self.decoder = vae.decoder

            def forward(self, x):
                mu, logvar = self.encoder(x)
                z = mu  # 결정적 추론
                x_recon = self.decoder(z)
                recon_error = torch.mean((x - x_recon) ** 2, dim=1, keepdim=True)
                return recon_error

        wrapped_model = VAEAnomalyWrapper(model)

        # 더미 입력
        dummy_input = torch.randn(1, input_dim)

        # 내보내기
        output_path = self.output_dir / output_name

        torch.onnx.export(
            wrapped_model,
            dummy_input,
            str(output_path),
            export_params=True,
            opset_version=17,
            do_constant_folding=True,
            input_names=['sensor_data'],
            output_names=['anomaly_score'],
            dynamic_axes={
                'sensor_data': {0: 'batch_size'},
                'anomaly_score': {0: 'batch_size'},
            },
        )

        logger.info(f"VAE exported to {output_path}")

        # 검증
        expected = wrapped_model(dummy_input)
        self._validate_onnx(str(output_path), dummy_input, expected)

        return str(output_path)

    def _validate_onnx(
        self,
        model_path: str,
        test_input: torch.Tensor,
        expected_output: torch.Tensor,
        rtol: float = 1e-3,
        atol: float = 1e-5,
    ):
        """ONNX 모델 검증"""
        # 모델 검사
        onnx_model = onnx.load(model_path)
        onnx.checker.check_model(onnx_model)
        logger.info("ONNX model check passed")

        # 추론 테스트
        session = ort.InferenceSession(model_path)
        input_name = session.get_inputs()[0].name

        onnx_output = session.run(
            None,
            {input_name: test_input.numpy()}
        )[0]

        # 출력 비교
        expected_np = expected_output.detach().numpy()

        if onnx_output.shape != expected_np.shape:
            logger.warning(
                f"Shape mismatch: ONNX {onnx_output.shape} vs PyTorch {expected_np.shape}"
            )
            return

        max_diff = abs(onnx_output - expected_np).max()
        logger.info(f"Max difference between ONNX and PyTorch: {max_diff:.6f}")

        if max_diff < atol:
            logger.info("ONNX validation passed")
        else:
            logger.warning(f"ONNX output differs from PyTorch by {max_diff}")

    def benchmark(self, model_path: str, iterations: int = 100) -> Dict[str, float]:
        """ONNX 모델 벤치마크"""
        import time
        import numpy as np

        session = ort.InferenceSession(model_path)
        input_info = session.get_inputs()[0]
        input_name = input_info.name

        # 입력 shape 추출
        shape = input_info.shape
        concrete_shape = [s if isinstance(s, int) and s > 0 else 1 for s in shape]

        dummy_input = np.random.randn(*concrete_shape).astype(np.float32)

        # 워밍업
        for _ in range(10):
            session.run(None, {input_name: dummy_input})

        # 벤치마크
        times = []
        for _ in range(iterations):
            start = time.perf_counter()
            session.run(None, {input_name: dummy_input})
            end = time.perf_counter()
            times.append((end - start) * 1000)

        return {
            "mean_ms": float(np.mean(times)),
            "std_ms": float(np.std(times)),
            "min_ms": float(np.min(times)),
            "max_ms": float(np.max(times)),
            "p50_ms": float(np.percentile(times, 50)),
            "p95_ms": float(np.percentile(times, 95)),
            "p99_ms": float(np.percentile(times, 99)),
        }


def main():
    """메인 함수"""
    parser = argparse.ArgumentParser(description="ONNX 모델 내보내기")
    parser.add_argument(
        "--model",
        type=str,
        required=True,
        choices=["lstm", "controller", "vae", "all"],
        help="내보낼 모델 유형",
    )
    parser.add_argument(
        "--checkpoint",
        type=str,
        default=None,
        help="체크포인트 경로",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="data/models",
        help="출력 디렉토리",
    )
    parser.add_argument(
        "--benchmark",
        action="store_true",
        help="벤치마크 실행",
    )
    args = parser.parse_args()

    exporter = ONNXExporter(args.output_dir)

    exported_models = []

    if args.model in ["lstm", "all"]:
        path = exporter.export_lstm(checkpoint_path=args.checkpoint)
        exported_models.append(("LSTM", path))

    if args.model in ["controller", "all"]:
        path = exporter.export_controller(checkpoint_path=args.checkpoint)
        exported_models.append(("Controller", path))

    if args.model in ["vae", "all"]:
        path = exporter.export_vae(checkpoint_path=args.checkpoint)
        exported_models.append(("VAE", path))

    # 벤치마크
    if args.benchmark:
        print("\n=== Benchmark Results ===\n")
        for name, path in exported_models:
            results = exporter.benchmark(path)
            print(f"{name} ({path}):")
            for key, value in results.items():
                print(f"  {key}: {value:.3f}")
            print()


if __name__ == "__main__":
    main()
