"""
LSTM 기반 수분함량 예측 모델

KAIST AI 슬러지 건조 최적화 시스템의 핵심 예측 모델입니다.
입력 슬러지 특성과 공정 파라미터를 기반으로 출력 수분함량을 예측합니다.

References:
- Hochreiter & Schmidhuber (1997). Long Short-Term Memory.
- 환경부 하수처리시설 운영관리 지침 (2024)
"""

from __future__ import annotations

import torch
import torch.nn as nn
from torch import Tensor
from typing import Optional, Tuple
from dataclasses import dataclass
from loguru import logger


@dataclass
class LSTMConfig:
    """LSTM 모델 설정"""
    input_size: int = 12        # 입력 특성 수
    hidden_size: int = 128      # LSTM hidden 크기
    num_layers: int = 3         # LSTM 레이어 수
    output_size: int = 1        # 출력 크기 (수분함량)
    dropout: float = 0.2        # 드롭아웃 비율
    bidirectional: bool = True  # 양방향 LSTM
    seq_length: int = 24        # 시퀀스 길이 (시간)

    # 입력 특성 정의
    # 1. 입력 슬러지 수분함량 (%)
    # 2. 입력 슬러지 온도 (°C)
    # 3. 건조기 온도 (°C)
    # 4. 열풍 온도 (°C)
    # 5. 열풍 풍량 (m³/h)
    # 6. 슬러지 투입량 (kg/h)
    # 7. 외기 온도 (°C)
    # 8. 외기 습도 (%)
    # 9. 증발량 (kg/h)
    # 10. 배기 온도 (°C)
    # 11. 배기 습도 (%)
    # 12. 전력 소비 (kWh)


class AttentionLayer(nn.Module):
    """Self-Attention 레이어 for 시계열 중요도 가중"""

    def __init__(self, hidden_size: int):
        super().__init__()
        self.attention = nn.Sequential(
            nn.Linear(hidden_size, hidden_size // 2),
            nn.Tanh(),
            nn.Linear(hidden_size // 2, 1),
        )

    def forward(self, lstm_output: Tensor) -> Tuple[Tensor, Tensor]:
        """
        Args:
            lstm_output: (batch, seq_len, hidden_size)
        Returns:
            context: (batch, hidden_size)
            attention_weights: (batch, seq_len)
        """
        # attention scores
        scores = self.attention(lstm_output).squeeze(-1)  # (batch, seq_len)
        weights = torch.softmax(scores, dim=1)

        # weighted sum
        context = torch.bmm(weights.unsqueeze(1), lstm_output).squeeze(1)

        return context, weights


class MoisturePredictorLSTM(nn.Module):
    """
    수분함량 예측 LSTM 모델

    Bidirectional LSTM + Self-Attention + Residual Connection
    """

    def __init__(self, config: Optional[LSTMConfig] = None):
        super().__init__()
        self.config = config or LSTMConfig()

        # Input normalization
        self.input_norm = nn.LayerNorm(self.config.input_size)

        # LSTM layers
        self.lstm = nn.LSTM(
            input_size=self.config.input_size,
            hidden_size=self.config.hidden_size,
            num_layers=self.config.num_layers,
            batch_first=True,
            dropout=self.config.dropout if self.config.num_layers > 1 else 0,
            bidirectional=self.config.bidirectional,
        )

        # Attention
        lstm_output_size = self.config.hidden_size * (2 if self.config.bidirectional else 1)
        self.attention = AttentionLayer(lstm_output_size)

        # Output layers
        self.output_layers = nn.Sequential(
            nn.Linear(lstm_output_size, self.config.hidden_size),
            nn.LayerNorm(self.config.hidden_size),
            nn.GELU(),
            nn.Dropout(self.config.dropout),
            nn.Linear(self.config.hidden_size, self.config.hidden_size // 2),
            nn.GELU(),
            nn.Linear(self.config.hidden_size // 2, self.config.output_size),
        )

        # 수분함량 범위 제약 (0-100%)
        self.output_activation = nn.Sigmoid()

        self._init_weights()
        logger.info(f"MoisturePredictorLSTM initialized: {self.count_parameters():,} parameters")

    def _init_weights(self):
        """Xavier/He 초기화"""
        for name, param in self.named_parameters():
            if 'weight_ih' in name:
                nn.init.xavier_uniform_(param)
            elif 'weight_hh' in name:
                nn.init.orthogonal_(param)
            elif 'bias' in name:
                nn.init.zeros_(param)
            elif 'weight' in name and param.dim() >= 2:
                nn.init.kaiming_normal_(param, mode='fan_out', nonlinearity='relu')

    def count_parameters(self) -> int:
        """학습 가능한 파라미터 수"""
        return sum(p.numel() for p in self.parameters() if p.requires_grad)

    def forward(
        self,
        x: Tensor,
        hidden: Optional[Tuple[Tensor, Tensor]] = None,
        return_attention: bool = False,
    ) -> Tensor | Tuple[Tensor, Tensor]:
        """
        Forward pass

        Args:
            x: (batch, seq_len, input_size) 입력 시퀀스
            hidden: Optional LSTM hidden state
            return_attention: attention weights 반환 여부

        Returns:
            moisture: (batch, 1) 예측 수분함량 (0-100%)
            attention_weights: Optional (batch, seq_len)
        """
        batch_size = x.size(0)

        # Input normalization
        x = self.input_norm(x)

        # LSTM
        lstm_out, hidden = self.lstm(x, hidden)
        # lstm_out: (batch, seq_len, hidden_size * 2)

        # Attention
        context, attn_weights = self.attention(lstm_out)
        # context: (batch, hidden_size * 2)

        # Output
        output = self.output_layers(context)
        moisture = self.output_activation(output) * 100  # 0-100% 범위

        if return_attention:
            return moisture, attn_weights
        return moisture

    def predict_sequence(
        self,
        x: Tensor,
        future_steps: int = 6,
    ) -> Tensor:
        """
        미래 시퀀스 예측 (Autoregressive)

        Args:
            x: (batch, seq_len, input_size) 입력 시퀀스
            future_steps: 예측할 미래 시간 스텝

        Returns:
            predictions: (batch, future_steps) 미래 수분함량 예측
        """
        self.eval()
        predictions = []
        current_input = x.clone()

        with torch.no_grad():
            for _ in range(future_steps):
                pred = self.forward(current_input)
                predictions.append(pred)

                # Shift input and append prediction
                # 간단화: 마지막 입력을 복제하고 수분함량만 예측값으로 대체
                new_step = current_input[:, -1:, :].clone()
                new_step[:, :, 0] = pred  # 수분함량 업데이트

                current_input = torch.cat([current_input[:, 1:, :], new_step], dim=1)

        return torch.cat(predictions, dim=1)


class MoistureLoss(nn.Module):
    """
    수분함량 예측 손실 함수

    MSE + MAPE + 물리적 제약 페널티
    """

    def __init__(
        self,
        mse_weight: float = 1.0,
        mape_weight: float = 0.5,
        physics_weight: float = 0.1,
    ):
        super().__init__()
        self.mse_weight = mse_weight
        self.mape_weight = mape_weight
        self.physics_weight = physics_weight
        self.mse = nn.MSELoss()

    def forward(
        self,
        pred: Tensor,
        target: Tensor,
        input_moisture: Optional[Tensor] = None,
    ) -> Tensor:
        """
        Args:
            pred: (batch, 1) 예측 수분함량
            target: (batch, 1) 실제 수분함량
            input_moisture: (batch, 1) 입력 슬러지 수분함량 (물리적 제약용)
        """
        # MSE Loss
        mse_loss = self.mse(pred, target)

        # MAPE Loss (Mean Absolute Percentage Error)
        mape_loss = torch.mean(torch.abs((target - pred) / (target + 1e-8))) * 100

        # Physics constraint: 출력 수분함량 <= 입력 수분함량
        physics_loss = torch.tensor(0.0, device=pred.device)
        if input_moisture is not None:
            # 출력이 입력보다 높으면 페널티
            violation = torch.relu(pred - input_moisture)
            physics_loss = torch.mean(violation ** 2)

        total_loss = (
            self.mse_weight * mse_loss +
            self.mape_weight * mape_loss +
            self.physics_weight * physics_loss
        )

        return total_loss


def create_predictor(
    pretrained_path: Optional[str] = None,
    device: str = "cuda" if torch.cuda.is_available() else "cpu",
) -> MoisturePredictorLSTM:
    """
    예측 모델 생성 팩토리

    Args:
        pretrained_path: 사전학습 가중치 경로
        device: 디바이스

    Returns:
        model: 초기화된 모델
    """
    config = LSTMConfig()
    model = MoisturePredictorLSTM(config)

    if pretrained_path:
        state_dict = torch.load(pretrained_path, map_location=device)
        model.load_state_dict(state_dict)
        logger.info(f"Loaded pretrained weights from {pretrained_path}")

    model = model.to(device)
    return model


if __name__ == "__main__":
    # 테스트
    config = LSTMConfig()
    model = MoisturePredictorLSTM(config)

    # 더미 입력: (batch=4, seq_len=24, features=12)
    x = torch.randn(4, 24, 12)

    # Forward pass
    output, attention = model(x, return_attention=True)

    print(f"Input shape: {x.shape}")
    print(f"Output shape: {output.shape}")
    print(f"Attention shape: {attention.shape}")
    print(f"Predicted moisture: {output.squeeze().tolist()}")
