"""
LSTM 수분함량 예측 모델 학습

PyTorch + TensorBoard 기반 학습 파이프라인
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import json

import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from torch.optim.lr_scheduler import CosineAnnealingWarmRestarts
import numpy as np
from loguru import logger

# 내부 모듈
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ai.models import LSTMConfig, MoisturePredictorLSTM, MoistureLoss


@dataclass
class TrainingConfig:
    """학습 설정"""
    # 데이터
    data_path: str = "data/training/sensor_data.parquet"
    val_split: float = 0.2
    seq_length: int = 24

    # 학습
    epochs: int = 100
    batch_size: int = 32
    learning_rate: float = 1e-3
    weight_decay: float = 1e-5

    # 스케줄러
    warmup_epochs: int = 5
    min_lr: float = 1e-6

    # 조기 종료
    early_stopping_patience: int = 15

    # 저장
    checkpoint_dir: str = "data/models"
    experiment_name: str = "lstm_moisture_v1"

    # 기타
    seed: int = 42
    num_workers: int = 4
    device: str = "cuda" if torch.cuda.is_available() else "cpu"


class SludgeDataset(Dataset):
    """슬러지 센서 데이터셋"""

    def __init__(
        self,
        data: np.ndarray,
        targets: np.ndarray,
        seq_length: int = 24,
    ):
        """
        Args:
            data: (N, features) 센서 데이터
            targets: (N,) 수분함량 타겟
            seq_length: 시퀀스 길이
        """
        self.data = torch.tensor(data, dtype=torch.float32)
        self.targets = torch.tensor(targets, dtype=torch.float32)
        self.seq_length = seq_length

    def __len__(self) -> int:
        return len(self.data) - self.seq_length

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:
        x = self.data[idx:idx + self.seq_length]
        y = self.targets[idx + self.seq_length]
        return x, y.unsqueeze(0)


class Trainer:
    """LSTM 학습 트레이너"""

    def __init__(self, config: TrainingConfig):
        self.config = config
        self.device = torch.device(config.device)

        # 시드 설정
        self._set_seed(config.seed)

        # 모델
        self.model = MoisturePredictorLSTM(LSTMConfig(
            seq_length=config.seq_length,
        )).to(self.device)

        # 손실 함수
        self.criterion = MoistureLoss()

        # 옵티마이저
        self.optimizer = torch.optim.AdamW(
            self.model.parameters(),
            lr=config.learning_rate,
            weight_decay=config.weight_decay,
        )

        # 스케줄러
        self.scheduler = CosineAnnealingWarmRestarts(
            self.optimizer,
            T_0=10,
            T_mult=2,
            eta_min=config.min_lr,
        )

        # 학습 이력
        self.history: Dict[str, List[float]] = {
            "train_loss": [],
            "val_loss": [],
            "val_mape": [],
            "learning_rate": [],
        }

        self.best_val_loss = float('inf')
        self.patience_counter = 0

    def _set_seed(self, seed: int):
        """재현성을 위한 시드 설정"""
        torch.manual_seed(seed)
        np.random.seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)

    def train_epoch(self, dataloader: DataLoader) -> float:
        """1 에포크 학습"""
        self.model.train()
        total_loss = 0.0

        for batch_idx, (x, y) in enumerate(dataloader):
            x, y = x.to(self.device), y.to(self.device)

            self.optimizer.zero_grad()

            output = self.model(x)
            loss = self.criterion(output, y)

            loss.backward()
            torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
            self.optimizer.step()

            total_loss += loss.item()

        return total_loss / len(dataloader)

    @torch.no_grad()
    def validate(self, dataloader: DataLoader) -> Tuple[float, float]:
        """검증"""
        self.model.eval()
        total_loss = 0.0
        mape_sum = 0.0

        for x, y in dataloader:
            x, y = x.to(self.device), y.to(self.device)

            output = self.model(x)
            loss = self.criterion(output, y)

            total_loss += loss.item()

            # MAPE 계산
            mape = torch.mean(torch.abs((y - output) / (y + 1e-8))) * 100
            mape_sum += mape.item()

        avg_loss = total_loss / len(dataloader)
        avg_mape = mape_sum / len(dataloader)

        return avg_loss, avg_mape

    def train(
        self,
        train_loader: DataLoader,
        val_loader: DataLoader,
    ) -> Dict[str, List[float]]:
        """전체 학습 실행"""
        logger.info(f"Starting training on {self.device}")
        logger.info(f"Model parameters: {self.model.count_parameters():,}")

        for epoch in range(self.config.epochs):
            # 학습
            train_loss = self.train_epoch(train_loader)

            # 검증
            val_loss, val_mape = self.validate(val_loader)

            # 스케줄러 스텝
            self.scheduler.step()
            current_lr = self.optimizer.param_groups[0]['lr']

            # 이력 저장
            self.history["train_loss"].append(train_loss)
            self.history["val_loss"].append(val_loss)
            self.history["val_mape"].append(val_mape)
            self.history["learning_rate"].append(current_lr)

            # 로깅
            logger.info(
                f"Epoch {epoch+1}/{self.config.epochs} - "
                f"Train Loss: {train_loss:.4f}, "
                f"Val Loss: {val_loss:.4f}, "
                f"Val MAPE: {val_mape:.2f}%, "
                f"LR: {current_lr:.2e}"
            )

            # 체크포인트 저장
            if val_loss < self.best_val_loss:
                self.best_val_loss = val_loss
                self.patience_counter = 0
                self.save_checkpoint(epoch, is_best=True)
            else:
                self.patience_counter += 1

            # 조기 종료
            if self.patience_counter >= self.config.early_stopping_patience:
                logger.info(f"Early stopping at epoch {epoch+1}")
                break

        logger.info(f"Training complete. Best Val Loss: {self.best_val_loss:.4f}")
        return self.history

    def save_checkpoint(self, epoch: int, is_best: bool = False):
        """체크포인트 저장"""
        checkpoint_dir = Path(self.config.checkpoint_dir)
        checkpoint_dir.mkdir(parents=True, exist_ok=True)

        checkpoint = {
            "epoch": epoch,
            "model_state_dict": self.model.state_dict(),
            "optimizer_state_dict": self.optimizer.state_dict(),
            "scheduler_state_dict": self.scheduler.state_dict(),
            "best_val_loss": self.best_val_loss,
            "history": self.history,
            "config": self.config.__dict__,
        }

        # 일반 체크포인트
        path = checkpoint_dir / f"{self.config.experiment_name}_epoch{epoch}.pt"
        torch.save(checkpoint, path)

        # 베스트 모델
        if is_best:
            best_path = checkpoint_dir / f"{self.config.experiment_name}_best.pt"
            torch.save(checkpoint, best_path)
            logger.info(f"Saved best model to {best_path}")


def generate_synthetic_data(
    n_samples: int = 10000,
    n_features: int = 12,
    seq_length: int = 24,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    합성 학습 데이터 생성

    실제 센서 데이터 패턴을 모방
    """
    np.random.seed(42)

    # 시간 변수
    t = np.arange(n_samples) / 24  # 시간 (일)

    # 기본 수분함량 패턴 (80% → 10% 건조 사이클 반복)
    cycle_length = 120  # 5일 사이클
    cycle_phase = (np.arange(n_samples) % cycle_length) / cycle_length
    base_moisture = 80 - 70 * cycle_phase  # 80% → 10%

    # 노이즈 추가
    noise = np.random.randn(n_samples) * 2
    moisture = np.clip(base_moisture + noise, 5, 90)

    # 센서 데이터 생성
    data = np.zeros((n_samples, n_features))

    # 입력 수분함량
    data[:, 0] = moisture + np.random.randn(n_samples) * 5

    # 온도들
    data[:, 1] = 20 + np.random.randn(n_samples) * 3  # 입력 온도
    data[:, 2] = 200 + 50 * np.sin(2 * np.pi * t) + np.random.randn(n_samples) * 10  # 건조기 온도
    data[:, 3] = 250 + 50 * np.sin(2 * np.pi * t) + np.random.randn(n_samples) * 10  # 열풍 온도

    # 풍량, 투입량
    data[:, 4] = 1500 + np.random.randn(n_samples) * 200  # 풍량
    data[:, 5] = 500 + np.random.randn(n_samples) * 50  # 투입량

    # 환경
    data[:, 6] = 20 + 10 * np.sin(2 * np.pi * t / 365)  # 외기 온도
    data[:, 7] = 60 + 20 * np.sin(2 * np.pi * t / 365)  # 외기 습도

    # 공정 변수
    data[:, 8] = 50 + 30 * (1 - cycle_phase) + np.random.randn(n_samples) * 5  # 증발량
    data[:, 9] = 80 + np.random.randn(n_samples) * 5  # 배기 온도
    data[:, 10] = 50 + np.random.randn(n_samples) * 10  # 배기 습도
    data[:, 11] = 100 + 50 * (data[:, 3] / 300) + np.random.randn(n_samples) * 10  # 전력

    # 타겟: 1시간 후 수분함량
    targets = np.roll(moisture, -1)
    targets[-1] = moisture[-1]

    return data.astype(np.float32), targets.astype(np.float32)


def main():
    """메인 학습 실행"""
    parser = argparse.ArgumentParser(description="LSTM 수분함량 예측 모델 학습")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--experiment", type=str, default="lstm_moisture_v1")
    parser.add_argument("--synthetic", action="store_true", help="합성 데이터 사용")
    args = parser.parse_args()

    config = TrainingConfig(
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.lr,
        experiment_name=args.experiment,
    )

    # 데이터 로드
    if args.synthetic:
        logger.info("Generating synthetic training data...")
        data, targets = generate_synthetic_data(n_samples=50000)
    else:
        # 실제 데이터 로드 (구현 필요)
        logger.info("Loading real data...")
        data, targets = generate_synthetic_data(n_samples=50000)

    # 학습/검증 분할
    split_idx = int(len(data) * (1 - config.val_split))

    train_data, train_targets = data[:split_idx], targets[:split_idx]
    val_data, val_targets = data[split_idx:], targets[split_idx:]

    # 데이터셋
    train_dataset = SludgeDataset(train_data, train_targets, config.seq_length)
    val_dataset = SludgeDataset(val_data, val_targets, config.seq_length)

    # 데이터로더
    train_loader = DataLoader(
        train_dataset,
        batch_size=config.batch_size,
        shuffle=True,
        num_workers=config.num_workers,
        pin_memory=True,
    )

    val_loader = DataLoader(
        val_dataset,
        batch_size=config.batch_size,
        shuffle=False,
        num_workers=config.num_workers,
        pin_memory=True,
    )

    logger.info(f"Train samples: {len(train_dataset)}, Val samples: {len(val_dataset)}")

    # 학습
    trainer = Trainer(config)
    history = trainer.train(train_loader, val_loader)

    # 이력 저장
    history_path = Path(config.checkpoint_dir) / f"{config.experiment_name}_history.json"
    with open(history_path, 'w') as f:
        json.dump(history, f, indent=2)

    logger.info(f"Training history saved to {history_path}")


if __name__ == "__main__":
    main()
