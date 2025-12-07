"""
API Key 인증 모듈

서비스 간 통신을 위한 API Key 인증
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
from pydantic import BaseModel


# ============================================================
# 설정
# ============================================================

API_KEY_HEADER = "X-API-Key"
API_KEY_LENGTH = 32  # 256 bits

# API Key 헤더 스키마
api_key_header = APIKeyHeader(name=API_KEY_HEADER, auto_error=False)


# ============================================================
# 모델
# ============================================================

class APIKey(BaseModel):
    """API Key 모델"""
    id: str
    name: str
    key_hash: str  # 해시된 키 (원본은 저장하지 않음)
    prefix: str  # 키 앞 8자 (식별용)
    scopes: list[str]  # 허용된 스코프
    created_at: datetime
    expires_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None
    is_active: bool = True
    rate_limit: int = 1000  # 시간당 요청 제한
    created_by: Optional[str] = None  # 생성한 사용자


class APIKeyCreate(BaseModel):
    """API Key 생성 요청"""
    name: str
    scopes: list[str] = ["read"]
    expires_in_days: Optional[int] = None
    rate_limit: int = 1000


class APIKeyResponse(BaseModel):
    """API Key 생성 응답 (원본 키 포함)"""
    id: str
    name: str
    key: str  # 원본 키 (한 번만 표시)
    prefix: str
    scopes: list[str]
    created_at: datetime
    expires_at: Optional[datetime] = None


# ============================================================
# 유틸리티 함수
# ============================================================

def generate_api_key() -> str:
    """API Key 생성"""
    return secrets.token_urlsafe(API_KEY_LENGTH)


def hash_api_key(key: str) -> str:
    """API Key 해싱"""
    return hashlib.sha256(key.encode()).hexdigest()


def get_key_prefix(key: str) -> str:
    """API Key 접두사 추출 (처음 8자)"""
    return key[:8]


# ============================================================
# 임시 저장소 (실제로는 데이터베이스 사용)
# ============================================================

_api_keys_db: dict[str, APIKey] = {}
_key_hash_to_id: dict[str, str] = {}  # 해시 -> ID 매핑


def _init_default_keys():
    """기본 API Key 초기화"""
    default_keys = [
        {
            "id": "key_1",
            "name": "Edge Device",
            "key": "edge_dev_key_12345678901234567890",
            "scopes": ["read:sensors", "write:sensors"],
            "rate_limit": 5000,
        },
        {
            "id": "key_2",
            "name": "Monitoring Service",
            "key": "monitor_key_12345678901234567890",
            "scopes": ["read:sensors", "read:predictions", "read:monitoring"],
            "rate_limit": 2000,
        },
    ]

    for key_data in default_keys:
        key_hash = hash_api_key(key_data["key"])
        api_key = APIKey(
            id=key_data["id"],
            name=key_data["name"],
            key_hash=key_hash,
            prefix=get_key_prefix(key_data["key"]),
            scopes=key_data["scopes"],
            created_at=datetime.now(timezone.utc),
            rate_limit=key_data["rate_limit"],
        )
        _api_keys_db[api_key.id] = api_key
        _key_hash_to_id[key_hash] = api_key.id


_init_default_keys()


# ============================================================
# API Key 관리 함수
# ============================================================

async def create_api_key(
    request: APIKeyCreate,
    created_by: Optional[str] = None
) -> APIKeyResponse:
    """
    API Key 생성

    Args:
        request: 생성 요청
        created_by: 생성한 사용자 ID

    Returns:
        생성된 API Key (원본 포함)
    """
    import uuid
    from datetime import timedelta

    # 원본 키 생성
    raw_key = generate_api_key()
    key_hash = hash_api_key(raw_key)
    key_id = f"key_{uuid.uuid4().hex[:8]}"

    # 만료일 계산
    expires_at = None
    if request.expires_in_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=request.expires_in_days)

    # API Key 저장
    api_key = APIKey(
        id=key_id,
        name=request.name,
        key_hash=key_hash,
        prefix=get_key_prefix(raw_key),
        scopes=request.scopes,
        created_at=datetime.now(timezone.utc),
        expires_at=expires_at,
        rate_limit=request.rate_limit,
        created_by=created_by,
    )

    _api_keys_db[key_id] = api_key
    _key_hash_to_id[key_hash] = key_id

    return APIKeyResponse(
        id=key_id,
        name=request.name,
        key=raw_key,  # 한 번만 표시
        prefix=get_key_prefix(raw_key),
        scopes=request.scopes,
        created_at=api_key.created_at,
        expires_at=expires_at,
    )


async def get_api_key_by_hash(key_hash: str) -> Optional[APIKey]:
    """해시로 API Key 조회"""
    key_id = _key_hash_to_id.get(key_hash)
    if key_id:
        return _api_keys_db.get(key_id)
    return None


async def revoke_api_key(key_id: str) -> bool:
    """API Key 폐기"""
    if key_id in _api_keys_db:
        _api_keys_db[key_id].is_active = False
        return True
    return False


async def list_api_keys() -> list[APIKey]:
    """API Key 목록 조회"""
    return list(_api_keys_db.values())


# ============================================================
# 인증 함수
# ============================================================

async def verify_api_key(
    api_key: Optional[str] = Security(api_key_header)
) -> APIKey:
    """
    API Key 검증 (의존성)

    Args:
        api_key: X-API-Key 헤더 값

    Returns:
        유효한 APIKey

    Raises:
        HTTPException: 인증 실패 시
    """
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key is missing",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    # 키 해시
    key_hash = hash_api_key(api_key)

    # 조회
    stored_key = await get_api_key_by_hash(key_hash)

    if not stored_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    # 활성 상태 확인
    if not stored_key.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key has been revoked",
        )

    # 만료 확인
    if stored_key.expires_at and stored_key.expires_at < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key has expired",
        )

    # 마지막 사용 시간 업데이트
    stored_key.last_used_at = datetime.now(timezone.utc)

    return stored_key


def require_scope(*required_scopes: str):
    """
    특정 스코프 필요 (의존성)

    Example:
        @router.post("/sensors")
        async def write_sensors(
            api_key: APIKey = Depends(require_scope("write:sensors"))
        ):
            ...
    """
    async def scope_dependency(
        api_key: APIKey = Depends(verify_api_key)
    ) -> APIKey:
        for scope in required_scopes:
            if scope not in api_key.scopes:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Required scope: {scope}",
                )
        return api_key

    return scope_dependency


# ============================================================
# 복합 인증 (JWT 또는 API Key)
# ============================================================

async def get_current_identity(
    api_key: Optional[str] = Security(api_key_header),
    token: Optional[str] = None,  # OAuth2 토큰은 별도 처리
) -> dict:
    """
    JWT 또는 API Key 중 하나로 인증

    Returns:
        {"type": "user" | "api_key", "identity": User | APIKey}
    """
    # API Key 우선 확인
    if api_key:
        try:
            key = await verify_api_key(api_key)
            return {"type": "api_key", "identity": key}
        except HTTPException:
            pass

    # JWT 토큰 확인은 별도 의존성에서 처리

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
    )
