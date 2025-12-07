"""
Rate Limiting 모듈

Sliding Window 알고리즘 기반 API 요청 제한
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from dataclasses import dataclass, field
from functools import wraps
from typing import Callable, Dict, Optional

from fastapi import Depends, HTTPException, Request, status


# ============================================================
# 설정
# ============================================================

@dataclass
class RateLimitConfig:
    """Rate Limit 설정"""
    requests_per_minute: int = 60
    requests_per_hour: int = 1000
    burst_limit: int = 10  # 순간 최대 요청
    window_size: int = 60  # 윈도우 크기 (초)


# 엔드포인트별 기본 설정
DEFAULT_LIMITS: Dict[str, RateLimitConfig] = {
    "default": RateLimitConfig(requests_per_minute=60, requests_per_hour=1000),
    "predictions": RateLimitConfig(requests_per_minute=120, requests_per_hour=2000),
    "control": RateLimitConfig(requests_per_minute=30, requests_per_hour=500),
    "simulation": RateLimitConfig(requests_per_minute=10, requests_per_hour=100),
}


# ============================================================
# Sliding Window Rate Limiter
# ============================================================

@dataclass
class WindowEntry:
    """윈도우 엔트리"""
    timestamp: float
    count: int = 1


@dataclass
class RateLimitState:
    """Rate Limit 상태"""
    requests: list[float] = field(default_factory=list)
    last_cleanup: float = 0.0


class RateLimiter:
    """
    Sliding Window Rate Limiter

    메모리 기반 구현 (프로덕션에서는 Redis 사용 권장)
    """

    def __init__(self, config: Optional[RateLimitConfig] = None):
        self.config = config or RateLimitConfig()
        self._state: Dict[str, RateLimitState] = defaultdict(RateLimitState)
        self._lock = asyncio.Lock()

    def _cleanup_old_requests(self, key: str, current_time: float) -> None:
        """오래된 요청 기록 정리"""
        state = self._state[key]
        window_start = current_time - self.config.window_size

        # 윈도우 밖의 요청 제거
        state.requests = [ts for ts in state.requests if ts > window_start]
        state.last_cleanup = current_time

    async def is_allowed(
        self,
        key: str,
        limit: Optional[int] = None
    ) -> tuple[bool, dict]:
        """
        요청 허용 여부 확인

        Args:
            key: 식별자 (IP, 사용자 ID 등)
            limit: 커스텀 제한 (None이면 기본값 사용)

        Returns:
            (허용 여부, 메타데이터)
        """
        async with self._lock:
            current_time = time.time()
            limit = limit or self.config.requests_per_minute

            # 주기적 정리 (10초마다)
            state = self._state[key]
            if current_time - state.last_cleanup > 10:
                self._cleanup_old_requests(key, current_time)

            # 현재 윈도우 내 요청 수 계산
            window_start = current_time - self.config.window_size
            current_requests = len([
                ts for ts in state.requests if ts > window_start
            ])

            # 제한 초과 확인
            if current_requests >= limit:
                retry_after = int(self.config.window_size - (current_time - min(state.requests, default=current_time)))
                return False, {
                    "remaining": 0,
                    "limit": limit,
                    "retry_after": max(1, retry_after),
                    "reset_at": current_time + retry_after,
                }

            # 요청 기록
            state.requests.append(current_time)

            return True, {
                "remaining": limit - current_requests - 1,
                "limit": limit,
                "retry_after": 0,
                "reset_at": current_time + self.config.window_size,
            }

    async def get_remaining(self, key: str) -> int:
        """남은 요청 수 조회"""
        async with self._lock:
            current_time = time.time()
            window_start = current_time - self.config.window_size
            state = self._state[key]

            current_requests = len([
                ts for ts in state.requests if ts > window_start
            ])

            return max(0, self.config.requests_per_minute - current_requests)

    def reset(self, key: str) -> None:
        """특정 키의 제한 초기화"""
        if key in self._state:
            del self._state[key]


# 전역 Rate Limiter 인스턴스
_rate_limiters: Dict[str, RateLimiter] = {}


def get_rate_limiter(endpoint: str = "default") -> RateLimiter:
    """엔드포인트별 Rate Limiter 조회"""
    if endpoint not in _rate_limiters:
        config = DEFAULT_LIMITS.get(endpoint, DEFAULT_LIMITS["default"])
        _rate_limiters[endpoint] = RateLimiter(config)
    return _rate_limiters[endpoint]


# ============================================================
# FastAPI 의존성
# ============================================================

def get_client_ip(request: Request) -> str:
    """클라이언트 IP 추출"""
    # X-Forwarded-For 헤더 확인 (프록시/로드밸런서 뒤에 있는 경우)
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()

    # X-Real-IP 헤더 확인
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip

    # 직접 연결 IP
    return request.client.host if request.client else "unknown"


async def rate_limit_dependency(
    request: Request,
    endpoint: str = "default",
    limit: Optional[int] = None,
) -> dict:
    """
    Rate Limit 의존성

    Args:
        request: FastAPI Request
        endpoint: 엔드포인트 이름
        limit: 커스텀 제한

    Returns:
        Rate Limit 메타데이터

    Raises:
        HTTPException: 제한 초과 시 429 반환
    """
    client_ip = get_client_ip(request)
    limiter = get_rate_limiter(endpoint)

    allowed, metadata = await limiter.is_allowed(client_ip, limit)

    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error": "Rate limit exceeded",
                "retry_after": metadata["retry_after"],
                "message": f"Too many requests. Please try again in {metadata['retry_after']} seconds.",
            },
            headers={
                "Retry-After": str(metadata["retry_after"]),
                "X-RateLimit-Limit": str(metadata["limit"]),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(int(metadata["reset_at"])),
            },
        )

    return metadata


def rate_limit(
    endpoint: str = "default",
    requests_per_minute: Optional[int] = None,
):
    """
    Rate Limit 데코레이터

    Example:
        @router.get("/predictions")
        @rate_limit(endpoint="predictions", requests_per_minute=120)
        async def get_predictions():
            ...
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, request: Request = None, **kwargs):
            if request is None:
                # kwargs에서 request 찾기
                for arg in args:
                    if isinstance(arg, Request):
                        request = arg
                        break

            if request:
                await rate_limit_dependency(
                    request,
                    endpoint=endpoint,
                    limit=requests_per_minute,
                )

            return await func(*args, **kwargs)
        return wrapper
    return decorator


# ============================================================
# 미들웨어
# ============================================================

class RateLimitMiddleware:
    """
    전역 Rate Limit 미들웨어

    모든 요청에 대해 기본 Rate Limit 적용
    """

    def __init__(self, app, config: Optional[RateLimitConfig] = None):
        self.app = app
        self.limiter = RateLimiter(config or RateLimitConfig())

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Request 객체 생성
        request = Request(scope, receive)
        client_ip = get_client_ip(request)

        # Rate Limit 확인
        allowed, metadata = await self.limiter.is_allowed(client_ip)

        if not allowed:
            # 429 응답
            response_body = b'{"error": "Rate limit exceeded"}'
            headers = [
                (b"content-type", b"application/json"),
                (b"retry-after", str(metadata["retry_after"]).encode()),
                (b"x-ratelimit-limit", str(metadata["limit"]).encode()),
                (b"x-ratelimit-remaining", b"0"),
            ]

            await send({
                "type": "http.response.start",
                "status": 429,
                "headers": headers,
            })
            await send({
                "type": "http.response.body",
                "body": response_body,
            })
            return

        # Rate Limit 헤더 추가
        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([
                    (b"x-ratelimit-limit", str(metadata["limit"]).encode()),
                    (b"x-ratelimit-remaining", str(metadata["remaining"]).encode()),
                ])
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)
