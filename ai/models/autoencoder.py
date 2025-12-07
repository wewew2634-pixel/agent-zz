"""
Variational Autoencoder 기반 이상탐지 모델

슬러지 건조 공정의 정상 운전 패턴을 학습하고,
이상 상태를 실시간으로 탐지합니다.

References:
- Kingma & Welling (2014). Auto-Encoding Variational Bayes.
- An & Cho (2015). Variational Autoencoder based Anomaly Detection.
"""

from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch import Tensor
from typing import Dict, Tuple, Optional, List
from dataclasses import dataclass
from loguru import logger
import numpy as np


@dataclass
class VAEConfig:
    """VAE 모델 설정"""
    input_dim: int = 12          # 입력 특성 수
    latent_dim: int = 8          # 잠재 공간 차원
    hidden_dims: List[int] = None  # 은닉층 차원
    dropout: float = 0.1
    beta: float = 1.0            # KL divergence 가중치

    # 이상 탐지 설정
    reconstruction_threshold: float = 0.1  # 재구성 오차 임계값
    kl_threshold: float = 0.5              # KL divergence 임계값

    def __post_init__(self):
        if self.hidden_dims is None:
            self.hidden_dims = [64, 32, 16]


class Encoder(nn.Module):
    """VAE 인코더"""

    def __init__(self, config: VAEConfig):
        super().__init__()
        self.config = config

        layers = []
        in_dim = config.input_dim

        for hidden_dim in config.hidden_dims:
            layers.extend([
                nn.Linear(in_dim, hidden_dim),
                nn.BatchNorm1d(hidden_dim),
                nn.LeakyReLU(0.2),
                nn.Dropout(config.dropout),
            ])
            in_dim = hidden_dim

        self.encoder = nn.Sequential(*layers)

        # Mean and log variance
        self.fc_mu = nn.Linear(config.hidden_dims[-1], config.latent_dim)
        self.fc_logvar = nn.Linear(config.hidden_dims[-1], config.latent_dim)

    def forward(self, x: Tensor) -> Tuple[Tensor, Tensor]:
        """
        Args:
            x: (batch, input_dim)
        Returns:
            mu: (batch, latent_dim)
            logvar: (batch, latent_dim)
        """
        h = self.encoder(x)
        mu = self.fc_mu(h)
        logvar = self.fc_logvar(h)
        return mu, logvar


class Decoder(nn.Module):
    """VAE 디코더"""

    def __init__(self, config: VAEConfig):
        super().__init__()
        self.config = config

        layers = []
        hidden_dims = config.hidden_dims[::-1]  # 역순
        in_dim = config.latent_dim

        for hidden_dim in hidden_dims:
            layers.extend([
                nn.Linear(in_dim, hidden_dim),
                nn.BatchNorm1d(hidden_dim),
                nn.LeakyReLU(0.2),
                nn.Dropout(config.dropout),
            ])
            in_dim = hidden_dim

        layers.append(nn.Linear(hidden_dims[-1], config.input_dim))
        self.decoder = nn.Sequential(*layers)

    def forward(self, z: Tensor) -> Tensor:
        """
        Args:
            z: (batch, latent_dim)
        Returns:
            x_recon: (batch, input_dim)
        """
        return self.decoder(z)


class SludgeVAE(nn.Module):
    """
    슬러지 건조 공정 이상탐지 VAE

    정상 운전 데이터로 학습 후, 재구성 오차 기반 이상 탐지
    """

    def __init__(self, config: Optional[VAEConfig] = None):
        super().__init__()
        self.config = config or VAEConfig()

        self.encoder = Encoder(self.config)
        self.decoder = Decoder(self.config)

        # 이상 탐지 통계
        self.register_buffer('recon_mean', torch.tensor(0.0))
        self.register_buffer('recon_std', torch.tensor(1.0))
        self.register_buffer('kl_mean', torch.tensor(0.0))
        self.register_buffer('kl_std', torch.tensor(1.0))

        self._init_weights()
        logger.info(f"SludgeVAE initialized: {self.count_parameters():,} parameters")

    def _init_weights(self):
        for module in self.modules():
            if isinstance(module, nn.Linear):
                nn.init.xavier_normal_(module.weight)
                if module.bias is not None:
                    nn.init.zeros_(module.bias)

    def count_parameters(self) -> int:
        return sum(p.numel() for p in self.parameters() if p.requires_grad)

    def reparameterize(self, mu: Tensor, logvar: Tensor) -> Tensor:
        """Reparameterization trick"""
        std = torch.exp(0.5 * logvar)
        eps = torch.randn_like(std)
        return mu + eps * std

    def forward(self, x: Tensor) -> Dict[str, Tensor]:
        """
        Forward pass

        Args:
            x: (batch, input_dim)

        Returns:
            dict with x_recon, mu, logvar, z
        """
        # Encode
        mu, logvar = self.encoder(x)

        # Reparameterize
        z = self.reparameterize(mu, logvar)

        # Decode
        x_recon = self.decoder(z)

        return {
            'x_recon': x_recon,
            'mu': mu,
            'logvar': logvar,
            'z': z,
        }

    def compute_loss(self, x: Tensor, output: Dict[str, Tensor]) -> Dict[str, Tensor]:
        """
        VAE 손실 계산

        Args:
            x: 원본 입력
            output: forward 출력

        Returns:
            dict with total_loss, recon_loss, kl_loss
        """
        x_recon = output['x_recon']
        mu = output['mu']
        logvar = output['logvar']

        # Reconstruction loss (MSE)
        recon_loss = F.mse_loss(x_recon, x, reduction='mean')

        # KL divergence
        kl_loss = -0.5 * torch.mean(1 + logvar - mu.pow(2) - logvar.exp())

        # Total loss
        total_loss = recon_loss + self.config.beta * kl_loss

        return {
            'total_loss': total_loss,
            'recon_loss': recon_loss,
            'kl_loss': kl_loss,
        }

    def compute_anomaly_score(self, x: Tensor) -> Dict[str, Tensor]:
        """
        이상 점수 계산

        Args:
            x: (batch, input_dim)

        Returns:
            dict with anomaly_score, recon_error, kl_divergence, is_anomaly
        """
        self.eval()
        with torch.no_grad():
            output = self.forward(x)

            # Reconstruction error
            recon_error = F.mse_loss(output['x_recon'], x, reduction='none')
            recon_error = recon_error.mean(dim=1)

            # KL divergence
            mu, logvar = output['mu'], output['logvar']
            kl_div = -0.5 * (1 + logvar - mu.pow(2) - logvar.exp())
            kl_div = kl_div.mean(dim=1)

            # Z-score 정규화
            recon_zscore = (recon_error - self.recon_mean) / (self.recon_std + 1e-8)
            kl_zscore = (kl_div - self.kl_mean) / (self.kl_std + 1e-8)

            # 종합 이상 점수
            anomaly_score = 0.7 * recon_zscore + 0.3 * kl_zscore

            # 이상 여부 판정
            is_anomaly = (
                (recon_error > self.config.reconstruction_threshold) |
                (kl_div > self.config.kl_threshold)
            )

        return {
            'anomaly_score': anomaly_score,
            'recon_error': recon_error,
            'kl_divergence': kl_div,
            'is_anomaly': is_anomaly,
        }

    def fit_threshold(self, normal_data: Tensor):
        """
        정상 데이터로 이상 탐지 임계값 학습

        Args:
            normal_data: (N, input_dim) 정상 운전 데이터
        """
        self.eval()
        with torch.no_grad():
            output = self.forward(normal_data)

            # Reconstruction error 통계
            recon_error = F.mse_loss(output['x_recon'], normal_data, reduction='none')
            recon_error = recon_error.mean(dim=1)
            self.recon_mean = recon_error.mean()
            self.recon_std = recon_error.std()

            # KL divergence 통계
            mu, logvar = output['mu'], output['logvar']
            kl_div = -0.5 * (1 + logvar - mu.pow(2) - logvar.exp())
            kl_div = kl_div.mean(dim=1)
            self.kl_mean = kl_div.mean()
            self.kl_std = kl_div.std()

            # 임계값 설정 (3 sigma rule)
            self.config.reconstruction_threshold = float(
                self.recon_mean + 3 * self.recon_std
            )
            self.config.kl_threshold = float(
                self.kl_mean + 3 * self.kl_std
            )

        logger.info(
            f"Thresholds fitted: "
            f"recon={self.config.reconstruction_threshold:.4f}, "
            f"kl={self.config.kl_threshold:.4f}"
        )


class AnomalyDetector:
    """
    이상 탐지 관리자

    VAE 기반 이상 탐지 + 규칙 기반 경보 통합
    """

    def __init__(self, config: Optional[VAEConfig] = None):
        self.config = config or VAEConfig()
        self.model = SludgeVAE(self.config)
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = self.model.to(self.device)

        # 규칙 기반 임계값
        self.rule_thresholds = {
            'dryer_temp': (50, 350),       # °C
            'hot_air_temp': (100, 450),    # °C
            'moisture_output': (5, 95),     # %
            'energy_consumption': (0, 1000), # kWh
        }

        # 이상 이력
        self.anomaly_history: List[Dict] = []

    def detect(self, sensor_data: Tensor) -> Dict:
        """
        이상 탐지 실행

        Args:
            sensor_data: (batch, input_dim) 센서 데이터

        Returns:
            dict with detection results
        """
        sensor_data = sensor_data.to(self.device)

        # VAE 기반 이상 탐지
        vae_result = self.model.compute_anomaly_score(sensor_data)

        # 규칙 기반 이상 탐지
        rule_result = self._check_rules(sensor_data)

        # 통합 판정
        is_anomaly = vae_result['is_anomaly'] | rule_result['is_anomaly']

        # 심각도 계산
        severity = self._compute_severity(
            vae_result['anomaly_score'],
            rule_result['violations']
        )

        result = {
            'is_anomaly': is_anomaly,
            'severity': severity,  # 0: Normal, 1: Warning, 2: Critical
            'vae_score': vae_result['anomaly_score'],
            'recon_error': vae_result['recon_error'],
            'rule_violations': rule_result['violations'],
            'recommendations': self._generate_recommendations(
                is_anomaly, vae_result, rule_result
            ),
        }

        # 이상 발생 시 이력 저장
        if is_anomaly.any():
            self._log_anomaly(result)

        return result

    def _check_rules(self, data: Tensor) -> Dict:
        """규칙 기반 이상 체크"""
        batch_size = data.shape[0]
        is_anomaly = torch.zeros(batch_size, dtype=torch.bool, device=data.device)
        violations = []

        # 각 센서에 대해 범위 체크
        sensor_names = [
            'input_moisture', 'input_temp', 'dryer_temp', 'hot_air_temp',
            'air_flow', 'feed_rate', 'ambient_temp', 'ambient_humidity',
            'evaporation', 'exhaust_temp', 'exhaust_humidity', 'energy'
        ]

        for i, name in enumerate(sensor_names):
            if name in self.rule_thresholds:
                low, high = self.rule_thresholds[name]
                value = data[:, i]

                low_violation = value < low
                high_violation = value > high

                if low_violation.any() or high_violation.any():
                    violations.append({
                        'sensor': name,
                        'type': 'range_violation',
                        'low': low_violation.cpu().numpy(),
                        'high': high_violation.cpu().numpy(),
                    })
                    is_anomaly |= low_violation | high_violation

        return {
            'is_anomaly': is_anomaly,
            'violations': violations,
        }

    def _compute_severity(
        self,
        anomaly_score: Tensor,
        violations: List[Dict]
    ) -> Tensor:
        """심각도 계산"""
        severity = torch.zeros_like(anomaly_score, dtype=torch.int)

        # VAE 점수 기반
        severity = torch.where(anomaly_score > 2.0, torch.tensor(1), severity)
        severity = torch.where(anomaly_score > 4.0, torch.tensor(2), severity)

        # 규칙 위반 개수 기반
        if len(violations) >= 3:
            severity = torch.clamp(severity + 1, max=2)

        return severity

    def _generate_recommendations(
        self,
        is_anomaly: Tensor,
        vae_result: Dict,
        rule_result: Dict
    ) -> List[str]:
        """조치 권장사항 생성"""
        recommendations = []

        if not is_anomaly.any():
            return ["정상 운전 상태입니다."]

        # 재구성 오차가 높은 경우
        if vae_result['recon_error'].mean() > self.config.reconstruction_threshold:
            recommendations.append("센서 데이터 패턴이 비정상입니다. 센서 점검이 필요합니다.")

        # 규칙 위반에 따른 권장사항
        for violation in rule_result['violations']:
            sensor = violation['sensor']
            if 'temp' in sensor:
                recommendations.append(f"{sensor} 온도 조절이 필요합니다.")
            elif 'moisture' in sensor:
                recommendations.append("슬러지 투입량 또는 건조 시간 조정이 필요합니다.")

        return recommendations if recommendations else ["이상 상태 점검이 필요합니다."]

    def _log_anomaly(self, result: Dict):
        """이상 이력 저장"""
        import time
        self.anomaly_history.append({
            'timestamp': time.time(),
            'severity': int(result['severity'].max()),
            'score': float(result['vae_score'].mean()),
            'violations': len(result['rule_violations']),
        })

        # 최근 1000개만 유지
        if len(self.anomaly_history) > 1000:
            self.anomaly_history = self.anomaly_history[-1000:]


def create_anomaly_detector(
    pretrained_path: Optional[str] = None,
) -> AnomalyDetector:
    """이상 탐지기 생성 팩토리"""
    config = VAEConfig()
    detector = AnomalyDetector(config)

    if pretrained_path:
        checkpoint = torch.load(pretrained_path, map_location=detector.device)
        detector.model.load_state_dict(checkpoint['model'])
        detector.config = checkpoint.get('config', config)
        logger.info(f"Loaded pretrained model from {pretrained_path}")

    return detector


if __name__ == "__main__":
    # 테스트
    config = VAEConfig()
    detector = AnomalyDetector(config)

    # 정상 데이터 생성
    normal_data = torch.randn(100, 12)
    detector.model.fit_threshold(normal_data)

    # 이상 탐지 테스트
    test_data = torch.randn(10, 12)
    test_data[0] *= 10  # 이상치 주입

    result = detector.detect(test_data)
    print(f"Is anomaly: {result['is_anomaly']}")
    print(f"Severity: {result['severity']}")
    print(f"Recommendations: {result['recommendations']}")
