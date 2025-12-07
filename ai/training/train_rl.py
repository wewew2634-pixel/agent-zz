"""
PPO 강화학습 제어기 학습

TorchRL 기반 학습 파이프라인
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass
import json

import torch
import numpy as np
from loguru import logger

# TorchRL
from tensordict import TensorDict
from torchrl.collectors import SyncDataCollector
from torchrl.data import ReplayBuffer, LazyTensorStorage

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ai.models import RLConfig, PPOController, SludgeDryingEnv


@dataclass
class RLTrainingConfig:
    """RL 학습 설정"""
    # 환경
    env_batch_size: int = 64

    # 학습
    total_frames: int = 1_000_000
    frames_per_batch: int = 4096
    num_epochs: int = 10
    minibatch_size: int = 256

    # PPO
    clip_epsilon: float = 0.2
    gamma: float = 0.99
    gae_lambda: float = 0.95
    entropy_coef: float = 0.01
    value_coef: float = 0.5
    max_grad_norm: float = 0.5

    # 옵티마이저
    lr_actor: float = 3e-4
    lr_critic: float = 1e-3

    # 저장
    checkpoint_dir: str = "data/models"
    experiment_name: str = "ppo_controller_v1"
    save_interval: int = 50000

    # 기타
    seed: int = 42
    device: str = "cuda" if torch.cuda.is_available() else "cpu"


class PPOTrainer:
    """PPO 학습 트레이너"""

    def __init__(self, config: RLTrainingConfig):
        self.config = config
        self.device = torch.device(config.device)

        # 시드
        torch.manual_seed(config.seed)
        np.random.seed(config.seed)

        # 환경
        rl_config = RLConfig(
            gamma=config.gamma,
            gae_lambda=config.gae_lambda,
            clip_epsilon=config.clip_epsilon,
            entropy_coef=config.entropy_coef,
            value_coef=config.value_coef,
            lr_actor=config.lr_actor,
            lr_critic=config.lr_critic,
        )

        self.env = SludgeDryingEnv(rl_config)
        self.controller = PPOController(rl_config)

        # 리플레이 버퍼
        self.buffer = ReplayBuffer(
            storage=LazyTensorStorage(config.frames_per_batch),
            batch_size=config.minibatch_size,
        )

        # 학습 이력
        self.history: Dict[str, List[float]] = {
            "episode_reward": [],
            "actor_loss": [],
            "critic_loss": [],
            "entropy": [],
            "frames": [],
        }

        self.total_frames = 0
        self.episode_count = 0

    def collect_rollout(self, num_steps: int) -> TensorDict:
        """롤아웃 수집"""
        observations = []
        actions = []
        rewards = []
        dones = []
        log_probs = []
        values = []

        obs = self.env.reset(batch_size=self.config.env_batch_size)

        for _ in range(num_steps):
            state = obs["observation"].to(self.device)

            # 행동 선택
            with torch.no_grad():
                action, log_prob = self.controller.select_action(state, deterministic=False)
                value = self.controller.critic(state)

            # 환경 스텝
            next_obs = self.env.step(action.cpu())

            observations.append(state.cpu())
            actions.append(action.cpu())
            rewards.append(next_obs["reward"])
            dones.append(next_obs["done"])
            log_probs.append(log_prob.cpu())
            values.append(value.cpu())

            obs = next_obs

            # 에피소드 종료 처리
            if next_obs["done"].any():
                done_indices = next_obs["done"].squeeze().nonzero().squeeze(-1)
                for idx in done_indices:
                    self.episode_count += 1
                    episode_reward = sum(r[idx].item() for r in rewards[-100:])
                    self.history["episode_reward"].append(episode_reward)

                # 리셋
                obs = self.env.reset(batch_size=self.config.env_batch_size)

        # TensorDict로 변환
        batch = TensorDict({
            "observation": torch.stack(observations),
            "action": torch.stack(actions),
            "reward": torch.stack(rewards),
            "done": torch.stack(dones),
            "log_prob": torch.stack(log_probs),
            "value": torch.stack(values),
        }, batch_size=[num_steps, self.config.env_batch_size])

        return batch

    def compute_advantages(self, batch: TensorDict) -> TensorDict:
        """GAE 계산"""
        rewards = batch["reward"]
        values = batch["value"]
        dones = batch["done"].float()

        num_steps = rewards.shape[0]
        advantages = torch.zeros_like(rewards)
        returns = torch.zeros_like(rewards)

        last_gae = 0
        last_value = values[-1]

        for t in reversed(range(num_steps)):
            if t == num_steps - 1:
                next_value = last_value
            else:
                next_value = values[t + 1]

            delta = rewards[t] + self.config.gamma * next_value * (1 - dones[t]) - values[t]
            advantages[t] = last_gae = delta + self.config.gamma * self.config.gae_lambda * (1 - dones[t]) * last_gae
            returns[t] = advantages[t] + values[t]

        # 정규화
        advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)

        batch["advantage"] = advantages
        batch["return"] = returns

        return batch

    def update(self, batch: TensorDict) -> Dict[str, float]:
        """PPO 업데이트"""
        # Flatten batch
        batch_size = batch.batch_size
        flat_batch = batch.reshape(-1)

        total_actor_loss = 0
        total_critic_loss = 0
        total_entropy = 0
        num_updates = 0

        # 여러 에포크 반복
        for _ in range(self.config.num_epochs):
            # 미니배치 샘플링
            indices = torch.randperm(len(flat_batch))

            for start in range(0, len(flat_batch), self.config.minibatch_size):
                end = start + self.config.minibatch_size
                mb_indices = indices[start:end]
                mb = flat_batch[mb_indices]

                # Forward
                obs = mb["observation"].to(self.device)
                actions = mb["action"].to(self.device)
                old_log_probs = mb["log_prob"].to(self.device)
                advantages = mb["advantage"].to(self.device)
                returns = mb["return"].to(self.device)

                # 새 log_prob 계산
                mean, log_std = self.controller.actor(obs)
                std = torch.exp(log_std)
                dist = torch.distributions.Normal(mean, std)

                # Tanh 보정
                raw_actions = torch.atanh(torch.clamp(actions, -0.999, 0.999))
                new_log_probs = dist.log_prob(raw_actions)
                new_log_probs -= torch.log(1 - actions.pow(2) + 1e-6)
                new_log_probs = new_log_probs.sum(dim=-1, keepdim=True)

                # 새 value
                new_values = self.controller.critic(obs)

                # PPO Loss
                ratio = torch.exp(new_log_probs - old_log_probs)
                surr1 = ratio * advantages
                surr2 = torch.clamp(ratio, 1 - self.config.clip_epsilon, 1 + self.config.clip_epsilon) * advantages
                actor_loss = -torch.min(surr1, surr2).mean()

                # Value Loss
                critic_loss = 0.5 * ((new_values - returns) ** 2).mean()

                # Entropy
                entropy = dist.entropy().mean()

                # Total Loss
                loss = actor_loss + self.config.value_coef * critic_loss - self.config.entropy_coef * entropy

                # 업데이트
                self.controller.actor_optimizer.zero_grad()
                self.controller.critic_optimizer.zero_grad()
                loss.backward()

                torch.nn.utils.clip_grad_norm_(self.controller.actor.parameters(), self.config.max_grad_norm)
                torch.nn.utils.clip_grad_norm_(self.controller.critic.parameters(), self.config.max_grad_norm)

                self.controller.actor_optimizer.step()
                self.controller.critic_optimizer.step()

                total_actor_loss += actor_loss.item()
                total_critic_loss += critic_loss.item()
                total_entropy += entropy.item()
                num_updates += 1

        return {
            "actor_loss": total_actor_loss / num_updates,
            "critic_loss": total_critic_loss / num_updates,
            "entropy": total_entropy / num_updates,
        }

    def train(self) -> Dict[str, List[float]]:
        """전체 학습 실행"""
        logger.info(f"Starting PPO training on {self.device}")
        logger.info(f"Total frames: {self.config.total_frames:,}")

        num_iterations = self.config.total_frames // self.config.frames_per_batch
        steps_per_rollout = self.config.frames_per_batch // self.config.env_batch_size

        for iteration in range(num_iterations):
            # 롤아웃 수집
            batch = self.collect_rollout(steps_per_rollout)
            self.total_frames += self.config.frames_per_batch

            # GAE 계산
            batch = self.compute_advantages(batch)

            # 업데이트
            losses = self.update(batch)

            # 이력 저장
            self.history["actor_loss"].append(losses["actor_loss"])
            self.history["critic_loss"].append(losses["critic_loss"])
            self.history["entropy"].append(losses["entropy"])
            self.history["frames"].append(self.total_frames)

            # 로깅
            if iteration % 10 == 0:
                avg_reward = np.mean(self.history["episode_reward"][-100:]) if self.history["episode_reward"] else 0
                logger.info(
                    f"Iteration {iteration}/{num_iterations} | "
                    f"Frames: {self.total_frames:,} | "
                    f"Episodes: {self.episode_count} | "
                    f"Avg Reward: {avg_reward:.2f} | "
                    f"Actor Loss: {losses['actor_loss']:.4f} | "
                    f"Critic Loss: {losses['critic_loss']:.4f}"
                )

            # 체크포인트 저장
            if self.total_frames % self.config.save_interval == 0:
                self.save_checkpoint()

        # 최종 저장
        self.save_checkpoint()
        logger.info("Training complete!")

        return self.history

    def save_checkpoint(self):
        """체크포인트 저장"""
        checkpoint_dir = Path(self.config.checkpoint_dir)
        checkpoint_dir.mkdir(parents=True, exist_ok=True)

        path = checkpoint_dir / f"{self.config.experiment_name}.pt"
        self.controller.save(str(path))

        # 이력 저장
        history_path = checkpoint_dir / f"{self.config.experiment_name}_history.json"
        with open(history_path, 'w') as f:
            json.dump(self.history, f, indent=2)

        logger.info(f"Checkpoint saved to {path}")


def main():
    """메인 학습 실행"""
    parser = argparse.ArgumentParser(description="PPO 강화학습 제어기 학습")
    parser.add_argument("--total-frames", type=int, default=1_000_000)
    parser.add_argument("--frames-per-batch", type=int, default=4096)
    parser.add_argument("--experiment", type=str, default="ppo_controller_v1")
    args = parser.parse_args()

    config = RLTrainingConfig(
        total_frames=args.total_frames,
        frames_per_batch=args.frames_per_batch,
        experiment_name=args.experiment,
    )

    trainer = PPOTrainer(config)
    history = trainer.train()

    logger.info(f"Final episode reward: {np.mean(history['episode_reward'][-100:]):.2f}")


if __name__ == "__main__":
    main()
