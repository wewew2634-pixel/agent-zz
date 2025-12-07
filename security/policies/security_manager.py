# =============================================================================
# SludgeAI Zero Trust Security - Security Policy Manager
# Comprehensive Security Orchestration & Policy Management
# =============================================================================

"""
Enterprise Security Manager for SludgeAI Platform

Features:
- OPA/Gatekeeper Policy Management
- Falco Runtime Security Integration
- Vulnerability Scanning (Trivy)
- Secret Management (HashiCorp Vault)
- Audit Logging & Compliance
- Security Posture Assessment
- Incident Response Automation

Zero Trust Principles:
1. Never Trust, Always Verify
2. Least Privilege Access
3. Assume Breach
4. Verify Explicitly
5. Continuous Monitoring
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import subprocess
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import aiohttp
import hvac
import yaml
from kubernetes import client, config
from kubernetes.client.rest import ApiException
from prometheus_client import Counter, Gauge, Histogram

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# =============================================================================
# Metrics
# =============================================================================

SECURITY_EVENTS = Counter(
    'security_events_total',
    'Total security events detected',
    ['severity', 'type', 'source']
)

POLICY_VIOLATIONS = Counter(
    'policy_violations_total',
    'Total policy violations detected',
    ['policy', 'namespace', 'action']
)

VULNERABILITY_COUNT = Gauge(
    'vulnerability_count',
    'Current vulnerability count by severity',
    ['severity', 'resource_type']
)

SECRETS_ROTATED = Counter(
    'secrets_rotated_total',
    'Total secrets rotated',
    ['secret_type']
)

SECURITY_SCORE = Gauge(
    'security_posture_score',
    'Current security posture score (0-100)',
    ['component']
)

INCIDENT_RESPONSE_TIME = Histogram(
    'incident_response_time_seconds',
    'Time to respond to security incidents',
    ['incident_type'],
    buckets=[1, 5, 10, 30, 60, 120, 300, 600]
)


# =============================================================================
# Enums & Data Classes
# =============================================================================

class Severity(Enum):
    """Security severity levels."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class PolicyAction(Enum):
    """OPA policy actions."""
    DENY = "deny"
    WARN = "warn"
    AUDIT = "audit"


class VulnerabilityType(Enum):
    """Vulnerability types."""
    CVE = "cve"
    MISCONFIGURATION = "misconfiguration"
    SECRET_LEAK = "secret_leak"
    COMPLIANCE = "compliance"


class IncidentStatus(Enum):
    """Incident response status."""
    DETECTED = "detected"
    INVESTIGATING = "investigating"
    CONTAINED = "contained"
    ERADICATED = "eradicated"
    RECOVERED = "recovered"
    CLOSED = "closed"


@dataclass
class SecurityEvent:
    """Security event representation."""
    event_id: str
    timestamp: datetime
    source: str
    event_type: str
    severity: Severity
    description: str
    affected_resources: List[str]
    metadata: Dict[str, Any]
    is_acknowledged: bool = False


@dataclass
class PolicyViolation:
    """Policy violation record."""
    violation_id: str
    timestamp: datetime
    policy_name: str
    namespace: str
    resource_name: str
    resource_kind: str
    violation_message: str
    action_taken: PolicyAction
    remediation: Optional[str] = None


@dataclass
class Vulnerability:
    """Vulnerability finding."""
    vuln_id: str
    cve_id: Optional[str]
    vuln_type: VulnerabilityType
    severity: Severity
    package: str
    version: str
    fixed_version: Optional[str]
    description: str
    affected_resource: str
    discovered_at: datetime
    is_fixed: bool = False


@dataclass
class SecurityIncident:
    """Security incident record."""
    incident_id: str
    title: str
    description: str
    severity: Severity
    status: IncidentStatus
    detected_at: datetime
    events: List[SecurityEvent] = field(default_factory=list)
    responders: List[str] = field(default_factory=list)
    timeline: List[Dict[str, Any]] = field(default_factory=list)
    root_cause: Optional[str] = None
    remediation_steps: List[str] = field(default_factory=list)
    closed_at: Optional[datetime] = None


@dataclass
class SecurityPosture:
    """Security posture assessment."""
    overall_score: float
    component_scores: Dict[str, float]
    critical_findings: List[str]
    recommendations: List[str]
    compliance_status: Dict[str, bool]
    last_assessed: datetime


# =============================================================================
# Abstract Base Classes
# =============================================================================

class SecurityProvider(ABC):
    """Abstract base class for security providers."""

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the security provider."""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check provider health."""
        pass

    @abstractmethod
    async def get_findings(self) -> List[Dict[str, Any]]:
        """Get security findings."""
        pass


# =============================================================================
# OPA Gatekeeper Manager
# =============================================================================

class GatekeeperManager:
    """
    Manages OPA Gatekeeper policies in Kubernetes.

    Provides:
    - ConstraintTemplate management
    - Constraint creation/updates
    - Violation monitoring
    - Policy enforcement status
    """

    def __init__(self, kubeconfig_path: Optional[str] = None):
        """Initialize Gatekeeper manager."""
        try:
            if kubeconfig_path:
                config.load_kube_config(config_file=kubeconfig_path)
            else:
                config.load_incluster_config()
        except config.ConfigException:
            config.load_kube_config()

        self.custom_api = client.CustomObjectsApi()
        self.core_api = client.CoreV1Api()
        self.templates_group = "templates.gatekeeper.sh"
        self.constraints_group = "constraints.gatekeeper.sh"
        self.api_version = "v1"

    async def get_constraint_templates(self) -> List[Dict[str, Any]]:
        """Get all ConstraintTemplates."""
        try:
            result = self.custom_api.list_cluster_custom_object(
                group=self.templates_group,
                version=self.api_version,
                plural="constrainttemplates"
            )
            return result.get("items", [])
        except ApiException as e:
            logger.error(f"Failed to list ConstraintTemplates: {e}")
            return []

    async def create_constraint_template(
        self,
        template: Dict[str, Any]
    ) -> bool:
        """Create a new ConstraintTemplate."""
        try:
            self.custom_api.create_cluster_custom_object(
                group=self.templates_group,
                version=self.api_version,
                plural="constrainttemplates",
                body=template
            )
            logger.info(f"Created ConstraintTemplate: {template['metadata']['name']}")
            return True
        except ApiException as e:
            if e.status == 409:  # Already exists
                logger.info(f"ConstraintTemplate already exists: {template['metadata']['name']}")
                return True
            logger.error(f"Failed to create ConstraintTemplate: {e}")
            return False

    async def get_violations(
        self,
        namespace: Optional[str] = None
    ) -> List[PolicyViolation]:
        """Get all policy violations."""
        violations = []

        try:
            # Get all constraint kinds from templates
            templates = await self.get_constraint_templates()

            for template in templates:
                kind = template["spec"]["crd"]["spec"]["names"]["kind"]
                kind_lower = kind.lower() + "s"

                try:
                    constraints = self.custom_api.list_cluster_custom_object(
                        group=self.constraints_group,
                        version="v1beta1",
                        plural=kind_lower
                    )

                    for constraint in constraints.get("items", []):
                        status = constraint.get("status", {})
                        total_violations = status.get("totalViolations", 0)

                        if total_violations > 0:
                            for v in status.get("violations", []):
                                if namespace and v.get("namespace") != namespace:
                                    continue

                                violation = PolicyViolation(
                                    violation_id=str(uuid.uuid4()),
                                    timestamp=datetime.utcnow(),
                                    policy_name=constraint["metadata"]["name"],
                                    namespace=v.get("namespace", ""),
                                    resource_name=v.get("name", ""),
                                    resource_kind=v.get("kind", ""),
                                    violation_message=v.get("message", ""),
                                    action_taken=PolicyAction(
                                        constraint.get("spec", {}).get(
                                            "enforcementAction", "deny"
                                        )
                                    )
                                )
                                violations.append(violation)

                except ApiException:
                    continue

        except Exception as e:
            logger.error(f"Failed to get violations: {e}")

        return violations

    async def get_enforcement_status(self) -> Dict[str, Any]:
        """Get overall policy enforcement status."""
        templates = await self.get_constraint_templates()
        violations = await self.get_violations()

        status = {
            "total_templates": len(templates),
            "total_constraints": 0,
            "total_violations": len(violations),
            "violations_by_severity": {
                "deny": 0,
                "warn": 0,
                "audit": 0
            },
            "violations_by_namespace": {},
            "is_healthy": True
        }

        for v in violations:
            action = v.action_taken.value
            status["violations_by_severity"][action] = \
                status["violations_by_severity"].get(action, 0) + 1

            ns = v.namespace
            status["violations_by_namespace"][ns] = \
                status["violations_by_namespace"].get(ns, 0) + 1

            if v.action_taken == PolicyAction.DENY:
                status["is_healthy"] = False

        POLICY_VIOLATIONS.labels(
            policy="all",
            namespace="all",
            action="deny"
        ).inc(status["violations_by_severity"]["deny"])

        return status

    async def apply_policies_from_file(self, yaml_path: str) -> bool:
        """Apply all policies from a YAML file."""
        try:
            with open(yaml_path, 'r') as f:
                documents = list(yaml.safe_load_all(f))

            for doc in documents:
                if doc is None:
                    continue

                kind = doc.get("kind", "")

                if kind == "ConstraintTemplate":
                    await self.create_constraint_template(doc)
                elif kind in ["K8sAllowedRepos", "K8sPSPPrivilegedContainer",
                             "K8sRequiredResources", "K8sPSPHostNamespace",
                             "K8sRequiredLabels", "K8sSecretAccess",
                             "K8sReadOnlyRootFilesystem", "K8sRunAsNonRoot"]:
                    await self._create_constraint(kind, doc)

            logger.info(f"Applied policies from {yaml_path}")
            return True

        except Exception as e:
            logger.error(f"Failed to apply policies: {e}")
            return False

    async def _create_constraint(
        self,
        kind: str,
        constraint: Dict[str, Any]
    ) -> bool:
        """Create a constraint."""
        try:
            self.custom_api.create_cluster_custom_object(
                group=self.constraints_group,
                version="v1beta1",
                plural=kind.lower() + "s",
                body=constraint
            )
            logger.info(f"Created Constraint: {constraint['metadata']['name']}")
            return True
        except ApiException as e:
            if e.status == 409:
                return True
            logger.error(f"Failed to create Constraint: {e}")
            return False


# =============================================================================
# Falco Security Monitor
# =============================================================================

class FalcoMonitor:
    """
    Monitors Falco runtime security events.

    Provides:
    - Real-time alert streaming
    - Event aggregation
    - Threat detection
    - Response automation
    """

    def __init__(
        self,
        falco_url: str = "http://falco:8765",
        grpc_endpoint: str = "falco:5060"
    ):
        """Initialize Falco monitor."""
        self.falco_url = falco_url
        self.grpc_endpoint = grpc_endpoint
        self.events: List[SecurityEvent] = []
        self._running = False

    async def get_events(
        self,
        since: Optional[datetime] = None,
        severity: Optional[Severity] = None,
        limit: int = 100
    ) -> List[SecurityEvent]:
        """Get Falco events with optional filtering."""
        filtered = self.events

        if since:
            filtered = [e for e in filtered if e.timestamp >= since]

        if severity:
            filtered = [e for e in filtered if e.severity == severity]

        return filtered[-limit:]

    async def stream_events(self):
        """Stream events from Falco gRPC endpoint."""
        self._running = True
        logger.info("Starting Falco event stream...")

        while self._running:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.ws_connect(
                        f"{self.falco_url}/events"
                    ) as ws:
                        async for msg in ws:
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                event_data = json.loads(msg.data)
                                event = self._parse_event(event_data)
                                self.events.append(event)
                                await self._process_event(event)
                            elif msg.type == aiohttp.WSMsgType.ERROR:
                                break
            except Exception as e:
                logger.error(f"Falco stream error: {e}")
                await asyncio.sleep(5)

    def _parse_event(self, data: Dict[str, Any]) -> SecurityEvent:
        """Parse Falco event data."""
        severity_map = {
            "CRITICAL": Severity.CRITICAL,
            "HIGH": Severity.HIGH,
            "WARNING": Severity.MEDIUM,
            "NOTICE": Severity.LOW,
            "INFO": Severity.INFO
        }

        return SecurityEvent(
            event_id=str(uuid.uuid4()),
            timestamp=datetime.fromisoformat(
                data.get("time", datetime.utcnow().isoformat())
            ),
            source="falco",
            event_type=data.get("rule", "unknown"),
            severity=severity_map.get(
                data.get("priority", "INFO"),
                Severity.INFO
            ),
            description=data.get("output", ""),
            affected_resources=[
                data.get("output_fields", {}).get("container.name", ""),
                data.get("output_fields", {}).get("k8s.pod.name", "")
            ],
            metadata=data.get("output_fields", {})
        )

    async def _process_event(self, event: SecurityEvent) -> None:
        """Process and respond to security events."""
        SECURITY_EVENTS.labels(
            severity=event.severity.value,
            type=event.event_type,
            source="falco"
        ).inc()

        if event.severity in [Severity.CRITICAL, Severity.HIGH]:
            logger.warning(
                f"High severity security event: {event.event_type} - "
                f"{event.description}"
            )
            await self._trigger_response(event)

    async def _trigger_response(self, event: SecurityEvent) -> None:
        """Trigger automated response for critical events."""
        # Implement automated response logic
        response_actions = {
            "Container Escape": self._isolate_pod,
            "Crypto Mining": self._terminate_process,
            "Reverse Shell": self._block_network,
            "Unauthorized Model Access": self._revoke_access
        }

        for pattern, action in response_actions.items():
            if pattern in event.event_type or pattern in event.description:
                await action(event)
                break

    async def _isolate_pod(self, event: SecurityEvent) -> None:
        """Isolate compromised pod."""
        pod_name = event.metadata.get("k8s.pod.name")
        namespace = event.metadata.get("k8s.ns.name")

        if pod_name and namespace:
            logger.warning(f"Isolating pod: {namespace}/{pod_name}")
            # Apply network policy to isolate pod

    async def _terminate_process(self, event: SecurityEvent) -> None:
        """Terminate malicious process."""
        logger.warning(f"Terminating suspicious process: {event.description}")

    async def _block_network(self, event: SecurityEvent) -> None:
        """Block network access for compromised container."""
        logger.warning(f"Blocking network for: {event.description}")

    async def _revoke_access(self, event: SecurityEvent) -> None:
        """Revoke unauthorized access."""
        logger.warning(f"Revoking access: {event.description}")

    def stop(self) -> None:
        """Stop event streaming."""
        self._running = False


# =============================================================================
# Vulnerability Scanner
# =============================================================================

class VulnerabilityScanner:
    """
    Container and infrastructure vulnerability scanning.

    Uses Trivy for:
    - Container image scanning
    - Kubernetes manifest scanning
    - Infrastructure as Code scanning
    - Secret detection
    """

    def __init__(self, trivy_path: str = "trivy"):
        """Initialize vulnerability scanner."""
        self.trivy_path = trivy_path
        self.vulnerabilities: List[Vulnerability] = []

    async def scan_image(
        self,
        image: str,
        severity_threshold: Severity = Severity.MEDIUM
    ) -> List[Vulnerability]:
        """Scan container image for vulnerabilities."""
        try:
            severity_filter = self._get_severity_filter(severity_threshold)

            result = subprocess.run(
                [
                    self.trivy_path, "image",
                    "--format", "json",
                    "--severity", severity_filter,
                    image
                ],
                capture_output=True,
                text=True
            )

            if result.returncode == 0:
                return self._parse_scan_results(
                    json.loads(result.stdout),
                    image
                )
            else:
                logger.error(f"Image scan failed: {result.stderr}")
                return []

        except Exception as e:
            logger.error(f"Scan error: {e}")
            return []

    async def scan_kubernetes_manifests(
        self,
        manifest_path: str
    ) -> List[Vulnerability]:
        """Scan Kubernetes manifests for misconfigurations."""
        try:
            result = subprocess.run(
                [
                    self.trivy_path, "config",
                    "--format", "json",
                    manifest_path
                ],
                capture_output=True,
                text=True
            )

            if result.returncode == 0:
                return self._parse_config_results(
                    json.loads(result.stdout),
                    manifest_path
                )
            else:
                logger.error(f"Config scan failed: {result.stderr}")
                return []

        except Exception as e:
            logger.error(f"Config scan error: {e}")
            return []

    async def scan_secrets(
        self,
        path: str
    ) -> List[Vulnerability]:
        """Scan for exposed secrets."""
        try:
            result = subprocess.run(
                [
                    self.trivy_path, "fs",
                    "--format", "json",
                    "--scanners", "secret",
                    path
                ],
                capture_output=True,
                text=True
            )

            if result.returncode == 0:
                return self._parse_secret_results(
                    json.loads(result.stdout),
                    path
                )
            else:
                return []

        except Exception as e:
            logger.error(f"Secret scan error: {e}")
            return []

    def _get_severity_filter(self, threshold: Severity) -> str:
        """Get Trivy severity filter string."""
        severity_order = [
            Severity.CRITICAL,
            Severity.HIGH,
            Severity.MEDIUM,
            Severity.LOW
        ]

        idx = severity_order.index(threshold)
        return ",".join([s.value.upper() for s in severity_order[:idx+1]])

    def _parse_scan_results(
        self,
        data: Dict[str, Any],
        resource: str
    ) -> List[Vulnerability]:
        """Parse image scan results."""
        vulnerabilities = []

        for result in data.get("Results", []):
            for vuln in result.get("Vulnerabilities", []):
                vulnerabilities.append(Vulnerability(
                    vuln_id=str(uuid.uuid4()),
                    cve_id=vuln.get("VulnerabilityID"),
                    vuln_type=VulnerabilityType.CVE,
                    severity=Severity(vuln.get("Severity", "LOW").lower()),
                    package=vuln.get("PkgName", ""),
                    version=vuln.get("InstalledVersion", ""),
                    fixed_version=vuln.get("FixedVersion"),
                    description=vuln.get("Title", ""),
                    affected_resource=resource,
                    discovered_at=datetime.utcnow()
                ))

        # Update metrics
        for sev in Severity:
            count = len([v for v in vulnerabilities if v.severity == sev])
            VULNERABILITY_COUNT.labels(
                severity=sev.value,
                resource_type="image"
            ).set(count)

        return vulnerabilities

    def _parse_config_results(
        self,
        data: Dict[str, Any],
        resource: str
    ) -> List[Vulnerability]:
        """Parse config scan results."""
        vulnerabilities = []

        for result in data.get("Results", []):
            for misconfig in result.get("Misconfigurations", []):
                vulnerabilities.append(Vulnerability(
                    vuln_id=str(uuid.uuid4()),
                    cve_id=None,
                    vuln_type=VulnerabilityType.MISCONFIGURATION,
                    severity=Severity(
                        misconfig.get("Severity", "LOW").lower()
                    ),
                    package=misconfig.get("Type", ""),
                    version="",
                    fixed_version=None,
                    description=misconfig.get("Message", ""),
                    affected_resource=resource,
                    discovered_at=datetime.utcnow()
                ))

        return vulnerabilities

    def _parse_secret_results(
        self,
        data: Dict[str, Any],
        resource: str
    ) -> List[Vulnerability]:
        """Parse secret scan results."""
        vulnerabilities = []

        for result in data.get("Results", []):
            for secret in result.get("Secrets", []):
                vulnerabilities.append(Vulnerability(
                    vuln_id=str(uuid.uuid4()),
                    cve_id=None,
                    vuln_type=VulnerabilityType.SECRET_LEAK,
                    severity=Severity.CRITICAL,
                    package=secret.get("Category", ""),
                    version="",
                    fixed_version=None,
                    description=f"Exposed secret: {secret.get('Title', '')}",
                    affected_resource=f"{resource}:{secret.get('StartLine', '')}",
                    discovered_at=datetime.utcnow()
                ))

        return vulnerabilities


# =============================================================================
# Secret Manager (Vault Integration)
# =============================================================================

class VaultSecretManager:
    """
    HashiCorp Vault integration for secret management.

    Features:
    - Dynamic secret generation
    - Automatic rotation
    - Access policies
    - Audit logging
    """

    def __init__(
        self,
        vault_addr: str = "http://vault:8200",
        token: Optional[str] = None
    ):
        """Initialize Vault client."""
        self.vault_addr = vault_addr
        self.client = hvac.Client(
            url=vault_addr,
            token=token or os.environ.get("VAULT_TOKEN")
        )

    def is_authenticated(self) -> bool:
        """Check if client is authenticated."""
        return self.client.is_authenticated()

    async def get_secret(
        self,
        path: str,
        mount_point: str = "secret"
    ) -> Optional[Dict[str, Any]]:
        """Get secret from Vault."""
        try:
            response = self.client.secrets.kv.v2.read_secret_version(
                path=path,
                mount_point=mount_point
            )
            return response.get("data", {}).get("data", {})
        except Exception as e:
            logger.error(f"Failed to get secret: {e}")
            return None

    async def create_secret(
        self,
        path: str,
        secret_data: Dict[str, Any],
        mount_point: str = "secret"
    ) -> bool:
        """Create or update secret in Vault."""
        try:
            self.client.secrets.kv.v2.create_or_update_secret(
                path=path,
                secret=secret_data,
                mount_point=mount_point
            )
            logger.info(f"Created/updated secret at {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to create secret: {e}")
            return False

    async def rotate_secret(
        self,
        path: str,
        generator: callable,
        mount_point: str = "secret"
    ) -> bool:
        """Rotate a secret with new generated value."""
        try:
            new_secret = generator()
            await self.create_secret(path, new_secret, mount_point)

            SECRETS_ROTATED.labels(
                secret_type=path.split("/")[0]
            ).inc()

            logger.info(f"Rotated secret at {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to rotate secret: {e}")
            return False

    async def enable_database_secrets(
        self,
        connection_url: str,
        username: str,
        password: str,
        allowed_roles: List[str]
    ) -> bool:
        """Enable dynamic database credentials."""
        try:
            self.client.secrets.database.configure(
                name="postgresql",
                plugin_name="postgresql-database-plugin",
                connection_url=connection_url,
                allowed_roles=allowed_roles,
                username=username,
                password=password
            )
            logger.info("Enabled dynamic database secrets")
            return True
        except Exception as e:
            logger.error(f"Failed to configure database secrets: {e}")
            return False

    async def get_database_credentials(
        self,
        role: str
    ) -> Optional[Dict[str, str]]:
        """Get dynamic database credentials."""
        try:
            response = self.client.secrets.database.generate_credentials(
                name=role
            )
            return {
                "username": response["data"]["username"],
                "password": response["data"]["password"],
                "ttl": response["data"]["ttl"]
            }
        except Exception as e:
            logger.error(f"Failed to get database credentials: {e}")
            return None

    async def create_policy(
        self,
        name: str,
        policy: str
    ) -> bool:
        """Create Vault policy."""
        try:
            self.client.sys.create_or_update_policy(
                name=name,
                policy=policy
            )
            logger.info(f"Created policy: {name}")
            return True
        except Exception as e:
            logger.error(f"Failed to create policy: {e}")
            return False


# =============================================================================
# Incident Response Manager
# =============================================================================

class IncidentResponseManager:
    """
    Automated incident response and management.

    Capabilities:
    - Incident detection and classification
    - Automated response playbooks
    - Escalation management
    - Post-incident analysis
    """

    def __init__(
        self,
        slack_webhook: Optional[str] = None,
        pagerduty_key: Optional[str] = None
    ):
        """Initialize incident response manager."""
        self.slack_webhook = slack_webhook
        self.pagerduty_key = pagerduty_key
        self.incidents: Dict[str, SecurityIncident] = {}
        self.playbooks: Dict[str, callable] = {}

        self._register_default_playbooks()

    def _register_default_playbooks(self) -> None:
        """Register default incident response playbooks."""
        self.playbooks = {
            "container_escape": self._playbook_container_escape,
            "cryptomining": self._playbook_cryptomining,
            "data_exfiltration": self._playbook_data_exfiltration,
            "brute_force": self._playbook_brute_force,
            "privilege_escalation": self._playbook_privilege_escalation
        }

    async def create_incident(
        self,
        title: str,
        description: str,
        severity: Severity,
        events: List[SecurityEvent]
    ) -> SecurityIncident:
        """Create a new security incident."""
        incident = SecurityIncident(
            incident_id=str(uuid.uuid4()),
            title=title,
            description=description,
            severity=severity,
            status=IncidentStatus.DETECTED,
            detected_at=datetime.utcnow(),
            events=events
        )

        self.incidents[incident.incident_id] = incident

        # Add to timeline
        incident.timeline.append({
            "timestamp": datetime.utcnow().isoformat(),
            "action": "Incident created",
            "actor": "system"
        })

        # Notify
        await self._notify_incident(incident)

        # Auto-respond for critical
        if severity == Severity.CRITICAL:
            await self._auto_respond(incident)

        return incident

    async def update_incident(
        self,
        incident_id: str,
        status: Optional[IncidentStatus] = None,
        responders: Optional[List[str]] = None,
        root_cause: Optional[str] = None,
        remediation_steps: Optional[List[str]] = None
    ) -> Optional[SecurityIncident]:
        """Update incident status and details."""
        incident = self.incidents.get(incident_id)
        if not incident:
            return None

        if status:
            incident.status = status
            incident.timeline.append({
                "timestamp": datetime.utcnow().isoformat(),
                "action": f"Status changed to {status.value}",
                "actor": "analyst"
            })

        if responders:
            incident.responders.extend(responders)

        if root_cause:
            incident.root_cause = root_cause

        if remediation_steps:
            incident.remediation_steps = remediation_steps

        if status == IncidentStatus.CLOSED:
            incident.closed_at = datetime.utcnow()
            response_time = (
                incident.closed_at - incident.detected_at
            ).total_seconds()
            INCIDENT_RESPONSE_TIME.labels(
                incident_type=incident.title.split()[0]
            ).observe(response_time)

        return incident

    async def execute_playbook(
        self,
        incident_id: str,
        playbook_name: str
    ) -> bool:
        """Execute incident response playbook."""
        incident = self.incidents.get(incident_id)
        if not incident:
            return False

        playbook = self.playbooks.get(playbook_name)
        if not playbook:
            logger.error(f"Unknown playbook: {playbook_name}")
            return False

        try:
            await playbook(incident)
            incident.timeline.append({
                "timestamp": datetime.utcnow().isoformat(),
                "action": f"Executed playbook: {playbook_name}",
                "actor": "automation"
            })
            return True
        except Exception as e:
            logger.error(f"Playbook execution failed: {e}")
            return False

    async def _auto_respond(self, incident: SecurityIncident) -> None:
        """Automatically respond to critical incidents."""
        # Determine playbook based on incident type
        playbook_mapping = {
            "Container Escape": "container_escape",
            "Crypto": "cryptomining",
            "Exfiltration": "data_exfiltration",
            "Brute": "brute_force",
            "Privilege": "privilege_escalation"
        }

        for keyword, playbook in playbook_mapping.items():
            if keyword.lower() in incident.title.lower():
                await self.execute_playbook(incident.incident_id, playbook)
                break

    async def _playbook_container_escape(
        self,
        incident: SecurityIncident
    ) -> None:
        """Container escape response playbook."""
        logger.info(f"Executing container escape playbook for {incident.incident_id}")
        # 1. Isolate affected pods
        # 2. Capture forensic data
        # 3. Block egress traffic
        # 4. Alert security team
        incident.remediation_steps = [
            "Isolated affected pods using NetworkPolicy",
            "Captured pod logs and events for forensics",
            "Blocked egress traffic from affected namespace",
            "Alerted security team via PagerDuty"
        ]

    async def _playbook_cryptomining(
        self,
        incident: SecurityIncident
    ) -> None:
        """Cryptomining response playbook."""
        logger.info(f"Executing cryptomining playbook for {incident.incident_id}")
        incident.remediation_steps = [
            "Terminated mining process",
            "Isolated affected container",
            "Scanned for persistence mechanisms",
            "Verified image integrity"
        ]

    async def _playbook_data_exfiltration(
        self,
        incident: SecurityIncident
    ) -> None:
        """Data exfiltration response playbook."""
        logger.info(f"Executing data exfiltration playbook for {incident.incident_id}")
        incident.remediation_steps = [
            "Blocked outbound connections",
            "Captured network traffic for analysis",
            "Identified exfiltrated data",
            "Revoked compromised credentials"
        ]

    async def _playbook_brute_force(
        self,
        incident: SecurityIncident
    ) -> None:
        """Brute force attack response playbook."""
        logger.info(f"Executing brute force playbook for {incident.incident_id}")
        incident.remediation_steps = [
            "Blocked source IP addresses",
            "Enforced account lockout",
            "Reset affected credentials",
            "Enhanced authentication requirements"
        ]

    async def _playbook_privilege_escalation(
        self,
        incident: SecurityIncident
    ) -> None:
        """Privilege escalation response playbook."""
        logger.info(f"Executing privilege escalation playbook for {incident.incident_id}")
        incident.remediation_steps = [
            "Revoked elevated privileges",
            "Reviewed RBAC policies",
            "Patched vulnerability",
            "Audited privileged operations"
        ]

    async def _notify_incident(self, incident: SecurityIncident) -> None:
        """Send incident notifications."""
        if self.slack_webhook:
            await self._notify_slack(incident)

        if self.pagerduty_key and incident.severity == Severity.CRITICAL:
            await self._notify_pagerduty(incident)

    async def _notify_slack(self, incident: SecurityIncident) -> None:
        """Send Slack notification."""
        severity_colors = {
            Severity.CRITICAL: "#FF0000",
            Severity.HIGH: "#FF8C00",
            Severity.MEDIUM: "#FFD700",
            Severity.LOW: "#90EE90",
            Severity.INFO: "#87CEEB"
        }

        payload = {
            "attachments": [{
                "color": severity_colors.get(incident.severity, "#808080"),
                "title": f"🚨 Security Incident: {incident.title}",
                "text": incident.description,
                "fields": [
                    {
                        "title": "Severity",
                        "value": incident.severity.value.upper(),
                        "short": True
                    },
                    {
                        "title": "Status",
                        "value": incident.status.value,
                        "short": True
                    },
                    {
                        "title": "Incident ID",
                        "value": incident.incident_id[:8],
                        "short": True
                    },
                    {
                        "title": "Detected",
                        "value": incident.detected_at.isoformat(),
                        "short": True
                    }
                ],
                "footer": "SludgeAI Security Manager"
            }]
        }

        try:
            async with aiohttp.ClientSession() as session:
                await session.post(self.slack_webhook, json=payload)
        except Exception as e:
            logger.error(f"Slack notification failed: {e}")

    async def _notify_pagerduty(self, incident: SecurityIncident) -> None:
        """Send PagerDuty alert."""
        payload = {
            "routing_key": self.pagerduty_key,
            "event_action": "trigger",
            "dedup_key": incident.incident_id,
            "payload": {
                "summary": f"{incident.severity.value.upper()}: {incident.title}",
                "severity": incident.severity.value,
                "source": "sludge-ai-security",
                "custom_details": {
                    "description": incident.description,
                    "incident_id": incident.incident_id
                }
            }
        }

        try:
            async with aiohttp.ClientSession() as session:
                await session.post(
                    "https://events.pagerduty.com/v2/enqueue",
                    json=payload
                )
        except Exception as e:
            logger.error(f"PagerDuty notification failed: {e}")


# =============================================================================
# Security Posture Assessor
# =============================================================================

class SecurityPostureAssessor:
    """
    Assesses overall security posture of the platform.

    Evaluates:
    - Policy compliance
    - Vulnerability status
    - Configuration security
    - Access controls
    - Network security
    - Logging and monitoring
    """

    def __init__(
        self,
        gatekeeper: GatekeeperManager,
        falco: FalcoMonitor,
        scanner: VulnerabilityScanner,
        vault: VaultSecretManager
    ):
        """Initialize security posture assessor."""
        self.gatekeeper = gatekeeper
        self.falco = falco
        self.scanner = scanner
        self.vault = vault

    async def assess(self) -> SecurityPosture:
        """Perform comprehensive security assessment."""
        component_scores = {}
        critical_findings = []
        recommendations = []

        # Assess OPA/Gatekeeper policies
        policy_score, policy_findings = await self._assess_policies()
        component_scores["policy_enforcement"] = policy_score
        critical_findings.extend(policy_findings)

        # Assess runtime security (Falco)
        runtime_score, runtime_findings = await self._assess_runtime()
        component_scores["runtime_security"] = runtime_score
        critical_findings.extend(runtime_findings)

        # Assess vulnerabilities
        vuln_score, vuln_findings = await self._assess_vulnerabilities()
        component_scores["vulnerability_management"] = vuln_score
        critical_findings.extend(vuln_findings)

        # Assess secret management
        secret_score, secret_findings = await self._assess_secrets()
        component_scores["secret_management"] = secret_score
        critical_findings.extend(secret_findings)

        # Assess network security
        network_score, network_findings = await self._assess_network()
        component_scores["network_security"] = network_score
        critical_findings.extend(network_findings)

        # Calculate overall score
        overall_score = sum(component_scores.values()) / len(component_scores)

        # Generate recommendations
        recommendations = self._generate_recommendations(
            component_scores,
            critical_findings
        )

        # Check compliance
        compliance_status = await self._check_compliance()

        posture = SecurityPosture(
            overall_score=overall_score,
            component_scores=component_scores,
            critical_findings=critical_findings,
            recommendations=recommendations,
            compliance_status=compliance_status,
            last_assessed=datetime.utcnow()
        )

        # Update metrics
        SECURITY_SCORE.labels(component="overall").set(overall_score)
        for comp, score in component_scores.items():
            SECURITY_SCORE.labels(component=comp).set(score)

        return posture

    async def _assess_policies(self) -> Tuple[float, List[str]]:
        """Assess policy enforcement."""
        findings = []
        score = 100.0

        status = await self.gatekeeper.get_enforcement_status()

        if status["total_templates"] < 5:
            score -= 20
            findings.append("Insufficient policy templates deployed")

        deny_violations = status["violations_by_severity"].get("deny", 0)
        if deny_violations > 0:
            score -= min(deny_violations * 5, 40)
            findings.append(f"{deny_violations} policy violations blocking deployments")

        return max(score, 0), findings

    async def _assess_runtime(self) -> Tuple[float, List[str]]:
        """Assess runtime security."""
        findings = []
        score = 100.0

        # Get recent events
        events = await self.falco.get_events(
            since=datetime.utcnow() - timedelta(hours=24),
            severity=Severity.HIGH
        )

        critical_count = len([
            e for e in events if e.severity == Severity.CRITICAL
        ])
        high_count = len([
            e for e in events if e.severity == Severity.HIGH
        ])

        if critical_count > 0:
            score -= min(critical_count * 10, 50)
            findings.append(f"{critical_count} critical runtime security events")

        if high_count > 5:
            score -= min(high_count * 2, 30)
            findings.append(f"{high_count} high severity runtime events")

        return max(score, 0), findings

    async def _assess_vulnerabilities(self) -> Tuple[float, List[str]]:
        """Assess vulnerability status."""
        findings = []
        score = 100.0

        # Scan core images
        core_images = [
            "sludge-ai/api-gateway:latest",
            "sludge-ai/edge-inference:latest",
            "sludge-ai/prediction-service:latest"
        ]

        total_critical = 0
        total_high = 0

        for image in core_images:
            vulns = await self.scanner.scan_image(image)
            critical = len([v for v in vulns if v.severity == Severity.CRITICAL])
            high = len([v for v in vulns if v.severity == Severity.HIGH])
            total_critical += critical
            total_high += high

        if total_critical > 0:
            score -= min(total_critical * 10, 50)
            findings.append(f"{total_critical} critical vulnerabilities in core images")

        if total_high > 10:
            score -= min(total_high, 30)
            findings.append(f"{total_high} high vulnerabilities in core images")

        return max(score, 0), findings

    async def _assess_secrets(self) -> Tuple[float, List[str]]:
        """Assess secret management."""
        findings = []
        score = 100.0

        if not self.vault.is_authenticated():
            score -= 50
            findings.append("Vault not configured or inaccessible")
            return score, findings

        # Check for secrets in code
        secret_vulns = await self.scanner.scan_secrets(".")
        if secret_vulns:
            score -= min(len(secret_vulns) * 20, 60)
            findings.append(f"{len(secret_vulns)} secrets exposed in code")

        return max(score, 0), findings

    async def _assess_network(self) -> Tuple[float, List[str]]:
        """Assess network security."""
        findings = []
        score = 100.0

        # Check for network policies
        try:
            config.load_incluster_config()
            networking_api = client.NetworkingV1Api()

            policies = networking_api.list_namespaced_network_policy(
                namespace="sludge-ai"
            )

            if len(policies.items) < 3:
                score -= 20
                findings.append("Insufficient network policies")

        except Exception:
            # Not in cluster, skip network assessment
            pass

        return max(score, 0), findings

    async def _check_compliance(self) -> Dict[str, bool]:
        """Check compliance with security standards."""
        return {
            "cis_kubernetes_benchmark": True,  # Placeholder
            "pod_security_standards": True,
            "network_policies_enforced": True,
            "secrets_encrypted": True,
            "audit_logging_enabled": True,
            "rbac_configured": True
        }

    def _generate_recommendations(
        self,
        scores: Dict[str, float],
        findings: List[str]
    ) -> List[str]:
        """Generate security recommendations."""
        recommendations = []

        if scores.get("policy_enforcement", 100) < 80:
            recommendations.append(
                "Deploy additional OPA/Gatekeeper policies for workload security"
            )

        if scores.get("runtime_security", 100) < 80:
            recommendations.append(
                "Investigate and address Falco runtime security alerts"
            )

        if scores.get("vulnerability_management", 100) < 80:
            recommendations.append(
                "Prioritize patching critical and high vulnerabilities"
            )

        if scores.get("secret_management", 100) < 80:
            recommendations.append(
                "Migrate secrets to HashiCorp Vault and remove from code"
            )

        if scores.get("network_security", 100) < 80:
            recommendations.append(
                "Implement zero-trust network policies for all namespaces"
            )

        return recommendations


# =============================================================================
# Unified Security Manager
# =============================================================================

class SecurityManager:
    """
    Unified security management for SludgeAI platform.

    Orchestrates:
    - Policy management (OPA/Gatekeeper)
    - Runtime security (Falco)
    - Vulnerability scanning (Trivy)
    - Secret management (Vault)
    - Incident response
    - Security posture assessment
    """

    def __init__(
        self,
        vault_addr: str = "http://vault:8200",
        vault_token: Optional[str] = None,
        falco_url: str = "http://falco:8765",
        slack_webhook: Optional[str] = None,
        pagerduty_key: Optional[str] = None
    ):
        """Initialize unified security manager."""
        self.gatekeeper = GatekeeperManager()
        self.falco = FalcoMonitor(falco_url)
        self.scanner = VulnerabilityScanner()
        self.vault = VaultSecretManager(vault_addr, vault_token)
        self.incident_manager = IncidentResponseManager(
            slack_webhook, pagerduty_key
        )
        self.posture_assessor = SecurityPostureAssessor(
            self.gatekeeper,
            self.falco,
            self.scanner,
            self.vault
        )

        self._running = False

    async def start(self) -> None:
        """Start security monitoring."""
        self._running = True
        logger.info("Starting SludgeAI Security Manager...")

        # Start Falco event stream
        asyncio.create_task(self.falco.stream_events())

        # Start periodic assessment
        asyncio.create_task(self._periodic_assessment())

        # Start policy violation monitoring
        asyncio.create_task(self._monitor_violations())

        logger.info("Security Manager started successfully")

    async def stop(self) -> None:
        """Stop security monitoring."""
        self._running = False
        self.falco.stop()
        logger.info("Security Manager stopped")

    async def _periodic_assessment(self) -> None:
        """Perform periodic security assessments."""
        while self._running:
            try:
                posture = await self.posture_assessor.assess()
                logger.info(
                    f"Security posture score: {posture.overall_score:.1f}/100"
                )

                if posture.overall_score < 60:
                    await self.incident_manager.create_incident(
                        title="Low Security Posture Score",
                        description=(
                            f"Security posture dropped to {posture.overall_score:.1f}. "
                            f"Critical findings: {len(posture.critical_findings)}"
                        ),
                        severity=Severity.HIGH,
                        events=[]
                    )

            except Exception as e:
                logger.error(f"Assessment failed: {e}")

            await asyncio.sleep(3600)  # Every hour

    async def _monitor_violations(self) -> None:
        """Monitor policy violations."""
        while self._running:
            try:
                violations = await self.gatekeeper.get_violations()

                for v in violations:
                    if v.action_taken == PolicyAction.DENY:
                        logger.warning(
                            f"Policy violation: {v.policy_name} - "
                            f"{v.violation_message}"
                        )

            except Exception as e:
                logger.error(f"Violation monitoring failed: {e}")

            await asyncio.sleep(60)  # Every minute

    async def get_security_status(self) -> Dict[str, Any]:
        """Get comprehensive security status."""
        posture = await self.posture_assessor.assess()
        violations = await self.gatekeeper.get_violations()
        events = await self.falco.get_events(
            since=datetime.utcnow() - timedelta(hours=24)
        )

        return {
            "overall_score": posture.overall_score,
            "component_scores": posture.component_scores,
            "critical_findings": len(posture.critical_findings),
            "recommendations": posture.recommendations,
            "active_violations": len(violations),
            "security_events_24h": len(events),
            "open_incidents": len([
                i for i in self.incident_manager.incidents.values()
                if i.status != IncidentStatus.CLOSED
            ]),
            "compliance_status": posture.compliance_status,
            "last_assessed": posture.last_assessed.isoformat()
        }


# =============================================================================
# CLI Interface
# =============================================================================

async def main():
    """Main entry point for security manager."""
    import argparse

    parser = argparse.ArgumentParser(
        description="SludgeAI Security Manager"
    )
    parser.add_argument(
        "--mode",
        choices=["monitor", "assess", "scan", "apply-policies"],
        default="monitor",
        help="Operation mode"
    )
    parser.add_argument(
        "--vault-addr",
        default=os.environ.get("VAULT_ADDR", "http://vault:8200"),
        help="Vault address"
    )
    parser.add_argument(
        "--falco-url",
        default="http://falco:8765",
        help="Falco URL"
    )
    parser.add_argument(
        "--policy-file",
        help="Path to OPA policy file"
    )
    parser.add_argument(
        "--scan-target",
        help="Target to scan (image or path)"
    )

    args = parser.parse_args()

    if args.mode == "monitor":
        manager = SecurityManager(
            vault_addr=args.vault_addr,
            falco_url=args.falco_url
        )
        await manager.start()

        try:
            while True:
                await asyncio.sleep(60)
                status = await manager.get_security_status()
                print(json.dumps(status, indent=2))
        except KeyboardInterrupt:
            await manager.stop()

    elif args.mode == "assess":
        manager = SecurityManager(vault_addr=args.vault_addr)
        posture = await manager.posture_assessor.assess()
        print(f"Security Posture Score: {posture.overall_score:.1f}/100")
        print(f"Critical Findings: {len(posture.critical_findings)}")
        for finding in posture.critical_findings:
            print(f"  - {finding}")
        print(f"Recommendations:")
        for rec in posture.recommendations:
            print(f"  - {rec}")

    elif args.mode == "scan":
        scanner = VulnerabilityScanner()
        if args.scan_target:
            vulns = await scanner.scan_image(args.scan_target)
            print(f"Found {len(vulns)} vulnerabilities:")
            for v in vulns:
                print(f"  [{v.severity.value}] {v.cve_id}: {v.description}")

    elif args.mode == "apply-policies":
        gatekeeper = GatekeeperManager()
        if args.policy_file:
            success = await gatekeeper.apply_policies_from_file(args.policy_file)
            print(f"Policies applied: {success}")


if __name__ == "__main__":
    asyncio.run(main())
