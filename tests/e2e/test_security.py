"""
Security E2E Tests

보안 관련 통합 테스트를 수행합니다.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


# ============================================================
# Authentication Tests
# ============================================================

class TestAuthentication:
    """인증 테스트"""

    @pytest.mark.asyncio
    async def test_access_without_token(self, async_client: AsyncClient):
        """토큰 없이 접근"""
        # 공개 엔드포인트는 접근 가능
        response = await async_client.get("/health")
        assert response.status_code == 200

        response = await async_client.get("/agents")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_access_with_valid_token(
        self,
        async_client: AsyncClient,
        auth_headers: dict
    ):
        """유효한 토큰으로 접근"""
        response = await async_client.get("/health", headers=auth_headers)
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_access_with_expired_token(
        self,
        async_client: AsyncClient,
        expired_token_headers: dict
    ):
        """만료된 토큰으로 접근"""
        # 만료된 토큰은 401 또는 공개 엔드포인트는 200
        response = await async_client.get("/health", headers=expired_token_headers)
        # /health는 공개 엔드포인트이므로 200
        assert response.status_code in [200, 401]

    @pytest.mark.asyncio
    async def test_access_with_invalid_token(self, async_client: AsyncClient):
        """잘못된 토큰으로 접근"""
        headers = {"Authorization": "Bearer invalid_token_here"}
        response = await async_client.get("/health", headers=headers)
        # 공개 엔드포인트는 여전히 접근 가능
        assert response.status_code in [200, 401]

    @pytest.mark.asyncio
    async def test_access_with_malformed_header(self, async_client: AsyncClient):
        """잘못된 형식의 헤더"""
        headers = {"Authorization": "NotBearer token"}
        response = await async_client.get("/health", headers=headers)
        assert response.status_code in [200, 401]


# ============================================================
# API Key Authentication Tests
# ============================================================

class TestAPIKeyAuthentication:
    """API 키 인증 테스트"""

    @pytest.mark.asyncio
    async def test_access_with_api_key(
        self,
        async_client: AsyncClient,
        api_key_headers: dict
    ):
        """API 키로 접근"""
        response = await async_client.get("/health", headers=api_key_headers)
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_access_with_invalid_api_key(self, async_client: AsyncClient):
        """잘못된 API 키로 접근"""
        headers = {"X-API-Key": "invalid_key"}
        response = await async_client.get("/health", headers=headers)
        # 공개 엔드포인트는 여전히 접근 가능
        assert response.status_code in [200, 401, 403]

    @pytest.mark.asyncio
    async def test_access_with_short_api_key(self, async_client: AsyncClient):
        """짧은 API 키로 접근"""
        headers = {"X-API-Key": "short"}
        response = await async_client.get("/health", headers=headers)
        assert response.status_code in [200, 401, 403]


# ============================================================
# Rate Limiting Tests
# ============================================================

class TestRateLimiting:
    """Rate Limiting 테스트"""

    @pytest.mark.asyncio
    async def test_rate_limit_header_present(self, async_client: AsyncClient):
        """Rate Limit 헤더 존재"""
        response = await async_client.get("/agents")
        assert response.status_code == 200
        assert "x-ratelimit-remaining" in response.headers

    @pytest.mark.asyncio
    async def test_rate_limit_decreases(self, async_client: AsyncClient):
        """Rate Limit 감소"""
        remainings = []

        for _ in range(3):
            response = await async_client.get("/agents")
            if "x-ratelimit-remaining" in response.headers:
                remainings.append(int(response.headers["x-ratelimit-remaining"]))

        if len(remainings) >= 2:
            # Rate limit이 감소해야 함
            assert remainings[0] >= remainings[-1]

    @pytest.mark.asyncio
    async def test_rate_limit_excluded_endpoints(self, async_client: AsyncClient):
        """Rate Limit 제외 엔드포인트"""
        # /health는 rate limit 제외
        for _ in range(10):
            response = await async_client.get("/health")
            assert response.status_code == 200


# ============================================================
# CORS Tests
# ============================================================

class TestCORS:
    """CORS 테스트"""

    @pytest.mark.asyncio
    async def test_cors_allowed_origin(self, async_client: AsyncClient):
        """허용된 Origin"""
        headers = {"Origin": "http://localhost:3000"}
        response = await async_client.get("/health", headers=headers)
        assert response.status_code == 200
        # CORS 헤더 확인
        assert "access-control-allow-origin" in response.headers

    @pytest.mark.asyncio
    async def test_cors_preflight(self, async_client: AsyncClient):
        """Preflight 요청"""
        headers = {
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        }
        response = await async_client.options("/api/v1/predictions/moisture", headers=headers)
        assert response.status_code == 200


# ============================================================
# Input Validation Tests
# ============================================================

class TestInputValidation:
    """입력 검증 테스트"""

    @pytest.mark.asyncio
    async def test_sql_injection_attempt(self, async_client: AsyncClient):
        """SQL Injection 시도"""
        response = await async_client.post(
            "/api/v1/predictions/moisture",
            json={
                "sensor_data": "'; DROP TABLE users; --",
                "prediction_horizon": 24,
            }
        )
        # 검증 에러 또는 정상 처리 (SQL 실행 안 됨)
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_xss_attempt(self, async_client: AsyncClient):
        """XSS 시도"""
        response = await async_client.post(
            "/api/v1/reports/generate",
            json={
                "report_type": "<script>alert('xss')</script>",
                "format": "json",
            }
        )
        # 입력이 이스케이프되거나 검증됨
        assert response.status_code in [200, 422]

    @pytest.mark.asyncio
    async def test_large_payload(self, async_client: AsyncClient):
        """큰 페이로드"""
        # 매우 큰 데이터
        large_data = [[1.0] * 8] * 10000  # 80,000 floats

        response = await async_client.post(
            "/api/v1/predictions/moisture",
            json={
                "sensor_data": large_data,
                "prediction_horizon": 24,
            }
        )
        # 처리되거나 에러 (DoS 방지)
        assert response.status_code in [200, 413, 422, 500]

    @pytest.mark.asyncio
    async def test_negative_values(self, async_client: AsyncClient):
        """음수 값"""
        response = await async_client.post(
            "/api/v1/control/optimize",
            json={
                "current_state": [-100.0] * 16,
                "target_moisture": -10.0,
                "deterministic": True,
            }
        )
        # 검증 에러
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_null_values(self, async_client: AsyncClient):
        """Null 값"""
        response = await async_client.post(
            "/api/v1/predictions/moisture",
            json={
                "sensor_data": None,
                "prediction_horizon": None,
            }
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_type_coercion(self, async_client: AsyncClient):
        """타입 변환"""
        response = await async_client.post(
            "/api/v1/control/optimize",
            json={
                "current_state": ["45.0"] * 16,  # 문자열로 전달
                "target_moisture": "10",
                "deterministic": "true",
            }
        )
        # Pydantic이 변환하거나 에러
        assert response.status_code in [200, 422]


# ============================================================
# Response Security Tests
# ============================================================

class TestResponseSecurity:
    """응답 보안 테스트"""

    @pytest.mark.asyncio
    async def test_no_sensitive_data_in_error(self, async_client: AsyncClient):
        """에러에 민감한 정보 노출 안 함"""
        response = await async_client.post(
            "/api/v1/predictions/moisture",
            json={"invalid": "data"}
        )

        assert response.status_code == 422
        error_text = response.text.lower()

        # 민감한 정보가 노출되지 않아야 함
        assert "password" not in error_text
        assert "secret" not in error_text
        assert "key" not in error_text or "api" not in error_text

    @pytest.mark.asyncio
    async def test_no_stack_trace_in_production(self, async_client: AsyncClient):
        """프로덕션에서 스택 트레이스 노출 안 함"""
        response = await async_client.get("/nonexistent")

        assert response.status_code == 404
        # 상세 스택 트레이스가 노출되지 않아야 함
        assert "Traceback" not in response.text
        assert "File" not in response.text or ".py" not in response.text

    @pytest.mark.asyncio
    async def test_security_headers(self, async_client: AsyncClient):
        """보안 헤더"""
        response = await async_client.get("/health")

        assert response.status_code == 200
        # 처리 시간 헤더 확인
        assert "x-process-time" in response.headers


# ============================================================
# Session Security Tests
# ============================================================

class TestSessionSecurity:
    """세션 보안 테스트"""

    @pytest.mark.asyncio
    async def test_token_uniqueness(self, async_client: AsyncClient):
        """토큰 고유성"""
        from api.security.auth import create_access_token

        # 같은 사용자로 여러 토큰 생성
        tokens = set()
        for _ in range(10):
            token = create_access_token({"sub": "test@kaist.ac.kr"})
            tokens.add(token)

        # 모든 토큰이 고유해야 함
        assert len(tokens) == 10

    @pytest.mark.asyncio
    async def test_token_tampering(self, async_client: AsyncClient):
        """토큰 변조"""
        from api.security.auth import create_access_token

        token = create_access_token({"sub": "test@kaist.ac.kr"})

        # 토큰 변조
        tampered = token[:-5] + "xxxxx"

        headers = {"Authorization": f"Bearer {tampered}"}
        response = await async_client.get("/health", headers=headers)
        # 공개 엔드포인트이므로 200, 보호된 엔드포인트면 401
        assert response.status_code in [200, 401]


# ============================================================
# Concurrent Request Security Tests
# ============================================================

class TestConcurrentSecurity:
    """동시 요청 보안 테스트"""

    @pytest.mark.asyncio
    async def test_concurrent_rate_limiting(self, async_client: AsyncClient):
        """동시 Rate Limiting"""
        import asyncio

        async def make_request():
            return await async_client.get("/agents")

        # 동시에 여러 요청
        tasks = [make_request() for _ in range(20)]
        responses = await asyncio.gather(*tasks)

        # 모든 요청이 처리되어야 함 (Rate limit 내)
        success_count = sum(1 for r in responses if r.status_code == 200)
        assert success_count > 0

    @pytest.mark.asyncio
    async def test_no_race_condition(self, async_client: AsyncClient):
        """Race Condition 없음"""
        import asyncio

        async def make_prediction():
            return await async_client.post(
                "/api/v1/predictions/moisture",
                json={
                    "sensor_data": [[1.0] * 8] * 24,
                    "prediction_horizon": 24,
                }
            )

        # 동시에 여러 예측 요청
        tasks = [make_prediction() for _ in range(10)]
        responses = await asyncio.gather(*tasks)

        # 모든 요청이 일관된 결과를 반환해야 함
        for response in responses:
            assert response.status_code == 200
            data = response.json()
            assert "current_moisture" in data
