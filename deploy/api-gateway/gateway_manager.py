# =============================================================================
# SludgeAI API Gateway Manager
# Kong Gateway Programmatic Management
# =============================================================================

"""
API Gateway Manager for SludgeAI Platform

Features:
- Dynamic route management
- Consumer and credential management
- Rate limit configuration
- Plugin management
- Health monitoring
- Traffic analytics
- API versioning

Integrations:
- Kong Admin API
- Prometheus metrics
- Rate limiting with Redis
"""

import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
from prometheus_client import Counter, Gauge, Histogram

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# =============================================================================
# Metrics
# =============================================================================

API_REQUESTS = Counter(
    'api_gateway_requests_total',
    'Total API requests through gateway',
    ['service', 'route', 'method', 'status']
)

API_LATENCY = Histogram(
    'api_gateway_latency_seconds',
    'API gateway latency',
    ['service', 'route'],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
)

RATE_LIMIT_HITS = Counter(
    'api_gateway_rate_limit_hits_total',
    'Rate limit hits',
    ['consumer', 'service']
)

UPSTREAM_HEALTH = Gauge(
    'api_gateway_upstream_health',
    'Upstream service health (1=healthy, 0=unhealthy)',
    ['upstream', 'target']
)


# =============================================================================
# Enums & Data Classes
# =============================================================================

class ConsumerTier(Enum):
    """Consumer tier levels."""
    PREMIUM = "premium"
    STANDARD = "standard"
    BASIC = "basic"
    EDGE = "edge"
    INTERNAL = "internal"


class PluginType(Enum):
    """Kong plugin types."""
    RATE_LIMITING = "rate-limiting"
    KEY_AUTH = "key-auth"
    JWT = "jwt"
    ACL = "acl"
    CORS = "cors"
    REQUEST_TRANSFORMER = "request-transformer"
    RESPONSE_TRANSFORMER = "response-transformer"
    IP_RESTRICTION = "ip-restriction"
    PROMETHEUS = "prometheus"
    ZIPKIN = "zipkin"
    HTTP_LOG = "http-log"


@dataclass
class RateLimitConfig:
    """Rate limit configuration."""
    requests_per_second: Optional[int] = None
    requests_per_minute: Optional[int] = None
    requests_per_hour: Optional[int] = None
    requests_per_day: Optional[int] = None
    policy: str = "redis"
    fault_tolerant: bool = True
    hide_client_headers: bool = False


@dataclass
class ServiceConfig:
    """API service configuration."""
    name: str
    url: str
    protocol: str = "http"
    connect_timeout: int = 10000
    write_timeout: int = 60000
    read_timeout: int = 60000
    retries: int = 3
    tags: List[str] = field(default_factory=list)


@dataclass
class RouteConfig:
    """API route configuration."""
    name: str
    paths: List[str]
    methods: List[str]
    service_name: str
    protocols: List[str] = field(default_factory=lambda: ["https"])
    strip_path: bool = False
    preserve_host: bool = True
    tags: List[str] = field(default_factory=list)


@dataclass
class ConsumerConfig:
    """API consumer configuration."""
    username: str
    custom_id: str
    tier: ConsumerTier
    tags: List[str] = field(default_factory=list)
    rate_limits: Optional[RateLimitConfig] = None


@dataclass
class UpstreamTarget:
    """Upstream target configuration."""
    target: str
    weight: int = 100
    tags: List[str] = field(default_factory=list)


@dataclass
class UpstreamConfig:
    """Upstream configuration."""
    name: str
    algorithm: str = "round-robin"
    slots: int = 10000
    targets: List[UpstreamTarget] = field(default_factory=list)
    healthcheck_path: str = "/health"
    healthcheck_interval: int = 5


# =============================================================================
# Tier Rate Limits
# =============================================================================

TIER_RATE_LIMITS: Dict[ConsumerTier, RateLimitConfig] = {
    ConsumerTier.PREMIUM: RateLimitConfig(
        requests_per_minute=500,
        requests_per_hour=30000,
        requests_per_day=500000
    ),
    ConsumerTier.STANDARD: RateLimitConfig(
        requests_per_minute=200,
        requests_per_hour=10000,
        requests_per_day=100000
    ),
    ConsumerTier.BASIC: RateLimitConfig(
        requests_per_minute=60,
        requests_per_hour=3000,
        requests_per_day=30000
    ),
    ConsumerTier.EDGE: RateLimitConfig(
        requests_per_minute=5000,
        requests_per_hour=500000,
        requests_per_day=5000000
    ),
    ConsumerTier.INTERNAL: RateLimitConfig(
        requests_per_minute=10000,
        requests_per_hour=1000000
    )
}


# =============================================================================
# Kong Admin Client
# =============================================================================

class KongAdminClient:
    """Client for Kong Admin API."""

    def __init__(
        self,
        admin_url: str = "http://kong-admin:8001",
        api_key: Optional[str] = None
    ):
        """Initialize Kong admin client."""
        self.admin_url = admin_url.rstrip("/")
        self.api_key = api_key
        self.session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        """Async context manager entry."""
        headers = {}
        if self.api_key:
            headers["Kong-Admin-Token"] = self.api_key

        self.session = aiohttp.ClientSession(headers=headers)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.session:
            await self.session.close()

    async def _request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Make request to Kong Admin API."""
        url = f"{self.admin_url}{endpoint}"

        async with self.session.request(method, url, json=data) as response:
            if response.status >= 400:
                error_text = await response.text()
                logger.error(f"Kong API error: {response.status} - {error_text}")
                raise Exception(f"Kong API error: {response.status}")

            if response.status == 204:
                return {}

            return await response.json()

    async def get(self, endpoint: str) -> Dict[str, Any]:
        """GET request."""
        return await self._request("GET", endpoint)

    async def post(self, endpoint: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """POST request."""
        return await self._request("POST", endpoint, data)

    async def put(self, endpoint: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """PUT request."""
        return await self._request("PUT", endpoint, data)

    async def patch(self, endpoint: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """PATCH request."""
        return await self._request("PATCH", endpoint, data)

    async def delete(self, endpoint: str) -> Dict[str, Any]:
        """DELETE request."""
        return await self._request("DELETE", endpoint)


# =============================================================================
# Gateway Manager
# =============================================================================

class GatewayManager:
    """
    Manages Kong API Gateway.

    Capabilities:
    - Service and route management
    - Consumer lifecycle
    - Plugin configuration
    - Rate limiting
    - Health monitoring
    """

    def __init__(
        self,
        admin_url: str = "http://kong-admin:8001",
        api_key: Optional[str] = None
    ):
        """Initialize gateway manager."""
        self.admin_url = admin_url
        self.api_key = api_key

    async def _get_client(self) -> KongAdminClient:
        """Get Kong admin client."""
        return KongAdminClient(self.admin_url, self.api_key)

    # -------------------------------------------------------------------------
    # Service Management
    # -------------------------------------------------------------------------

    async def create_service(self, config: ServiceConfig) -> Dict[str, Any]:
        """Create a new service."""
        async with await self._get_client() as client:
            data = {
                "name": config.name,
                "url": config.url,
                "protocol": config.protocol,
                "connect_timeout": config.connect_timeout,
                "write_timeout": config.write_timeout,
                "read_timeout": config.read_timeout,
                "retries": config.retries,
                "tags": config.tags
            }

            try:
                result = await client.post("/services", data)
                logger.info(f"Created service: {config.name}")
                return result
            except Exception as e:
                if "unique" in str(e).lower():
                    return await self.update_service(config.name, config)
                raise

    async def update_service(
        self,
        name: str,
        config: ServiceConfig
    ) -> Dict[str, Any]:
        """Update existing service."""
        async with await self._get_client() as client:
            data = {
                "url": config.url,
                "connect_timeout": config.connect_timeout,
                "write_timeout": config.write_timeout,
                "read_timeout": config.read_timeout,
                "retries": config.retries,
                "tags": config.tags
            }

            result = await client.patch(f"/services/{name}", data)
            logger.info(f"Updated service: {name}")
            return result

    async def delete_service(self, name: str) -> bool:
        """Delete a service."""
        async with await self._get_client() as client:
            await client.delete(f"/services/{name}")
            logger.info(f"Deleted service: {name}")
            return True

    async def list_services(self) -> List[Dict[str, Any]]:
        """List all services."""
        async with await self._get_client() as client:
            result = await client.get("/services")
            return result.get("data", [])

    # -------------------------------------------------------------------------
    # Route Management
    # -------------------------------------------------------------------------

    async def create_route(self, config: RouteConfig) -> Dict[str, Any]:
        """Create a new route."""
        async with await self._get_client() as client:
            data = {
                "name": config.name,
                "paths": config.paths,
                "methods": config.methods,
                "protocols": config.protocols,
                "strip_path": config.strip_path,
                "preserve_host": config.preserve_host,
                "tags": config.tags
            }

            result = await client.post(
                f"/services/{config.service_name}/routes",
                data
            )
            logger.info(f"Created route: {config.name}")
            return result

    async def update_route(
        self,
        name: str,
        config: RouteConfig
    ) -> Dict[str, Any]:
        """Update existing route."""
        async with await self._get_client() as client:
            data = {
                "paths": config.paths,
                "methods": config.methods,
                "protocols": config.protocols,
                "strip_path": config.strip_path,
                "preserve_host": config.preserve_host,
                "tags": config.tags
            }

            result = await client.patch(f"/routes/{name}", data)
            logger.info(f"Updated route: {name}")
            return result

    async def delete_route(self, name: str) -> bool:
        """Delete a route."""
        async with await self._get_client() as client:
            await client.delete(f"/routes/{name}")
            logger.info(f"Deleted route: {name}")
            return True

    # -------------------------------------------------------------------------
    # Consumer Management
    # -------------------------------------------------------------------------

    async def create_consumer(
        self,
        config: ConsumerConfig
    ) -> Dict[str, Any]:
        """Create a new consumer with credentials and rate limits."""
        async with await self._get_client() as client:
            # Create consumer
            consumer_data = {
                "username": config.username,
                "custom_id": config.custom_id,
                "tags": config.tags + [config.tier.value]
            }

            try:
                consumer = await client.post("/consumers", consumer_data)
            except Exception as e:
                if "unique" in str(e).lower():
                    consumer = await client.get(f"/consumers/{config.username}")
                else:
                    raise

            # Generate API key
            api_key = await self._generate_api_key(config.username)
            await client.post(
                f"/consumers/{config.username}/key-auth",
                {"key": api_key}
            )

            # Apply rate limits
            rate_config = config.rate_limits or TIER_RATE_LIMITS[config.tier]
            await self._apply_consumer_rate_limit(config.username, rate_config)

            # Apply ACL groups
            await client.post(
                f"/consumers/{config.username}/acls",
                {"group": config.tier.value}
            )

            logger.info(f"Created consumer: {config.username}")
            return {**consumer, "api_key": api_key}

    async def _generate_api_key(self, username: str) -> str:
        """Generate unique API key."""
        import secrets
        prefix = username[:8]
        random_part = secrets.token_urlsafe(32)
        return f"{prefix}-{random_part}"

    async def _apply_consumer_rate_limit(
        self,
        username: str,
        config: RateLimitConfig
    ) -> Dict[str, Any]:
        """Apply rate limit to consumer."""
        async with await self._get_client() as client:
            plugin_data = {
                "name": "rate-limiting",
                "consumer": {"username": username},
                "config": {
                    "policy": config.policy,
                    "fault_tolerant": config.fault_tolerant,
                    "hide_client_headers": config.hide_client_headers,
                    "redis_host": "redis",
                    "redis_port": 6379
                }
            }

            if config.requests_per_second:
                plugin_data["config"]["second"] = config.requests_per_second
            if config.requests_per_minute:
                plugin_data["config"]["minute"] = config.requests_per_minute
            if config.requests_per_hour:
                plugin_data["config"]["hour"] = config.requests_per_hour
            if config.requests_per_day:
                plugin_data["config"]["day"] = config.requests_per_day

            return await client.post("/plugins", plugin_data)

    async def rotate_api_key(self, username: str) -> str:
        """Rotate API key for consumer."""
        async with await self._get_client() as client:
            # Get existing keys
            keys = await client.get(f"/consumers/{username}/key-auth")

            # Generate new key
            new_key = await self._generate_api_key(username)
            await client.post(
                f"/consumers/{username}/key-auth",
                {"key": new_key}
            )

            # Delete old keys after grace period (handled by caller)
            old_keys = [k["id"] for k in keys.get("data", [])]

            logger.info(f"Rotated API key for consumer: {username}")
            return new_key

    async def delete_consumer(self, username: str) -> bool:
        """Delete a consumer."""
        async with await self._get_client() as client:
            await client.delete(f"/consumers/{username}")
            logger.info(f"Deleted consumer: {username}")
            return True

    async def list_consumers(
        self,
        tier: Optional[ConsumerTier] = None
    ) -> List[Dict[str, Any]]:
        """List all consumers."""
        async with await self._get_client() as client:
            result = await client.get("/consumers")
            consumers = result.get("data", [])

            if tier:
                consumers = [
                    c for c in consumers
                    if tier.value in c.get("tags", [])
                ]

            return consumers

    # -------------------------------------------------------------------------
    # Plugin Management
    # -------------------------------------------------------------------------

    async def enable_plugin(
        self,
        plugin_type: PluginType,
        config: Dict[str, Any],
        service: Optional[str] = None,
        route: Optional[str] = None,
        consumer: Optional[str] = None
    ) -> Dict[str, Any]:
        """Enable a plugin globally or for specific entity."""
        async with await self._get_client() as client:
            data = {
                "name": plugin_type.value,
                "config": config,
                "enabled": True
            }

            if service:
                data["service"] = {"name": service}
            if route:
                data["route"] = {"name": route}
            if consumer:
                data["consumer"] = {"username": consumer}

            result = await client.post("/plugins", data)
            logger.info(f"Enabled plugin: {plugin_type.value}")
            return result

    async def disable_plugin(self, plugin_id: str) -> bool:
        """Disable a plugin."""
        async with await self._get_client() as client:
            await client.patch(f"/plugins/{plugin_id}", {"enabled": False})
            logger.info(f"Disabled plugin: {plugin_id}")
            return True

    async def list_plugins(
        self,
        service: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List all plugins."""
        async with await self._get_client() as client:
            if service:
                result = await client.get(f"/services/{service}/plugins")
            else:
                result = await client.get("/plugins")

            return result.get("data", [])

    # -------------------------------------------------------------------------
    # Upstream Management
    # -------------------------------------------------------------------------

    async def create_upstream(
        self,
        config: UpstreamConfig
    ) -> Dict[str, Any]:
        """Create upstream with targets."""
        async with await self._get_client() as client:
            # Create upstream
            upstream_data = {
                "name": config.name,
                "algorithm": config.algorithm,
                "slots": config.slots,
                "healthchecks": {
                    "active": {
                        "healthy": {
                            "interval": config.healthcheck_interval,
                            "successes": 2
                        },
                        "unhealthy": {
                            "http_failures": 3,
                            "interval": config.healthcheck_interval,
                            "timeouts": 3
                        },
                        "http_path": config.healthcheck_path,
                        "timeout": 3
                    }
                }
            }

            upstream = await client.post("/upstreams", upstream_data)

            # Add targets
            for target in config.targets:
                await client.post(
                    f"/upstreams/{config.name}/targets",
                    {
                        "target": target.target,
                        "weight": target.weight,
                        "tags": target.tags
                    }
                )

            logger.info(f"Created upstream: {config.name}")
            return upstream

    async def add_upstream_target(
        self,
        upstream: str,
        target: UpstreamTarget
    ) -> Dict[str, Any]:
        """Add target to upstream."""
        async with await self._get_client() as client:
            result = await client.post(
                f"/upstreams/{upstream}/targets",
                {
                    "target": target.target,
                    "weight": target.weight,
                    "tags": target.tags
                }
            )
            logger.info(f"Added target {target.target} to upstream {upstream}")
            return result

    async def remove_upstream_target(
        self,
        upstream: str,
        target: str
    ) -> bool:
        """Remove target from upstream."""
        async with await self._get_client() as client:
            # Get target ID
            targets = await client.get(f"/upstreams/{upstream}/targets")
            target_id = None
            for t in targets.get("data", []):
                if t["target"] == target:
                    target_id = t["id"]
                    break

            if target_id:
                await client.delete(f"/upstreams/{upstream}/targets/{target_id}")
                logger.info(f"Removed target {target} from upstream {upstream}")
                return True

            return False

    async def get_upstream_health(
        self,
        upstream: str
    ) -> Dict[str, Any]:
        """Get upstream health status."""
        async with await self._get_client() as client:
            result = await client.get(f"/upstreams/{upstream}/health")

            # Update metrics
            for target_data in result.get("data", []):
                health = 1 if target_data.get("health") == "HEALTHY" else 0
                UPSTREAM_HEALTH.labels(
                    upstream=upstream,
                    target=target_data.get("target", "")
                ).set(health)

            return result

    # -------------------------------------------------------------------------
    # Traffic Analytics
    # -------------------------------------------------------------------------

    async def get_traffic_stats(
        self,
        service: Optional[str] = None,
        consumer: Optional[str] = None,
        time_range: timedelta = timedelta(hours=1)
    ) -> Dict[str, Any]:
        """Get traffic statistics from Prometheus."""
        import aiohttp

        prometheus_url = "http://prometheus:9090"

        queries = {
            "total_requests": f'sum(rate(kong_http_requests_total[{int(time_range.total_seconds())}s]))',
            "avg_latency": f'avg(rate(kong_latency_sum[{int(time_range.total_seconds())}s]) / rate(kong_latency_count[{int(time_range.total_seconds())}s]))',
            "error_rate": f'sum(rate(kong_http_requests_total{{status=~"5.."}}[{int(time_range.total_seconds())}s])) / sum(rate(kong_http_requests_total[{int(time_range.total_seconds())}s]))',
            "rate_limit_hits": f'sum(rate(kong_rate_limiting_total[{int(time_range.total_seconds())}s]))'
        }

        if service:
            queries = {
                k: v.replace("kong_", f'kong_{{service="{service}"}}_') if "service" not in v else v
                for k, v in queries.items()
            }

        results = {}
        async with aiohttp.ClientSession() as session:
            for name, query in queries.items():
                async with session.get(
                    f"{prometheus_url}/api/v1/query",
                    params={"query": query}
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data.get("data", {}).get("result"):
                            results[name] = float(
                                data["data"]["result"][0]["value"][1]
                            )

        return results

    # -------------------------------------------------------------------------
    # API Versioning
    # -------------------------------------------------------------------------

    async def create_versioned_route(
        self,
        service: str,
        version: str,
        paths: List[str],
        methods: List[str] = None
    ) -> Dict[str, Any]:
        """Create versioned API route."""
        versioned_paths = [f"/api/{version}{path}" for path in paths]

        config = RouteConfig(
            name=f"{service}-{version}",
            paths=versioned_paths,
            methods=methods or ["GET", "POST", "PUT", "DELETE"],
            service_name=service,
            tags=["versioned", version]
        )

        return await self.create_route(config)

    async def deprecate_version(
        self,
        service: str,
        version: str,
        sunset_date: datetime
    ) -> Dict[str, Any]:
        """Mark API version as deprecated."""
        route_name = f"{service}-{version}"

        # Add deprecation headers via response-transformer plugin
        plugin_config = {
            "add": {
                "headers": [
                    f"Sunset:{sunset_date.isoformat()}",
                    f"Deprecation:true",
                    f"Link:<https://api.sludge.kaist.ac.kr/docs/{service}/migration>; rel=\"successor-version\""
                ]
            }
        }

        return await self.enable_plugin(
            PluginType.RESPONSE_TRANSFORMER,
            plugin_config,
            route=route_name
        )


# =============================================================================
# Gateway Health Monitor
# =============================================================================

class GatewayHealthMonitor:
    """Monitors API Gateway health."""

    def __init__(self, manager: GatewayManager):
        """Initialize health monitor."""
        self.manager = manager
        self._running = False

    async def start(self, interval: int = 30):
        """Start health monitoring."""
        self._running = True
        logger.info("Starting gateway health monitor...")

        while self._running:
            await self._check_health()
            await asyncio.sleep(interval)

    def stop(self):
        """Stop health monitoring."""
        self._running = False

    async def _check_health(self):
        """Check gateway health."""
        try:
            # Check all upstreams
            async with await self.manager._get_client() as client:
                upstreams = await client.get("/upstreams")

                for upstream in upstreams.get("data", []):
                    await self.manager.get_upstream_health(upstream["name"])

            # Check services
            services = await self.manager.list_services()
            for service in services:
                # Simple connectivity check
                try:
                    async with aiohttp.ClientSession() as session:
                        async with session.get(
                            f"{service['url']}/health",
                            timeout=aiohttp.ClientTimeout(total=5)
                        ) as response:
                            health = 1 if response.status == 200 else 0
                            UPSTREAM_HEALTH.labels(
                                upstream=service["name"],
                                target=service["url"]
                            ).set(health)
                except Exception:
                    UPSTREAM_HEALTH.labels(
                        upstream=service["name"],
                        target=service["url"]
                    ).set(0)

        except Exception as e:
            logger.error(f"Health check failed: {e}")


# =============================================================================
# Main Entry Point
# =============================================================================

async def main():
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="API Gateway Manager")
    parser.add_argument("command", choices=[
        "list-services", "list-consumers", "list-plugins",
        "create-consumer", "rotate-key", "stats"
    ])
    parser.add_argument("--username", help="Consumer username")
    parser.add_argument("--tier", choices=["premium", "standard", "basic", "edge"])
    parser.add_argument("--service", help="Service name")
    parser.add_argument("--kong-url", default="http://localhost:8001")

    args = parser.parse_args()
    manager = GatewayManager(admin_url=args.kong_url)

    if args.command == "list-services":
        services = await manager.list_services()
        for s in services:
            print(f"{s['name']}: {s['url']}")

    elif args.command == "list-consumers":
        tier = ConsumerTier(args.tier) if args.tier else None
        consumers = await manager.list_consumers(tier)
        for c in consumers:
            print(f"{c['username']} ({c.get('custom_id', 'N/A')})")

    elif args.command == "list-plugins":
        plugins = await manager.list_plugins(args.service)
        for p in plugins:
            print(f"{p['name']}: enabled={p['enabled']}")

    elif args.command == "create-consumer":
        config = ConsumerConfig(
            username=args.username,
            custom_id=f"tenant-{args.username}",
            tier=ConsumerTier(args.tier or "basic")
        )
        result = await manager.create_consumer(config)
        print(f"Created consumer: {result['username']}")
        print(f"API Key: {result['api_key']}")

    elif args.command == "rotate-key":
        new_key = await manager.rotate_api_key(args.username)
        print(f"New API Key: {new_key}")

    elif args.command == "stats":
        stats = await manager.get_traffic_stats(args.service)
        for k, v in stats.items():
            print(f"{k}: {v:.4f}")


if __name__ == "__main__":
    asyncio.run(main())
