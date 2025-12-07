"""
API 보안 모듈

KAIST AI 슬러지 건조 최적화 시스템의 API 보안 기능을 제공합니다.

Features:
- OAuth2 + JWT 인증
- Role-based Access Control (RBAC)
- Rate Limiting
- API Key 인증
- 감사 로깅
"""

from api.security.auth import (
    create_access_token,
    create_refresh_token,
    verify_token,
    get_current_user,
    get_current_active_user,
    oauth2_scheme,
)
from api.security.rbac import (
    Permission,
    Role,
    require_permissions,
    require_role,
)
from api.security.rate_limit import (
    RateLimiter,
    rate_limit,
)
from api.security.api_key import (
    verify_api_key,
    create_api_key,
)

__all__ = [
    # Auth
    "create_access_token",
    "create_refresh_token",
    "verify_token",
    "get_current_user",
    "get_current_active_user",
    "oauth2_scheme",
    # RBAC
    "Permission",
    "Role",
    "require_permissions",
    "require_role",
    # Rate Limiting
    "RateLimiter",
    "rate_limit",
    # API Key
    "verify_api_key",
    "create_api_key",
]
