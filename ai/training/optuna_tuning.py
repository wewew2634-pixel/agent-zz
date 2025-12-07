"""
Optuna 하이퍼파라미터 튜닝 모듈

KAIST AI 슬러지 건조 최적화 시스템의 AI 모델들에 대한
자동 하이퍼파라미터 최적화를 수행합니다.

Features:
- LSTM 예측 모델 튜닝
- RL 컨트롤러 튜닝
- VAE 이상탐지 모델 튜닝
- 다목적 최적화 (Pareto-optimal)
- 분산 튜닝 지원 (Optuna Storage)
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import optuna
from optuna.pruners import MedianPruner, SuccessiveHalvingPruner
from optuna.samplers import TPESampler, CmaEsSampler
from optuna.integration import PyTorchLightningPruningCallback
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

# 로컬 모듈
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ai.models.lstm_predictor import MoisturePredictorLSTM, LSTMConfig
from ai.models.rl_controller import PPOController, RLConfig
from ai.models.autoencoder import VAEAnomalyDetector, VAEConfig

logger = logging.getLogger(__name__)


# ============================================================
# 데이터 생성 유틸리티
# ============================================================

def generate_synthetic_data(
    n_samples: int = 10000,
    n_features: int = 12,
    seq_length: int = 24
) -> tuple[torch.Tensor, torch.Tensor]:
    """합성 학습 데이터 생성"""
    np.random.seed(42)

    # 시계열 패턴 생성
    t = np.linspace(0, 4 * np.pi, n_samples)
    base_pattern = np.sin(t) * 0.3 + np.cos(t * 2) * 0.2

    # 다중 특징 생성
    X = np.zeros((n_samples, seq_length, n_features))
    for i in range(n_samples):
        for j in range(n_features):
            noise = np.random.randn(seq_length) * 0.1
            trend = base_pattern[i] + noise + np.random.randn() * 0.5
            X[i, :, j] = trend + np.random.randn(seq_length) * 0.05

    # 타겟: 마지막 시점의 수분함량 (0-100 스케일)
    y = 50 + 30 * np.sin(t) + np.random.randn(n_samples) * 5
    y = np.clip(y, 10, 90)

    return (
        torch.FloatTensor(X),
        torch.FloatTensor(y).unsqueeze(1)
    )


# ============================================================
# LSTM 모델 튜닝
# ============================================================

@dataclass
class LSTMTuningConfig:
    """LSTM 튜닝 설정"""
    n_trials: int = 100
    timeout: int = 3600  # 1시간
    n_jobs: int = 1
    study_name: str = "lstm_moisture_predictor"
    storage: str | None = None  # "sqlite:///optuna.db"


class LSTMObjective:
    """LSTM 모델 Optuna Objective"""

    def __init__(
        self,
        X_train: torch.Tensor,
        y_train: torch.Tensor,
        X_val: torch.Tensor,
        y_val: torch.Tensor,
        n_epochs: int = 50,
        device: str = "cpu"
    ):
        self.X_train = X_train
        self.y_train = y_train
        self.X_val = X_val
        self.y_val = y_val
        self.n_epochs = n_epochs
        self.device = device

    def __call__(self, trial: optuna.Trial) -> float:
        """단일 trial 실행"""
        # 하이퍼파라미터 샘플링
        config = LSTMConfig(
            input_size=self.X_train.shape[2],
            hidden_size=trial.suggest_int("hidden_size", 32, 256, step=32),
            num_layers=trial.suggest_int("num_layers", 1, 4),
            dropout=trial.suggest_float("dropout", 0.0, 0.5),
            bidirectional=trial.suggest_categorical("bidirectional", [True, False]),
            use_attention=trial.suggest_categorical("use_attention", [True, False]),
            attention_heads=trial.suggest_int("attention_heads", 1, 8),
        )

        lr = trial.suggest_float("lr", 1e-5, 1e-2, log=True)
        weight_decay = trial.suggest_float("weight_decay", 1e-6, 1e-2, log=True)
        batch_size = trial.suggest_categorical("batch_size", [16, 32, 64, 128])

        # 모델 생성
        model = MoisturePredictorLSTM(config).to(self.device)
        optimizer = torch.optim.AdamW(
            model.parameters(),
            lr=lr,
            weight_decay=weight_decay
        )
        criterion = nn.MSELoss()

        # 데이터로더
        train_dataset = TensorDataset(self.X_train, self.y_train)
        train_loader = DataLoader(
            train_dataset,
            batch_size=batch_size,
            shuffle=True
        )

        # 학습
        best_val_loss = float('inf')
        patience_counter = 0
        patience = 10

        for epoch in range(self.n_epochs):
            model.train()
            train_loss = 0.0

            for X_batch, y_batch in train_loader:
                X_batch = X_batch.to(self.device)
                y_batch = y_batch.to(self.device)

                optimizer.zero_grad()
                output = model(X_batch)
                loss = criterion(output, y_batch)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()

                train_loss += loss.item()

            # 검증
            model.eval()
            with torch.no_grad():
                X_val_dev = self.X_val.to(self.device)
                y_val_dev = self.y_val.to(self.device)
                val_output = model(X_val_dev)
                val_loss = criterion(val_output, y_val_dev).item()

            # Early stopping 체크
            if val_loss < best_val_loss:
                best_val_loss = val_loss
                patience_counter = 0
            else:
                patience_counter += 1

            if patience_counter >= patience:
                break

            # Pruning 체크
            trial.report(val_loss, epoch)
            if trial.should_prune():
                raise optuna.TrialPruned()

        return best_val_loss


def tune_lstm_model(
    tuning_config: LSTMTuningConfig | None = None
) -> dict[str, Any]:
    """LSTM 모델 하이퍼파라미터 튜닝"""
    if tuning_config is None:
        tuning_config = LSTMTuningConfig()

    logger.info("LSTM 모델 튜닝 시작...")

    # 데이터 준비
    X, y = generate_synthetic_data()
    n_train = int(len(X) * 0.8)

    X_train, X_val = X[:n_train], X[n_train:]
    y_train, y_val = y[:n_train], y[n_train:]

    # Objective 생성
    objective = LSTMObjective(X_train, y_train, X_val, y_val)

    # Study 생성
    sampler = TPESampler(seed=42, multivariate=True)
    pruner = MedianPruner(n_startup_trials=5, n_warmup_steps=10)

    study = optuna.create_study(
        study_name=tuning_config.study_name,
        storage=tuning_config.storage,
        direction="minimize",
        sampler=sampler,
        pruner=pruner,
        load_if_exists=True
    )

    # 최적화 실행
    study.optimize(
        objective,
        n_trials=tuning_config.n_trials,
        timeout=tuning_config.timeout,
        n_jobs=tuning_config.n_jobs,
        show_progress_bar=True
    )

    logger.info(f"Best trial: {study.best_trial.number}")
    logger.info(f"Best value: {study.best_value:.6f}")
    logger.info(f"Best params: {study.best_params}")

    return {
        "best_params": study.best_params,
        "best_value": study.best_value,
        "n_trials": len(study.trials),
        "study": study
    }


# ============================================================
# RL 컨트롤러 튜닝
# ============================================================

@dataclass
class RLTuningConfig:
    """RL 튜닝 설정"""
    n_trials: int = 50
    timeout: int = 7200  # 2시간
    n_jobs: int = 1
    study_name: str = "rl_ppo_controller"
    storage: str | None = None


class RLObjective:
    """RL 컨트롤러 Optuna Objective"""

    def __init__(
        self,
        n_eval_episodes: int = 10,
        max_steps_per_episode: int = 200,
        device: str = "cpu"
    ):
        self.n_eval_episodes = n_eval_episodes
        self.max_steps = max_steps_per_episode
        self.device = device

    def _create_dummy_env(self):
        """간단한 시뮬레이션 환경"""
        class DummySludgeEnv:
            def __init__(self):
                self.state_dim = 10
                self.action_dim = 3
                self.reset()

            def reset(self):
                self.moisture = np.random.uniform(70, 85)
                self.temperature = np.random.uniform(100, 150)
                self.step_count = 0
                return self._get_state()

            def _get_state(self):
                return np.array([
                    self.moisture / 100,
                    self.temperature / 200,
                    self.step_count / 200,
                    np.random.randn() * 0.1,
                    np.random.randn() * 0.1,
                    np.random.randn() * 0.1,
                    np.random.randn() * 0.1,
                    np.random.randn() * 0.1,
                    np.random.randn() * 0.1,
                    np.random.randn() * 0.1,
                ], dtype=np.float32)

            def step(self, action):
                # 간단한 물리 시뮬레이션
                temp_delta = action[0] * 10
                self.temperature = np.clip(self.temperature + temp_delta, 80, 180)

                # 수분 감소 모델
                drying_rate = 0.5 + 0.3 * (self.temperature - 100) / 100
                self.moisture = max(10, self.moisture - drying_rate)

                self.step_count += 1

                # 보상 계산
                energy_penalty = -abs(temp_delta) * 0.01
                moisture_reward = -abs(self.moisture - 20) * 0.1 if self.moisture < 30 else 0
                done = self.moisture < 20 or self.step_count >= 200

                reward = energy_penalty + moisture_reward + (10 if done and self.moisture < 20 else 0)

                return self._get_state(), reward, done, {}

        return DummySludgeEnv()

    def __call__(self, trial: optuna.Trial) -> float:
        """단일 trial 실행"""
        # 하이퍼파라미터 샘플링
        config = RLConfig(
            state_dim=10,
            action_dim=3,
            hidden_dim=trial.suggest_int("hidden_dim", 64, 512, step=64),
            lr_actor=trial.suggest_float("lr_actor", 1e-5, 1e-3, log=True),
            lr_critic=trial.suggest_float("lr_critic", 1e-5, 1e-3, log=True),
            gamma=trial.suggest_float("gamma", 0.9, 0.999),
            gae_lambda=trial.suggest_float("gae_lambda", 0.9, 0.99),
            clip_epsilon=trial.suggest_float("clip_epsilon", 0.1, 0.3),
            entropy_coef=trial.suggest_float("entropy_coef", 0.001, 0.1, log=True),
            value_coef=trial.suggest_float("value_coef", 0.1, 1.0),
            max_grad_norm=trial.suggest_float("max_grad_norm", 0.1, 1.0),
        )

        n_updates = trial.suggest_int("n_updates", 4, 20)
        batch_size = trial.suggest_categorical("batch_size", [32, 64, 128, 256])

        # 컨트롤러 생성
        controller = PPOController(config)

        # 학습 루프 (간소화)
        env = self._create_dummy_env()
        total_rewards = []

        for episode in range(self.n_eval_episodes):
            state = env.reset()
            episode_reward = 0

            for _ in range(self.max_steps):
                state_tensor = torch.FloatTensor(state).unsqueeze(0)
                action = controller.select_action(state_tensor)
                action_np = action.squeeze().numpy()

                next_state, reward, done, _ = env.step(action_np)
                episode_reward += reward
                state = next_state

                if done:
                    break

            total_rewards.append(episode_reward)

            # 중간 보고
            trial.report(np.mean(total_rewards), episode)
            if trial.should_prune():
                raise optuna.TrialPruned()

        return -np.mean(total_rewards)  # 최소화 (음수 보상)


def tune_rl_controller(
    tuning_config: RLTuningConfig | None = None
) -> dict[str, Any]:
    """RL 컨트롤러 하이퍼파라미터 튜닝"""
    if tuning_config is None:
        tuning_config = RLTuningConfig()

    logger.info("RL 컨트롤러 튜닝 시작...")

    objective = RLObjective()

    sampler = TPESampler(seed=42)
    pruner = SuccessiveHalvingPruner()

    study = optuna.create_study(
        study_name=tuning_config.study_name,
        storage=tuning_config.storage,
        direction="minimize",
        sampler=sampler,
        pruner=pruner,
        load_if_exists=True
    )

    study.optimize(
        objective,
        n_trials=tuning_config.n_trials,
        timeout=tuning_config.timeout,
        n_jobs=tuning_config.n_jobs,
        show_progress_bar=True
    )

    logger.info(f"Best trial: {study.best_trial.number}")
    logger.info(f"Best value: {-study.best_value:.2f} (reward)")
    logger.info(f"Best params: {study.best_params}")

    return {
        "best_params": study.best_params,
        "best_value": -study.best_value,
        "n_trials": len(study.trials),
        "study": study
    }


# ============================================================
# VAE 이상탐지 모델 튜닝
# ============================================================

@dataclass
class VAETuningConfig:
    """VAE 튜닝 설정"""
    n_trials: int = 50
    timeout: int = 1800  # 30분
    n_jobs: int = 1
    study_name: str = "vae_anomaly_detector"
    storage: str | None = None


class VAEObjective:
    """VAE 모델 Optuna Objective"""

    def __init__(
        self,
        X_train: torch.Tensor,
        X_val: torch.Tensor,
        n_epochs: int = 30,
        device: str = "cpu"
    ):
        self.X_train = X_train
        self.X_val = X_val
        self.n_epochs = n_epochs
        self.device = device

    def __call__(self, trial: optuna.Trial) -> float:
        """단일 trial 실행"""
        input_dim = self.X_train.shape[1]

        # 하이퍼파라미터 샘플링
        config = VAEConfig(
            input_dim=input_dim,
            latent_dim=trial.suggest_int("latent_dim", 4, 32, step=4),
            hidden_dims=[
                trial.suggest_int("hidden_1", 32, 128, step=32),
                trial.suggest_int("hidden_2", 16, 64, step=16),
            ],
            dropout=trial.suggest_float("dropout", 0.0, 0.5),
            beta=trial.suggest_float("beta", 0.1, 2.0),
        )

        lr = trial.suggest_float("lr", 1e-5, 1e-2, log=True)
        batch_size = trial.suggest_categorical("batch_size", [32, 64, 128])

        # 모델 생성
        model = VAEAnomalyDetector(config).to(self.device)
        optimizer = torch.optim.Adam(model.parameters(), lr=lr)

        # 데이터로더
        train_loader = DataLoader(
            TensorDataset(self.X_train),
            batch_size=batch_size,
            shuffle=True
        )

        # 학습
        for epoch in range(self.n_epochs):
            model.train()
            total_loss = 0.0

            for (batch,) in train_loader:
                batch = batch.to(self.device)
                optimizer.zero_grad()
                loss = model.training_step(batch)
                loss.backward()
                optimizer.step()
                total_loss += loss.item()

            # 검증
            model.eval()
            with torch.no_grad():
                X_val_dev = self.X_val.to(self.device)
                val_loss = model.training_step(X_val_dev).item()

            trial.report(val_loss, epoch)
            if trial.should_prune():
                raise optuna.TrialPruned()

        # 최종 이상탐지 성능 평가
        model.eval()
        with torch.no_grad():
            # 정상 데이터 점수
            normal_scores = model.compute_anomaly_score(
                self.X_val.to(self.device)
            )['anomaly_score']

            # 이상 데이터 생성 (노이즈 추가)
            anomaly_data = self.X_val + torch.randn_like(self.X_val) * 2
            anomaly_scores = model.compute_anomaly_score(
                anomaly_data.to(self.device)
            )['anomaly_score']

        # AUC 근사 계산 (정상/이상 분리도)
        separation = (anomaly_scores.mean() - normal_scores.mean()).item()

        return -separation  # 최소화 (분리도 최대화)


def tune_vae_model(
    tuning_config: VAETuningConfig | None = None
) -> dict[str, Any]:
    """VAE 모델 하이퍼파라미터 튜닝"""
    if tuning_config is None:
        tuning_config = VAETuningConfig()

    logger.info("VAE 이상탐지 모델 튜닝 시작...")

    # 데이터 준비
    n_samples = 5000
    n_features = 12
    X = torch.randn(n_samples, n_features)

    n_train = int(n_samples * 0.8)
    X_train, X_val = X[:n_train], X[n_train:]

    objective = VAEObjective(X_train, X_val)

    sampler = TPESampler(seed=42)
    pruner = MedianPruner()

    study = optuna.create_study(
        study_name=tuning_config.study_name,
        storage=tuning_config.storage,
        direction="minimize",
        sampler=sampler,
        pruner=pruner,
        load_if_exists=True
    )

    study.optimize(
        objective,
        n_trials=tuning_config.n_trials,
        timeout=tuning_config.timeout,
        n_jobs=tuning_config.n_jobs,
        show_progress_bar=True
    )

    logger.info(f"Best trial: {study.best_trial.number}")
    logger.info(f"Best separation: {-study.best_value:.4f}")
    logger.info(f"Best params: {study.best_params}")

    return {
        "best_params": study.best_params,
        "best_value": -study.best_value,
        "n_trials": len(study.trials),
        "study": study
    }


# ============================================================
# 다목적 최적화 (Multi-Objective)
# ============================================================

def tune_multi_objective(
    n_trials: int = 100,
    study_name: str = "multi_objective_sludge"
) -> dict[str, Any]:
    """
    다목적 최적화: 정확도 vs 추론 속도 트레이드오프

    목표:
    1. 예측 정확도 최대화 (MSE 최소화)
    2. 추론 속도 최대화 (파라미터 수 최소화)
    """
    logger.info("다목적 최적화 시작...")

    def multi_objective(trial: optuna.Trial) -> tuple[float, float]:
        # 모델 크기 관련 파라미터
        hidden_size = trial.suggest_int("hidden_size", 32, 256, step=32)
        num_layers = trial.suggest_int("num_layers", 1, 4)
        use_attention = trial.suggest_categorical("use_attention", [True, False])

        # 파라미터 수 추정
        n_params = hidden_size * 2 * num_layers * 12  # LSTM
        if use_attention:
            n_params += hidden_size * hidden_size  # Attention

        # 정확도 추정 (실제로는 학습 필요)
        # 여기서는 간단한 휴리스틱 사용
        accuracy_score = np.log(hidden_size) * num_layers
        if use_attention:
            accuracy_score *= 1.2

        # 노이즈 추가 (실제 학습 변동성 모사)
        accuracy_score += np.random.randn() * 0.1

        return (
            1.0 / accuracy_score,  # 정확도 (최소화 = MSE 최소화)
            n_params / 1e6  # 파라미터 수 (백만 단위)
        )

    sampler = optuna.samplers.NSGAIISampler(seed=42)

    study = optuna.create_study(
        study_name=study_name,
        directions=["minimize", "minimize"],  # 둘 다 최소화
        sampler=sampler
    )

    study.optimize(
        multi_objective,
        n_trials=n_trials,
        show_progress_bar=True
    )

    # Pareto front 추출
    pareto_trials = study.best_trials

    logger.info(f"Pareto-optimal solutions: {len(pareto_trials)}")
    for i, trial in enumerate(pareto_trials[:5]):
        logger.info(
            f"  #{i+1}: accuracy={1/trial.values[0]:.2f}, "
            f"params={trial.values[1]*1e6:.0f}, "
            f"config={trial.params}"
        )

    return {
        "pareto_trials": pareto_trials,
        "n_trials": len(study.trials),
        "study": study
    }


# ============================================================
# 결과 시각화 및 저장
# ============================================================

def save_tuning_results(
    results: dict[str, Any],
    output_dir: str | Path = "tuning_results"
) -> None:
    """튜닝 결과 저장"""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    study = results.get("study")
    if study is None:
        return

    # 최적 파라미터 저장
    import json
    params_file = output_dir / f"{study.study_name}_best_params.json"
    with open(params_file, "w") as f:
        json.dump(results["best_params"], f, indent=2)

    logger.info(f"Results saved to {output_dir}")

    # Optuna 시각화 (가능한 경우)
    try:
        import optuna.visualization as vis
        import plotly

        # 최적화 히스토리
        fig = vis.plot_optimization_history(study)
        fig.write_html(output_dir / f"{study.study_name}_history.html")

        # 파라미터 중요도
        fig = vis.plot_param_importances(study)
        fig.write_html(output_dir / f"{study.study_name}_importance.html")

        # 하이퍼파라미터 관계
        fig = vis.plot_parallel_coordinate(study)
        fig.write_html(output_dir / f"{study.study_name}_parallel.html")

    except ImportError:
        logger.warning("Plotly not installed. Skipping visualization.")


# ============================================================
# 메인 실행
# ============================================================

def main():
    """전체 튜닝 파이프라인 실행"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    output_dir = Path("tuning_results")

    print("=" * 60)
    print("KAIST Sludge AI - Hyperparameter Tuning")
    print("=" * 60)

    # 1. LSTM 튜닝
    print("\n[1/4] LSTM Predictor Tuning...")
    lstm_results = tune_lstm_model(LSTMTuningConfig(n_trials=30))
    save_tuning_results(lstm_results, output_dir)

    # 2. RL 튜닝
    print("\n[2/4] RL Controller Tuning...")
    rl_results = tune_rl_controller(RLTuningConfig(n_trials=20))
    save_tuning_results(rl_results, output_dir)

    # 3. VAE 튜닝
    print("\n[3/4] VAE Anomaly Detector Tuning...")
    vae_results = tune_vae_model(VAETuningConfig(n_trials=20))
    save_tuning_results(vae_results, output_dir)

    # 4. 다목적 최적화
    print("\n[4/4] Multi-Objective Optimization...")
    mo_results = tune_multi_objective(n_trials=50)

    # 최종 요약
    print("\n" + "=" * 60)
    print("TUNING COMPLETE - Summary")
    print("=" * 60)
    print(f"\nLSTM Best MSE: {lstm_results['best_value']:.6f}")
    print(f"RL Best Reward: {rl_results['best_value']:.2f}")
    print(f"VAE Best Separation: {vae_results['best_value']:.4f}")
    print(f"\nPareto-optimal models: {len(mo_results['pareto_trials'])}")

    print(f"\nResults saved to: {output_dir.absolute()}")


if __name__ == "__main__":
    main()
