# =============================================================================
# A/B Testing Framework - KAIST Sludge AI Platform
# 모델 실험 및 카나리 배포 프레임워크
# =============================================================================

import hashlib
import json
import random
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable

import numpy as np
from scipy import stats


# =============================================================================
# Enums & Constants
# =============================================================================

class ExperimentStatus(Enum):
    """실험 상태"""
    DRAFT = "draft"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    STOPPED = "stopped"  # 조기 종료


class TrafficAllocation(Enum):
    """트래픽 할당 방식"""
    RANDOM = "random"  # 순수 랜덤
    HASH_BASED = "hash_based"  # 해시 기반 (일관성 보장)
    STICKY = "sticky"  # 세션 고정
    WEIGHTED = "weighted"  # 가중치 기반


class MetricType(Enum):
    """메트릭 유형"""
    CONTINUOUS = "continuous"  # 연속형 (예: 에너지 소비량)
    BINARY = "binary"  # 이진형 (예: 성공/실패)
    COUNT = "count"  # 카운트 (예: 이상탐지 횟수)
    RATIO = "ratio"  # 비율 (예: 목표 달성률)


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class Variant:
    """실험 변형 (A/B 각 그룹)"""
    id: str
    name: str
    model_version: str
    config: dict = field(default_factory=dict)
    traffic_weight: float = 0.5
    is_control: bool = False  # 대조군 여부

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "model_version": self.model_version,
            "config": self.config,
            "traffic_weight": self.traffic_weight,
            "is_control": self.is_control
        }


@dataclass
class Metric:
    """실험 메트릭 정의"""
    name: str
    type: MetricType
    is_primary: bool = False  # 주요 성공 지표
    minimum_detectable_effect: float = 0.05  # 최소 감지 효과 (MDE)
    direction: str = "decrease"  # increase/decrease

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "type": self.type.value,
            "is_primary": self.is_primary,
            "mde": self.minimum_detectable_effect,
            "direction": self.direction
        }


@dataclass
class ExperimentResult:
    """실험 결과"""
    variant_id: str
    metric_name: str
    sample_size: int
    mean: float
    std: float
    confidence_interval: tuple[float, float]

    def to_dict(self) -> dict:
        return {
            "variant_id": self.variant_id,
            "metric_name": self.metric_name,
            "sample_size": self.sample_size,
            "mean": self.mean,
            "std": self.std,
            "confidence_interval_lower": self.confidence_interval[0],
            "confidence_interval_upper": self.confidence_interval[1]
        }


@dataclass
class StatisticalTestResult:
    """통계 검정 결과"""
    test_name: str
    control_mean: float
    treatment_mean: float
    relative_difference: float
    p_value: float
    is_significant: bool
    confidence_level: float
    power: float
    sample_size_control: int
    sample_size_treatment: int

    def to_dict(self) -> dict:
        return {
            "test_name": self.test_name,
            "control_mean": self.control_mean,
            "treatment_mean": self.treatment_mean,
            "relative_difference_percent": self.relative_difference * 100,
            "p_value": self.p_value,
            "is_significant": self.is_significant,
            "confidence_level": self.confidence_level,
            "statistical_power": self.power,
            "sample_size_control": self.sample_size_control,
            "sample_size_treatment": self.sample_size_treatment
        }


# =============================================================================
# Statistical Analysis
# =============================================================================

class StatisticalAnalyzer:
    """통계 분석기"""

    def __init__(self, confidence_level: float = 0.95):
        self.confidence_level = confidence_level
        self.alpha = 1 - confidence_level

    def calculate_sample_size(
        self,
        baseline_rate: float,
        mde: float,
        power: float = 0.8,
        metric_type: MetricType = MetricType.CONTINUOUS
    ) -> int:
        """필요 샘플 크기 계산 (Power Analysis)"""
        z_alpha = stats.norm.ppf(1 - self.alpha / 2)
        z_beta = stats.norm.ppf(power)

        if metric_type == MetricType.BINARY:
            # 이진 메트릭 (비율)
            p1 = baseline_rate
            p2 = baseline_rate * (1 + mde)
            pooled_p = (p1 + p2) / 2

            effect_size = abs(p2 - p1)
            pooled_std = np.sqrt(2 * pooled_p * (1 - pooled_p))

            n = 2 * ((z_alpha + z_beta) ** 2) * (pooled_std ** 2) / (effect_size ** 2)
        else:
            # 연속형 메트릭
            effect_size = baseline_rate * mde
            # 표준편차는 평균의 30%로 가정
            std = baseline_rate * 0.3

            n = 2 * ((z_alpha + z_beta) * std / effect_size) ** 2

        return int(np.ceil(n))

    def t_test(
        self,
        control_data: list[float],
        treatment_data: list[float]
    ) -> StatisticalTestResult:
        """독립표본 t-검정"""
        control_arr = np.array(control_data)
        treatment_arr = np.array(treatment_data)

        # Welch's t-test (등분산 가정 X)
        t_stat, p_value = stats.ttest_ind(
            control_arr, treatment_arr, equal_var=False
        )

        control_mean = np.mean(control_arr)
        treatment_mean = np.mean(treatment_arr)

        relative_diff = (treatment_mean - control_mean) / control_mean if control_mean != 0 else 0

        # 통계적 검정력 계산
        effect_size = abs(treatment_mean - control_mean) / np.sqrt(
            (np.var(control_arr) + np.var(treatment_arr)) / 2
        )
        power = self._calculate_power(
            len(control_arr), len(treatment_arr), effect_size
        )

        return StatisticalTestResult(
            test_name="Welch's t-test",
            control_mean=control_mean,
            treatment_mean=treatment_mean,
            relative_difference=relative_diff,
            p_value=p_value,
            is_significant=p_value < self.alpha,
            confidence_level=self.confidence_level,
            power=power,
            sample_size_control=len(control_arr),
            sample_size_treatment=len(treatment_arr)
        )

    def mann_whitney_u_test(
        self,
        control_data: list[float],
        treatment_data: list[float]
    ) -> StatisticalTestResult:
        """Mann-Whitney U 검정 (비모수 검정)"""
        control_arr = np.array(control_data)
        treatment_arr = np.array(treatment_data)

        _, p_value = stats.mannwhitneyu(
            control_arr, treatment_arr, alternative='two-sided'
        )

        control_mean = np.mean(control_arr)
        treatment_mean = np.mean(treatment_arr)
        relative_diff = (treatment_mean - control_mean) / control_mean if control_mean != 0 else 0

        return StatisticalTestResult(
            test_name="Mann-Whitney U test",
            control_mean=control_mean,
            treatment_mean=treatment_mean,
            relative_difference=relative_diff,
            p_value=p_value,
            is_significant=p_value < self.alpha,
            confidence_level=self.confidence_level,
            power=0.0,  # 비모수 검정은 power 계산 복잡
            sample_size_control=len(control_arr),
            sample_size_treatment=len(treatment_arr)
        )

    def chi_square_test(
        self,
        control_success: int,
        control_total: int,
        treatment_success: int,
        treatment_total: int
    ) -> StatisticalTestResult:
        """카이제곱 검정 (이진 메트릭)"""
        # 2x2 분할표
        observed = np.array([
            [control_success, control_total - control_success],
            [treatment_success, treatment_total - treatment_success]
        ])

        chi2, p_value, _, _ = stats.chi2_contingency(observed)

        control_rate = control_success / control_total
        treatment_rate = treatment_success / treatment_total
        relative_diff = (treatment_rate - control_rate) / control_rate if control_rate != 0 else 0

        return StatisticalTestResult(
            test_name="Chi-square test",
            control_mean=control_rate,
            treatment_mean=treatment_rate,
            relative_difference=relative_diff,
            p_value=p_value,
            is_significant=p_value < self.alpha,
            confidence_level=self.confidence_level,
            power=0.0,
            sample_size_control=control_total,
            sample_size_treatment=treatment_total
        )

    def bayesian_ab_test(
        self,
        control_data: list[float],
        treatment_data: list[float],
        prior_mean: float = 0.0,
        prior_std: float = 1.0,
        num_samples: int = 10000
    ) -> dict:
        """베이지안 A/B 테스트"""
        control_arr = np.array(control_data)
        treatment_arr = np.array(treatment_data)

        # 사후 분포 파라미터 (정규-정규 켤레)
        control_posterior_mean = (
            prior_mean / prior_std**2 + np.sum(control_arr) / np.var(control_arr)
        ) / (1 / prior_std**2 + len(control_arr) / np.var(control_arr))

        treatment_posterior_mean = (
            prior_mean / prior_std**2 + np.sum(treatment_arr) / np.var(treatment_arr)
        ) / (1 / prior_std**2 + len(treatment_arr) / np.var(treatment_arr))

        control_posterior_std = np.sqrt(
            1 / (1 / prior_std**2 + len(control_arr) / np.var(control_arr))
        )
        treatment_posterior_std = np.sqrt(
            1 / (1 / prior_std**2 + len(treatment_arr) / np.var(treatment_arr))
        )

        # 몬테카를로 시뮬레이션
        control_samples = np.random.normal(
            control_posterior_mean, control_posterior_std, num_samples
        )
        treatment_samples = np.random.normal(
            treatment_posterior_mean, treatment_posterior_std, num_samples
        )

        # Treatment이 더 좋을 확률
        prob_treatment_better = np.mean(treatment_samples < control_samples)  # lower is better

        # 예상 손실 (Expected Loss)
        expected_loss_control = np.mean(
            np.maximum(treatment_samples - control_samples, 0)
        )
        expected_loss_treatment = np.mean(
            np.maximum(control_samples - treatment_samples, 0)
        )

        return {
            "probability_treatment_better": prob_treatment_better,
            "expected_loss_control": expected_loss_control,
            "expected_loss_treatment": expected_loss_treatment,
            "control_posterior_mean": control_posterior_mean,
            "treatment_posterior_mean": treatment_posterior_mean,
            "recommendation": "treatment" if prob_treatment_better > 0.95 else "control" if prob_treatment_better < 0.05 else "continue"
        }

    def sequential_analysis(
        self,
        control_data: list[float],
        treatment_data: list[float],
        spending_function: str = "obrien_fleming"
    ) -> dict:
        """순차 분석 (Sequential Testing)"""
        # 중간 분석을 위한 알파 소비 함수
        n = len(control_data) + len(treatment_data)
        max_n = n * 2  # 최대 샘플 크기 가정

        information_fraction = n / max_n

        if spending_function == "obrien_fleming":
            # O'Brien-Fleming 경계
            adjusted_alpha = 2 * (1 - stats.norm.cdf(
                stats.norm.ppf(1 - self.alpha / 2) / np.sqrt(information_fraction)
            ))
        elif spending_function == "pocock":
            # Pocock 경계
            adjusted_alpha = self.alpha * np.log(1 + (np.e - 1) * information_fraction)
        else:
            adjusted_alpha = self.alpha

        # t-검정 수행
        t_stat, p_value = stats.ttest_ind(control_data, treatment_data, equal_var=False)

        return {
            "spending_function": spending_function,
            "information_fraction": information_fraction,
            "adjusted_alpha": adjusted_alpha,
            "p_value": p_value,
            "can_stop_early": p_value < adjusted_alpha,
            "decision": "stop_significant" if p_value < adjusted_alpha else "continue"
        }

    def _calculate_power(
        self,
        n1: int,
        n2: int,
        effect_size: float
    ) -> float:
        """통계적 검정력 계산"""
        z_alpha = stats.norm.ppf(1 - self.alpha / 2)

        # 합동 표준오차
        se = np.sqrt(1/n1 + 1/n2)

        # 비중심 파라미터
        ncp = effect_size / se

        # 검정력
        power = 1 - stats.norm.cdf(z_alpha - ncp) + stats.norm.cdf(-z_alpha - ncp)

        return min(max(power, 0.0), 1.0)


# =============================================================================
# Traffic Router
# =============================================================================

class TrafficRouter:
    """트래픽 라우터 - 요청을 변형에 할당"""

    def __init__(self, allocation_type: TrafficAllocation = TrafficAllocation.HASH_BASED):
        self.allocation_type = allocation_type
        self._sticky_assignments: dict[str, str] = {}

    def assign_variant(
        self,
        variants: list[Variant],
        entity_id: str,
        session_id: str | None = None
    ) -> Variant:
        """변형 할당"""
        if self.allocation_type == TrafficAllocation.RANDOM:
            return self._random_assignment(variants)
        elif self.allocation_type == TrafficAllocation.HASH_BASED:
            return self._hash_based_assignment(variants, entity_id)
        elif self.allocation_type == TrafficAllocation.STICKY:
            return self._sticky_assignment(variants, entity_id, session_id)
        elif self.allocation_type == TrafficAllocation.WEIGHTED:
            return self._weighted_assignment(variants)
        else:
            return self._random_assignment(variants)

    def _random_assignment(self, variants: list[Variant]) -> Variant:
        """순수 랜덤 할당"""
        weights = [v.traffic_weight for v in variants]
        return random.choices(variants, weights=weights, k=1)[0]

    def _hash_based_assignment(
        self,
        variants: list[Variant],
        entity_id: str
    ) -> Variant:
        """해시 기반 할당 (일관성 보장)"""
        hash_value = int(hashlib.md5(entity_id.encode()).hexdigest(), 16)
        normalized = (hash_value % 10000) / 10000

        cumulative_weight = 0.0
        for variant in variants:
            cumulative_weight += variant.traffic_weight
            if normalized < cumulative_weight:
                return variant

        return variants[-1]

    def _sticky_assignment(
        self,
        variants: list[Variant],
        entity_id: str,
        session_id: str | None
    ) -> Variant:
        """세션 고정 할당"""
        key = session_id or entity_id

        if key in self._sticky_assignments:
            variant_id = self._sticky_assignments[key]
            for v in variants:
                if v.id == variant_id:
                    return v

        # 새 할당
        variant = self._hash_based_assignment(variants, entity_id)
        self._sticky_assignments[key] = variant.id
        return variant

    def _weighted_assignment(self, variants: list[Variant]) -> Variant:
        """가중치 기반 할당"""
        return self._random_assignment(variants)


# =============================================================================
# Experiment
# =============================================================================

@dataclass
class Experiment:
    """A/B 테스트 실험"""
    id: str
    name: str
    description: str
    variants: list[Variant]
    metrics: list[Metric]
    status: ExperimentStatus = ExperimentStatus.DRAFT
    traffic_percentage: float = 100.0  # 전체 트래픽 중 실험 참여 비율
    start_time: datetime | None = None
    end_time: datetime | None = None
    created_at: datetime = field(default_factory=datetime.now)

    # 데이터 저장
    observations: dict[str, dict[str, list[float]]] = field(default_factory=dict)
    # {"variant_id": {"metric_name": [values...]}}

    # 트래픽 라우터
    router: TrafficRouter = field(default_factory=TrafficRouter)

    # 분석기
    analyzer: StatisticalAnalyzer = field(default_factory=StatisticalAnalyzer)

    def __post_init__(self):
        """초기화 후 검증"""
        # 변형별 관측치 초기화
        for variant in self.variants:
            if variant.id not in self.observations:
                self.observations[variant.id] = {}
                for metric in self.metrics:
                    self.observations[variant.id][metric.name] = []

    def start(self) -> None:
        """실험 시작"""
        if self.status == ExperimentStatus.DRAFT:
            self.status = ExperimentStatus.RUNNING
            self.start_time = datetime.now()

    def pause(self) -> None:
        """실험 일시정지"""
        if self.status == ExperimentStatus.RUNNING:
            self.status = ExperimentStatus.PAUSED

    def resume(self) -> None:
        """실험 재개"""
        if self.status == ExperimentStatus.PAUSED:
            self.status = ExperimentStatus.RUNNING

    def stop(self) -> None:
        """실험 조기 종료"""
        if self.status in [ExperimentStatus.RUNNING, ExperimentStatus.PAUSED]:
            self.status = ExperimentStatus.STOPPED
            self.end_time = datetime.now()

    def complete(self) -> None:
        """실험 완료"""
        self.status = ExperimentStatus.COMPLETED
        self.end_time = datetime.now()

    def get_variant(self, entity_id: str, session_id: str | None = None) -> Variant | None:
        """엔티티에 할당된 변형 반환"""
        if self.status != ExperimentStatus.RUNNING:
            return None

        # 트래픽 샘플링
        if random.random() * 100 > self.traffic_percentage:
            return None

        return self.router.assign_variant(self.variants, entity_id, session_id)

    def record_observation(
        self,
        variant_id: str,
        metric_name: str,
        value: float
    ) -> None:
        """관측치 기록"""
        if variant_id in self.observations:
            if metric_name in self.observations[variant_id]:
                self.observations[variant_id][metric_name].append(value)

    def get_results(self) -> list[ExperimentResult]:
        """실험 결과 조회"""
        results = []

        for variant in self.variants:
            for metric in self.metrics:
                values = self.observations[variant.id].get(metric.name, [])

                if len(values) > 0:
                    mean = np.mean(values)
                    std = np.std(values)
                    n = len(values)

                    # 95% 신뢰구간
                    margin = 1.96 * std / np.sqrt(n) if n > 0 else 0
                    ci = (mean - margin, mean + margin)

                    results.append(ExperimentResult(
                        variant_id=variant.id,
                        metric_name=metric.name,
                        sample_size=n,
                        mean=mean,
                        std=std,
                        confidence_interval=ci
                    ))

        return results

    def analyze(self, metric_name: str) -> StatisticalTestResult | None:
        """통계 분석 수행"""
        control_variant = next((v for v in self.variants if v.is_control), None)
        treatment_variant = next((v for v in self.variants if not v.is_control), None)

        if not control_variant or not treatment_variant:
            return None

        control_data = self.observations[control_variant.id].get(metric_name, [])
        treatment_data = self.observations[treatment_variant.id].get(metric_name, [])

        if len(control_data) < 30 or len(treatment_data) < 30:
            return None

        return self.analyzer.t_test(control_data, treatment_data)

    def should_stop_early(self, metric_name: str) -> bool:
        """조기 종료 여부 판단 (Sequential Testing)"""
        control_variant = next((v for v in self.variants if v.is_control), None)
        treatment_variant = next((v for v in self.variants if not v.is_control), None)

        if not control_variant or not treatment_variant:
            return False

        control_data = self.observations[control_variant.id].get(metric_name, [])
        treatment_data = self.observations[treatment_variant.id].get(metric_name, [])

        if len(control_data) < 100 or len(treatment_data) < 100:
            return False

        result = self.analyzer.sequential_analysis(control_data, treatment_data)
        return result["can_stop_early"]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "status": self.status.value,
            "variants": [v.to_dict() for v in self.variants],
            "metrics": [m.to_dict() for m in self.metrics],
            "traffic_percentage": self.traffic_percentage,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "created_at": self.created_at.isoformat()
        }


# =============================================================================
# Experiment Manager
# =============================================================================

class ExperimentManager:
    """실험 관리자"""

    def __init__(self):
        self.experiments: dict[str, Experiment] = {}
        self._hooks: dict[str, list[Callable]] = {
            "on_experiment_start": [],
            "on_experiment_end": [],
            "on_variant_assigned": [],
            "on_observation_recorded": []
        }

    def create_experiment(
        self,
        name: str,
        description: str,
        control_model: str,
        treatment_model: str,
        metrics: list[Metric],
        control_config: dict | None = None,
        treatment_config: dict | None = None,
        traffic_percentage: float = 100.0,
        traffic_split: float = 0.5
    ) -> Experiment:
        """새 실험 생성"""
        exp_id = str(uuid.uuid4())[:8]

        control_variant = Variant(
            id=f"{exp_id}_control",
            name="Control",
            model_version=control_model,
            config=control_config or {},
            traffic_weight=traffic_split,
            is_control=True
        )

        treatment_variant = Variant(
            id=f"{exp_id}_treatment",
            name="Treatment",
            model_version=treatment_model,
            config=treatment_config or {},
            traffic_weight=1 - traffic_split,
            is_control=False
        )

        experiment = Experiment(
            id=exp_id,
            name=name,
            description=description,
            variants=[control_variant, treatment_variant],
            metrics=metrics,
            traffic_percentage=traffic_percentage
        )

        self.experiments[exp_id] = experiment
        return experiment

    def create_multivariate_experiment(
        self,
        name: str,
        description: str,
        variants: list[dict],  # [{"name": "A", "model": "v1", "config": {}, "weight": 0.33}]
        metrics: list[Metric],
        traffic_percentage: float = 100.0
    ) -> Experiment:
        """다변량 실험 생성 (A/B/n)"""
        exp_id = str(uuid.uuid4())[:8]

        variant_objects = []
        for i, v in enumerate(variants):
            variant_objects.append(Variant(
                id=f"{exp_id}_v{i}",
                name=v["name"],
                model_version=v["model"],
                config=v.get("config", {}),
                traffic_weight=v.get("weight", 1 / len(variants)),
                is_control=(i == 0)  # 첫 번째를 대조군으로
            ))

        experiment = Experiment(
            id=exp_id,
            name=name,
            description=description,
            variants=variant_objects,
            metrics=metrics,
            traffic_percentage=traffic_percentage
        )

        self.experiments[exp_id] = experiment
        return experiment

    def start_experiment(self, experiment_id: str) -> bool:
        """실험 시작"""
        if experiment_id in self.experiments:
            exp = self.experiments[experiment_id]
            exp.start()
            self._trigger_hook("on_experiment_start", exp)
            return True
        return False

    def stop_experiment(self, experiment_id: str) -> bool:
        """실험 종료"""
        if experiment_id in self.experiments:
            exp = self.experiments[experiment_id]
            exp.stop()
            self._trigger_hook("on_experiment_end", exp)
            return True
        return False

    def get_variant_for_request(
        self,
        experiment_id: str,
        entity_id: str,
        session_id: str | None = None
    ) -> Variant | None:
        """요청에 대한 변형 할당"""
        if experiment_id not in self.experiments:
            return None

        exp = self.experiments[experiment_id]
        variant = exp.get_variant(entity_id, session_id)

        if variant:
            self._trigger_hook("on_variant_assigned", exp, variant, entity_id)

        return variant

    def record_metric(
        self,
        experiment_id: str,
        variant_id: str,
        metric_name: str,
        value: float
    ) -> bool:
        """메트릭 기록"""
        if experiment_id not in self.experiments:
            return False

        exp = self.experiments[experiment_id]
        exp.record_observation(variant_id, metric_name, value)
        self._trigger_hook("on_observation_recorded", exp, variant_id, metric_name, value)

        return True

    def get_experiment_status(self, experiment_id: str) -> dict | None:
        """실험 상태 조회"""
        if experiment_id not in self.experiments:
            return None

        exp = self.experiments[experiment_id]
        results = exp.get_results()

        return {
            "experiment": exp.to_dict(),
            "results": [r.to_dict() for r in results]
        }

    def analyze_experiment(self, experiment_id: str) -> dict | None:
        """실험 분석"""
        if experiment_id not in self.experiments:
            return None

        exp = self.experiments[experiment_id]
        analysis_results = {}

        for metric in exp.metrics:
            result = exp.analyze(metric.name)
            if result:
                analysis_results[metric.name] = result.to_dict()

        return {
            "experiment_id": experiment_id,
            "analysis": analysis_results,
            "recommendation": self._get_recommendation(exp, analysis_results)
        }

    def get_active_experiments(self) -> list[Experiment]:
        """활성 실험 목록"""
        return [
            exp for exp in self.experiments.values()
            if exp.status == ExperimentStatus.RUNNING
        ]

    def register_hook(self, event: str, callback: Callable) -> None:
        """이벤트 훅 등록"""
        if event in self._hooks:
            self._hooks[event].append(callback)

    def _trigger_hook(self, event: str, *args) -> None:
        """훅 실행"""
        for callback in self._hooks.get(event, []):
            try:
                callback(*args)
            except Exception:
                pass

    def _get_recommendation(
        self,
        experiment: Experiment,
        analysis: dict
    ) -> str:
        """실험 권장 사항"""
        primary_metric = next(
            (m for m in experiment.metrics if m.is_primary), None
        )

        if not primary_metric:
            return "no_primary_metric_defined"

        if primary_metric.name not in analysis:
            return "insufficient_data"

        result = analysis[primary_metric.name]

        if not result.get("is_significant", False):
            return "continue_experiment"

        if result.get("relative_difference_percent", 0) > 0:
            if primary_metric.direction == "increase":
                return "adopt_treatment"
            else:
                return "keep_control"
        else:
            if primary_metric.direction == "decrease":
                return "adopt_treatment"
            else:
                return "keep_control"


# =============================================================================
# Canary Deployment Manager
# =============================================================================

class CanaryDeploymentManager:
    """카나리 배포 관리자"""

    def __init__(self, experiment_manager: ExperimentManager):
        self.experiment_manager = experiment_manager
        self.canary_experiments: dict[str, str] = {}  # model_id -> experiment_id

    def start_canary_deployment(
        self,
        model_id: str,
        current_version: str,
        new_version: str,
        initial_traffic: float = 5.0,  # 5% 시작
        success_metrics: list[Metric] | None = None
    ) -> str:
        """카나리 배포 시작"""
        if success_metrics is None:
            success_metrics = [
                Metric(
                    name="energy_consumption",
                    type=MetricType.CONTINUOUS,
                    is_primary=True,
                    direction="decrease"
                ),
                Metric(
                    name="prediction_error",
                    type=MetricType.CONTINUOUS,
                    is_primary=False,
                    direction="decrease"
                )
            ]

        experiment = self.experiment_manager.create_experiment(
            name=f"Canary: {model_id} {current_version} -> {new_version}",
            description="Canary deployment experiment",
            control_model=current_version,
            treatment_model=new_version,
            metrics=success_metrics,
            traffic_percentage=100.0,
            traffic_split=1 - (initial_traffic / 100)  # treatment gets initial_traffic%
        )

        self.experiment_manager.start_experiment(experiment.id)
        self.canary_experiments[model_id] = experiment.id

        return experiment.id

    def increase_canary_traffic(
        self,
        model_id: str,
        new_traffic_percentage: float
    ) -> bool:
        """카나리 트래픽 증가"""
        if model_id not in self.canary_experiments:
            return False

        exp_id = self.canary_experiments[model_id]
        exp = self.experiment_manager.experiments.get(exp_id)

        if exp:
            # Treatment 변형의 트래픽 가중치 업데이트
            for variant in exp.variants:
                if not variant.is_control:
                    variant.traffic_weight = new_traffic_percentage / 100
                else:
                    variant.traffic_weight = 1 - (new_traffic_percentage / 100)
            return True

        return False

    def promote_canary(self, model_id: str) -> bool:
        """카나리 승격 (새 버전을 100%로)"""
        return self.increase_canary_traffic(model_id, 100.0)

    def rollback_canary(self, model_id: str) -> bool:
        """카나리 롤백"""
        if model_id not in self.canary_experiments:
            return False

        exp_id = self.canary_experiments[model_id]
        self.experiment_manager.stop_experiment(exp_id)
        del self.canary_experiments[model_id]

        return True

    def get_canary_health(self, model_id: str) -> dict | None:
        """카나리 상태 조회"""
        if model_id not in self.canary_experiments:
            return None

        exp_id = self.canary_experiments[model_id]
        return self.experiment_manager.analyze_experiment(exp_id)

    def auto_promote_or_rollback(
        self,
        model_id: str,
        min_sample_size: int = 1000,
        significance_threshold: float = 0.05
    ) -> str:
        """자동 승격 또는 롤백"""
        health = self.get_canary_health(model_id)

        if not health:
            return "experiment_not_found"

        recommendation = health.get("recommendation", "")

        if recommendation == "adopt_treatment":
            self.promote_canary(model_id)
            return "promoted"
        elif recommendation == "keep_control":
            self.rollback_canary(model_id)
            return "rolled_back"
        else:
            return "continue_monitoring"


# =============================================================================
# FastAPI Router
# =============================================================================

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/experiments", tags=["A/B Testing"])

# 글로벌 매니저
experiment_manager = ExperimentManager()
canary_manager = CanaryDeploymentManager(experiment_manager)


class CreateExperimentRequest(BaseModel):
    name: str
    description: str
    control_model: str
    treatment_model: str
    metric_names: list[str]
    traffic_percentage: float = 100.0
    traffic_split: float = 0.5


class RecordMetricRequest(BaseModel):
    variant_id: str
    metric_name: str
    value: float


class CanaryDeploymentRequest(BaseModel):
    model_id: str
    current_version: str
    new_version: str
    initial_traffic: float = 5.0


@router.post("/create")
async def create_experiment(request: CreateExperimentRequest):
    """새 A/B 테스트 실험 생성"""
    metrics = [
        Metric(
            name=name,
            type=MetricType.CONTINUOUS,
            is_primary=(i == 0)
        )
        for i, name in enumerate(request.metric_names)
    ]

    experiment = experiment_manager.create_experiment(
        name=request.name,
        description=request.description,
        control_model=request.control_model,
        treatment_model=request.treatment_model,
        metrics=metrics,
        traffic_percentage=request.traffic_percentage,
        traffic_split=request.traffic_split
    )

    return {"experiment_id": experiment.id, "experiment": experiment.to_dict()}


@router.post("/{experiment_id}/start")
async def start_experiment(experiment_id: str):
    """실험 시작"""
    if experiment_manager.start_experiment(experiment_id):
        return {"status": "started", "experiment_id": experiment_id}
    raise HTTPException(status_code=404, detail="Experiment not found")


@router.post("/{experiment_id}/stop")
async def stop_experiment(experiment_id: str):
    """실험 중지"""
    if experiment_manager.stop_experiment(experiment_id):
        return {"status": "stopped", "experiment_id": experiment_id}
    raise HTTPException(status_code=404, detail="Experiment not found")


@router.get("/{experiment_id}/variant")
async def get_variant(experiment_id: str, entity_id: str, session_id: str | None = None):
    """엔티티에 할당된 변형 조회"""
    variant = experiment_manager.get_variant_for_request(
        experiment_id, entity_id, session_id
    )

    if variant:
        return {"variant": variant.to_dict()}
    return {"variant": None, "message": "Not enrolled in experiment"}


@router.post("/{experiment_id}/record")
async def record_metric(experiment_id: str, request: RecordMetricRequest):
    """메트릭 기록"""
    success = experiment_manager.record_metric(
        experiment_id,
        request.variant_id,
        request.metric_name,
        request.value
    )

    if success:
        return {"status": "recorded"}
    raise HTTPException(status_code=404, detail="Experiment not found")


@router.get("/{experiment_id}/status")
async def get_status(experiment_id: str):
    """실험 상태 조회"""
    status = experiment_manager.get_experiment_status(experiment_id)

    if status:
        return status
    raise HTTPException(status_code=404, detail="Experiment not found")


@router.get("/{experiment_id}/analyze")
async def analyze(experiment_id: str):
    """실험 분석"""
    analysis = experiment_manager.analyze_experiment(experiment_id)

    if analysis:
        return analysis
    raise HTTPException(status_code=404, detail="Experiment not found")


@router.get("/active")
async def get_active_experiments():
    """활성 실험 목록"""
    experiments = experiment_manager.get_active_experiments()
    return {"experiments": [exp.to_dict() for exp in experiments]}


# Canary Deployment Endpoints
@router.post("/canary/start")
async def start_canary(request: CanaryDeploymentRequest):
    """카나리 배포 시작"""
    experiment_id = canary_manager.start_canary_deployment(
        model_id=request.model_id,
        current_version=request.current_version,
        new_version=request.new_version,
        initial_traffic=request.initial_traffic
    )

    return {
        "status": "canary_started",
        "experiment_id": experiment_id,
        "model_id": request.model_id,
        "traffic_percentage": request.initial_traffic
    }


@router.post("/canary/{model_id}/increase")
async def increase_canary(model_id: str, traffic_percentage: float):
    """카나리 트래픽 증가"""
    if canary_manager.increase_canary_traffic(model_id, traffic_percentage):
        return {"status": "traffic_increased", "traffic_percentage": traffic_percentage}
    raise HTTPException(status_code=404, detail="Canary not found")


@router.post("/canary/{model_id}/promote")
async def promote_canary(model_id: str):
    """카나리 승격"""
    if canary_manager.promote_canary(model_id):
        return {"status": "promoted", "model_id": model_id}
    raise HTTPException(status_code=404, detail="Canary not found")


@router.post("/canary/{model_id}/rollback")
async def rollback_canary(model_id: str):
    """카나리 롤백"""
    if canary_manager.rollback_canary(model_id):
        return {"status": "rolled_back", "model_id": model_id}
    raise HTTPException(status_code=404, detail="Canary not found")


@router.get("/canary/{model_id}/health")
async def canary_health(model_id: str):
    """카나리 상태 조회"""
    health = canary_manager.get_canary_health(model_id)

    if health:
        return health
    raise HTTPException(status_code=404, detail="Canary not found")


if __name__ == "__main__":
    # 테스트
    manager = ExperimentManager()

    # 실험 생성
    exp = manager.create_experiment(
        name="LSTM vs Transformer",
        description="Compare LSTM and Transformer for moisture prediction",
        control_model="lstm_v1.0",
        treatment_model="transformer_v1.0",
        metrics=[
            Metric("mape", MetricType.CONTINUOUS, is_primary=True, direction="decrease"),
            Metric("inference_time_ms", MetricType.CONTINUOUS, direction="decrease")
        ]
    )

    print(f"Created experiment: {exp.id}")

    # 실험 시작
    manager.start_experiment(exp.id)

    # 시뮬레이션 데이터 생성
    import random
    for _ in range(1000):
        entity_id = f"sensor_{random.randint(1, 100)}"
        variant = manager.get_variant_for_request(exp.id, entity_id)

        if variant:
            # 시뮬레이션: Treatment가 약간 더 좋은 성능
            if variant.is_control:
                mape = random.gauss(5.0, 1.0)
                inference_time = random.gauss(10.0, 2.0)
            else:
                mape = random.gauss(4.5, 1.0)  # 10% 개선
                inference_time = random.gauss(8.0, 1.5)  # 20% 개선

            manager.record_metric(exp.id, variant.id, "mape", mape)
            manager.record_metric(exp.id, variant.id, "inference_time_ms", inference_time)

    # 분석
    analysis = manager.analyze_experiment(exp.id)
    print(json.dumps(analysis, indent=2, default=str))
