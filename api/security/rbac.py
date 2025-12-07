"""
Role-Based Access Control (RBAC) 모듈

역할 기반 접근 제어를 제공합니다.
"""

from __future__ import annotations

from enum import Enum
from functools import wraps
from typing import Callable, List, Set

from fastapi import Depends, HTTPException, status

from api.security.auth import User, get_current_active_user


# ============================================================
# 권한 정의
# ============================================================

class Permission(str, Enum):
    """시스템 권한"""
    # 읽기 권한
    READ_SENSORS = "read:sensors"
    READ_PREDICTIONS = "read:predictions"
    READ_CONTROL = "read:control"
    READ_MONITORING = "read:monitoring"
    READ_AGENTS = "read:agents"
    READ_SIMULATION = "read:simulation"
    READ_REPORTS = "read:reports"

    # 쓰기/실행 권한
    WRITE_CONTROL = "write:control"
    EXECUTE_CONTROL = "execute:control"
    EXECUTE_AGENTS = "execute:agents"
    RUN_SIMULATION = "run:simulation"

    # 관리 권한
    MANAGE_USERS = "manage:users"
    MANAGE_SETTINGS = "manage:settings"
    MANAGE_MODELS = "manage:models"
    VIEW_AUDIT_LOG = "view:audit_log"


# ============================================================
# 역할 정의
# ============================================================

class Role(str, Enum):
    """사용자 역할"""
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


# 역할별 권한 매핑
ROLE_PERMISSIONS: dict[Role, Set[Permission]] = {
    Role.ADMIN: {
        # 모든 권한
        Permission.READ_SENSORS,
        Permission.READ_PREDICTIONS,
        Permission.READ_CONTROL,
        Permission.READ_MONITORING,
        Permission.READ_AGENTS,
        Permission.READ_SIMULATION,
        Permission.READ_REPORTS,
        Permission.WRITE_CONTROL,
        Permission.EXECUTE_CONTROL,
        Permission.EXECUTE_AGENTS,
        Permission.RUN_SIMULATION,
        Permission.MANAGE_USERS,
        Permission.MANAGE_SETTINGS,
        Permission.MANAGE_MODELS,
        Permission.VIEW_AUDIT_LOG,
    },
    Role.OPERATOR: {
        # 읽기 + 제어 실행 권한
        Permission.READ_SENSORS,
        Permission.READ_PREDICTIONS,
        Permission.READ_CONTROL,
        Permission.READ_MONITORING,
        Permission.READ_AGENTS,
        Permission.READ_SIMULATION,
        Permission.READ_REPORTS,
        Permission.WRITE_CONTROL,
        Permission.EXECUTE_CONTROL,
        Permission.EXECUTE_AGENTS,
        Permission.RUN_SIMULATION,
    },
    Role.VIEWER: {
        # 읽기 전용
        Permission.READ_SENSORS,
        Permission.READ_PREDICTIONS,
        Permission.READ_CONTROL,
        Permission.READ_MONITORING,
        Permission.READ_REPORTS,
    },
}


# ============================================================
# 권한 확인 함수
# ============================================================

def get_user_permissions(role: str) -> Set[Permission]:
    """
    사용자 역할의 권한 목록 조회

    Args:
        role: 역할 이름

    Returns:
        권한 집합
    """
    try:
        role_enum = Role(role)
        return ROLE_PERMISSIONS.get(role_enum, set())
    except ValueError:
        return set()


def has_permission(user: User, permission: Permission) -> bool:
    """
    사용자가 특정 권한을 가지고 있는지 확인

    Args:
        user: 사용자
        permission: 확인할 권한

    Returns:
        권한 보유 여부
    """
    user_permissions = get_user_permissions(user.role)
    return permission in user_permissions


def has_any_permission(user: User, permissions: List[Permission]) -> bool:
    """
    사용자가 권한 목록 중 하나라도 가지고 있는지 확인

    Args:
        user: 사용자
        permissions: 확인할 권한 목록

    Returns:
        권한 보유 여부
    """
    user_permissions = get_user_permissions(user.role)
    return bool(user_permissions & set(permissions))


def has_all_permissions(user: User, permissions: List[Permission]) -> bool:
    """
    사용자가 모든 권한을 가지고 있는지 확인

    Args:
        user: 사용자
        permissions: 확인할 권한 목록

    Returns:
        모든 권한 보유 여부
    """
    user_permissions = get_user_permissions(user.role)
    return set(permissions).issubset(user_permissions)


# ============================================================
# 의존성 함수
# ============================================================

def require_permissions(*permissions: Permission) -> Callable:
    """
    특정 권한 필요 (의존성)

    Args:
        permissions: 필요한 권한 목록

    Returns:
        의존성 함수

    Example:
        @router.get("/admin-only")
        async def admin_endpoint(
            user: User = Depends(require_permissions(Permission.MANAGE_USERS))
        ):
            ...
    """
    async def permission_dependency(
        current_user: User = Depends(get_current_active_user)
    ) -> User:
        if not has_all_permissions(current_user, list(permissions)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required permissions: {[p.value for p in permissions]}",
            )
        return current_user

    return permission_dependency


def require_role(*roles: Role) -> Callable:
    """
    특정 역할 필요 (의존성)

    Args:
        roles: 허용된 역할 목록

    Returns:
        의존성 함수

    Example:
        @router.post("/control")
        async def control_endpoint(
            user: User = Depends(require_role(Role.ADMIN, Role.OPERATOR))
        ):
            ...
    """
    async def role_dependency(
        current_user: User = Depends(get_current_active_user)
    ) -> User:
        try:
            user_role = Role(current_user.role)
            if user_role not in roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Required roles: {[r.value for r in roles]}",
                )
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid role",
            )
        return current_user

    return role_dependency


# ============================================================
# 데코레이터
# ============================================================

def check_permission(*permissions: Permission):
    """
    권한 확인 데코레이터

    Example:
        @check_permission(Permission.EXECUTE_CONTROL)
        async def execute_control(request: ControlRequest):
            ...
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # kwargs에서 current_user 찾기
            user = kwargs.get("current_user")
            if user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            if not has_all_permissions(user, list(permissions)):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Required permissions: {[p.value for p in permissions]}",
                )

            return await func(*args, **kwargs)
        return wrapper
    return decorator
