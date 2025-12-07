# =============================================================================
# SludgeAI Kubernetes Operator
# Python Operator using kopf framework
# =============================================================================

import asyncio
import logging
from datetime import datetime
from typing import Any

import kopf
import kubernetes
from kubernetes import client, config
from kubernetes.client.rest import ApiException


# =============================================================================
# Configuration
# =============================================================================

# 로깅 설정
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sludgeai-operator")

# Kubernetes API 클라이언트
try:
    config.load_incluster_config()
except config.ConfigException:
    config.load_kube_config()

core_api = client.CoreV1Api()
apps_api = client.AppsV1Api()
custom_api = client.CustomObjectsApi()
autoscaling_api = client.AutoscalingV2Api()

# 상수
GROUP = "ai.kaist.ac.kr"
VERSION = "v1"
PLURAL = "sludgeais"
NAMESPACE = "sludge-ai"


# =============================================================================
# Helper Functions
# =============================================================================

def get_labels(name: str, component: str = "inference") -> dict:
    """공통 레이블 생성"""
    return {
        "app.kubernetes.io/name": "sludgeai",
        "app.kubernetes.io/instance": name,
        "app.kubernetes.io/component": component,
        "app.kubernetes.io/managed-by": "sludgeai-operator"
    }


def get_owner_reference(body: dict) -> list:
    """Owner Reference 생성"""
    return [{
        "apiVersion": f"{GROUP}/{VERSION}",
        "kind": "SludgeAI",
        "name": body["metadata"]["name"],
        "uid": body["metadata"]["uid"],
        "controller": True,
        "blockOwnerDeletion": True
    }]


def update_status(
    name: str,
    namespace: str,
    status: dict
) -> None:
    """CRD 상태 업데이트"""
    try:
        custom_api.patch_namespaced_custom_object_status(
            group=GROUP,
            version=VERSION,
            namespace=namespace,
            plural=PLURAL,
            name=name,
            body={"status": status}
        )
    except ApiException as e:
        logger.error(f"Failed to update status: {e}")


# =============================================================================
# Resource Builders
# =============================================================================

class ResourceBuilder:
    """Kubernetes 리소스 빌더"""

    @staticmethod
    def build_deployment(
        name: str,
        namespace: str,
        spec: dict,
        owner_ref: list
    ) -> client.V1Deployment:
        """Deployment 생성"""
        labels = get_labels(name)
        model_spec = spec.get("model", {})
        inference_spec = spec.get("inference", {})
        resources_spec = inference_spec.get("resources", {})

        # 컨테이너 리소스
        resources = client.V1ResourceRequirements(
            requests={
                "cpu": resources_spec.get("cpu", "500m"),
                "memory": resources_spec.get("memory", "1Gi")
            },
            limits={
                "cpu": resources_spec.get("cpu", "1"),
                "memory": resources_spec.get("memory", "2Gi")
            }
        )

        # GPU 지원
        if resources_spec.get("gpu", "0") != "0":
            resources.limits["nvidia.com/gpu"] = resources_spec["gpu"]

        # 환경변수
        env_vars = [
            client.V1EnvVar(name="MODEL_NAME", value=model_spec.get("name", "")),
            client.V1EnvVar(name="MODEL_VERSION", value=model_spec.get("version", "")),
            client.V1EnvVar(name="MODEL_REGISTRY", value=model_spec.get("registry", "mlflow")),
            client.V1EnvVar(name="REGISTRY_URI", value=model_spec.get("registryUri", "")),
            client.V1EnvVar(name="INFERENCE_PORT", value=str(inference_spec.get("port", 8080))),
        ]

        # 컨테이너
        container = client.V1Container(
            name="inference",
            image="sludge-ai/inference-server:latest",
            ports=[
                client.V1ContainerPort(container_port=inference_spec.get("port", 8080), name="http"),
                client.V1ContainerPort(container_port=9090, name="metrics")
            ],
            env=env_vars,
            resources=resources,
            liveness_probe=client.V1Probe(
                http_get=client.V1HTTPGetAction(path="/health", port=8080),
                initial_delay_seconds=30,
                period_seconds=10
            ),
            readiness_probe=client.V1Probe(
                http_get=client.V1HTTPGetAction(path="/ready", port=8080),
                initial_delay_seconds=10,
                period_seconds=5
            )
        )

        # Pod 템플릿
        template = client.V1PodTemplateSpec(
            metadata=client.V1ObjectMeta(labels=labels),
            spec=client.V1PodSpec(
                containers=[container],
                service_account_name=f"{name}-sa"
            )
        )

        # Deployment 스펙
        deployment_spec = client.V1DeploymentSpec(
            replicas=inference_spec.get("replicas", 1),
            selector=client.V1LabelSelector(match_labels=labels),
            template=template,
            strategy=client.V1DeploymentStrategy(
                type="RollingUpdate",
                rolling_update=client.V1RollingUpdateDeployment(
                    max_surge="25%",
                    max_unavailable="25%"
                )
            )
        )

        return client.V1Deployment(
            api_version="apps/v1",
            kind="Deployment",
            metadata=client.V1ObjectMeta(
                name=f"{name}-inference",
                namespace=namespace,
                labels=labels,
                owner_references=owner_ref
            ),
            spec=deployment_spec
        )

    @staticmethod
    def build_service(
        name: str,
        namespace: str,
        spec: dict,
        owner_ref: list
    ) -> client.V1Service:
        """Service 생성"""
        labels = get_labels(name)
        inference_spec = spec.get("inference", {})

        return client.V1Service(
            api_version="v1",
            kind="Service",
            metadata=client.V1ObjectMeta(
                name=f"{name}-inference",
                namespace=namespace,
                labels=labels,
                owner_references=owner_ref
            ),
            spec=client.V1ServiceSpec(
                selector=labels,
                ports=[
                    client.V1ServicePort(
                        name="http",
                        port=80,
                        target_port=inference_spec.get("port", 8080)
                    ),
                    client.V1ServicePort(
                        name="metrics",
                        port=9090,
                        target_port=9090
                    )
                ],
                type="ClusterIP"
            )
        )

    @staticmethod
    def build_hpa(
        name: str,
        namespace: str,
        spec: dict,
        owner_ref: list
    ) -> client.V2HorizontalPodAutoscaler:
        """HPA 생성"""
        autoscaling_spec = spec.get("inference", {}).get("autoscaling", {})

        if not autoscaling_spec.get("enabled", False):
            return None

        return client.V2HorizontalPodAutoscaler(
            api_version="autoscaling/v2",
            kind="HorizontalPodAutoscaler",
            metadata=client.V1ObjectMeta(
                name=f"{name}-hpa",
                namespace=namespace,
                owner_references=owner_ref
            ),
            spec=client.V2HorizontalPodAutoscalerSpec(
                scale_target_ref=client.V2CrossVersionObjectReference(
                    api_version="apps/v1",
                    kind="Deployment",
                    name=f"{name}-inference"
                ),
                min_replicas=autoscaling_spec.get("minReplicas", 1),
                max_replicas=autoscaling_spec.get("maxReplicas", 5),
                metrics=[
                    client.V2MetricSpec(
                        type="Resource",
                        resource=client.V2ResourceMetricSource(
                            name="cpu",
                            target=client.V2MetricTarget(
                                type="Utilization",
                                average_utilization=autoscaling_spec.get("targetCPUUtilization", 70)
                            )
                        )
                    )
                ]
            )
        )

    @staticmethod
    def build_service_account(
        name: str,
        namespace: str,
        owner_ref: list
    ) -> client.V1ServiceAccount:
        """ServiceAccount 생성"""
        return client.V1ServiceAccount(
            api_version="v1",
            kind="ServiceAccount",
            metadata=client.V1ObjectMeta(
                name=f"{name}-sa",
                namespace=namespace,
                owner_references=owner_ref
            )
        )


# =============================================================================
# Operator Handlers
# =============================================================================

@kopf.on.create(GROUP, VERSION, PLURAL)
async def create_fn(body: dict, spec: dict, meta: dict, logger: logging.Logger, **kwargs):
    """SludgeAI 리소스 생성 핸들러"""
    name = meta["name"]
    namespace = meta.get("namespace", "default")

    logger.info(f"Creating SludgeAI: {name}")

    owner_ref = get_owner_reference(body)

    try:
        # 상태 업데이트: Deploying
        update_status(name, namespace, {
            "phase": "Deploying",
            "conditions": [{
                "type": "Deploying",
                "status": "True",
                "reason": "ResourcesCreating",
                "message": "Creating Kubernetes resources",
                "lastTransitionTime": datetime.now().isoformat()
            }],
            "lastUpdated": datetime.now().isoformat()
        })

        # ServiceAccount 생성
        sa = ResourceBuilder.build_service_account(name, namespace, owner_ref)
        try:
            core_api.create_namespaced_service_account(namespace, sa)
            logger.info(f"Created ServiceAccount: {name}-sa")
        except ApiException as e:
            if e.status != 409:  # Already exists
                raise

        # Deployment 생성
        deployment = ResourceBuilder.build_deployment(name, namespace, spec, owner_ref)
        try:
            apps_api.create_namespaced_deployment(namespace, deployment)
            logger.info(f"Created Deployment: {name}-inference")
        except ApiException as e:
            if e.status != 409:
                raise

        # Service 생성
        service = ResourceBuilder.build_service(name, namespace, spec, owner_ref)
        try:
            core_api.create_namespaced_service(namespace, service)
            logger.info(f"Created Service: {name}-inference")
        except ApiException as e:
            if e.status != 409:
                raise

        # HPA 생성 (활성화된 경우)
        hpa = ResourceBuilder.build_hpa(name, namespace, spec, owner_ref)
        if hpa:
            try:
                autoscaling_api.create_namespaced_horizontal_pod_autoscaler(namespace, hpa)
                logger.info(f"Created HPA: {name}-hpa")
            except ApiException as e:
                if e.status != 409:
                    raise

        # 상태 업데이트: Running
        model_spec = spec.get("model", {})
        update_status(name, namespace, {
            "phase": "Running",
            "conditions": [{
                "type": "Ready",
                "status": "True",
                "reason": "ResourcesCreated",
                "message": "All resources created successfully",
                "lastTransitionTime": datetime.now().isoformat()
            }],
            "currentModel": {
                "name": model_spec.get("name", ""),
                "version": model_spec.get("version", ""),
                "deployedAt": datetime.now().isoformat()
            },
            "replicas": {
                "desired": spec.get("inference", {}).get("replicas", 1),
                "ready": 0,
                "available": 0
            },
            "lastUpdated": datetime.now().isoformat()
        })

        return {"message": f"SludgeAI {name} created successfully"}

    except Exception as e:
        logger.error(f"Failed to create SludgeAI: {e}")
        update_status(name, namespace, {
            "phase": "Failed",
            "conditions": [{
                "type": "Failed",
                "status": "True",
                "reason": "CreationFailed",
                "message": str(e),
                "lastTransitionTime": datetime.now().isoformat()
            }],
            "lastUpdated": datetime.now().isoformat()
        })
        raise kopf.PermanentError(f"Failed to create SludgeAI: {e}")


@kopf.on.update(GROUP, VERSION, PLURAL)
async def update_fn(body: dict, spec: dict, meta: dict, old: dict, new: dict, logger: logging.Logger, **kwargs):
    """SludgeAI 리소스 업데이트 핸들러"""
    name = meta["name"]
    namespace = meta.get("namespace", "default")

    logger.info(f"Updating SludgeAI: {name}")

    owner_ref = get_owner_reference(body)

    try:
        # 상태 업데이트: Updating
        update_status(name, namespace, {
            "phase": "Updating",
            "conditions": [{
                "type": "Updating",
                "status": "True",
                "reason": "ResourcesUpdating",
                "message": "Updating Kubernetes resources",
                "lastTransitionTime": datetime.now().isoformat()
            }],
            "lastUpdated": datetime.now().isoformat()
        })

        # Deployment 업데이트
        deployment = ResourceBuilder.build_deployment(name, namespace, spec, owner_ref)
        apps_api.patch_namespaced_deployment(
            f"{name}-inference",
            namespace,
            deployment
        )
        logger.info(f"Updated Deployment: {name}-inference")

        # 모델 버전이 변경된 경우
        old_model = old.get("spec", {}).get("model", {})
        new_model = new.get("spec", {}).get("model", {})

        if old_model.get("version") != new_model.get("version"):
            logger.info(f"Model version changed: {old_model.get('version')} -> {new_model.get('version')}")

            # 카나리 배포 확인
            canary_spec = spec.get("canary", {})
            if canary_spec.get("enabled", False):
                logger.info(f"Canary deployment enabled with {canary_spec.get('weight', 10)}% traffic")
                # 카나리 로직 구현

        # 상태 업데이트: Running
        update_status(name, namespace, {
            "phase": "Running",
            "conditions": [{
                "type": "Ready",
                "status": "True",
                "reason": "ResourcesUpdated",
                "message": "All resources updated successfully",
                "lastTransitionTime": datetime.now().isoformat()
            }],
            "currentModel": {
                "name": new_model.get("name", ""),
                "version": new_model.get("version", ""),
                "deployedAt": datetime.now().isoformat()
            },
            "lastUpdated": datetime.now().isoformat()
        })

        return {"message": f"SludgeAI {name} updated successfully"}

    except Exception as e:
        logger.error(f"Failed to update SludgeAI: {e}")
        raise kopf.TemporaryError(f"Failed to update SludgeAI: {e}", delay=30)


@kopf.on.delete(GROUP, VERSION, PLURAL)
async def delete_fn(body: dict, meta: dict, logger: logging.Logger, **kwargs):
    """SludgeAI 리소스 삭제 핸들러"""
    name = meta["name"]
    namespace = meta.get("namespace", "default")

    logger.info(f"Deleting SludgeAI: {name}")

    # Owner Reference로 인해 자동 삭제되지만, 추가 정리 작업 수행
    try:
        # 외부 리소스 정리 (예: MLflow 등록 해제)
        logger.info(f"Cleaning up external resources for {name}")

    except Exception as e:
        logger.warning(f"Cleanup warning: {e}")

    return {"message": f"SludgeAI {name} deleted"}


@kopf.timer(GROUP, VERSION, PLURAL, interval=60)
async def monitor_fn(body: dict, spec: dict, meta: dict, logger: logging.Logger, **kwargs):
    """정기 모니터링 핸들러 (1분마다)"""
    name = meta["name"]
    namespace = meta.get("namespace", "default")

    try:
        # Deployment 상태 확인
        deployment = apps_api.read_namespaced_deployment(
            f"{name}-inference",
            namespace
        )

        replicas = {
            "desired": deployment.spec.replicas,
            "ready": deployment.status.ready_replicas or 0,
            "available": deployment.status.available_replicas or 0
        }

        # 메트릭 수집 (실제로는 Prometheus에서 조회)
        metrics = {
            "mape": 3.2,  # 예시
            "inferenceLatencyP99": 15.5,
            "requestsPerSecond": 120
        }

        # 상태 업데이트
        update_status(name, namespace, {
            "replicas": replicas,
            "metrics": metrics,
            "lastUpdated": datetime.now().isoformat()
        })

    except ApiException as e:
        if e.status == 404:
            logger.warning(f"Deployment not found for {name}")
        else:
            logger.error(f"Monitor error: {e}")


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    # 로컬 테스트용
    kopf.run()
