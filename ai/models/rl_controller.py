"""
강화학습 기반 슬러지 건조 공정 제어기

PPO (Proximal Policy Optimization) 알고리즘을 사용하여
에너지 효율 최적화와 목표 수분함량 달성을 동시에 추구합니다.

References:
- Schulman et al. (2017). Proximal Policy Optimization Algorithms.
- TorchRL Documentation (2024)
"""

from __future__ import annotations

import torch
import torch.nn as nn
from torch import Tensor
from typing import Dict, Tuple, Optional
from dataclasses import dataclass, field
from loguru import logger

from tensordict import TensorDict
from tensordict.nn import TensorDictModule, TensorDictSequential
from torchrl.modules import ProbabilisticActor, ValueOperator, TanhNormal
from torchrl.objectives import ClipPPOLoss
from torchrl.objectives.value import GAE


@dataclass
class RLConfig:
    """강화학습 설정"""
    # 상태 공간: 12개 센서 + 4개 제어 상태
    state_dim: int = 16
    # 행동 공간: 건조기온도, 열풍온도, 풍량, 투입량
    action_dim: int = 4

    # PPO 하이퍼파라미터
    hidden_dim: int = 256
    num_layers: int = 3
    gamma: float = 0.99
    gae_lambda: float = 0.95
    clip_epsilon: float = 0.2
    entropy_coef: float = 0.01
    value_coef: float = 0.5
    max_grad_norm: float = 0.5
    lr_actor: float = 3e-4
    lr_critic: float = 1e-3

    # 행동 범위 (정규화된 값)
    action_bounds: Dict[str, Tuple[float, float]] = field(default_factory=lambda: {
        'dryer_temp': (100.0, 300.0),      # °C
        'hot_air_temp': (150.0, 400.0),    # °C
        'air_flow': (500.0, 3000.0),       # m³/h
        'feed_rate': (100.0, 1000.0),      # kg/h
    })


class ActorNetwork(nn.Module):
    """정책 네트워크 (Actor)"""

    def __init__(self, config: RLConfig):
        super().__init__()
        self.config = config

        layers = []
        in_dim = config.state_dim

        for i in range(config.num_layers):
            out_dim = config.hidden_dim
            layers.extend([
                nn.Linear(in_dim, out_dim),
                nn.LayerNorm(out_dim),
                nn.GELU(),
            ])
            in_dim = out_dim

        self.backbone = nn.Sequential(*layers)

        # Mean and log_std heads
        self.mean_head = nn.Linear(config.hidden_dim, config.action_dim)
        self.log_std_head = nn.Linear(config.hidden_dim, config.action_dim)

        self._init_weights()

    def _init_weights(self):
        for module in self.modules():
            if isinstance(module, nn.Linear):
                nn.init.orthogonal_(module.weight, gain=0.01)
                nn.init.zeros_(module.bias)

    def forward(self, state: Tensor) -> Tuple[Tensor, Tensor]:
        """
        Args:
            state: (batch, state_dim)
        Returns:
            mean: (batch, action_dim)
            log_std: (batch, action_dim)
        """
        features = self.backbone(state)
        mean = self.mean_head(features)
        log_std = self.log_std_head(features)
        # log_std 범위 제한
        log_std = torch.clamp(log_std, min=-20, max=2)
        return mean, log_std


class CriticNetwork(nn.Module):
    """가치 네트워크 (Critic)"""

    def __init__(self, config: RLConfig):
        super().__init__()
        self.config = config

        layers = []
        in_dim = config.state_dim

        for i in range(config.num_layers):
            out_dim = config.hidden_dim
            layers.extend([
                nn.Linear(in_dim, out_dim),
                nn.LayerNorm(out_dim),
                nn.GELU(),
            ])
            in_dim = out_dim

        layers.append(nn.Linear(config.hidden_dim, 1))
        self.network = nn.Sequential(*layers)

        self._init_weights()

    def _init_weights(self):
        for module in self.modules():
            if isinstance(module, nn.Linear):
                nn.init.orthogonal_(module.weight, gain=1.0)
                nn.init.zeros_(module.bias)

    def forward(self, state: Tensor) -> Tensor:
        """
        Args:
            state: (batch, state_dim)
        Returns:
            value: (batch, 1)
        """
        return self.network(state)


class SludgeDryingEnv:
    """
    슬러지 건조 공정 환경

    디지털 트윈 기반 시뮬레이션 환경
    """

    def __init__(self, config: RLConfig):
        self.config = config
        self.state_dim = config.state_dim
        self.action_dim = config.action_dim

        # 현재 상태
        self._state: Optional[Tensor] = None

        # 목표 수분함량
        self.target_moisture = 10.0  # %

        # 에너지 가격 (원/kWh)
        self.energy_price = 120.0

    def reset(self, batch_size: int = 1) -> TensorDict:
        """환경 리셋"""
        # 초기 상태 샘플링
        self._state = torch.zeros(batch_size, self.state_dim)

        # 입력 슬러지 수분함량: 75-85%
        self._state[:, 0] = torch.empty(batch_size).uniform_(75, 85)
        # 입력 슬러지 온도: 15-25°C
        self._state[:, 1] = torch.empty(batch_size).uniform_(15, 25)
        # 나머지 초기화...
        for i in range(2, 12):
            self._state[:, i] = torch.randn(batch_size) * 0.1

        # 현재 제어값
        self._state[:, 12] = 200.0  # dryer_temp
        self._state[:, 13] = 250.0  # hot_air_temp
        self._state[:, 14] = 1500.0  # air_flow
        self._state[:, 15] = 500.0  # feed_rate

        return TensorDict({
            "observation": self._state.clone(),
            "done": torch.zeros(batch_size, 1, dtype=torch.bool),
        }, batch_size=[batch_size])

    def step(self, action: Tensor) -> TensorDict:
        """
        환경 스텝 실행

        Args:
            action: (batch, action_dim) 정규화된 행동 [-1, 1]

        Returns:
            TensorDict with next_observation, reward, done
        """
        batch_size = action.shape[0]

        # 행동 스케일링
        scaled_action = self._scale_action(action)

        # 물리 기반 시뮬레이션 (간소화)
        next_state = self._simulate_step(scaled_action)

        # 보상 계산
        reward = self._compute_reward(next_state, scaled_action)

        # 종료 조건
        done = next_state[:, 0:1] <= self.target_moisture

        self._state = next_state

        return TensorDict({
            "observation": next_state.clone(),
            "reward": reward,
            "done": done,
        }, batch_size=[batch_size])

    def _scale_action(self, action: Tensor) -> Tensor:
        """[-1, 1] 범위를 실제 제어값 범위로 스케일링"""
        bounds = self.config.action_bounds
        scaled = torch.zeros_like(action)

        for i, (name, (low, high)) in enumerate(bounds.items()):
            scaled[:, i] = (action[:, i] + 1) / 2 * (high - low) + low

        return scaled

    def _simulate_step(self, action: Tensor) -> Tensor:
        """물리 기반 건조 시뮬레이션 (간소화 버전)"""
        next_state = self._state.clone()
        batch_size = action.shape[0]

        # 현재 수분함량
        current_moisture = self._state[:, 0]

        # 건조율 계산 (간소화된 물리 모델)
        dryer_temp = action[:, 0]
        hot_air_temp = action[:, 1]
        air_flow = action[:, 2]
        feed_rate = action[:, 3]

        # 증발률 (kg/h) = f(온도, 풍량, 수분함량)
        evaporation_rate = (
            0.001 * (hot_air_temp - 100) *
            (air_flow / 1000) *
            (current_moisture / 100)
        )

        # 수분함량 감소
        moisture_reduction = evaporation_rate / (feed_rate / 1000 + 0.01) * 100
        next_state[:, 0] = torch.clamp(
            current_moisture - moisture_reduction,
            min=5.0, max=90.0
        )

        # 에너지 소비 (kWh)
        energy = (
            0.5 * (dryer_temp / 100) +
            0.3 * (hot_air_temp / 100) +
            0.2 * (air_flow / 1000)
        )
        next_state[:, 11] = energy

        # 제어값 업데이트
        next_state[:, 12:16] = action

        # 노이즈 추가
        next_state += torch.randn_like(next_state) * 0.01

        return next_state

    def _compute_reward(self, state: Tensor, action: Tensor) -> Tensor:
        """보상 함수"""
        batch_size = state.shape[0]

        # 1. 수분함량 목표 달성 보상
        moisture = state[:, 0]
        moisture_error = torch.abs(moisture - self.target_moisture)
        moisture_reward = -moisture_error / 10.0

        # 목표 달성 보너스
        target_bonus = torch.where(
            moisture <= self.target_moisture,
            torch.tensor(10.0),
            torch.tensor(0.0)
        )

        # 2. 에너지 효율 보상
        energy = state[:, 11]
        energy_cost = energy * self.energy_price / 1000
        energy_reward = -energy_cost

        # 3. 안정성 보상 (급격한 제어 변화 페널티)
        action_change = torch.abs(action - state[:, 12:16])
        stability_penalty = -0.1 * torch.mean(action_change, dim=1)

        # 총 보상
        total_reward = (
            moisture_reward +
            target_bonus +
            0.5 * energy_reward +
            stability_penalty
        )

        return total_reward.unsqueeze(1)


class PPOController:
    """
    PPO 기반 슬러지 건조 제어기

    TorchRL의 ClipPPOLoss와 GAE를 활용한 구현
    """

    def __init__(self, config: Optional[RLConfig] = None):
        self.config = config or RLConfig()
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        # 네트워크 초기화
        self.actor = ActorNetwork(self.config).to(self.device)
        self.critic = CriticNetwork(self.config).to(self.device)

        # TorchRL 모듈 래핑
        self._setup_torchrl_modules()

        # 옵티마이저
        self.actor_optimizer = torch.optim.Adam(
            self.actor.parameters(),
            lr=self.config.lr_actor
        )
        self.critic_optimizer = torch.optim.Adam(
            self.critic.parameters(),
            lr=self.config.lr_critic
        )

        # GAE for advantage estimation
        self.gae = GAE(
            gamma=self.config.gamma,
            lmbda=self.config.gae_lambda,
            value_network=self.value_module,
        )

        # PPO Loss
        self.ppo_loss = ClipPPOLoss(
            actor_network=self.policy_module,
            critic_network=self.value_module,
            clip_epsilon=self.config.clip_epsilon,
            entropy_coef=self.config.entropy_coef,
            critic_coef=self.config.value_coef,
        )

        logger.info(
            f"PPOController initialized: "
            f"Actor {sum(p.numel() for p in self.actor.parameters()):,} params, "
            f"Critic {sum(p.numel() for p in self.critic.parameters()):,} params"
        )

    def _setup_torchrl_modules(self):
        """TorchRL 모듈 설정"""
        # Policy module
        policy_net = TensorDictModule(
            self.actor,
            in_keys=["observation"],
            out_keys=["loc", "scale"],
        )

        self.policy_module = ProbabilisticActor(
            module=policy_net,
            in_keys=["loc", "scale"],
            out_keys=["action"],
            distribution_class=TanhNormal,
            return_log_prob=True,
        )

        # Value module
        self.value_module = ValueOperator(
            module=self.critic,
            in_keys=["observation"],
        )

    def select_action(
        self,
        state: Tensor,
        deterministic: bool = False
    ) -> Tuple[Tensor, Tensor]:
        """
        행동 선택

        Args:
            state: (batch, state_dim)
            deterministic: 결정적 정책 사용 여부

        Returns:
            action: (batch, action_dim)
            log_prob: (batch, 1)
        """
        self.actor.eval()
        with torch.no_grad():
            mean, log_std = self.actor(state)
            std = torch.exp(log_std)

            if deterministic:
                action = torch.tanh(mean)
            else:
                dist = torch.distributions.Normal(mean, std)
                raw_action = dist.rsample()
                action = torch.tanh(raw_action)

                # Log probability with tanh correction
                log_prob = dist.log_prob(raw_action)
                log_prob -= torch.log(1 - action.pow(2) + 1e-6)
                log_prob = log_prob.sum(dim=-1, keepdim=True)

        return action, log_prob if not deterministic else torch.zeros(action.shape[0], 1)

    def update(self, batch: TensorDict) -> Dict[str, float]:
        """
        PPO 업데이트

        Args:
            batch: 경험 배치

        Returns:
            losses: 손실 값 딕셔너리
        """
        self.actor.train()
        self.critic.train()

        # GAE 계산
        with torch.no_grad():
            batch = self.gae(batch)

        # PPO Loss 계산
        loss_dict = self.ppo_loss(batch)

        # Actor 업데이트
        self.actor_optimizer.zero_grad()
        loss_dict["loss_objective"].backward(retain_graph=True)
        nn.utils.clip_grad_norm_(self.actor.parameters(), self.config.max_grad_norm)
        self.actor_optimizer.step()

        # Critic 업데이트
        self.critic_optimizer.zero_grad()
        loss_dict["loss_critic"].backward()
        nn.utils.clip_grad_norm_(self.critic.parameters(), self.config.max_grad_norm)
        self.critic_optimizer.step()

        return {
            "actor_loss": loss_dict["loss_objective"].item(),
            "critic_loss": loss_dict["loss_critic"].item(),
            "entropy": loss_dict.get("entropy", torch.tensor(0.0)).item(),
        }

    def save(self, path: str):
        """모델 저장"""
        torch.save({
            'actor': self.actor.state_dict(),
            'critic': self.critic.state_dict(),
            'config': self.config,
        }, path)
        logger.info(f"Model saved to {path}")

    def load(self, path: str):
        """모델 로드"""
        checkpoint = torch.load(path, map_location=self.device)
        self.actor.load_state_dict(checkpoint['actor'])
        self.critic.load_state_dict(checkpoint['critic'])
        logger.info(f"Model loaded from {path}")


def create_controller(
    pretrained_path: Optional[str] = None,
) -> PPOController:
    """제어기 생성 팩토리"""
    config = RLConfig()
    controller = PPOController(config)

    if pretrained_path:
        controller.load(pretrained_path)

    return controller


if __name__ == "__main__":
    # 테스트
    config = RLConfig()
    controller = PPOController(config)
    env = SludgeDryingEnv(config)

    # 환경 리셋
    obs = env.reset(batch_size=4)
    print(f"Initial observation: {obs['observation'].shape}")

    # 행동 선택
    action, log_prob = controller.select_action(obs['observation'])
    print(f"Action: {action.shape}, Log prob: {log_prob.shape}")

    # 환경 스텝
    next_obs = env.step(action)
    print(f"Next observation: {next_obs['observation'].shape}")
    print(f"Reward: {next_obs['reward'].squeeze()}")
