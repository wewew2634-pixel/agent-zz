"""
VAE 이상탐지 모델 학습

정상 운전 데이터로 학습하여 이상 패턴 탐지
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List, Tuple
from dataclasses import dataclass
import json

import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
import numpy as np
from loguru import logger

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ai.models import VAEConfig, SludgeVAE


@dataclass
class VAETrainingConfig:
    """VAE 학습 설정"""
    # 데이터
    data_path: str = "data/training/normal_data.parquet"
    val_split: float = 0.2

    # 학습
    epochs: int = 100
    batch_size: int = 64
    learning_rate: float = 1e-3
    weight_decay: float = 1e-5
    beta: float = 1.0  # KL weight

    # 조기 종료
    early_stopping_patience: int = 20

    # 저장
    checkpoint_dir: str = "data/models"
    experiment_name: str = "vae_anomaly_v1"

    # 기타
    seed: int = 42
    device: str = "cuda" if torch.cuda.is_available() else "cpu"


class NormalDataset(Dataset):
    """정상 운전 데이터셋"""

    def __init__(self, data: np.ndarray):
        self.data = torch.tensor(data, dtype=torch.float32)

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, idx: int) -> torch.Tensor:
        return self.data[idx]


class VAETrainer:
    """VAE 학습 트레이너"""

    def __init__(self, config: VAETrainingConfig):
        self.config = config
        self.device = torch.device(config.device)

        torch.manual_seed(config.seed)
        np.random.seed(config.seed)

        # 모델
        vae_config = VAEConfig(beta=config.beta)
        self.model = SludgeVAE(vae_config).to(self.device)

        # 옵티마이저
        self.optimizer = torch.optim.AdamW(
            self.model.parameters(),
            lr=config.learning_rate,
            weight_decay=config.weight_decay,
        )

        # 스케줄러
        self.scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            self.optimizer, mode='min', factor=0.5, patience=10
        )

        # 이력
        self.history: Dict[str, List[float]] = {
            "train_loss": [],
            "train_recon": [],
            "train_kl": [],
            "val_loss": [],
            "val_recon": [],
            "val_kl": [],
        }

        self.best_val_loss = float('inf')
        self.patience_counter = 0

    def train_epoch(self, dataloader: DataLoader) -> Tuple[float, float, float]:
        """1 에포크 학습"""
        self.model.train()
        total_loss = 0
        total_recon = 0
        total_kl = 0

        for batch in dataloader:
            batch = batch.to(self.device)

            self.optimizer.zero_grad()

            output = self.model(batch)
            losses = self.model.compute_loss(batch, output)

            losses["total_loss"].backward()
            self.optimizer.step()

            total_loss += losses["total_loss"].item()
            total_recon += losses["recon_loss"].item()
            total_kl += losses["kl_loss"].item()

        n = len(dataloader)
        return total_loss / n, total_recon / n, total_kl / n

    @torch.no_grad()
    def validate(self, dataloader: DataLoader) -> Tuple[float, float, float]:
        """검증"""
        self.model.eval()
        total_loss = 0
        total_recon = 0
        total_kl = 0

        for batch in dataloader:
            batch = batch.to(self.device)

            output = self.model(batch)
            losses = self.model.compute_loss(batch, output)

            total_loss += losses["total_loss"].item()
            total_recon += losses["recon_loss"].item()
            total_kl += losses["kl_loss"].item()

        n = len(dataloader)
        return total_loss / n, total_recon / n, total_kl / n

    def train(
        self,
        train_loader: DataLoader,
        val_loader: DataLoader,
    ) -> Dict[str, List[float]]:
        """전체 학습"""
        logger.info(f"Starting VAE training on {self.device}")
        logger.info(f"Model parameters: {self.model.count_parameters():,}")

        for epoch in range(self.config.epochs):
            train_loss, train_recon, train_kl = self.train_epoch(train_loader)
            val_loss, val_recon, val_kl = self.validate(val_loader)

            self.scheduler.step(val_loss)

            # 이력 저장
            self.history["train_loss"].append(train_loss)
            self.history["train_recon"].append(train_recon)
            self.history["train_kl"].append(train_kl)
            self.history["val_loss"].append(val_loss)
            self.history["val_recon"].append(val_recon)
            self.history["val_kl"].append(val_kl)

            logger.info(
                f"Epoch {epoch+1}/{self.config.epochs} - "
                f"Train: {train_loss:.4f} (recon: {train_recon:.4f}, kl: {train_kl:.4f}) | "
                f"Val: {val_loss:.4f} (recon: {val_recon:.4f}, kl: {val_kl:.4f})"
            )

            # 체크포인트
            if val_loss < self.best_val_loss:
                self.best_val_loss = val_loss
                self.patience_counter = 0
                self.save_checkpoint(is_best=True)
            else:
                self.patience_counter += 1

            if self.patience_counter >= self.config.early_stopping_patience:
                logger.info(f"Early stopping at epoch {epoch+1}")
                break

        # 임계값 학습
        logger.info("Fitting anomaly thresholds...")
        all_data = torch.cat([batch for batch in train_loader], dim=0).to(self.device)
        self.model.fit_threshold(all_data)

        self.save_checkpoint(is_best=True)
        logger.info(f"Training complete. Best Val Loss: {self.best_val_loss:.4f}")

        return self.history

    def save_checkpoint(self, is_best: bool = False):
        """체크포인트 저장"""
        checkpoint_dir = Path(self.config.checkpoint_dir)
        checkpoint_dir.mkdir(parents=True, exist_ok=True)

        checkpoint = {
            "model_state_dict": self.model.state_dict(),
            "config": self.model.config,
            "recon_mean": self.model.recon_mean,
            "recon_std": self.model.recon_std,
            "kl_mean": self.model.kl_mean,
            "kl_std": self.model.kl_std,
        }

        if is_best:
            path = checkpoint_dir / f"{self.config.experiment_name}_best.pt"
            torch.save(checkpoint, path)
            logger.info(f"Saved best model to {path}")


def generate_normal_data(n_samples: int = 10000, n_features: int = 12) -> np.ndarray:
    """정상 운전 데이터 생성"""
    np.random.seed(42)

    # 정상 범위 내 데이터
    data = np.zeros((n_samples, n_features))

    data[:, 0] = np.random.uniform(75, 85, n_samples)   # 입력 수분함량
    data[:, 1] = np.random.uniform(15, 25, n_samples)   # 입력 온도
    data[:, 2] = np.random.uniform(180, 220, n_samples) # 건조기 온도
    data[:, 3] = np.random.uniform(230, 270, n_samples) # 열풍 온도
    data[:, 4] = np.random.uniform(1300, 1700, n_samples) # 풍량
    data[:, 5] = np.random.uniform(450, 550, n_samples)  # 투입량
    data[:, 6] = np.random.uniform(15, 25, n_samples)    # 외기 온도
    data[:, 7] = np.random.uniform(50, 70, n_samples)    # 외기 습도
    data[:, 8] = np.random.uniform(40, 60, n_samples)    # 증발량
    data[:, 9] = np.random.uniform(70, 90, n_samples)    # 배기 온도
    data[:, 10] = np.random.uniform(40, 60, n_samples)   # 배기 습도
    data[:, 11] = np.random.uniform(80, 120, n_samples)  # 전력

    # 노이즈 추가
    data += np.random.randn(n_samples, n_features) * 0.5

    return data.astype(np.float32)


def main():
    """메인 학습 실행"""
    parser = argparse.ArgumentParser(description="VAE 이상탐지 모델 학습")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--beta", type=float, default=1.0)
    parser.add_argument("--experiment", type=str, default="vae_anomaly_v1")
    args = parser.parse_args()

    config = VAETrainingConfig(
        epochs=args.epochs,
        batch_size=args.batch_size,
        beta=args.beta,
        experiment_name=args.experiment,
    )

    # 데이터 생성
    logger.info("Generating normal training data...")
    data = generate_normal_data(n_samples=20000)

    # 분할
    split_idx = int(len(data) * (1 - config.val_split))
    train_data, val_data = data[:split_idx], data[split_idx:]

    # 데이터셋
    train_dataset = NormalDataset(train_data)
    val_dataset = NormalDataset(val_data)

    train_loader = DataLoader(train_dataset, batch_size=config.batch_size, shuffle=True)
    val_loader = DataLoader(val_dataset, batch_size=config.batch_size, shuffle=False)

    logger.info(f"Train: {len(train_dataset)}, Val: {len(val_dataset)}")

    # 학습
    trainer = VAETrainer(config)
    history = trainer.train(train_loader, val_loader)

    # 이력 저장
    history_path = Path(config.checkpoint_dir) / f"{config.experiment_name}_history.json"
    with open(history_path, 'w') as f:
        json.dump(history, f, indent=2)


if __name__ == "__main__":
    main()
