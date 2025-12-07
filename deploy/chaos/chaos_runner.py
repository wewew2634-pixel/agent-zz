# =============================================================================
# SludgeAI Chaos Engineering Runner
# Automated Chaos Experiment Orchestration
# =============================================================================

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Callable

import httpx
from kubernetes import client, config
from kubernetes.client.rest import ApiException


# =============================================================================
# Configuration & Types
# =============================================================================

class ExperimentStatus(Enum):
    """실험 상태"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ABORTED = "aborted"


class ExperimentType(Enum):
    """실험 유형"""
    POD_DELETE = "pod-delete"
    POD_CPU_HOG = "pod-cpu-hog"
    POD_MEMORY_HOG = "pod-memory-hog"
    POD_NETWORK_LATENCY = "pod-network-latency"
    POD_NETWORK_LOSS = "pod-network-loss"
    POD_NETWORK_PARTITION = "pod-network-partition"
    POD_IO_STRESS = "pod-io-stress"
    CONTAINER_KILL = "container-kill"
    NODE_DRAIN = "node-drain"
    DNS_ERROR = "pod-dns-error"


@dataclass
class ChaosExperiment:
    """카오스 실험 정의"""
    name: str
    experiment_type: ExperimentType
    target_app: str
    target_namespace: str = "sludge-ai"
    duration_seconds: int = 60
    parameters: Dict[str, Any] = field(default_factory=dict)
    probes: List[Dict] = field(default_factory=list)
    schedule: Optional[str] = None  # Cron expression
    enabled: bool = True


@dataclass
class ExperimentResult:
    """실험 결과"""
    experiment_name: str
    status: ExperimentStatus
    start_time: datetime
    end_time: Optional[datetime] = None
    verdict: str = "N/A"
    probe_results: List[Dict] = field(default_factory=list)
    failure_reason: Optional[str] = None
    metrics: Dict[str, float] = field(default_factory=dict)


# =============================================================================
# Chaos Runner
# =============================================================================

class ChaosRunner:
    """카오스 실험 실행기"""

    def __init__(
        self,
        namespace: str = "sludge-ai",
        litmus_namespace: str = "litmus"
    ):
        self.namespace = namespace
        self.litmus_namespace = litmus_namespace
        self.logger = logging.getLogger(__name__)

        # Kubernetes 클라이언트
        try:
            config.load_incluster_config()
        except config.ConfigException:
            config.load_kube_config()

        self.custom_api = client.CustomObjectsApi()
        self.core_api = client.CoreV1Api()

        # LitmusChaos API 그룹
        self.group = "litmuschaos.io"
        self.version = "v1alpha1"

        # 실험 기록
        self.experiment_history: List[ExperimentResult] = []

        # 콜백
        self._on_experiment_start: Optional[Callable] = None
        self._on_experiment_end: Optional[Callable] = None
        self._on_probe_failure: Optional[Callable] = None

    def register_callbacks(
        self,
        on_start: Callable = None,
        on_end: Callable = None,
        on_probe_failure: Callable = None
    ):
        """콜백 등록"""
        self._on_experiment_start = on_start
        self._on_experiment_end = on_end
        self._on_probe_failure = on_probe_failure

    async def run_experiment(
        self,
        experiment: ChaosExperiment
    ) -> ExperimentResult:
        """단일 실험 실행"""
        self.logger.info(f"Starting chaos experiment: {experiment.name}")

        result = ExperimentResult(
            experiment_name=experiment.name,
            status=ExperimentStatus.PENDING,
            start_time=datetime.now()
        )

        try:
            # 콜백 호출
            if self._on_experiment_start:
                await self._on_experiment_start(experiment)

            # ChaosEngine 생성
            engine_spec = self._build_chaos_engine(experiment)
            await self._create_chaos_engine(engine_spec)

            result.status = ExperimentStatus.RUNNING

            # 실험 모니터링
            await self._monitor_experiment(experiment, result)

            # 결과 수집
            chaos_result = await self._get_chaos_result(experiment.name)
            result.verdict = chaos_result.get("spec", {}).get("experimentStatus", {}).get("verdict", "N/A")

            if result.verdict == "Pass":
                result.status = ExperimentStatus.COMPLETED
            else:
                result.status = ExperimentStatus.FAILED
                result.failure_reason = chaos_result.get("spec", {}).get("experimentStatus", {}).get("failStep", "")

        except Exception as e:
            self.logger.error(f"Experiment failed: {e}")
            result.status = ExperimentStatus.FAILED
            result.failure_reason = str(e)

        finally:
            result.end_time = datetime.now()
            self.experiment_history.append(result)

            # 콜백 호출
            if self._on_experiment_end:
                await self._on_experiment_end(experiment, result)

            # 정리
            await self._cleanup_chaos_engine(experiment.name)

        return result

    async def run_experiment_suite(
        self,
        experiments: List[ChaosExperiment],
        parallel: bool = False,
        abort_on_failure: bool = True
    ) -> List[ExperimentResult]:
        """실험 스위트 실행"""
        results = []

        if parallel:
            tasks = [
                self.run_experiment(exp)
                for exp in experiments
                if exp.enabled
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)
        else:
            for experiment in experiments:
                if not experiment.enabled:
                    continue

                result = await self.run_experiment(experiment)
                results.append(result)

                if abort_on_failure and result.status == ExperimentStatus.FAILED:
                    self.logger.warning(f"Aborting suite due to failed experiment: {experiment.name}")
                    break

        return results

    def _build_chaos_engine(self, experiment: ChaosExperiment) -> Dict:
        """ChaosEngine 스펙 생성"""
        engine = {
            "apiVersion": f"{self.group}/{self.version}",
            "kind": "ChaosEngine",
            "metadata": {
                "name": experiment.name,
                "namespace": self.namespace,
                "labels": {
                    "chaos.type": experiment.experiment_type.value,
                    "app.kubernetes.io/managed-by": "chaos-runner"
                }
            },
            "spec": {
                "engineState": "active",
                "appinfo": {
                    "appns": experiment.target_namespace,
                    "applabel": f"app={experiment.target_app}",
                    "appkind": "deployment"
                },
                "chaosServiceAccount": "litmus-admin",
                "experiments": [{
                    "name": experiment.experiment_type.value,
                    "spec": {
                        "components": {
                            "env": self._build_env_vars(experiment)
                        },
                        "probe": self._build_probes(experiment)
                    }
                }]
            }
        }

        return engine

    def _build_env_vars(self, experiment: ChaosExperiment) -> List[Dict]:
        """환경변수 생성"""
        env_vars = [
            {"name": "TOTAL_CHAOS_DURATION", "value": str(experiment.duration_seconds)}
        ]

        # 실험 유형별 기본값
        defaults = {
            ExperimentType.POD_DELETE: {
                "CHAOS_INTERVAL": "10",
                "FORCE": "false",
                "PODS_AFFECTED_PERC": "50"
            },
            ExperimentType.POD_CPU_HOG: {
                "CPU_CORES": "1",
                "CPU_LOAD": "80"
            },
            ExperimentType.POD_MEMORY_HOG: {
                "MEMORY_CONSUMPTION": "500",
                "NUMBER_OF_WORKERS": "1"
            },
            ExperimentType.POD_NETWORK_LATENCY: {
                "NETWORK_LATENCY": "100",
                "JITTER": "20",
                "NETWORK_INTERFACE": "eth0"
            },
            ExperimentType.POD_NETWORK_LOSS: {
                "NETWORK_PACKET_LOSS_PERCENTAGE": "30",
                "NETWORK_INTERFACE": "eth0"
            }
        }

        # 기본값 적용
        if experiment.experiment_type in defaults:
            for key, value in defaults[experiment.experiment_type].items():
                env_vars.append({"name": key, "value": value})

        # 사용자 정의 파라미터 오버라이드
        for key, value in experiment.parameters.items():
            # 기존 환경변수 업데이트 또는 추가
            found = False
            for env in env_vars:
                if env["name"] == key:
                    env["value"] = str(value)
                    found = True
                    break
            if not found:
                env_vars.append({"name": key, "value": str(value)})

        return env_vars

    def _build_probes(self, experiment: ChaosExperiment) -> List[Dict]:
        """프로브 생성"""
        probes = []

        # 기본 Health Check 프로브
        probes.append({
            "name": "health-check",
            "type": "httpProbe",
            "mode": "Continuous",
            "runProperties": {
                "probeTimeout": 5,
                "retry": 3,
                "interval": 5
            },
            "httpProbe/inputs": {
                "url": f"http://{experiment.target_app}:8080/health",
                "method": {
                    "get": {
                        "criteria": "==",
                        "responseCode": "200"
                    }
                }
            }
        })

        # 사용자 정의 프로브
        probes.extend(experiment.probes)

        return probes

    async def _create_chaos_engine(self, engine_spec: Dict):
        """ChaosEngine 생성"""
        try:
            self.custom_api.create_namespaced_custom_object(
                group=self.group,
                version=self.version,
                namespace=self.namespace,
                plural="chaosengines",
                body=engine_spec
            )
        except ApiException as e:
            if e.status == 409:  # Already exists
                await self._delete_chaos_engine(engine_spec["metadata"]["name"])
                self.custom_api.create_namespaced_custom_object(
                    group=self.group,
                    version=self.version,
                    namespace=self.namespace,
                    plural="chaosengines",
                    body=engine_spec
                )
            else:
                raise

    async def _delete_chaos_engine(self, name: str):
        """ChaosEngine 삭제"""
        try:
            self.custom_api.delete_namespaced_custom_object(
                group=self.group,
                version=self.version,
                namespace=self.namespace,
                plural="chaosengines",
                name=name
            )
        except ApiException as e:
            if e.status != 404:
                raise

    async def _cleanup_chaos_engine(self, name: str):
        """정리 작업"""
        await self._delete_chaos_engine(name)

    async def _monitor_experiment(
        self,
        experiment: ChaosExperiment,
        result: ExperimentResult
    ):
        """실험 모니터링"""
        timeout = experiment.duration_seconds + 60  # 여유 시간
        start_time = datetime.now()

        while (datetime.now() - start_time).seconds < timeout:
            try:
                engine = self.custom_api.get_namespaced_custom_object(
                    group=self.group,
                    version=self.version,
                    namespace=self.namespace,
                    plural="chaosengines",
                    name=experiment.name
                )

                status = engine.get("status", {})
                engine_status = status.get("engineStatus", "")

                if engine_status in ["completed", "stopped"]:
                    break

                # 프로브 실패 체크
                experiments_status = status.get("experiments", [])
                for exp_status in experiments_status:
                    if exp_status.get("status") == "Running":
                        probes = exp_status.get("probeStatuses", [])
                        for probe in probes:
                            if probe.get("status", {}).get("verdict") == "Fail":
                                if self._on_probe_failure:
                                    await self._on_probe_failure(
                                        experiment,
                                        probe.get("name"),
                                        probe.get("status", {}).get("description")
                                    )
                                result.probe_results.append({
                                    "name": probe.get("name"),
                                    "verdict": "Fail",
                                    "description": probe.get("status", {}).get("description")
                                })

            except ApiException:
                pass

            await asyncio.sleep(5)

    async def _get_chaos_result(self, engine_name: str) -> Dict:
        """ChaosResult 조회"""
        try:
            results = self.custom_api.list_namespaced_custom_object(
                group=self.group,
                version=self.version,
                namespace=self.namespace,
                plural="chaosresults",
                label_selector=f"chaosUID={engine_name}"
            )

            if results.get("items"):
                return results["items"][0]

        except ApiException:
            pass

        return {}


# =============================================================================
# Chaos Scheduler
# =============================================================================

class ChaosScheduler:
    """카오스 실험 스케줄러"""

    def __init__(self, runner: ChaosRunner):
        self.runner = runner
        self.logger = logging.getLogger(__name__)
        self.scheduled_experiments: Dict[str, ChaosExperiment] = {}
        self._running = False

    def schedule(self, experiment: ChaosExperiment):
        """실험 스케줄 등록"""
        if experiment.schedule:
            self.scheduled_experiments[experiment.name] = experiment
            self.logger.info(f"Scheduled experiment: {experiment.name} ({experiment.schedule})")

    def unschedule(self, experiment_name: str):
        """실험 스케줄 해제"""
        if experiment_name in self.scheduled_experiments:
            del self.scheduled_experiments[experiment_name]

    async def start(self):
        """스케줄러 시작"""
        self._running = True
        while self._running:
            await self._check_schedules()
            await asyncio.sleep(60)

    def stop(self):
        """스케줄러 중지"""
        self._running = False

    async def _check_schedules(self):
        """스케줄 체크 (간단한 구현)"""
        # 실제로는 croniter 등을 사용하여 cron 표현식 파싱
        pass


# =============================================================================
# GameDay Manager
# =============================================================================

class GameDayManager:
    """GameDay 관리자 - 정기 카오스 테스트"""

    def __init__(self, runner: ChaosRunner):
        self.runner = runner
        self.logger = logging.getLogger(__name__)

    async def run_gameday(
        self,
        name: str,
        experiments: List[ChaosExperiment],
        notify_channel: str = None
    ) -> Dict:
        """GameDay 실행"""
        self.logger.info(f"Starting GameDay: {name}")

        start_time = datetime.now()
        results = []

        for experiment in experiments:
            self.logger.info(f"Running experiment: {experiment.name}")
            result = await self.runner.run_experiment(experiment)
            results.append(result)

            # 실패 시 5분 대기 후 계속
            if result.status == ExperimentStatus.FAILED:
                self.logger.warning(f"Experiment {experiment.name} failed, waiting 5 minutes...")
                await asyncio.sleep(300)

        end_time = datetime.now()

        # 결과 요약
        summary = {
            "name": name,
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "duration_minutes": (end_time - start_time).seconds // 60,
            "total_experiments": len(results),
            "passed": sum(1 for r in results if r.status == ExperimentStatus.COMPLETED),
            "failed": sum(1 for r in results if r.status == ExperimentStatus.FAILED),
            "experiments": [
                {
                    "name": r.experiment_name,
                    "status": r.status.value,
                    "verdict": r.verdict,
                    "failure_reason": r.failure_reason
                }
                for r in results
            ]
        }

        self.logger.info(f"GameDay {name} completed: {summary['passed']}/{summary['total_experiments']} passed")

        return summary


# =============================================================================
# Predefined Experiment Suites
# =============================================================================

class ExperimentSuites:
    """사전 정의된 실험 스위트"""

    @staticmethod
    def resilience_basic() -> List[ChaosExperiment]:
        """기본 복원력 테스트"""
        return [
            ChaosExperiment(
                name="prediction-pod-delete",
                experiment_type=ExperimentType.POD_DELETE,
                target_app="prediction-service",
                duration_seconds=30,
                parameters={"PODS_AFFECTED_PERC": "30"}
            ),
            ChaosExperiment(
                name="control-network-latency",
                experiment_type=ExperimentType.POD_NETWORK_LATENCY,
                target_app="control-service",
                duration_seconds=60,
                parameters={"NETWORK_LATENCY": "50"}
            ),
            ChaosExperiment(
                name="monitoring-cpu-stress",
                experiment_type=ExperimentType.POD_CPU_HOG,
                target_app="monitoring-service",
                duration_seconds=120,
                parameters={"CPU_LOAD": "70"}
            )
        ]

    @staticmethod
    def ml_serving_resilience() -> List[ChaosExperiment]:
        """ML 서빙 복원력 테스트"""
        return [
            ChaosExperiment(
                name="lstm-memory-stress",
                experiment_type=ExperimentType.POD_MEMORY_HOG,
                target_app="lstm-serving",
                duration_seconds=60,
                parameters={"MEMORY_CONSUMPTION": "1000"}
            ),
            ChaosExperiment(
                name="rl-pod-delete",
                experiment_type=ExperimentType.POD_DELETE,
                target_app="rl-serving",
                duration_seconds=30
            )
        ]

    @staticmethod
    def full_chaos() -> List[ChaosExperiment]:
        """전체 카오스 테스트"""
        return (
            ExperimentSuites.resilience_basic() +
            ExperimentSuites.ml_serving_resilience() +
            [
                ChaosExperiment(
                    name="network-partition-test",
                    experiment_type=ExperimentType.POD_NETWORK_PARTITION,
                    target_app="api-gateway",
                    duration_seconds=30
                ),
                ChaosExperiment(
                    name="container-kill-test",
                    experiment_type=ExperimentType.CONTAINER_KILL,
                    target_app="websocket-service",
                    duration_seconds=60
                )
            ]
        )


# =============================================================================
# Example Usage
# =============================================================================

async def main():
    """메인 함수"""
    logging.basicConfig(level=logging.INFO)

    runner = ChaosRunner()

    # 콜백 등록
    async def on_start(exp):
        print(f"🔥 Starting: {exp.name}")

    async def on_end(exp, result):
        emoji = "✅" if result.status == ExperimentStatus.COMPLETED else "❌"
        print(f"{emoji} Completed: {exp.name} - {result.verdict}")

    runner.register_callbacks(on_start=on_start, on_end=on_end)

    # 기본 복원력 테스트 실행
    experiments = ExperimentSuites.resilience_basic()
    results = await runner.run_experiment_suite(experiments)

    # 결과 출력
    for result in results:
        print(f"{result.experiment_name}: {result.status.value}")


if __name__ == "__main__":
    asyncio.run(main())
