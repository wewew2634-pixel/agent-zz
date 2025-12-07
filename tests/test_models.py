"""
AI 모델 테스트

LSTM, RL, VAE 모델 유닛 테스트
"""

import pytest
import torch
import numpy as np
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from ai.models import (
    LSTMConfig,
    MoisturePredictorLSTM,
    MoistureLoss,
    create_predictor,
    RLConfig,
    PPOController,
    SludgeDryingEnv,
    create_controller,
    VAEConfig,
    SludgeVAE,
    AnomalyDetector,
    create_anomaly_detector,
)


class TestLSTMPredictor:
    """LSTM 예측 모델 테스트"""

    @pytest.fixture
    def config(self):
        return LSTMConfig(
            input_size=12,
            hidden_size=64,
            num_layers=2,
            output_size=1,
            seq_length=24,
        )

    @pytest.fixture
    def model(self, config):
        return MoisturePredictorLSTM(config)

    def test_model_init(self, model, config):
        """모델 초기화 테스트"""
        assert model is not None
        assert model.config.input_size == config.input_size
        assert model.config.hidden_size == config.hidden_size

    def test_forward_shape(self, model):
        """Forward pass 출력 shape 테스트"""
        batch_size = 4
        seq_len = 24
        features = 12

        x = torch.randn(batch_size, seq_len, features)
        output = model(x)

        assert output.shape == (batch_size, 1)

    def test_forward_with_attention(self, model):
        """Attention weights 반환 테스트"""
        x = torch.randn(4, 24, 12)
        output, attention = model(x, return_attention=True)

        assert output.shape == (4, 1)
        assert attention.shape == (4, 24)
        assert torch.allclose(attention.sum(dim=1), torch.ones(4), atol=1e-5)

    def test_predict_sequence(self, model):
        """시퀀스 예측 테스트"""
        x = torch.randn(2, 24, 12)
        future_steps = 6

        predictions = model.predict_sequence(x, future_steps=future_steps)

        assert predictions.shape == (2, future_steps)

    def test_output_range(self, model):
        """출력 범위 (0-100%) 테스트"""
        x = torch.randn(10, 24, 12)
        output = model(x)

        assert (output >= 0).all()
        assert (output <= 100).all()

    def test_parameter_count(self, model):
        """파라미터 수 확인"""
        count = model.count_parameters()
        assert count > 0
        assert isinstance(count, int)


class TestMoistureLoss:
    """손실 함수 테스트"""

    @pytest.fixture
    def criterion(self):
        return MoistureLoss()

    def test_loss_computation(self, criterion):
        """손실 계산 테스트"""
        pred = torch.tensor([[50.0], [60.0]])
        target = torch.tensor([[48.0], [62.0]])

        loss = criterion(pred, target)

        assert loss.shape == ()
        assert loss.item() >= 0

    def test_physics_constraint(self, criterion):
        """물리적 제약 테스트"""
        pred = torch.tensor([[50.0]])
        target = torch.tensor([[45.0]])
        input_moisture = torch.tensor([[40.0]])  # 출력이 입력보다 높음 → 페널티

        loss = criterion(pred, target, input_moisture)

        assert loss.item() > 0


class TestPPOController:
    """PPO 컨트롤러 테스트"""

    @pytest.fixture
    def config(self):
        return RLConfig(
            state_dim=16,
            action_dim=4,
            hidden_dim=64,
            num_layers=2,
        )

    @pytest.fixture
    def controller(self, config):
        return PPOController(config)

    @pytest.fixture
    def env(self, config):
        return SludgeDryingEnv(config)

    def test_controller_init(self, controller):
        """컨트롤러 초기화 테스트"""
        assert controller is not None
        assert controller.actor is not None
        assert controller.critic is not None

    def test_select_action(self, controller):
        """행동 선택 테스트"""
        state = torch.randn(4, 16)

        action, log_prob = controller.select_action(state, deterministic=False)

        assert action.shape == (4, 4)
        assert log_prob.shape == (4, 1)
        assert (action >= -1).all() and (action <= 1).all()

    def test_deterministic_action(self, controller):
        """결정적 행동 테스트"""
        state = torch.randn(1, 16)

        action1, _ = controller.select_action(state, deterministic=True)
        action2, _ = controller.select_action(state, deterministic=True)

        assert torch.allclose(action1, action2)

    def test_env_reset(self, env):
        """환경 리셋 테스트"""
        obs = env.reset(batch_size=4)

        assert "observation" in obs.keys()
        assert obs["observation"].shape == (4, 16)

    def test_env_step(self, env):
        """환경 스텝 테스트"""
        env.reset(batch_size=4)
        action = torch.randn(4, 4).clamp(-1, 1)

        next_obs = env.step(action)

        assert "observation" in next_obs.keys()
        assert "reward" in next_obs.keys()
        assert "done" in next_obs.keys()


class TestSludgeVAE:
    """VAE 이상탐지 모델 테스트"""

    @pytest.fixture
    def config(self):
        return VAEConfig(
            input_dim=12,
            latent_dim=4,
            hidden_dims=[32, 16],
        )

    @pytest.fixture
    def model(self, config):
        return SludgeVAE(config)

    @pytest.fixture
    def detector(self, config):
        return AnomalyDetector(config)

    def test_vae_forward(self, model):
        """VAE forward 테스트"""
        x = torch.randn(8, 12)
        output = model(x)

        assert "x_recon" in output
        assert "mu" in output
        assert "logvar" in output
        assert "z" in output

        assert output["x_recon"].shape == x.shape
        assert output["z"].shape == (8, 4)

    def test_vae_loss(self, model):
        """VAE 손실 계산 테스트"""
        x = torch.randn(8, 12)
        output = model(x)
        losses = model.compute_loss(x, output)

        assert "total_loss" in losses
        assert "recon_loss" in losses
        assert "kl_loss" in losses

        assert losses["total_loss"].item() >= 0

    def test_anomaly_score(self, model):
        """이상 점수 계산 테스트"""
        # 정상 데이터로 임계값 설정
        normal_data = torch.randn(100, 12)
        model.fit_threshold(normal_data)

        # 테스트 데이터
        test_data = torch.randn(10, 12)
        result = model.compute_anomaly_score(test_data)

        assert "anomaly_score" in result
        assert "is_anomaly" in result
        assert result["anomaly_score"].shape == (10,)

    def test_detector(self, detector):
        """이상탐지기 테스트"""
        # 정상 데이터로 학습
        normal_data = torch.randn(100, 12)
        detector.model.fit_threshold(normal_data)

        # 탐지
        test_data = torch.randn(5, 12)
        result = detector.detect(test_data)

        assert "is_anomaly" in result
        assert "severity" in result
        assert "recommendations" in result


class TestCreateFunctions:
    """팩토리 함수 테스트"""

    def test_create_predictor(self):
        """예측 모델 생성 테스트"""
        model = create_predictor()
        assert isinstance(model, MoisturePredictorLSTM)

    def test_create_controller(self):
        """컨트롤러 생성 테스트"""
        controller = create_controller()
        assert isinstance(controller, PPOController)

    def test_create_anomaly_detector(self):
        """이상탐지기 생성 테스트"""
        detector = create_anomaly_detector()
        assert isinstance(detector, AnomalyDetector)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
