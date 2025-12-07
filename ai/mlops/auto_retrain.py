"""
자동 재학습 모듈

모델 성능 드리프트 감지 및 자동 재학습을 담당합니다.
"""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

import numpy as np
from scipy import stats

logger = logging.getLogger(__name__)


# ============================================================
# 설정
# ============================================================

class DriftType(str, Enum):
    """드리프트 유형"""
    NONE = "none"
    DATA_DRIFT = "data_drift"       # 입력 데이터 분포 변화
    CONCEPT_DRIFT = "concept_drift"  # 입출력 관계 변화
    PERFORMANCE_DRIFT = "performance_drift"  # 성능 저하


@dataclass
class DriftConfig:
    """드리프트 감지 설정"""
    # 통계 테스트 임계값
    ks_test_threshold: float = 0.05  # Kolmogorov-Smirnov p-value
    psi_threshold: float = 0.2       # Population Stability Index

    # 성능 임계값
    mape_threshold: float = 0.10     # MAPE 10% 초과 시 드리프트
    accuracy_drop_threshold: float = 0.05  # 정확도 5% 하락 시 드리프트

    # 감지 주기
    check_interval_hours: int = 1
    window_size: int = 1000  # 비교 샘플 수


@dataclass
class RetrainConfig:
    """재학습 설정"""
    min_samples: int = 5000          # 최소 학습 샘플
    max_retrain_frequency_hours: int = 24  # 최대 재학습 빈도
    validation_threshold: float = 0.05    # 검증 성능 임계값
    auto_deploy: bool = False        # 자동 배포 여부


# ============================================================
# 드리프트 감지기
# ============================================================

class DriftDetector:
    """
    데이터/모델 드리프트 감지기

    사용법:
        detector = DriftDetector(config)

        # 레퍼런스 데이터 설정
        detector.set_reference(training_data)

        # 드리프트 감지
        result = detector.detect(new_data)
        if result.is_drift:
            print(f"Drift detected: {result.drift_type}")
    """

    def __init__(self, config: Optional[DriftConfig] = None):
        self.config = config or DriftConfig()
        self._reference_data: Optional[np.ndarray] = None
        self._reference_stats: Dict[str, float] = {}

    def set_reference(self, data: np.ndarray) -> None:
        """
        레퍼런스 데이터 설정

        Args:
            data: 학습 데이터 (N x D)
        """
        self._reference_data = data
        self._reference_stats = {
            "mean": np.mean(data, axis=0),
            "std": np.std(data, axis=0),
            "min": np.min(data, axis=0),
            "max": np.max(data, axis=0),
        }
        logger.info(f"Set reference data: {data.shape}")

    def detect_data_drift(
        self,
        current_data: np.ndarray
    ) -> Dict[str, Any]:
        """
        데이터 드리프트 감지 (Kolmogorov-Smirnov 검정)

        Args:
            current_data: 현재 데이터 (N x D)

        Returns:
            감지 결과
        """
        if self._reference_data is None:
            return {"is_drift": False, "reason": "No reference data"}

        results = {
            "is_drift": False,
            "features": {},
            "overall_p_value": 1.0,
        }

        p_values = []

        # 특징별 KS 검정
        n_features = current_data.shape[1]
        for i in range(n_features):
            stat, p_value = stats.ks_2samp(
                self._reference_data[:, i],
                current_data[:, i]
            )
            p_values.append(p_value)
            results["features"][f"feature_{i}"] = {
                "ks_statistic": float(stat),
                "p_value": float(p_value),
                "is_drift": p_value < self.config.ks_test_threshold,
            }

        # 전체 드리프트 판정 (Bonferroni 보정)
        corrected_threshold = self.config.ks_test_threshold / n_features
        results["overall_p_value"] = float(np.min(p_values))
        results["is_drift"] = results["overall_p_value"] < corrected_threshold

        return results

    def detect_psi(
        self,
        current_data: np.ndarray,
        n_bins: int = 10
    ) -> Dict[str, Any]:
        """
        Population Stability Index (PSI) 계산

        Args:
            current_data: 현재 데이터
            n_bins: 히스토그램 빈 수

        Returns:
            PSI 결과
        """
        if self._reference_data is None:
            return {"is_drift": False, "psi": 0.0}

        psi_values = []

        for i in range(current_data.shape[1]):
            ref_col = self._reference_data[:, i]
            curr_col = current_data[:, i]

            # 빈 경계 계산
            bins = np.histogram_bin_edges(ref_col, bins=n_bins)

            # 히스토그램
            ref_hist, _ = np.histogram(ref_col, bins=bins, density=True)
            curr_hist, _ = np.histogram(curr_col, bins=bins, density=True)

            # 0 방지
            ref_hist = np.maximum(ref_hist, 1e-10)
            curr_hist = np.maximum(curr_hist, 1e-10)

            # PSI 계산
            psi = np.sum(
                (curr_hist - ref_hist) * np.log(curr_hist / ref_hist)
            )
            psi_values.append(psi)

        total_psi = float(np.mean(psi_values))

        return {
            "is_drift": total_psi > self.config.psi_threshold,
            "psi": total_psi,
            "feature_psi": psi_values,
        }

    def detect_performance_drift(
        self,
        predictions: np.ndarray,
        actuals: np.ndarray,
        baseline_mape: float
    ) -> Dict[str, Any]:
        """
        성능 드리프트 감지

        Args:
            predictions: 예측값
            actuals: 실제값
            baseline_mape: 기준 MAPE

        Returns:
            성능 드리프트 결과
        """
        # MAPE 계산
        mape = np.mean(np.abs((actuals - predictions) / actuals))

        # 드리프트 판정
        drift_ratio = mape / baseline_mape

        return {
            "is_drift": mape > self.config.mape_threshold,
            "current_mape": float(mape),
            "baseline_mape": baseline_mape,
            "drift_ratio": float(drift_ratio),
        }

    def detect(
        self,
        current_data: np.ndarray,
        predictions: Optional[np.ndarray] = None,
        actuals: Optional[np.ndarray] = None,
        baseline_mape: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        통합 드리프트 감지

        Args:
            current_data: 현재 입력 데이터
            predictions: 예측값 (성능 드리프트 감지용)
            actuals: 실제값 (성능 드리프트 감지용)
            baseline_mape: 기준 MAPE

        Returns:
            종합 드리프트 결과
        """
        result = {
            "timestamp": datetime.now().isoformat(),
            "drift_type": DriftType.NONE,
            "is_drift": False,
            "details": {},
        }

        # 데이터 드리프트 감지
        data_drift = self.detect_data_drift(current_data)
        result["details"]["data_drift"] = data_drift

        if data_drift["is_drift"]:
            result["is_drift"] = True
            result["drift_type"] = DriftType.DATA_DRIFT

        # PSI 계산
        psi_result = self.detect_psi(current_data)
        result["details"]["psi"] = psi_result

        if psi_result["is_drift"] and not result["is_drift"]:
            result["is_drift"] = True
            result["drift_type"] = DriftType.DATA_DRIFT

        # 성능 드리프트 감지
        if predictions is not None and actuals is not None and baseline_mape is not None:
            perf_drift = self.detect_performance_drift(
                predictions, actuals, baseline_mape
            )
            result["details"]["performance_drift"] = perf_drift

            if perf_drift["is_drift"]:
                result["is_drift"] = True
                result["drift_type"] = DriftType.PERFORMANCE_DRIFT

        return result


# ============================================================
# 재학습 트리거
# ============================================================

class RetrainTrigger(ABC):
    """재학습 트리거 베이스 클래스"""

    @abstractmethod
    def should_retrain(self, **kwargs) -> bool:
        """재학습 필요 여부 판단"""
        pass


class DriftBasedTrigger(RetrainTrigger):
    """드리프트 기반 재학습 트리거"""

    def __init__(self, detector: DriftDetector):
        self.detector = detector

    def should_retrain(
        self,
        current_data: np.ndarray,
        predictions: Optional[np.ndarray] = None,
        actuals: Optional[np.ndarray] = None,
        baseline_mape: Optional[float] = None
    ) -> bool:
        result = self.detector.detect(
            current_data, predictions, actuals, baseline_mape
        )
        return result["is_drift"]


class ScheduledTrigger(RetrainTrigger):
    """스케줄 기반 재학습 트리거"""

    def __init__(self, interval_hours: int = 24):
        self.interval = timedelta(hours=interval_hours)
        self.last_retrain: Optional[datetime] = None

    def should_retrain(self, **kwargs) -> bool:
        if self.last_retrain is None:
            return True

        return datetime.now() - self.last_retrain > self.interval

    def mark_retrained(self) -> None:
        self.last_retrain = datetime.now()


class PerformanceThresholdTrigger(RetrainTrigger):
    """성능 임계값 기반 재학습 트리거"""

    def __init__(self, mape_threshold: float = 0.10):
        self.threshold = mape_threshold

    def should_retrain(
        self,
        current_mape: float,
        **kwargs
    ) -> bool:
        return current_mape > self.threshold


# ============================================================
# 자동 재학습기
# ============================================================

class AutoRetrainer:
    """
    자동 재학습 관리자

    사용법:
        retrainer = AutoRetrainer(
            train_fn=train_model,
            triggers=[DriftBasedTrigger(detector), ScheduledTrigger(24)]
        )

        # 모니터링 시작
        await retrainer.start_monitoring()
    """

    def __init__(
        self,
        train_fn: Callable,
        triggers: List[RetrainTrigger],
        config: Optional[RetrainConfig] = None
    ):
        self.train_fn = train_fn
        self.triggers = triggers
        self.config = config or RetrainConfig()

        self._is_running = False
        self._last_retrain: Optional[datetime] = None
        self._retrain_history: List[Dict] = []

    async def check_and_retrain(
        self,
        data: np.ndarray,
        **kwargs
    ) -> Optional[Dict]:
        """
        재학습 필요 여부 확인 및 실행

        Args:
            data: 현재 데이터
            **kwargs: 트리거에 전달할 추가 인자

        Returns:
            재학습 결과 또는 None
        """
        # 재학습 빈도 제한
        if self._last_retrain:
            min_interval = timedelta(hours=self.config.max_retrain_frequency_hours)
            if datetime.now() - self._last_retrain < min_interval:
                logger.debug("Skipping retrain: too frequent")
                return None

        # 트리거 확인
        should_retrain = False
        triggered_by = []

        for trigger in self.triggers:
            try:
                if trigger.should_retrain(current_data=data, **kwargs):
                    should_retrain = True
                    triggered_by.append(type(trigger).__name__)
            except Exception as e:
                logger.error(f"Trigger check failed: {e}")

        if not should_retrain:
            return None

        logger.info(f"Retrain triggered by: {triggered_by}")

        # 재학습 실행
        try:
            result = await self._execute_retrain(data)
            result["triggered_by"] = triggered_by
            self._retrain_history.append(result)
            return result

        except Exception as e:
            logger.error(f"Retrain failed: {e}")
            return {"success": False, "error": str(e)}

    async def _execute_retrain(self, data: np.ndarray) -> Dict:
        """재학습 실행"""
        start_time = datetime.now()

        # 학습 함수 실행 (비동기)
        if asyncio.iscoroutinefunction(self.train_fn):
            result = await self.train_fn(data)
        else:
            result = await asyncio.get_event_loop().run_in_executor(
                None, self.train_fn, data
            )

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        self._last_retrain = end_time

        return {
            "success": True,
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "duration_seconds": duration,
            "result": result,
        }

    async def start_monitoring(
        self,
        data_source: Callable[[], np.ndarray],
        interval_seconds: int = 3600
    ) -> None:
        """
        지속적 모니터링 시작

        Args:
            data_source: 데이터 소스 함수
            interval_seconds: 체크 간격 (초)
        """
        self._is_running = True
        logger.info(f"Started auto-retrain monitoring (interval: {interval_seconds}s)")

        while self._is_running:
            try:
                # 데이터 조회
                data = data_source()

                # 재학습 체크
                await self.check_and_retrain(data)

            except Exception as e:
                logger.error(f"Monitoring cycle failed: {e}")

            await asyncio.sleep(interval_seconds)

    def stop_monitoring(self) -> None:
        """모니터링 중지"""
        self._is_running = False
        logger.info("Stopped auto-retrain monitoring")

    def get_history(self) -> List[Dict]:
        """재학습 이력 조회"""
        return self._retrain_history
