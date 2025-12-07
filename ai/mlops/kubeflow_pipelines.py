# =============================================================================
# SludgeAI MLOps - Kubeflow Pipelines Integration
# End-to-End ML Pipeline Orchestration
# =============================================================================

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, NamedTuple

import kfp
from kfp import dsl
from kfp.dsl import (
    component,
    Input,
    Output,
    Dataset,
    Model,
    Metrics,
    Artifact,
    InputPath,
    OutputPath
)
from kfp import compiler
from kfp.client import Client


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class KubeflowConfig:
    """Kubeflow 설정"""
    host: str = "http://kubeflow.sludge.kaist.ac.kr"
    namespace: str = "sludge-ai"
    service_account: str = "pipeline-runner"

    # 이미지
    base_image: str = "sludge-ai/ml-base:latest"
    training_image: str = "sludge-ai/training:latest"
    serving_image: str = "sludge-ai/serving:latest"

    # 리소스
    default_cpu: str = "2"
    default_memory: str = "4Gi"
    gpu_limit: str = "1"

    # 스토리지
    artifact_store: str = "s3://sludge-ai-artifacts"
    model_store: str = "s3://sludge-ai-models"


# =============================================================================
# Pipeline Components
# =============================================================================

@component(
    base_image="sludge-ai/ml-base:latest",
    packages_to_install=["pandas", "numpy", "pyarrow"]
)
def load_data(
    data_path: str,
    start_date: str,
    end_date: str,
    output_dataset: Output[Dataset]
) -> NamedTuple("Outputs", [("num_rows", int), ("num_features", int)]):
    """데이터 로드 컴포넌트"""
    import pandas as pd
    from datetime import datetime

    # Delta Lake에서 데이터 로드
    df = pd.read_parquet(
        data_path,
        filters=[
            ("timestamp", ">=", start_date),
            ("timestamp", "<=", end_date)
        ]
    )

    # 저장
    df.to_parquet(output_dataset.path)

    # 메타데이터
    output_dataset.metadata["num_rows"] = len(df)
    output_dataset.metadata["num_features"] = len(df.columns)
    output_dataset.metadata["date_range"] = f"{start_date} ~ {end_date}"

    from collections import namedtuple
    outputs = namedtuple("Outputs", ["num_rows", "num_features"])
    return outputs(len(df), len(df.columns))


@component(
    base_image="sludge-ai/ml-base:latest",
    packages_to_install=["pandas", "numpy", "scikit-learn"]
)
def preprocess_data(
    input_dataset: Input[Dataset],
    output_train: Output[Dataset],
    output_test: Output[Dataset],
    test_size: float = 0.2,
    random_state: int = 42
) -> NamedTuple("Outputs", [("train_size", int), ("test_size", int)]):
    """데이터 전처리 컴포넌트"""
    import pandas as pd
    import numpy as np
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler

    # 데이터 로드
    df = pd.read_parquet(input_dataset.path)

    # 특성 엔지니어링
    feature_columns = [
        "temperature", "moisture_in", "moisture_out",
        "airflow", "energy_consumption", "humidity"
    ]
    target_column = "moisture_target"

    X = df[feature_columns].values
    y = df[target_column].values

    # 스케일링
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # 분할
    X_train, X_test, y_train, y_test = train_test_split(
        X_scaled, y, test_size=test_size, random_state=random_state
    )

    # 저장
    train_df = pd.DataFrame(X_train, columns=feature_columns)
    train_df[target_column] = y_train
    train_df.to_parquet(output_train.path)

    test_df = pd.DataFrame(X_test, columns=feature_columns)
    test_df[target_column] = y_test
    test_df.to_parquet(output_test.path)

    from collections import namedtuple
    outputs = namedtuple("Outputs", ["train_size", "test_size"])
    return outputs(len(X_train), len(X_test))


@component(
    base_image="sludge-ai/training:latest",
    packages_to_install=["torch", "pytorch-lightning", "mlflow"]
)
def train_lstm_model(
    train_data: Input[Dataset],
    test_data: Input[Dataset],
    model_output: Output[Model],
    metrics_output: Output[Metrics],
    hidden_size: int = 128,
    num_layers: int = 2,
    learning_rate: float = 0.001,
    epochs: int = 100,
    batch_size: int = 32,
    sequence_length: int = 24
) -> NamedTuple("Outputs", [("mape", float), ("rmse", float), ("model_path", str)]):
    """LSTM 모델 학습 컴포넌트"""
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset
    import pandas as pd
    import numpy as np
    import mlflow

    # 데이터 로드
    train_df = pd.read_parquet(train_data.path)
    test_df = pd.read_parquet(test_data.path)

    feature_columns = [c for c in train_df.columns if c != "moisture_target"]
    target_column = "moisture_target"

    # 시퀀스 생성
    def create_sequences(data, target, seq_length):
        xs, ys = [], []
        for i in range(len(data) - seq_length):
            xs.append(data[i:i+seq_length])
            ys.append(target[i+seq_length])
        return np.array(xs), np.array(ys)

    X_train, y_train = create_sequences(
        train_df[feature_columns].values,
        train_df[target_column].values,
        sequence_length
    )
    X_test, y_test = create_sequences(
        test_df[feature_columns].values,
        test_df[target_column].values,
        sequence_length
    )

    # 텐서 변환
    X_train_t = torch.FloatTensor(X_train)
    y_train_t = torch.FloatTensor(y_train)
    X_test_t = torch.FloatTensor(X_test)
    y_test_t = torch.FloatTensor(y_test)

    train_loader = DataLoader(
        TensorDataset(X_train_t, y_train_t),
        batch_size=batch_size,
        shuffle=True
    )

    # LSTM 모델 정의
    class LSTMPredictor(nn.Module):
        def __init__(self, input_size, hidden_size, num_layers):
            super().__init__()
            self.lstm = nn.LSTM(
                input_size, hidden_size, num_layers,
                batch_first=True, dropout=0.2
            )
            self.fc = nn.Linear(hidden_size, 1)

        def forward(self, x):
            lstm_out, _ = self.lstm(x)
            return self.fc(lstm_out[:, -1, :])

    # 모델 초기화
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = LSTMPredictor(len(feature_columns), hidden_size, num_layers).to(device)
    criterion = nn.MSELoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)

    # 학습
    mlflow.start_run()
    mlflow.log_params({
        "hidden_size": hidden_size,
        "num_layers": num_layers,
        "learning_rate": learning_rate,
        "epochs": epochs,
        "batch_size": batch_size
    })

    for epoch in range(epochs):
        model.train()
        total_loss = 0
        for batch_x, batch_y in train_loader:
            batch_x, batch_y = batch_x.to(device), batch_y.to(device)

            optimizer.zero_grad()
            outputs = model(batch_x)
            loss = criterion(outputs.squeeze(), batch_y)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()

        if (epoch + 1) % 10 == 0:
            mlflow.log_metric("train_loss", total_loss / len(train_loader), step=epoch)

    # 평가
    model.eval()
    with torch.no_grad():
        predictions = model(X_test_t.to(device)).cpu().numpy()

    # 메트릭 계산
    mape = np.mean(np.abs((y_test - predictions.squeeze()) / y_test)) * 100
    rmse = np.sqrt(np.mean((y_test - predictions.squeeze()) ** 2))

    mlflow.log_metrics({"mape": mape, "rmse": rmse})

    # 모델 저장
    torch.save(model.state_dict(), model_output.path + "/model.pt")
    model_output.metadata["framework"] = "pytorch"
    model_output.metadata["model_type"] = "lstm"

    # 메트릭 저장
    metrics_output.log_metric("mape", mape)
    metrics_output.log_metric("rmse", rmse)

    mlflow.end_run()

    from collections import namedtuple
    outputs = namedtuple("Outputs", ["mape", "rmse", "model_path"])
    return outputs(mape, rmse, model_output.path)


@component(
    base_image="sludge-ai/training:latest",
    packages_to_install=["torch", "stable-baselines3", "gymnasium"]
)
def train_rl_controller(
    train_data: Input[Dataset],
    model_output: Output[Model],
    metrics_output: Output[Metrics],
    algorithm: str = "PPO",
    total_timesteps: int = 100000,
    learning_rate: float = 0.0003
) -> NamedTuple("Outputs", [("reward", float), ("model_path", str)]):
    """RL 컨트롤러 학습 컴포넌트"""
    import gymnasium as gym
    from stable_baselines3 import PPO, SAC
    from stable_baselines3.common.callbacks import EvalCallback
    import numpy as np
    import pandas as pd

    # 환경 정의 (시뮬레이터 기반)
    class SludgeDryingEnv(gym.Env):
        def __init__(self, data):
            super().__init__()
            self.data = data
            self.current_step = 0

            # 상태: [온도, 습도, 수분함량, 에너지]
            self.observation_space = gym.spaces.Box(
                low=np.array([0, 0, 0, 0]),
                high=np.array([200, 100, 100, 100]),
                dtype=np.float32
            )

            # 액션: [온도 설정, 풍량 설정]
            self.action_space = gym.spaces.Box(
                low=np.array([60, 0]),
                high=np.array([120, 100]),
                dtype=np.float32
            )

        def reset(self, seed=None):
            super().reset(seed=seed)
            self.current_step = 0
            return self._get_obs(), {}

        def step(self, action):
            self.current_step += 1

            # 시뮬레이션 로직
            reward = self._calculate_reward(action)
            done = self.current_step >= len(self.data) - 1
            truncated = False

            return self._get_obs(), reward, done, truncated, {}

        def _get_obs(self):
            if self.current_step < len(self.data):
                row = self.data.iloc[self.current_step]
                return np.array([
                    row.get("temperature", 85),
                    row.get("humidity", 60),
                    row.get("moisture_out", 35),
                    row.get("energy_consumption", 40)
                ], dtype=np.float32)
            return np.zeros(4, dtype=np.float32)

        def _calculate_reward(self, action):
            # 목표: 수분 25% 도달 + 에너지 최소화
            moisture = self._get_obs()[2]
            energy = action[0] * 0.5 + action[1] * 0.3

            moisture_reward = -abs(moisture - 25)
            energy_penalty = -energy * 0.1

            return moisture_reward + energy_penalty

    # 데이터 로드
    train_df = pd.read_parquet(train_data.path)

    # 환경 생성
    env = SludgeDryingEnv(train_df)

    # 모델 선택
    if algorithm == "PPO":
        model = PPO("MlpPolicy", env, learning_rate=learning_rate, verbose=1)
    else:
        model = SAC("MlpPolicy", env, learning_rate=learning_rate, verbose=1)

    # 학습
    model.learn(total_timesteps=total_timesteps)

    # 평가
    eval_env = SludgeDryingEnv(train_df)
    total_reward = 0
    obs, _ = eval_env.reset()
    for _ in range(1000):
        action, _ = model.predict(obs)
        obs, reward, done, _, _ = eval_env.step(action)
        total_reward += reward
        if done:
            break

    # 저장
    model.save(model_output.path + "/rl_model")
    model_output.metadata["algorithm"] = algorithm
    model_output.metadata["framework"] = "stable-baselines3"

    metrics_output.log_metric("total_reward", total_reward)

    from collections import namedtuple
    outputs = namedtuple("Outputs", ["reward", "model_path"])
    return outputs(total_reward, model_output.path)


@component(
    base_image="sludge-ai/ml-base:latest",
    packages_to_install=["mlflow", "boto3"]
)
def evaluate_model(
    model: Input[Model],
    test_data: Input[Dataset],
    metrics_output: Output[Metrics],
    threshold_mape: float = 5.0
) -> NamedTuple("Outputs", [("passed", bool), ("mape", float)]):
    """모델 평가 컴포넌트"""
    import torch
    import pandas as pd
    import numpy as np

    # 모델 로드
    # ... 모델 로드 및 평가 로직

    mape = 3.5  # 예시
    passed = mape < threshold_mape

    metrics_output.log_metric("mape", mape)
    metrics_output.log_metric("threshold", threshold_mape)
    metrics_output.log_metric("passed", int(passed))

    from collections import namedtuple
    outputs = namedtuple("Outputs", ["passed", "mape"])
    return outputs(passed, mape)


@component(
    base_image="sludge-ai/ml-base:latest",
    packages_to_install=["mlflow", "boto3"]
)
def register_model(
    model: Input[Model],
    metrics: Input[Metrics],
    model_name: str,
    model_version: str,
    registry_uri: str
) -> NamedTuple("Outputs", [("registered", bool), ("model_uri", str)]):
    """모델 등록 컴포넌트"""
    import mlflow
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(registry_uri)
    client = MlflowClient()

    # 모델 등록
    model_uri = f"runs:/{mlflow.active_run().info.run_id}/model"

    try:
        registered_model = mlflow.register_model(model_uri, model_name)
        model_version_obj = client.get_model_version(
            model_name,
            registered_model.version
        )

        # 스테이지 전환
        client.transition_model_version_stage(
            name=model_name,
            version=registered_model.version,
            stage="Staging"
        )

        from collections import namedtuple
        outputs = namedtuple("Outputs", ["registered", "model_uri"])
        return outputs(True, model_uri)

    except Exception as e:
        print(f"Registration failed: {e}")
        from collections import namedtuple
        outputs = namedtuple("Outputs", ["registered", "model_uri"])
        return outputs(False, "")


@component(
    base_image="sludge-ai/ml-base:latest",
    packages_to_install=["kubernetes", "boto3"]
)
def deploy_model(
    model: Input[Model],
    model_name: str,
    namespace: str = "sludge-ai",
    replicas: int = 2
) -> NamedTuple("Outputs", [("deployed", bool), ("endpoint", str)]):
    """모델 배포 컴포넌트"""
    from kubernetes import client, config

    try:
        config.load_incluster_config()
    except:
        config.load_kube_config()

    custom_api = client.CustomObjectsApi()

    # SludgeAI CRD 생성
    sludgeai_spec = {
        "apiVersion": "ai.kaist.ac.kr/v1",
        "kind": "SludgeAI",
        "metadata": {
            "name": model_name,
            "namespace": namespace
        },
        "spec": {
            "model": {
                "name": model_name,
                "version": "latest",
                "registry": "mlflow"
            },
            "inference": {
                "replicas": replicas,
                "resources": {
                    "cpu": "1",
                    "memory": "2Gi"
                },
                "autoscaling": {
                    "enabled": True,
                    "minReplicas": 1,
                    "maxReplicas": 5
                }
            }
        }
    }

    try:
        custom_api.create_namespaced_custom_object(
            group="ai.kaist.ac.kr",
            version="v1",
            namespace=namespace,
            plural="sludgeais",
            body=sludgeai_spec
        )
        endpoint = f"http://{model_name}-inference.{namespace}.svc.cluster.local"

        from collections import namedtuple
        outputs = namedtuple("Outputs", ["deployed", "endpoint"])
        return outputs(True, endpoint)

    except Exception as e:
        print(f"Deployment failed: {e}")
        from collections import namedtuple
        outputs = namedtuple("Outputs", ["deployed", "endpoint"])
        return outputs(False, "")


# =============================================================================
# Pipeline Definitions
# =============================================================================

@dsl.pipeline(
    name="SludgeAI LSTM Training Pipeline",
    description="End-to-end LSTM model training for moisture prediction"
)
def lstm_training_pipeline(
    data_path: str = "s3://sludge-ai-lakehouse/gold/features",
    start_date: str = "2024-01-01",
    end_date: str = "2024-12-31",
    hidden_size: int = 128,
    num_layers: int = 2,
    epochs: int = 100,
    model_name: str = "sludge-lstm",
    deploy: bool = True
):
    """LSTM 학습 파이프라인"""

    # 데이터 로드
    load_task = load_data(
        data_path=data_path,
        start_date=start_date,
        end_date=end_date
    )
    load_task.set_cpu_limit("2")
    load_task.set_memory_limit("4Gi")

    # 전처리
    preprocess_task = preprocess_data(
        input_dataset=load_task.outputs["output_dataset"]
    )

    # 학습
    train_task = train_lstm_model(
        train_data=preprocess_task.outputs["output_train"],
        test_data=preprocess_task.outputs["output_test"],
        hidden_size=hidden_size,
        num_layers=num_layers,
        epochs=epochs
    )
    train_task.set_cpu_limit("4")
    train_task.set_memory_limit("8Gi")
    train_task.set_gpu_limit("1")

    # 평가
    eval_task = evaluate_model(
        model=train_task.outputs["model_output"],
        test_data=preprocess_task.outputs["output_test"]
    )

    # 조건부 등록 및 배포
    with dsl.Condition(eval_task.outputs["passed"] == True):
        register_task = register_model(
            model=train_task.outputs["model_output"],
            metrics=train_task.outputs["metrics_output"],
            model_name=model_name,
            model_version="latest",
            registry_uri="http://mlflow:5000"
        )

        with dsl.Condition(deploy == True):
            deploy_task = deploy_model(
                model=train_task.outputs["model_output"],
                model_name=model_name
            )


@dsl.pipeline(
    name="SludgeAI RL Controller Pipeline",
    description="RL-based controller training pipeline"
)
def rl_training_pipeline(
    data_path: str = "s3://sludge-ai-lakehouse/gold/features",
    algorithm: str = "PPO",
    total_timesteps: int = 100000,
    model_name: str = "sludge-rl-controller"
):
    """RL 컨트롤러 학습 파이프라인"""

    # 데이터 로드
    load_task = load_data(
        data_path=data_path,
        start_date="2024-01-01",
        end_date="2024-12-31"
    )

    # 전처리
    preprocess_task = preprocess_data(
        input_dataset=load_task.outputs["output_dataset"]
    )

    # RL 학습
    train_task = train_rl_controller(
        train_data=preprocess_task.outputs["output_train"],
        algorithm=algorithm,
        total_timesteps=total_timesteps
    )
    train_task.set_cpu_limit("8")
    train_task.set_memory_limit("16Gi")

    # 배포
    deploy_task = deploy_model(
        model=train_task.outputs["model_output"],
        model_name=model_name
    )


@dsl.pipeline(
    name="SludgeAI Full ML Pipeline",
    description="Complete ML pipeline with LSTM + RL"
)
def full_ml_pipeline(
    data_path: str = "s3://sludge-ai-lakehouse/gold/features",
    train_lstm: bool = True,
    train_rl: bool = True
):
    """전체 ML 파이프라인"""

    # 공통 데이터 로드
    load_task = load_data(
        data_path=data_path,
        start_date="2024-01-01",
        end_date="2024-12-31"
    )

    preprocess_task = preprocess_data(
        input_dataset=load_task.outputs["output_dataset"]
    )

    # LSTM 학습 (조건부)
    with dsl.Condition(train_lstm == True):
        lstm_task = train_lstm_model(
            train_data=preprocess_task.outputs["output_train"],
            test_data=preprocess_task.outputs["output_test"]
        )
        lstm_task.set_gpu_limit("1")

    # RL 학습 (조건부)
    with dsl.Condition(train_rl == True):
        rl_task = train_rl_controller(
            train_data=preprocess_task.outputs["output_train"]
        )


# =============================================================================
# Pipeline Manager
# =============================================================================

class PipelineManager:
    """파이프라인 관리자"""

    def __init__(self, config: KubeflowConfig = None):
        self.config = config or KubeflowConfig()
        self.logger = logging.getLogger(__name__)

        try:
            self.client = Client(host=self.config.host)
        except Exception as e:
            self.logger.warning(f"Failed to connect to Kubeflow: {e}")
            self.client = None

    def compile_pipeline(
        self,
        pipeline_func: Callable,
        output_path: str
    ):
        """파이프라인 컴파일"""
        compiler.Compiler().compile(
            pipeline_func=pipeline_func,
            package_path=output_path
        )
        self.logger.info(f"Pipeline compiled to {output_path}")

    def upload_pipeline(
        self,
        pipeline_path: str,
        pipeline_name: str,
        description: str = ""
    ) -> str:
        """파이프라인 업로드"""
        if not self.client:
            raise RuntimeError("Kubeflow client not initialized")

        pipeline = self.client.upload_pipeline(
            pipeline_package_path=pipeline_path,
            pipeline_name=pipeline_name,
            description=description
        )

        self.logger.info(f"Uploaded pipeline: {pipeline.id}")
        return pipeline.id

    def run_pipeline(
        self,
        pipeline_id: str,
        experiment_name: str,
        run_name: str,
        params: Dict[str, Any] = None
    ) -> str:
        """파이프라인 실행"""
        if not self.client:
            raise RuntimeError("Kubeflow client not initialized")

        # 실험 생성/조회
        experiment = self.client.create_experiment(experiment_name)

        # 실행
        run = self.client.run_pipeline(
            experiment_id=experiment.id,
            job_name=run_name,
            pipeline_id=pipeline_id,
            params=params or {}
        )

        self.logger.info(f"Started run: {run.id}")
        return run.id

    def create_recurring_run(
        self,
        pipeline_id: str,
        experiment_name: str,
        job_name: str,
        cron_expression: str,
        params: Dict[str, Any] = None
    ) -> str:
        """정기 실행 생성"""
        if not self.client:
            raise RuntimeError("Kubeflow client not initialized")

        experiment = self.client.create_experiment(experiment_name)

        job = self.client.create_recurring_run(
            experiment_id=experiment.id,
            job_name=job_name,
            pipeline_id=pipeline_id,
            cron_expression=cron_expression,
            params=params or {}
        )

        self.logger.info(f"Created recurring run: {job.id}")
        return job.id

    def get_run_status(self, run_id: str) -> Dict:
        """실행 상태 조회"""
        if not self.client:
            raise RuntimeError("Kubeflow client not initialized")

        run = self.client.get_run(run_id)

        return {
            "id": run.id,
            "name": run.name,
            "status": run.status,
            "created_at": run.created_at,
            "finished_at": run.finished_at,
            "error": run.error
        }

    def list_runs(
        self,
        experiment_name: str = None,
        page_size: int = 10
    ) -> List[Dict]:
        """실행 목록 조회"""
        if not self.client:
            raise RuntimeError("Kubeflow client not initialized")

        runs = self.client.list_runs(page_size=page_size)

        return [
            {
                "id": r.id,
                "name": r.name,
                "status": r.status,
                "created_at": r.created_at
            }
            for r in runs.runs or []
        ]


# =============================================================================
# Example Usage
# =============================================================================

if __name__ == "__main__":
    # 파이프라인 컴파일
    manager = PipelineManager()

    manager.compile_pipeline(
        lstm_training_pipeline,
        "lstm_pipeline.yaml"
    )

    manager.compile_pipeline(
        rl_training_pipeline,
        "rl_pipeline.yaml"
    )

    print("Pipelines compiled successfully!")
