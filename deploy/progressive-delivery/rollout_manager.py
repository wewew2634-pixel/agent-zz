# =============================================================================
# SludgeAI Progressive Delivery - Rollout Manager
# Automated Deployment Orchestration with Argo Rollouts
# =============================================================================

"""
Rollout Manager for SludgeAI Platform

Features:
- Canary deployment automation
- Blue-Green deployment orchestration
- Analysis run management
- Rollback automation
- Deployment metrics
- Slack/PagerDuty notifications

Deployment Strategies:
- Canary: Gradual traffic shifting with analysis
- Blue-Green: Instant switch with preview
- A/B Testing: Feature-based traffic splitting
- Experiment: Side-by-side comparison
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

import aiohttp
from kubernetes import client, config, watch
from kubernetes.client.rest import ApiException
from prometheus_client import Counter, Gauge, Histogram

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# =============================================================================
# Metrics
# =============================================================================

ROLLOUT_COUNT = Counter(
    'rollout_total',
    'Total rollout operations',
    ['service', 'strategy', 'result']
)

ROLLOUT_DURATION = Histogram(
    'rollout_duration_seconds',
    'Time to complete rollout',
    ['service', 'strategy'],
    buckets=[60, 300, 600, 1800, 3600, 7200]
)

ROLLOUT_CURRENT_STEP = Gauge(
    'rollout_current_step',
    'Current step in rollout',
    ['service']
)

ANALYSIS_RUNS = Counter(
    'analysis_runs_total',
    'Total analysis runs',
    ['service', 'template', 'result']
)

CANARY_WEIGHT = Gauge(
    'canary_weight_percent',
    'Current canary traffic weight',
    ['service']
)


# =============================================================================
# Enums & Data Classes
# =============================================================================

class RolloutStrategy(Enum):
    """Deployment strategy types."""
    CANARY = "canary"
    BLUE_GREEN = "blueGreen"
    RECREATE = "recreate"


class RolloutPhase(Enum):
    """Rollout lifecycle phases."""
    PROGRESSING = "Progressing"
    PAUSED = "Paused"
    HEALTHY = "Healthy"
    DEGRADED = "Degraded"
    ABORT = "Abort"


class AnalysisPhase(Enum):
    """Analysis run phases."""
    PENDING = "Pending"
    RUNNING = "Running"
    SUCCESSFUL = "Successful"
    FAILED = "Failed"
    INCONCLUSIVE = "Inconclusive"
    ERROR = "Error"


@dataclass
class RolloutStep:
    """Rollout step configuration."""
    index: int
    step_type: str  # setWeight, pause, analysis, experiment
    weight: Optional[int] = None
    duration: Optional[str] = None
    analysis_templates: List[str] = field(default_factory=list)
    status: str = "pending"


@dataclass
class AnalysisResult:
    """Analysis run result."""
    name: str
    template: str
    phase: AnalysisPhase
    started_at: datetime
    completed_at: Optional[datetime]
    metrics: Dict[str, Any]
    message: str = ""


@dataclass
class RolloutStatus:
    """Current rollout status."""
    name: str
    namespace: str
    strategy: RolloutStrategy
    phase: RolloutPhase
    current_step: int
    total_steps: int
    stable_revision: str
    canary_revision: Optional[str]
    canary_weight: int
    ready_replicas: int
    available_replicas: int
    current_analysis: Optional[AnalysisResult]
    message: str
    started_at: datetime
    updated_at: datetime


@dataclass
class DeploymentRequest:
    """Deployment request configuration."""
    service_name: str
    image: str
    tag: str
    strategy: RolloutStrategy
    replicas: int = 3
    resources: Optional[Dict[str, Any]] = None
    env_vars: Optional[Dict[str, str]] = None
    analysis_templates: List[str] = field(default_factory=list)
    notify_channels: List[str] = field(default_factory=list)
    auto_promote: bool = True
    auto_promote_delay: int = 300  # seconds


# =============================================================================
# Rollout Manager
# =============================================================================

class RolloutManager:
    """
    Manages progressive delivery with Argo Rollouts.

    Capabilities:
    - Deploy with canary/blue-green strategies
    - Monitor rollout progress
    - Automated analysis-based promotion
    - Manual promotion gates
    - Rollback automation
    - Multi-service orchestration
    """

    def __init__(
        self,
        kubeconfig_path: Optional[str] = None,
        slack_webhook: Optional[str] = None
    ):
        """Initialize rollout manager."""
        try:
            if kubeconfig_path:
                config.load_kube_config(config_file=kubeconfig_path)
            else:
                config.load_incluster_config()
        except config.ConfigException:
            config.load_kube_config()

        self.custom_api = client.CustomObjectsApi()
        self.core_api = client.CoreV1Api()
        self.apps_api = client.AppsV1Api()

        self.rollouts_group = "argoproj.io"
        self.rollouts_version = "v1alpha1"
        self.rollouts_plural = "rollouts"
        self.analysis_plural = "analysisruns"

        self.slack_webhook = slack_webhook
        self.active_rollouts: Dict[str, RolloutStatus] = {}

    async def deploy(
        self,
        request: DeploymentRequest
    ) -> RolloutStatus:
        """Deploy a new version with progressive delivery."""
        logger.info(
            f"Starting {request.strategy.value} deployment for "
            f"{request.service_name}:{request.tag}"
        )

        start_time = datetime.utcnow()

        try:
            # Get current rollout
            rollout = await self._get_rollout(
                request.service_name,
                "sludge-ai"
            )

            if rollout:
                # Update existing rollout
                await self._update_rollout_image(
                    request.service_name,
                    "sludge-ai",
                    f"{request.image}:{request.tag}"
                )
            else:
                # Create new rollout
                await self._create_rollout(request)

            # Wait for rollout to start
            await asyncio.sleep(5)

            # Get initial status
            status = await self.get_rollout_status(
                request.service_name,
                "sludge-ai"
            )

            if status:
                self.active_rollouts[request.service_name] = status

                # Notify
                await self._notify_rollout_started(request, status)

                ROLLOUT_COUNT.labels(
                    service=request.service_name,
                    strategy=request.strategy.value,
                    result="started"
                ).inc()

            return status

        except Exception as e:
            logger.error(f"Deployment failed: {e}")
            ROLLOUT_COUNT.labels(
                service=request.service_name,
                strategy=request.strategy.value,
                result="failed"
            ).inc()
            raise

    async def _get_rollout(
        self,
        name: str,
        namespace: str
    ) -> Optional[Dict[str, Any]]:
        """Get rollout by name."""
        try:
            return self.custom_api.get_namespaced_custom_object(
                group=self.rollouts_group,
                version=self.rollouts_version,
                namespace=namespace,
                plural=self.rollouts_plural,
                name=name
            )
        except ApiException as e:
            if e.status == 404:
                return None
            raise

    async def _update_rollout_image(
        self,
        name: str,
        namespace: str,
        image: str
    ) -> None:
        """Update rollout container image."""
        patch = {
            "spec": {
                "template": {
                    "spec": {
                        "containers": [{
                            "name": name,
                            "image": image
                        }]
                    }
                }
            }
        }

        self.custom_api.patch_namespaced_custom_object(
            group=self.rollouts_group,
            version=self.rollouts_version,
            namespace=namespace,
            plural=self.rollouts_plural,
            name=name,
            body=patch
        )

        logger.info(f"Updated rollout {name} to image {image}")

    async def _create_rollout(
        self,
        request: DeploymentRequest
    ) -> None:
        """Create new rollout resource."""
        rollout = self._build_rollout_spec(request)

        self.custom_api.create_namespaced_custom_object(
            group=self.rollouts_group,
            version=self.rollouts_version,
            namespace="sludge-ai",
            plural=self.rollouts_plural,
            body=rollout
        )

        logger.info(f"Created rollout {request.service_name}")

    def _build_rollout_spec(
        self,
        request: DeploymentRequest
    ) -> Dict[str, Any]:
        """Build rollout specification."""
        spec = {
            "apiVersion": f"{self.rollouts_group}/{self.rollouts_version}",
            "kind": "Rollout",
            "metadata": {
                "name": request.service_name,
                "namespace": "sludge-ai",
                "labels": {
                    "app": request.service_name,
                    "managed-by": "rollout-manager"
                }
            },
            "spec": {
                "replicas": request.replicas,
                "selector": {
                    "matchLabels": {
                        "app": request.service_name
                    }
                },
                "template": {
                    "metadata": {
                        "labels": {
                            "app": request.service_name
                        }
                    },
                    "spec": {
                        "containers": [{
                            "name": request.service_name,
                            "image": f"{request.image}:{request.tag}",
                            "ports": [{"containerPort": 8080}],
                            "resources": request.resources or {
                                "requests": {"cpu": "100m", "memory": "256Mi"},
                                "limits": {"cpu": "500m", "memory": "512Mi"}
                            }
                        }]
                    }
                },
                "strategy": self._build_strategy(request)
            }
        }

        # Add env vars if provided
        if request.env_vars:
            spec["spec"]["template"]["spec"]["containers"][0]["env"] = [
                {"name": k, "value": v} for k, v in request.env_vars.items()
            ]

        return spec

    def _build_strategy(
        self,
        request: DeploymentRequest
    ) -> Dict[str, Any]:
        """Build rollout strategy configuration."""
        if request.strategy == RolloutStrategy.CANARY:
            return {
                "canary": {
                    "canaryService": f"{request.service_name}-canary",
                    "stableService": f"{request.service_name}-stable",
                    "steps": [
                        {"setWeight": 10},
                        {"pause": {"duration": "5m"}},
                        {"analysis": {
                            "templates": [
                                {"templateName": t}
                                for t in request.analysis_templates
                            ] or [{"templateName": "success-rate"}]
                        }},
                        {"setWeight": 25},
                        {"pause": {"duration": "10m"}},
                        {"setWeight": 50},
                        {"pause": {"duration": "10m"}},
                        {"analysis": {
                            "templates": [
                                {"templateName": "success-rate"},
                                {"templateName": "latency-check"}
                            ]
                        }},
                        {"setWeight": 100}
                    ],
                    "maxSurge": "25%",
                    "maxUnavailable": 0
                }
            }
        elif request.strategy == RolloutStrategy.BLUE_GREEN:
            return {
                "blueGreen": {
                    "activeService": f"{request.service_name}-active",
                    "previewService": f"{request.service_name}-preview",
                    "autoPromotionEnabled": request.auto_promote,
                    "autoPromotionSeconds": request.auto_promote_delay,
                    "scaleDownDelaySeconds": 60,
                    "prePromotionAnalysis": {
                        "templates": [
                            {"templateName": t}
                            for t in request.analysis_templates
                        ] or [{"templateName": "success-rate"}]
                    }
                }
            }
        else:
            return {"recreate": {}}

    async def get_rollout_status(
        self,
        name: str,
        namespace: str
    ) -> Optional[RolloutStatus]:
        """Get current rollout status."""
        rollout = await self._get_rollout(name, namespace)
        if not rollout:
            return None

        status = rollout.get("status", {})
        spec = rollout.get("spec", {})

        # Determine strategy
        strategy_spec = spec.get("strategy", {})
        if "canary" in strategy_spec:
            strategy = RolloutStrategy.CANARY
        elif "blueGreen" in strategy_spec:
            strategy = RolloutStrategy.BLUE_GREEN
        else:
            strategy = RolloutStrategy.RECREATE

        # Parse phase
        phase_str = status.get("phase", "Progressing")
        try:
            phase = RolloutPhase(phase_str)
        except ValueError:
            phase = RolloutPhase.PROGRESSING

        # Get step info
        current_step = status.get("currentStepIndex", 0)
        steps = strategy_spec.get("canary", {}).get("steps", [])
        total_steps = len(steps)

        # Get canary weight
        canary_weight = 0
        if strategy == RolloutStrategy.CANARY:
            if current_step < total_steps:
                for i, step in enumerate(steps[:current_step + 1]):
                    if "setWeight" in step:
                        canary_weight = step["setWeight"]

        # Get current analysis
        current_analysis = None
        if status.get("currentStepAnalysisRunStatus"):
            ar_status = status["currentStepAnalysisRunStatus"]
            current_analysis = AnalysisResult(
                name=ar_status.get("name", ""),
                template=ar_status.get("analysisRun", ""),
                phase=AnalysisPhase(ar_status.get("phase", "Running")),
                started_at=datetime.utcnow(),
                completed_at=None,
                metrics={}
            )

        rollout_status = RolloutStatus(
            name=name,
            namespace=namespace,
            strategy=strategy,
            phase=phase,
            current_step=current_step,
            total_steps=total_steps,
            stable_revision=status.get("stableRS", ""),
            canary_revision=status.get("canaryRS"),
            canary_weight=canary_weight,
            ready_replicas=status.get("readyReplicas", 0),
            available_replicas=status.get("availableReplicas", 0),
            current_analysis=current_analysis,
            message=status.get("message", ""),
            started_at=datetime.fromisoformat(
                rollout["metadata"].get("creationTimestamp", "").replace("Z", "+00:00")
            ) if rollout["metadata"].get("creationTimestamp") else datetime.utcnow(),
            updated_at=datetime.utcnow()
        )

        # Update metrics
        CANARY_WEIGHT.labels(service=name).set(canary_weight)
        ROLLOUT_CURRENT_STEP.labels(service=name).set(current_step)

        return rollout_status

    async def promote(
        self,
        name: str,
        namespace: str = "sludge-ai",
        full: bool = False
    ) -> bool:
        """Promote canary or skip pause."""
        try:
            # Patch rollout to promote
            patch = {"status": {}}

            if full:
                patch["status"]["promoteFull"] = True
            else:
                patch["status"]["promote"] = True

            self.custom_api.patch_namespaced_custom_object_status(
                group=self.rollouts_group,
                version=self.rollouts_version,
                namespace=namespace,
                plural=self.rollouts_plural,
                name=name,
                body=patch
            )

            logger.info(f"Promoted rollout {name} (full={full})")
            return True

        except ApiException as e:
            logger.error(f"Failed to promote: {e}")
            return False

    async def abort(
        self,
        name: str,
        namespace: str = "sludge-ai"
    ) -> bool:
        """Abort rollout and rollback."""
        try:
            # Patch rollout to abort
            patch = {"spec": {"strategy": {"canary": {"abort": True}}}}

            self.custom_api.patch_namespaced_custom_object(
                group=self.rollouts_group,
                version=self.rollouts_version,
                namespace=namespace,
                plural=self.rollouts_plural,
                name=name,
                body=patch
            )

            logger.info(f"Aborted rollout {name}")

            # Notify
            await self._notify_rollout_aborted(name, namespace)

            ROLLOUT_COUNT.labels(
                service=name,
                strategy="canary",
                result="aborted"
            ).inc()

            return True

        except ApiException as e:
            logger.error(f"Failed to abort: {e}")
            return False

    async def retry(
        self,
        name: str,
        namespace: str = "sludge-ai"
    ) -> bool:
        """Retry a failed or aborted rollout."""
        try:
            # Patch to retry
            patch = {"spec": {"restartAt": datetime.utcnow().isoformat()}}

            self.custom_api.patch_namespaced_custom_object(
                group=self.rollouts_group,
                version=self.rollouts_version,
                namespace=namespace,
                plural=self.rollouts_plural,
                name=name,
                body=patch
            )

            logger.info(f"Retried rollout {name}")
            return True

        except ApiException as e:
            logger.error(f"Failed to retry: {e}")
            return False

    async def get_analysis_runs(
        self,
        rollout_name: str,
        namespace: str = "sludge-ai"
    ) -> List[AnalysisResult]:
        """Get analysis runs for a rollout."""
        results = []

        try:
            analysis_runs = self.custom_api.list_namespaced_custom_object(
                group=self.rollouts_group,
                version=self.rollouts_version,
                namespace=namespace,
                plural=self.analysis_plural,
                label_selector=f"rollout={rollout_name}"
            )

            for ar in analysis_runs.get("items", []):
                status = ar.get("status", {})
                phase_str = status.get("phase", "Pending")

                try:
                    phase = AnalysisPhase(phase_str)
                except ValueError:
                    phase = AnalysisPhase.PENDING

                # Parse metrics
                metrics = {}
                for metric_result in status.get("metricResults", []):
                    metrics[metric_result["name"]] = {
                        "phase": metric_result.get("phase"),
                        "count": metric_result.get("count"),
                        "measurements": metric_result.get("measurements", [])
                    }

                results.append(AnalysisResult(
                    name=ar["metadata"]["name"],
                    template=ar["spec"].get("analysisTemplate", {}).get("templateName", ""),
                    phase=phase,
                    started_at=datetime.fromisoformat(
                        ar["metadata"]["creationTimestamp"].replace("Z", "+00:00")
                    ),
                    completed_at=None,
                    metrics=metrics,
                    message=status.get("message", "")
                ))

                ANALYSIS_RUNS.labels(
                    service=rollout_name,
                    template=results[-1].template,
                    result=phase.value
                ).inc(0)  # Just set to current

        except ApiException as e:
            logger.error(f"Failed to get analysis runs: {e}")

        return results

    async def watch_rollout(
        self,
        name: str,
        namespace: str = "sludge-ai",
        callback: Optional[Callable[[RolloutStatus], None]] = None,
        timeout: int = 3600
    ) -> RolloutStatus:
        """Watch rollout until completion."""
        start_time = datetime.utcnow()
        w = watch.Watch()

        try:
            for event in w.stream(
                self.custom_api.list_namespaced_custom_object,
                group=self.rollouts_group,
                version=self.rollouts_version,
                namespace=namespace,
                plural=self.rollouts_plural,
                field_selector=f"metadata.name={name}",
                timeout_seconds=timeout
            ):
                rollout = event["object"]
                status = await self.get_rollout_status(name, namespace)

                if status and callback:
                    callback(status)

                # Check for completion
                if status and status.phase in [
                    RolloutPhase.HEALTHY,
                    RolloutPhase.DEGRADED,
                    RolloutPhase.ABORT
                ]:
                    duration = (datetime.utcnow() - start_time).total_seconds()
                    ROLLOUT_DURATION.labels(
                        service=name,
                        strategy=status.strategy.value
                    ).observe(duration)

                    if status.phase == RolloutPhase.HEALTHY:
                        await self._notify_rollout_completed(name, namespace)
                        ROLLOUT_COUNT.labels(
                            service=name,
                            strategy=status.strategy.value,
                            result="success"
                        ).inc()
                    else:
                        await self._notify_rollout_failed(name, namespace, status.message)
                        ROLLOUT_COUNT.labels(
                            service=name,
                            strategy=status.strategy.value,
                            result="failed"
                        ).inc()

                    w.stop()
                    return status

        except Exception as e:
            logger.error(f"Watch error: {e}")

        return await self.get_rollout_status(name, namespace)

    async def list_rollouts(
        self,
        namespace: str = "sludge-ai"
    ) -> List[RolloutStatus]:
        """List all rollouts in namespace."""
        rollouts = []

        try:
            result = self.custom_api.list_namespaced_custom_object(
                group=self.rollouts_group,
                version=self.rollouts_version,
                namespace=namespace,
                plural=self.rollouts_plural
            )

            for item in result.get("items", []):
                status = await self.get_rollout_status(
                    item["metadata"]["name"],
                    namespace
                )
                if status:
                    rollouts.append(status)

        except ApiException as e:
            logger.error(f"Failed to list rollouts: {e}")

        return rollouts

    async def _notify_rollout_started(
        self,
        request: DeploymentRequest,
        status: RolloutStatus
    ) -> None:
        """Send rollout started notification."""
        if not self.slack_webhook:
            return

        message = {
            "attachments": [{
                "color": "#36a64f",
                "title": f"Rollout Started: {request.service_name}",
                "fields": [
                    {"title": "Image", "value": f"{request.image}:{request.tag}", "short": True},
                    {"title": "Strategy", "value": request.strategy.value, "short": True},
                    {"title": "Replicas", "value": str(request.replicas), "short": True},
                    {"title": "Steps", "value": str(status.total_steps), "short": True}
                ],
                "footer": "SludgeAI Progressive Delivery"
            }]
        }

        await self._send_slack(message)

    async def _notify_rollout_completed(
        self,
        name: str,
        namespace: str
    ) -> None:
        """Send rollout completed notification."""
        if not self.slack_webhook:
            return

        message = {
            "attachments": [{
                "color": "#2eb886",
                "title": f"Rollout Completed: {name}",
                "text": "Deployment successfully completed and promoted to production.",
                "footer": "SludgeAI Progressive Delivery"
            }]
        }

        await self._send_slack(message)

    async def _notify_rollout_failed(
        self,
        name: str,
        namespace: str,
        reason: str
    ) -> None:
        """Send rollout failed notification."""
        if not self.slack_webhook:
            return

        message = {
            "attachments": [{
                "color": "#ff0000",
                "title": f"Rollout Failed: {name}",
                "text": f"Deployment failed and was rolled back.\nReason: {reason}",
                "footer": "SludgeAI Progressive Delivery"
            }]
        }

        await self._send_slack(message)

    async def _notify_rollout_aborted(
        self,
        name: str,
        namespace: str
    ) -> None:
        """Send rollout aborted notification."""
        if not self.slack_webhook:
            return

        message = {
            "attachments": [{
                "color": "#ff9800",
                "title": f"Rollout Aborted: {name}",
                "text": "Deployment was manually aborted and rolled back.",
                "footer": "SludgeAI Progressive Delivery"
            }]
        }

        await self._send_slack(message)

    async def _send_slack(self, message: Dict[str, Any]) -> None:
        """Send Slack notification."""
        try:
            async with aiohttp.ClientSession() as session:
                await session.post(self.slack_webhook, json=message)
        except Exception as e:
            logger.error(f"Slack notification failed: {e}")


# =============================================================================
# Deployment Orchestrator
# =============================================================================

class DeploymentOrchestrator:
    """
    Orchestrates complex multi-service deployments.

    Features:
    - Ordered service deployment
    - Dependency management
    - Parallel deployment where possible
    - Rollback coordination
    """

    def __init__(self, rollout_manager: RolloutManager):
        """Initialize deployment orchestrator."""
        self.manager = rollout_manager
        self.deployment_order: List[List[str]] = []

    def set_deployment_order(
        self,
        order: List[List[str]]
    ) -> None:
        """Set deployment order (groups deploy in parallel)."""
        self.deployment_order = order

    async def deploy_all(
        self,
        requests: Dict[str, DeploymentRequest]
    ) -> Dict[str, RolloutStatus]:
        """Deploy all services in order."""
        results = {}

        for group in self.deployment_order:
            # Deploy group in parallel
            tasks = []
            for service in group:
                if service in requests:
                    tasks.append(self._deploy_and_wait(requests[service]))

            group_results = await asyncio.gather(*tasks, return_exceptions=True)

            # Check for failures
            for i, result in enumerate(group_results):
                service = group[i]
                if isinstance(result, Exception):
                    logger.error(f"Deployment failed for {service}: {result}")
                    # Rollback previous services
                    await self._rollback_group(list(results.keys()))
                    raise result
                else:
                    results[service] = result

        return results

    async def _deploy_and_wait(
        self,
        request: DeploymentRequest
    ) -> RolloutStatus:
        """Deploy and wait for completion."""
        await self.manager.deploy(request)

        return await self.manager.watch_rollout(
            request.service_name,
            "sludge-ai"
        )

    async def _rollback_group(
        self,
        services: List[str]
    ) -> None:
        """Rollback a group of services."""
        for service in reversed(services):
            await self.manager.abort(service)


# =============================================================================
# CLI Entry Point
# =============================================================================

async def main():
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="Rollout Manager CLI")
    parser.add_argument("command", choices=["deploy", "promote", "abort", "status", "list"])
    parser.add_argument("--service", help="Service name")
    parser.add_argument("--image", help="Docker image")
    parser.add_argument("--tag", help="Image tag")
    parser.add_argument("--strategy", choices=["canary", "blueGreen"], default="canary")
    parser.add_argument("--namespace", default="sludge-ai")
    parser.add_argument("--full", action="store_true", help="Full promotion")

    args = parser.parse_args()
    manager = RolloutManager()

    if args.command == "deploy":
        request = DeploymentRequest(
            service_name=args.service,
            image=args.image,
            tag=args.tag,
            strategy=RolloutStrategy(args.strategy)
        )
        status = await manager.deploy(request)
        print(f"Deployment started: {status.phase.value}")

    elif args.command == "promote":
        success = await manager.promote(args.service, args.namespace, args.full)
        print(f"Promotion: {'success' if success else 'failed'}")

    elif args.command == "abort":
        success = await manager.abort(args.service, args.namespace)
        print(f"Abort: {'success' if success else 'failed'}")

    elif args.command == "status":
        status = await manager.get_rollout_status(args.service, args.namespace)
        if status:
            print(f"Service: {status.name}")
            print(f"Phase: {status.phase.value}")
            print(f"Strategy: {status.strategy.value}")
            print(f"Step: {status.current_step}/{status.total_steps}")
            print(f"Canary Weight: {status.canary_weight}%")
        else:
            print("Rollout not found")

    elif args.command == "list":
        rollouts = await manager.list_rollouts(args.namespace)
        for r in rollouts:
            print(f"{r.name}: {r.phase.value} ({r.canary_weight}%)")


if __name__ == "__main__":
    asyncio.run(main())
