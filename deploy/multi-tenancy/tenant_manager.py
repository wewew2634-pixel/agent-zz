# =============================================================================
# SludgeAI Multi-Tenancy - Tenant Management System
# Enterprise Multi-Tenant Orchestration
# =============================================================================

"""
Tenant Management System for SludgeAI Platform

Features:
- Tenant lifecycle management (create, update, delete)
- Resource quota enforcement
- Namespace provisioning
- RBAC policy management
- Usage monitoring and billing
- Tenant isolation validation
- Cost allocation and chargeback

Tenant Tiers:
- Premium: Full features, GPU access, priority support
- Standard: Core features, no GPU, standard support
- Basic: Limited features, shared resources
- Edge: Lightweight, optimized for edge devices
"""

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import yaml
from kubernetes import client, config, watch
from kubernetes.client.rest import ApiException
from prometheus_client import Counter, Gauge, Histogram

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# =============================================================================
# Metrics
# =============================================================================

TENANT_COUNT = Gauge(
    'tenant_count',
    'Number of active tenants',
    ['tier']
)

TENANT_RESOURCE_USAGE = Gauge(
    'tenant_resource_usage',
    'Resource usage by tenant',
    ['tenant', 'resource_type']
)

TENANT_QUOTA_UTILIZATION = Gauge(
    'tenant_quota_utilization_percent',
    'Quota utilization percentage',
    ['tenant', 'resource_type']
)

TENANT_OPERATIONS = Counter(
    'tenant_operations_total',
    'Total tenant operations',
    ['operation', 'status']
)

TENANT_COST = Gauge(
    'tenant_cost_monthly',
    'Estimated monthly cost by tenant',
    ['tenant', 'tier']
)


# =============================================================================
# Enums & Data Classes
# =============================================================================

class TenantTier(Enum):
    """Tenant service tiers."""
    PREMIUM = "premium"
    STANDARD = "standard"
    BASIC = "basic"
    EDGE = "edge"


class TenantStatus(Enum):
    """Tenant lifecycle status."""
    PENDING = "pending"
    PROVISIONING = "provisioning"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETING = "deleting"
    DELETED = "deleted"


class ResourceType(Enum):
    """Resource types for quotas."""
    CPU = "cpu"
    MEMORY = "memory"
    GPU = "gpu"
    STORAGE = "storage"
    PODS = "pods"


@dataclass
class TenantQuota:
    """Tenant resource quota configuration."""
    cpu_requests: str = "8"
    cpu_limits: str = "16"
    memory_requests: str = "16Gi"
    memory_limits: str = "32Gi"
    gpu_requests: int = 0
    gpu_limits: int = 0
    storage: str = "100Gi"
    pods: int = 25
    services: int = 10
    secrets: int = 15
    configmaps: int = 15
    pvcs: int = 5
    loadbalancers: int = 0
    nodeports: int = 3


@dataclass
class TenantLimits:
    """Container limit ranges."""
    container_cpu_default: str = "250m"
    container_cpu_default_request: str = "50m"
    container_cpu_min: str = "25m"
    container_cpu_max: str = "2"
    container_memory_default: str = "512Mi"
    container_memory_default_request: str = "128Mi"
    container_memory_min: str = "32Mi"
    container_memory_max: str = "8Gi"
    pvc_min: str = "1Gi"
    pvc_max: str = "20Gi"


@dataclass
class TenantConfig:
    """Complete tenant configuration."""
    tenant_id: str
    name: str
    display_name: str
    tier: TenantTier
    admin_email: str
    status: TenantStatus = TenantStatus.PENDING
    quota: TenantQuota = field(default_factory=TenantQuota)
    limits: TenantLimits = field(default_factory=TenantLimits)
    namespaces: List[str] = field(default_factory=list)
    max_namespaces: int = 3
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = field(default_factory=dict)
    billing_account: Optional[str] = None
    cost_center: Optional[str] = None


@dataclass
class TenantUsage:
    """Tenant resource usage snapshot."""
    tenant_id: str
    timestamp: datetime
    cpu_used: float  # cores
    cpu_requested: float
    memory_used: int  # bytes
    memory_requested: int
    gpu_used: int
    storage_used: int  # bytes
    pod_count: int
    estimated_cost: float  # USD


# =============================================================================
# Tier Configurations
# =============================================================================

TIER_QUOTAS: Dict[TenantTier, TenantQuota] = {
    TenantTier.PREMIUM: TenantQuota(
        cpu_requests="32",
        cpu_limits="64",
        memory_requests="64Gi",
        memory_limits="128Gi",
        gpu_requests=4,
        gpu_limits=8,
        storage="500Gi",
        pods=100,
        services=30,
        secrets=50,
        configmaps=50,
        pvcs=20,
        loadbalancers=5,
        nodeports=10
    ),
    TenantTier.STANDARD: TenantQuota(
        cpu_requests="16",
        cpu_limits="32",
        memory_requests="32Gi",
        memory_limits="64Gi",
        gpu_requests=0,
        gpu_limits=0,
        storage="200Gi",
        pods=50,
        services=15,
        secrets=25,
        configmaps=25,
        pvcs=10,
        loadbalancers=2,
        nodeports=5
    ),
    TenantTier.BASIC: TenantQuota(
        cpu_requests="8",
        cpu_limits="16",
        memory_requests="16Gi",
        memory_limits="32Gi",
        gpu_requests=0,
        gpu_limits=0,
        storage="100Gi",
        pods=25,
        services=10,
        secrets=15,
        configmaps=15,
        pvcs=5,
        loadbalancers=0,
        nodeports=3
    ),
    TenantTier.EDGE: TenantQuota(
        cpu_requests="4",
        cpu_limits="8",
        memory_requests="8Gi",
        memory_limits="16Gi",
        gpu_requests=0,
        gpu_limits=0,
        storage="50Gi",
        pods=20,
        services=5,
        secrets=10,
        configmaps=10,
        pvcs=5,
        loadbalancers=0,
        nodeports=2
    )
}

TIER_LIMITS: Dict[TenantTier, TenantLimits] = {
    TenantTier.PREMIUM: TenantLimits(
        container_cpu_default="1",
        container_cpu_default_request="100m",
        container_cpu_min="50m",
        container_cpu_max="8",
        container_memory_default="2Gi",
        container_memory_default_request="256Mi",
        container_memory_min="64Mi",
        container_memory_max="32Gi",
        pvc_min="1Gi",
        pvc_max="100Gi"
    ),
    TenantTier.STANDARD: TenantLimits(
        container_cpu_default="500m",
        container_cpu_default_request="100m",
        container_cpu_min="50m",
        container_cpu_max="4",
        container_memory_default="1Gi",
        container_memory_default_request="256Mi",
        container_memory_min="64Mi",
        container_memory_max="16Gi",
        pvc_min="1Gi",
        pvc_max="50Gi"
    ),
    TenantTier.BASIC: TenantLimits(
        container_cpu_default="250m",
        container_cpu_default_request="50m",
        container_cpu_min="25m",
        container_cpu_max="2",
        container_memory_default="512Mi",
        container_memory_default_request="128Mi",
        container_memory_min="32Mi",
        container_memory_max="8Gi",
        pvc_min="1Gi",
        pvc_max="20Gi"
    ),
    TenantTier.EDGE: TenantLimits(
        container_cpu_default="200m",
        container_cpu_default_request="50m",
        container_cpu_min="10m",
        container_cpu_max="2",
        container_memory_default="256Mi",
        container_memory_default_request="64Mi",
        container_memory_min="32Mi",
        container_memory_max="4Gi",
        pvc_min="1Gi",
        pvc_max="10Gi"
    )
}

# Pricing per tier (USD/month base + per-resource)
TIER_PRICING = {
    TenantTier.PREMIUM: {"base": 500, "cpu_hour": 0.05, "memory_gb_hour": 0.01, "gpu_hour": 0.50},
    TenantTier.STANDARD: {"base": 200, "cpu_hour": 0.04, "memory_gb_hour": 0.008, "gpu_hour": 0},
    TenantTier.BASIC: {"base": 50, "cpu_hour": 0.03, "memory_gb_hour": 0.006, "gpu_hour": 0},
    TenantTier.EDGE: {"base": 25, "cpu_hour": 0.02, "memory_gb_hour": 0.004, "gpu_hour": 0}
}


# =============================================================================
# Tenant Manager
# =============================================================================

class TenantManager:
    """
    Manages multi-tenant environments in Kubernetes.

    Handles:
    - Tenant provisioning and lifecycle
    - Namespace creation with quotas
    - RBAC configuration
    - Network policy isolation
    - Resource monitoring
    - Cost tracking
    """

    def __init__(self, kubeconfig_path: Optional[str] = None):
        """Initialize tenant manager."""
        try:
            if kubeconfig_path:
                config.load_kube_config(config_file=kubeconfig_path)
            else:
                config.load_incluster_config()
        except config.ConfigException:
            config.load_kube_config()

        self.core_api = client.CoreV1Api()
        self.apps_api = client.AppsV1Api()
        self.rbac_api = client.RbacAuthorizationV1Api()
        self.networking_api = client.NetworkingV1Api()
        self.custom_api = client.CustomObjectsApi()

        self.tenants: Dict[str, TenantConfig] = {}
        self.parent_namespace = "sludge-ai"

    async def create_tenant(
        self,
        name: str,
        display_name: str,
        tier: TenantTier,
        admin_email: str,
        billing_account: Optional[str] = None,
        cost_center: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> TenantConfig:
        """Create a new tenant with full provisioning."""
        tenant_id = str(uuid.uuid4())[:8]

        tenant = TenantConfig(
            tenant_id=tenant_id,
            name=name,
            display_name=display_name,
            tier=tier,
            admin_email=admin_email,
            quota=TIER_QUOTAS[tier],
            limits=TIER_LIMITS[tier],
            max_namespaces=self._get_max_namespaces(tier),
            billing_account=billing_account,
            cost_center=cost_center,
            metadata=metadata or {}
        )

        try:
            tenant.status = TenantStatus.PROVISIONING
            logger.info(f"Provisioning tenant: {name} (ID: {tenant_id})")

            # Create primary namespace
            primary_ns = f"sludge-ai-{name}"
            await self._create_namespace(tenant, primary_ns)
            tenant.namespaces.append(primary_ns)

            # Apply resource quota
            await self._apply_resource_quota(tenant, primary_ns)

            # Apply limit range
            await self._apply_limit_range(tenant, primary_ns)

            # Configure RBAC
            await self._configure_rbac(tenant, primary_ns)

            # Apply network policies
            await self._apply_network_policies(tenant, primary_ns)

            # Create service account
            await self._create_service_account(tenant, primary_ns)

            tenant.status = TenantStatus.ACTIVE
            tenant.updated_at = datetime.utcnow()
            self.tenants[tenant_id] = tenant

            TENANT_OPERATIONS.labels(operation="create", status="success").inc()
            TENANT_COUNT.labels(tier=tier.value).inc()

            logger.info(f"Tenant provisioned successfully: {name}")
            return tenant

        except Exception as e:
            tenant.status = TenantStatus.PENDING
            TENANT_OPERATIONS.labels(operation="create", status="failed").inc()
            logger.error(f"Failed to provision tenant: {e}")
            raise

    async def _create_namespace(
        self,
        tenant: TenantConfig,
        namespace_name: str
    ) -> None:
        """Create namespace for tenant."""
        namespace = client.V1Namespace(
            metadata=client.V1ObjectMeta(
                name=namespace_name,
                labels={
                    "hnc.x-k8s.io/included-namespace": "true",
                    "pod-security.kubernetes.io/enforce": self._get_pod_security_level(tenant.tier),
                    "pod-security.kubernetes.io/audit": "restricted",
                    "pod-security.kubernetes.io/warn": "restricted",
                    "tenant": tenant.name,
                    "tenant-id": tenant.tenant_id,
                    "tier": tenant.tier.value,
                    "project": "sludge-ai",
                    "environment": "production"
                },
                annotations={
                    "hnc.x-k8s.io/subnamespace-of": self.parent_namespace,
                    "tenant-admin": tenant.admin_email,
                    "display-name": tenant.display_name,
                    "cost-center": tenant.cost_center or "",
                    "billing-account": tenant.billing_account or ""
                }
            )
        )

        try:
            self.core_api.create_namespace(namespace)
            logger.info(f"Created namespace: {namespace_name}")
        except ApiException as e:
            if e.status == 409:
                logger.info(f"Namespace already exists: {namespace_name}")
            else:
                raise

    async def _apply_resource_quota(
        self,
        tenant: TenantConfig,
        namespace: str
    ) -> None:
        """Apply ResourceQuota to namespace."""
        quota = tenant.quota

        quota_spec = {
            "requests.cpu": quota.cpu_requests,
            "requests.memory": quota.memory_requests,
            "limits.cpu": quota.cpu_limits,
            "limits.memory": quota.memory_limits,
            "requests.storage": quota.storage,
            "persistentvolumeclaims": str(quota.pvcs),
            "pods": str(quota.pods),
            "services": str(quota.services),
            "secrets": str(quota.secrets),
            "configmaps": str(quota.configmaps),
            "count/deployments.apps": str(quota.pods // 2),
            "services.loadbalancers": str(quota.loadbalancers),
            "services.nodeports": str(quota.nodeports)
        }

        if quota.gpu_limits > 0:
            quota_spec["requests.nvidia.com/gpu"] = str(quota.gpu_requests)
            quota_spec["limits.nvidia.com/gpu"] = str(quota.gpu_limits)

        resource_quota = client.V1ResourceQuota(
            metadata=client.V1ObjectMeta(
                name=f"{tenant.tier.value}-tier-quota",
                namespace=namespace
            ),
            spec=client.V1ResourceQuotaSpec(hard=quota_spec)
        )

        try:
            self.core_api.create_namespaced_resource_quota(namespace, resource_quota)
            logger.info(f"Applied ResourceQuota to {namespace}")
        except ApiException as e:
            if e.status == 409:
                self.core_api.replace_namespaced_resource_quota(
                    f"{tenant.tier.value}-tier-quota",
                    namespace,
                    resource_quota
                )
            else:
                raise

    async def _apply_limit_range(
        self,
        tenant: TenantConfig,
        namespace: str
    ) -> None:
        """Apply LimitRange to namespace."""
        limits = tenant.limits

        limit_range = client.V1LimitRange(
            metadata=client.V1ObjectMeta(
                name=f"{tenant.tier.value}-tier-limits",
                namespace=namespace
            ),
            spec=client.V1LimitRangeSpec(
                limits=[
                    client.V1LimitRangeItem(
                        type="Container",
                        default={
                            "cpu": limits.container_cpu_default,
                            "memory": limits.container_memory_default
                        },
                        default_request={
                            "cpu": limits.container_cpu_default_request,
                            "memory": limits.container_memory_default_request
                        },
                        min={
                            "cpu": limits.container_cpu_min,
                            "memory": limits.container_memory_min
                        },
                        max={
                            "cpu": limits.container_cpu_max,
                            "memory": limits.container_memory_max
                        }
                    ),
                    client.V1LimitRangeItem(
                        type="PersistentVolumeClaim",
                        min={"storage": limits.pvc_min},
                        max={"storage": limits.pvc_max}
                    )
                ]
            )
        )

        try:
            self.core_api.create_namespaced_limit_range(namespace, limit_range)
            logger.info(f"Applied LimitRange to {namespace}")
        except ApiException as e:
            if e.status != 409:
                raise

    async def _configure_rbac(
        self,
        tenant: TenantConfig,
        namespace: str
    ) -> None:
        """Configure RBAC for tenant."""
        # Admin Role
        admin_role = client.V1Role(
            metadata=client.V1ObjectMeta(
                name="tenant-admin",
                namespace=namespace
            ),
            rules=[
                client.V1PolicyRule(
                    api_groups=["apps"],
                    resources=["deployments", "statefulsets", "daemonsets", "replicasets"],
                    verbs=["*"]
                ),
                client.V1PolicyRule(
                    api_groups=["batch"],
                    resources=["jobs", "cronjobs"],
                    verbs=["*"]
                ),
                client.V1PolicyRule(
                    api_groups=[""],
                    resources=["pods", "services", "configmaps", "secrets", "persistentvolumeclaims"],
                    verbs=["*"]
                ),
                client.V1PolicyRule(
                    api_groups=[""],
                    resources=["pods/log", "events"],
                    verbs=["get", "list", "watch"]
                ),
                client.V1PolicyRule(
                    api_groups=[""],
                    resources=["pods/portforward", "pods/exec"],
                    verbs=["create"]
                ),
                client.V1PolicyRule(
                    api_groups=["autoscaling"],
                    resources=["horizontalpodautoscalers"],
                    verbs=["*"]
                )
            ]
        )

        # Developer Role
        developer_role = client.V1Role(
            metadata=client.V1ObjectMeta(
                name="tenant-developer",
                namespace=namespace
            ),
            rules=[
                client.V1PolicyRule(
                    api_groups=["apps"],
                    resources=["deployments", "statefulsets"],
                    verbs=["get", "list", "watch", "update", "patch"]
                ),
                client.V1PolicyRule(
                    api_groups=[""],
                    resources=["pods"],
                    verbs=["get", "list", "watch", "delete"]
                ),
                client.V1PolicyRule(
                    api_groups=[""],
                    resources=["configmaps", "secrets"],
                    verbs=["get", "list", "watch"]
                ),
                client.V1PolicyRule(
                    api_groups=[""],
                    resources=["pods/log", "events"],
                    verbs=["get", "list", "watch"]
                ),
                client.V1PolicyRule(
                    api_groups=[""],
                    resources=["pods/portforward"],
                    verbs=["create"]
                )
            ]
        )

        # Viewer Role
        viewer_role = client.V1Role(
            metadata=client.V1ObjectMeta(
                name="tenant-viewer",
                namespace=namespace
            ),
            rules=[
                client.V1PolicyRule(
                    api_groups=["", "apps", "batch", "autoscaling"],
                    resources=["*"],
                    verbs=["get", "list", "watch"]
                )
            ]
        )

        for role in [admin_role, developer_role, viewer_role]:
            try:
                self.rbac_api.create_namespaced_role(namespace, role)
            except ApiException as e:
                if e.status != 409:
                    raise

        # Create role bindings
        admin_binding = client.V1RoleBinding(
            metadata=client.V1ObjectMeta(
                name="tenant-admin-binding",
                namespace=namespace
            ),
            subjects=[
                client.V1Subject(
                    kind="Group",
                    name=f"{tenant.name}-admins",
                    api_group="rbac.authorization.k8s.io"
                )
            ],
            role_ref=client.V1RoleRef(
                kind="Role",
                name="tenant-admin",
                api_group="rbac.authorization.k8s.io"
            )
        )

        try:
            self.rbac_api.create_namespaced_role_binding(namespace, admin_binding)
        except ApiException as e:
            if e.status != 409:
                raise

        logger.info(f"Configured RBAC for {namespace}")

    async def _apply_network_policies(
        self,
        tenant: TenantConfig,
        namespace: str
    ) -> None:
        """Apply network isolation policies."""
        # Default deny all
        deny_all = client.V1NetworkPolicy(
            metadata=client.V1ObjectMeta(
                name="default-deny-all",
                namespace=namespace
            ),
            spec=client.V1NetworkPolicySpec(
                pod_selector=client.V1LabelSelector(),
                policy_types=["Ingress", "Egress"]
            )
        )

        # Allow same namespace
        allow_same_ns = client.V1NetworkPolicy(
            metadata=client.V1ObjectMeta(
                name="allow-same-namespace",
                namespace=namespace
            ),
            spec=client.V1NetworkPolicySpec(
                pod_selector=client.V1LabelSelector(),
                policy_types=["Ingress", "Egress"],
                ingress=[
                    client.V1NetworkPolicyIngressRule(
                        _from=[
                            client.V1NetworkPolicyPeer(
                                namespace_selector=client.V1LabelSelector(
                                    match_labels={"tenant": tenant.name}
                                )
                            )
                        ]
                    )
                ],
                egress=[
                    client.V1NetworkPolicyEgressRule(
                        to=[
                            client.V1NetworkPolicyPeer(
                                namespace_selector=client.V1LabelSelector(
                                    match_labels={"tenant": tenant.name}
                                )
                            )
                        ]
                    )
                ]
            )
        )

        # Allow DNS
        allow_dns = client.V1NetworkPolicy(
            metadata=client.V1ObjectMeta(
                name="allow-dns",
                namespace=namespace
            ),
            spec=client.V1NetworkPolicySpec(
                pod_selector=client.V1LabelSelector(),
                policy_types=["Egress"],
                egress=[
                    client.V1NetworkPolicyEgressRule(
                        to=[
                            client.V1NetworkPolicyPeer(
                                namespace_selector=client.V1LabelSelector(
                                    match_labels={
                                        "kubernetes.io/metadata.name": "kube-system"
                                    }
                                )
                            )
                        ],
                        ports=[
                            client.V1NetworkPolicyPort(protocol="UDP", port=53),
                            client.V1NetworkPolicyPort(protocol="TCP", port=53)
                        ]
                    )
                ]
            )
        )

        for policy in [deny_all, allow_same_ns, allow_dns]:
            try:
                self.networking_api.create_namespaced_network_policy(namespace, policy)
            except ApiException as e:
                if e.status != 409:
                    raise

        logger.info(f"Applied NetworkPolicies to {namespace}")

    async def _create_service_account(
        self,
        tenant: TenantConfig,
        namespace: str
    ) -> None:
        """Create service account for tenant workloads."""
        sa = client.V1ServiceAccount(
            metadata=client.V1ObjectMeta(
                name=f"{tenant.name}-workload-sa",
                namespace=namespace,
                labels={
                    "tenant": tenant.name,
                    "tenant-id": tenant.tenant_id
                }
            )
        )

        try:
            self.core_api.create_namespaced_service_account(namespace, sa)
            logger.info(f"Created ServiceAccount for {namespace}")
        except ApiException as e:
            if e.status != 409:
                raise

    def _get_max_namespaces(self, tier: TenantTier) -> int:
        """Get max namespaces for tier."""
        return {
            TenantTier.PREMIUM: 5,
            TenantTier.STANDARD: 3,
            TenantTier.BASIC: 1,
            TenantTier.EDGE: 2
        }.get(tier, 1)

    def _get_pod_security_level(self, tier: TenantTier) -> str:
        """Get Pod Security Standard level for tier."""
        return {
            TenantTier.PREMIUM: "restricted",
            TenantTier.STANDARD: "restricted",
            TenantTier.BASIC: "baseline",
            TenantTier.EDGE: "baseline"
        }.get(tier, "restricted")

    async def get_tenant(self, tenant_id: str) -> Optional[TenantConfig]:
        """Get tenant by ID."""
        return self.tenants.get(tenant_id)

    async def list_tenants(
        self,
        tier: Optional[TenantTier] = None,
        status: Optional[TenantStatus] = None
    ) -> List[TenantConfig]:
        """List tenants with optional filtering."""
        tenants = list(self.tenants.values())

        if tier:
            tenants = [t for t in tenants if t.tier == tier]

        if status:
            tenants = [t for t in tenants if t.status == status]

        return tenants

    async def update_tenant_tier(
        self,
        tenant_id: str,
        new_tier: TenantTier
    ) -> Optional[TenantConfig]:
        """Update tenant tier (upgrade/downgrade)."""
        tenant = self.tenants.get(tenant_id)
        if not tenant:
            return None

        old_tier = tenant.tier
        tenant.tier = new_tier
        tenant.quota = TIER_QUOTAS[new_tier]
        tenant.limits = TIER_LIMITS[new_tier]
        tenant.max_namespaces = self._get_max_namespaces(new_tier)
        tenant.updated_at = datetime.utcnow()

        # Update quotas in all namespaces
        for ns in tenant.namespaces:
            await self._apply_resource_quota(tenant, ns)
            await self._apply_limit_range(tenant, ns)

        TENANT_COUNT.labels(tier=old_tier.value).dec()
        TENANT_COUNT.labels(tier=new_tier.value).inc()
        TENANT_OPERATIONS.labels(operation="tier_change", status="success").inc()

        logger.info(f"Updated tenant {tenant_id} from {old_tier.value} to {new_tier.value}")
        return tenant

    async def suspend_tenant(self, tenant_id: str) -> bool:
        """Suspend tenant (disable workloads)."""
        tenant = self.tenants.get(tenant_id)
        if not tenant:
            return False

        tenant.status = TenantStatus.SUSPENDED
        tenant.updated_at = datetime.utcnow()

        # Scale down all deployments
        for ns in tenant.namespaces:
            deployments = self.apps_api.list_namespaced_deployment(ns)
            for dep in deployments.items:
                dep.spec.replicas = 0
                self.apps_api.patch_namespaced_deployment(
                    dep.metadata.name,
                    ns,
                    {"spec": {"replicas": 0}}
                )

        TENANT_OPERATIONS.labels(operation="suspend", status="success").inc()
        logger.info(f"Suspended tenant: {tenant_id}")
        return True

    async def delete_tenant(self, tenant_id: str) -> bool:
        """Delete tenant and all resources."""
        tenant = self.tenants.get(tenant_id)
        if not tenant:
            return False

        tenant.status = TenantStatus.DELETING
        logger.info(f"Deleting tenant: {tenant_id}")

        # Delete all namespaces
        for ns in tenant.namespaces:
            try:
                self.core_api.delete_namespace(ns)
                logger.info(f"Deleted namespace: {ns}")
            except ApiException as e:
                logger.error(f"Failed to delete namespace {ns}: {e}")

        tenant.status = TenantStatus.DELETED
        TENANT_COUNT.labels(tier=tenant.tier.value).dec()
        TENANT_OPERATIONS.labels(operation="delete", status="success").inc()

        del self.tenants[tenant_id]
        return True

    async def get_tenant_usage(
        self,
        tenant_id: str
    ) -> Optional[TenantUsage]:
        """Get current resource usage for tenant."""
        tenant = self.tenants.get(tenant_id)
        if not tenant:
            return None

        total_cpu_used = 0.0
        total_cpu_requested = 0.0
        total_memory_used = 0
        total_memory_requested = 0
        total_pods = 0

        for ns in tenant.namespaces:
            try:
                # Get pods
                pods = self.core_api.list_namespaced_pod(ns)
                total_pods += len(pods.items)

                for pod in pods.items:
                    for container in pod.spec.containers:
                        resources = container.resources
                        if resources and resources.requests:
                            cpu_req = resources.requests.get("cpu", "0")
                            mem_req = resources.requests.get("memory", "0")
                            total_cpu_requested += self._parse_cpu(cpu_req)
                            total_memory_requested += self._parse_memory(mem_req)

            except ApiException:
                continue

        # Calculate estimated cost
        pricing = TIER_PRICING[tenant.tier]
        hours_in_month = 730
        estimated_cost = (
            pricing["base"] +
            total_cpu_requested * pricing["cpu_hour"] * hours_in_month +
            (total_memory_requested / (1024**3)) * pricing["memory_gb_hour"] * hours_in_month
        )

        usage = TenantUsage(
            tenant_id=tenant_id,
            timestamp=datetime.utcnow(),
            cpu_used=total_cpu_used,
            cpu_requested=total_cpu_requested,
            memory_used=total_memory_used,
            memory_requested=total_memory_requested,
            gpu_used=0,
            storage_used=0,
            pod_count=total_pods,
            estimated_cost=estimated_cost
        )

        # Update metrics
        TENANT_RESOURCE_USAGE.labels(
            tenant=tenant.name,
            resource_type="cpu"
        ).set(total_cpu_requested)
        TENANT_RESOURCE_USAGE.labels(
            tenant=tenant.name,
            resource_type="memory_gb"
        ).set(total_memory_requested / (1024**3))
        TENANT_COST.labels(
            tenant=tenant.name,
            tier=tenant.tier.value
        ).set(estimated_cost)

        return usage

    async def get_quota_utilization(
        self,
        tenant_id: str
    ) -> Dict[str, float]:
        """Get quota utilization percentages."""
        tenant = self.tenants.get(tenant_id)
        if not tenant:
            return {}

        utilization = {}

        for ns in tenant.namespaces:
            try:
                quotas = self.core_api.list_namespaced_resource_quota(ns)
                for quota in quotas.items:
                    if quota.status and quota.status.hard and quota.status.used:
                        for resource, hard in quota.status.hard.items():
                            used = quota.status.used.get(resource, "0")
                            hard_val = self._parse_resource_value(hard)
                            used_val = self._parse_resource_value(used)

                            if hard_val > 0:
                                pct = (used_val / hard_val) * 100
                                utilization[resource] = pct

                                TENANT_QUOTA_UTILIZATION.labels(
                                    tenant=tenant.name,
                                    resource_type=resource
                                ).set(pct)

            except ApiException:
                continue

        return utilization

    def _parse_cpu(self, value: str) -> float:
        """Parse CPU value to cores."""
        if value.endswith("m"):
            return float(value[:-1]) / 1000
        return float(value)

    def _parse_memory(self, value: str) -> int:
        """Parse memory value to bytes."""
        units = {
            "Ki": 1024,
            "Mi": 1024**2,
            "Gi": 1024**3,
            "Ti": 1024**4,
            "K": 1000,
            "M": 1000**2,
            "G": 1000**3,
            "T": 1000**4
        }

        for suffix, multiplier in units.items():
            if value.endswith(suffix):
                return int(float(value[:-len(suffix)]) * multiplier)

        return int(value)

    def _parse_resource_value(self, value: str) -> float:
        """Parse resource value to float."""
        try:
            if value.endswith("m"):
                return float(value[:-1]) / 1000
            elif value.endswith("Gi"):
                return float(value[:-2])
            elif value.endswith("Mi"):
                return float(value[:-2]) / 1024
            elif value.endswith("Ki"):
                return float(value[:-2]) / (1024**2)
            else:
                return float(value)
        except ValueError:
            return 0.0


# =============================================================================
# Tenant Admission Controller
# =============================================================================

class TenantAdmissionController:
    """
    Validates tenant resource requests.

    Ensures:
    - Quota compliance
    - Naming conventions
    - Label requirements
    - Resource limits
    """

    def __init__(self, tenant_manager: TenantManager):
        """Initialize admission controller."""
        self.manager = tenant_manager

    async def validate_deployment(
        self,
        tenant_id: str,
        deployment: Dict[str, Any]
    ) -> Tuple[bool, List[str]]:
        """Validate deployment request."""
        errors = []

        tenant = await self.manager.get_tenant(tenant_id)
        if not tenant:
            return False, ["Tenant not found"]

        if tenant.status != TenantStatus.ACTIVE:
            return False, [f"Tenant is {tenant.status.value}"]

        # Check namespace
        namespace = deployment.get("metadata", {}).get("namespace", "")
        if namespace not in tenant.namespaces:
            errors.append(f"Namespace {namespace} not allowed for tenant")

        # Check labels
        labels = deployment.get("metadata", {}).get("labels", {})
        required_labels = ["app", "version"]
        for label in required_labels:
            if label not in labels:
                errors.append(f"Missing required label: {label}")

        # Check resources
        spec = deployment.get("spec", {}).get("template", {}).get("spec", {})
        containers = spec.get("containers", [])

        for container in containers:
            resources = container.get("resources", {})
            if not resources.get("limits"):
                errors.append(f"Container {container.get('name')} missing resource limits")
            if not resources.get("requests"):
                errors.append(f"Container {container.get('name')} missing resource requests")

        # Check quota availability
        usage = await self.manager.get_tenant_usage(tenant_id)
        if usage and usage.pod_count >= tenant.quota.pods:
            errors.append("Pod quota exceeded")

        return len(errors) == 0, errors


# =============================================================================
# Main Entry Point
# =============================================================================

async def main():
    """Demo tenant management."""
    manager = TenantManager()

    # Create a premium tenant
    tenant = await manager.create_tenant(
        name="kaist-research",
        display_name="KAIST Research Lab",
        tier=TenantTier.PREMIUM,
        admin_email="research-admin@kaist.ac.kr",
        billing_account="KAIST-001",
        cost_center="AI-Platform"
    )

    print(f"Created tenant: {tenant.name} ({tenant.tenant_id})")
    print(f"Status: {tenant.status.value}")
    print(f"Tier: {tenant.tier.value}")
    print(f"Namespaces: {tenant.namespaces}")

    # Get usage
    usage = await manager.get_tenant_usage(tenant.tenant_id)
    if usage:
        print(f"Estimated monthly cost: ${usage.estimated_cost:.2f}")


if __name__ == "__main__":
    asyncio.run(main())
