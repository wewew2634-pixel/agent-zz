"""
JWT 기반 인증 모듈

OAuth2 + JWT를 사용한 인증/인가 시스템
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr

# ============================================================
# 설정
# ============================================================

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-super-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 7

# 비밀번호 해싱
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2 스키마
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


# ============================================================
# 모델
# ============================================================

class Token(BaseModel):
    """토큰 응답 모델"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenData(BaseModel):
    """토큰 페이로드"""
    sub: str  # 사용자 ID
    email: Optional[str] = None
    role: Optional[str] = None
    exp: Optional[datetime] = None
    iat: Optional[datetime] = None
    jti: Optional[str] = None  # JWT ID (토큰 고유 식별자)


class User(BaseModel):
    """사용자 모델"""
    id: str
    email: EmailStr
    name: str
    role: str  # admin, operator, viewer
    department: Optional[str] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
    last_login: Optional[datetime] = None


class UserInDB(User):
    """DB 저장용 사용자 모델"""
    hashed_password: str


# ============================================================
# 비밀번호 유틸리티
# ============================================================

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """비밀번호 검증"""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """비밀번호 해싱"""
    return pwd_context.hash(password)


# ============================================================
# 토큰 생성
# ============================================================

def create_access_token(
    data: dict,
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Access Token 생성

    Args:
        data: 토큰에 포함할 데이터 (sub 필수)
        expires_delta: 만료 시간

    Returns:
        JWT 토큰 문자열
    """
    to_encode = data.copy()
    now = datetime.now(timezone.utc)

    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({
        "exp": expire,
        "iat": now,
        "type": "access",
    })

    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def create_refresh_token(
    data: dict,
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Refresh Token 생성

    Args:
        data: 토큰에 포함할 데이터 (sub 필수)
        expires_delta: 만료 시간

    Returns:
        JWT 토큰 문자열
    """
    import uuid
    to_encode = data.copy()
    now = datetime.now(timezone.utc)

    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)

    to_encode.update({
        "exp": expire,
        "iat": now,
        "type": "refresh",
        "jti": str(uuid.uuid4()),  # 고유 ID (블랙리스트용)
    })

    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


# ============================================================
# 토큰 검증
# ============================================================

def verify_token(token: str, token_type: str = "access") -> TokenData:
    """
    토큰 검증

    Args:
        token: JWT 토큰
        token_type: 토큰 타입 (access/refresh)

    Returns:
        TokenData

    Raises:
        HTTPException: 토큰 검증 실패 시
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

        # 토큰 타입 확인
        if payload.get("type") != token_type:
            raise credentials_exception

        sub: str = payload.get("sub")
        if sub is None:
            raise credentials_exception

        token_data = TokenData(
            sub=sub,
            email=payload.get("email"),
            role=payload.get("role"),
            exp=datetime.fromtimestamp(payload.get("exp"), tz=timezone.utc),
            iat=datetime.fromtimestamp(payload.get("iat"), tz=timezone.utc),
            jti=payload.get("jti"),
        )

        return token_data

    except JWTError:
        raise credentials_exception


# ============================================================
# 의존성 함수
# ============================================================

# 임시 사용자 DB (실제로는 데이터베이스 사용)
FAKE_USERS_DB: dict[str, UserInDB] = {
    "admin@kaist.ac.kr": UserInDB(
        id="1",
        email="admin@kaist.ac.kr",
        name="관리자",
        role="admin",
        department="AI Lab",
        hashed_password=get_password_hash("admin123"),
        is_active=True,
    ),
    "operator@kaist.ac.kr": UserInDB(
        id="2",
        email="operator@kaist.ac.kr",
        name="운영자",
        role="operator",
        department="Operations",
        hashed_password=get_password_hash("operator123"),
        is_active=True,
    ),
}


async def get_user(email: str) -> Optional[UserInDB]:
    """사용자 조회"""
    return FAKE_USERS_DB.get(email)


async def authenticate_user(email: str, password: str) -> Optional[UserInDB]:
    """사용자 인증"""
    user = await get_user(email)
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


async def get_current_user(token: str = Depends(oauth2_scheme)) -> User:
    """
    현재 사용자 조회 (의존성)

    Args:
        token: Bearer 토큰

    Returns:
        현재 사용자

    Raises:
        HTTPException: 인증 실패 시
    """
    token_data = verify_token(token)
    user = await get_user(token_data.email or token_data.sub)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return User(
        id=user.id,
        email=user.email,
        name=user.name,
        role=user.role,
        department=user.department,
        is_active=user.is_active,
    )


async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    활성 사용자 확인 (의존성)

    Args:
        current_user: 현재 사용자

    Returns:
        활성 사용자

    Raises:
        HTTPException: 비활성 사용자인 경우
    """
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user",
        )
    return current_user


# ============================================================
# 토큰 블랙리스트 (로그아웃 처리용)
# ============================================================

# 실제로는 Redis 사용 권장
_token_blacklist: set[str] = set()


def blacklist_token(jti: str) -> None:
    """토큰 블랙리스트 추가"""
    _token_blacklist.add(jti)


def is_token_blacklisted(jti: str) -> bool:
    """토큰 블랙리스트 확인"""
    return jti in _token_blacklist
