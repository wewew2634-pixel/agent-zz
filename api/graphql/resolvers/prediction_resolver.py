# =============================================================================
# Prediction Resolver
# =============================================================================

from datetime import datetime, timedelta
from strawberry.types import Info
import random


async def get_predictions(info: Info, hours_ahead: int = 6):
    """예측 타임라인"""
    from ..schema import PredictionTimeline, Prediction

    current_moisture = 35.2
    target_moisture = 25.0

    # 시간별 예측 생성
    predictions = []
    now = datetime.now()

    moisture = current_moisture
    for i in range(hours_ahead + 1):
        # 수분함량 감소 시뮬레이션
        decrease_rate = random.uniform(1.0, 2.5)
        moisture = max(target_moisture - 2, moisture - decrease_rate)

        prediction = Prediction(
            id=f"pred_{i}",
            timestamp=now + timedelta(hours=i),
            moisture_prediction=round(moisture, 1),
            moisture_upper_bound=round(moisture + 2.0, 1),
            moisture_lower_bound=round(moisture - 2.0, 1),
            energy_prediction=round(40 - i * 2 + random.uniform(-3, 3), 1),
            confidence=0.95 - (i * 0.02),
            model_version="lstm_v2.1.0"
        )
        predictions.append(prediction)

    # 완료 예상 시간 계산
    completion_hours = (current_moisture - target_moisture) / 1.8
    estimated_completion = now + timedelta(hours=completion_hours)

    return PredictionTimeline(
        current_moisture=current_moisture,
        target_moisture=target_moisture,
        estimated_completion_time=estimated_completion,
        estimated_duration_hours=round(completion_hours, 1),
        predictions=predictions,
        energy_forecast_total=round(sum(p.energy_prediction for p in predictions), 1)
    )


async def get_model_metrics(info: Info):
    """모델 성능 지표"""
    from ..schema import ModelMetrics

    return [
        ModelMetrics(
            model_name="LSTM Moisture Predictor",
            version="v2.1.0",
            mape=3.2,
            rmse=1.8,
            inference_time_ms=8.5,
            last_trained=datetime.now() - timedelta(hours=2),
            samples_trained=150000
        ),
        ModelMetrics(
            model_name="Transformer Energy Predictor",
            version="v1.5.0",
            mape=4.1,
            rmse=2.3,
            inference_time_ms=12.3,
            last_trained=datetime.now() - timedelta(days=1),
            samples_trained=120000
        ),
        ModelMetrics(
            model_name="Autoencoder Anomaly Detector",
            version="v1.2.0",
            mape=0.0,  # 분류 모델
            rmse=0.0,
            inference_time_ms=5.2,
            last_trained=datetime.now() - timedelta(hours=12),
            samples_trained=200000
        ),
        ModelMetrics(
            model_name="PPO Controller",
            version="v3.0.0",
            mape=0.0,
            rmse=0.0,
            inference_time_ms=3.1,
            last_trained=datetime.now() - timedelta(days=3),
            samples_trained=500000
        ),
    ]
