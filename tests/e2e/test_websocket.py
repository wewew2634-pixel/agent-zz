"""
WebSocket E2E Tests

WebSocket 실시간 통신 테스트를 수행합니다.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


# ============================================================
# WebSocket Connection Tests
# ============================================================

class TestWebSocketConnection:
    """WebSocket 연결 테스트"""

    def test_websocket_connect(self, sync_client: TestClient):
        """WebSocket 연결 성공"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            # 연결 성공 확인
            assert websocket is not None

    def test_websocket_ping_pong(self, sync_client: TestClient):
        """Ping/Pong 테스트"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            # Ping 전송
            websocket.send_json({"action": "ping"})

            # Pong 수신
            response = websocket.receive_json()
            assert response["type"] == "pong"

    def test_websocket_multiple_messages(self, sync_client: TestClient):
        """다중 메시지 테스트"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            for i in range(5):
                websocket.send_json({"action": "ping"})
                response = websocket.receive_json()
                assert response["type"] == "pong"


# ============================================================
# WebSocket Prediction Tests
# ============================================================

class TestWebSocketPrediction:
    """WebSocket 예측 테스트"""

    def test_realtime_prediction(self, sync_client: TestClient):
        """실시간 예측"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            # 예측 요청
            sensor_data = [[1.0] * 8] * 24
            websocket.send_json({
                "action": "predict",
                "sensor_data": sensor_data,
            })

            # 응답 수신
            response = websocket.receive_json()
            assert response["type"] == "prediction"
            assert "data" in response

    def test_streaming_predictions(self, sync_client: TestClient):
        """스트리밍 예측"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            predictions = []

            for i in range(3):
                # 다른 센서 데이터로 예측
                sensor_data = [[float(i + j) for j in range(8)] for _ in range(24)]
                websocket.send_json({
                    "action": "predict",
                    "sensor_data": sensor_data,
                })

                response = websocket.receive_json()
                predictions.append(response)

            assert len(predictions) == 3
            for pred in predictions:
                assert pred["type"] == "prediction"


# ============================================================
# WebSocket Monitoring Tests
# ============================================================

class TestWebSocketMonitoring:
    """WebSocket 모니터링 테스트"""

    def test_realtime_monitoring(self, sync_client: TestClient):
        """실시간 모니터링"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            # 모니터링 요청
            websocket.send_json({
                "action": "monitor",
                "sensor_data": [45.2, 142.5, 3.5] + [0.0] * 9,
            })

            # 응답 수신
            response = websocket.receive_json()
            assert response["type"] == "monitor"
            assert "data" in response

    def test_anomaly_alert(self, sync_client: TestClient):
        """이상 알림"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            # 비정상 데이터로 모니터링
            websocket.send_json({
                "action": "monitor",
                "sensor_data": [95.0, 200.0, 10.0] + [0.0] * 9,  # 비정상 값
            })

            response = websocket.receive_json()
            assert response["type"] == "monitor"
            # 이상 탐지 결과 확인
            assert "data" in response


# ============================================================
# WebSocket Error Handling Tests
# ============================================================

class TestWebSocketErrorHandling:
    """WebSocket 에러 처리 테스트"""

    def test_invalid_action(self, sync_client: TestClient):
        """잘못된 액션"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            websocket.send_json({
                "action": "invalid_action",
            })

            # 에러 응답 또는 무시
            # 타임아웃 설정으로 응답 없음 처리
            try:
                response = websocket.receive_json()
                # 에러 응답이 있을 수 있음
            except Exception:
                pass  # 무시될 수 있음

    def test_malformed_json(self, sync_client: TestClient):
        """잘못된 JSON"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            try:
                websocket.send_text("not valid json")
                # 연결이 끊어지거나 에러 응답
            except Exception:
                pass  # 예외 발생 가능

    def test_missing_action(self, sync_client: TestClient):
        """액션 누락"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            websocket.send_json({
                "data": "some data without action",
            })

            # 무시되거나 에러 응답
            # Ping으로 연결 확인
            websocket.send_json({"action": "ping"})
            response = websocket.receive_json()
            assert response["type"] == "pong"


# ============================================================
# WebSocket Concurrent Connection Tests
# ============================================================

class TestWebSocketConcurrency:
    """WebSocket 동시 연결 테스트"""

    def test_multiple_connections(self, sync_client: TestClient):
        """다중 연결"""
        connections = []

        try:
            # 여러 연결 생성
            for i in range(3):
                ws = sync_client.websocket_connect("/ws/realtime")
                ws = ws.__enter__()
                connections.append(ws)

            # 각 연결에서 메시지 전송
            for i, ws in enumerate(connections):
                ws.send_json({"action": "ping"})
                response = ws.receive_json()
                assert response["type"] == "pong"

        finally:
            # 연결 정리
            for ws in connections:
                try:
                    ws.__exit__(None, None, None)
                except Exception:
                    pass

    def test_connection_disconnect(self, sync_client: TestClient):
        """연결 해제"""
        # 연결 후 해제
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            websocket.send_json({"action": "ping"})
            response = websocket.receive_json()
            assert response["type"] == "pong"

        # 재연결 가능 확인
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            websocket.send_json({"action": "ping"})
            response = websocket.receive_json()
            assert response["type"] == "pong"


# ============================================================
# WebSocket Performance Tests
# ============================================================

class TestWebSocketPerformance:
    """WebSocket 성능 테스트"""

    def test_message_latency(self, sync_client: TestClient):
        """메시지 지연 시간"""
        import time

        latencies = []

        with sync_client.websocket_connect("/ws/realtime") as websocket:
            for _ in range(10):
                start = time.time()
                websocket.send_json({"action": "ping"})
                response = websocket.receive_json()
                latency = time.time() - start
                latencies.append(latency)

        avg_latency = sum(latencies) / len(latencies)
        assert avg_latency < 0.1  # 100ms 이내

    def test_throughput(self, sync_client: TestClient):
        """처리량 테스트"""
        import time

        message_count = 50
        start = time.time()

        with sync_client.websocket_connect("/ws/realtime") as websocket:
            for _ in range(message_count):
                websocket.send_json({"action": "ping"})
                websocket.receive_json()

        elapsed = time.time() - start
        throughput = message_count / elapsed

        # 초당 최소 10개 메시지 처리
        assert throughput > 10

    def test_large_message(self, sync_client: TestClient):
        """큰 메시지 처리"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            # 큰 센서 데이터
            large_data = [[float(i) for i in range(8)] for _ in range(100)]

            websocket.send_json({
                "action": "predict",
                "sensor_data": large_data,
            })

            response = websocket.receive_json()
            assert response["type"] == "prediction"


# ============================================================
# WebSocket State Tests
# ============================================================

class TestWebSocketState:
    """WebSocket 상태 테스트"""

    def test_session_persistence(self, sync_client: TestClient):
        """세션 지속성"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            # 첫 번째 요청
            websocket.send_json({
                "action": "predict",
                "sensor_data": [[1.0] * 8] * 24,
            })
            response1 = websocket.receive_json()

            # 두 번째 요청 (같은 세션)
            websocket.send_json({
                "action": "monitor",
                "sensor_data": [45.0] * 12,
            })
            response2 = websocket.receive_json()

            assert response1["type"] == "prediction"
            assert response2["type"] == "monitor"

    def test_interleaved_actions(self, sync_client: TestClient):
        """인터리브드 액션"""
        with sync_client.websocket_connect("/ws/realtime") as websocket:
            actions = ["predict", "monitor", "ping", "predict", "ping"]
            responses = []

            for action in actions:
                if action == "predict":
                    websocket.send_json({
                        "action": "predict",
                        "sensor_data": [[1.0] * 8] * 24,
                    })
                elif action == "monitor":
                    websocket.send_json({
                        "action": "monitor",
                        "sensor_data": [45.0] * 12,
                    })
                else:
                    websocket.send_json({"action": action})

                response = websocket.receive_json()
                responses.append(response)

            assert len(responses) == len(actions)
