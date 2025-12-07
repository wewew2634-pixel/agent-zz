"""
Locust 성능 벤치마크

KAIST AI 슬러지 건조 최적화 시스템 API 부하 테스트

실행 방법:
    # 웹 UI 모드
    locust -f tests/performance/locustfile.py --host=http://localhost:8000

    # 헤드리스 모드
    locust -f tests/performance/locustfile.py --host=http://localhost:8000 \
        --headless -u 100 -r 10 -t 5m

    # 분산 모드 (master)
    locust -f tests/performance/locustfile.py --master

    # 분산 모드 (worker)
    locust -f tests/performance/locustfile.py --worker --master-host=localhost
"""

from __future__ import annotations

import json
import random
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List

from locust import HttpUser, TaskSet, between, events, task
from locust.contrib.fasthttp import FastHttpUser


# ============================================================
# 테스트 데이터 생성
# ============================================================

def generate_sensor_data() -> Dict[str, Any]:
    """센서 데이터 생성"""
    return {
        "timestamp": datetime.now().isoformat(),
        "moisture": random.uniform(20, 80),
        "temperature": random.uniform(100, 160),
        "air_flow": random.uniform(2, 5),
        "paddle_speed": random.uniform(10, 30),
        "energy_consumption": random.uniform(200, 400),
        "humidity": random.uniform(30, 70),
        "pressure": random.uniform(100, 105),
    }


def generate_process_state() -> Dict[str, Any]:
    """공정 상태 데이터 생성"""
    return {
        "current_moisture": random.uniform(30, 70),
        "target_moisture": 20,
        "dryer_temperature": random.uniform(120, 150),
        "inlet_temperature": random.uniform(80, 100),
        "outlet_temperature": random.uniform(60, 80),
        "air_flow_rate": random.uniform(2.5, 4.5),
        "energy_efficiency": random.uniform(0.7, 0.9),
        "running_time": random.randint(60, 480),
        "batch_progress": random.uniform(20, 80),
    }


def generate_simulation_params() -> Dict[str, Any]:
    """시뮬레이션 파라미터 생성"""
    return {
        "initial_moisture": random.uniform(70, 85),
        "target_moisture": 20,
        "temperature": random.uniform(130, 150),
        "air_flow": random.uniform(3, 4),
        "duration": random.randint(4, 8),
        "step_size": 5,
    }


# ============================================================
# API 엔드포인트 테스트
# ============================================================

class SensorAPITasks(TaskSet):
    """센서 API 테스트"""

    @task(10)
    def get_current_sensors(self):
        """현재 센서 데이터 조회"""
        with self.client.get(
            "/api/v1/sensors/current",
            name="/sensors/current [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")

    @task(5)
    def get_sensor_history(self):
        """센서 이력 조회"""
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=1)

        with self.client.get(
            "/api/v1/sensors/history",
            params={
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
            },
            name="/sensors/history [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")

    @task(3)
    def get_process_state(self):
        """공정 상태 조회"""
        with self.client.get(
            "/api/v1/sensors/process-state",
            name="/sensors/process-state [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")


class PredictionAPITasks(TaskSet):
    """예측 API 테스트"""

    @task(10)
    def predict_moisture(self):
        """수분함량 예측"""
        sensor_data = generate_sensor_data()

        with self.client.post(
            "/api/v1/predictions/moisture",
            json=sensor_data,
            name="/predictions/moisture [POST]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                data = response.json()
                if "predicted" in str(data) or "prediction" in str(data):
                    response.success()
                else:
                    response.failure("Invalid response format")
            else:
                response.failure(f"Status: {response.status_code}")

    @task(5)
    def get_prediction_history(self):
        """예측 이력 조회"""
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=24)

        with self.client.get(
            "/api/v1/predictions/history",
            params={
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
            },
            name="/predictions/history [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")

    @task(3)
    def get_model_metrics(self):
        """모델 성능 메트릭 조회"""
        with self.client.get(
            "/api/v1/predictions/metrics",
            name="/predictions/metrics [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")


class ControlAPITasks(TaskSet):
    """제어 API 테스트"""

    @task(5)
    def get_optimal_action(self):
        """최적 제어 행동 조회"""
        process_state = generate_process_state()

        with self.client.post(
            "/api/v1/control/optimize",
            json=process_state,
            name="/control/optimize [POST]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")

    @task(3)
    def get_control_history(self):
        """제어 이력 조회"""
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=6)

        with self.client.get(
            "/api/v1/control/history",
            params={
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
            },
            name="/control/history [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")


class MonitoringAPITasks(TaskSet):
    """모니터링 API 테스트"""

    @task(10)
    def get_anomaly_status(self):
        """이상 상태 조회"""
        with self.client.get(
            "/api/v1/monitoring/anomaly",
            name="/monitoring/anomaly [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")

    @task(5)
    def get_system_health(self):
        """시스템 상태 조회"""
        with self.client.get(
            "/api/v1/monitoring/health",
            name="/monitoring/health [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")

    @task(5)
    def get_kpi(self):
        """KPI 조회"""
        with self.client.get(
            "/api/v1/monitoring/kpi",
            name="/monitoring/kpi [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")

    @task(3)
    def get_alerts(self):
        """알림 목록 조회"""
        with self.client.get(
            "/api/v1/monitoring/alerts",
            params={"page": 1, "page_size": 20},
            name="/monitoring/alerts [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")


class SimulationAPITasks(TaskSet):
    """시뮬레이션 API 테스트 (무거운 작업)"""

    @task(1)
    def run_simulation(self):
        """시뮬레이션 실행"""
        params = generate_simulation_params()

        with self.client.post(
            "/api/v1/simulation/run",
            json=params,
            name="/simulation/run [POST]",
            catch_response=True,
            timeout=60  # 시뮬레이션은 오래 걸릴 수 있음
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")


class AgentAPITasks(TaskSet):
    """에이전트 API 테스트"""

    @task(5)
    def get_agent_status(self):
        """에이전트 상태 조회"""
        with self.client.get(
            "/api/v1/agents/status",
            name="/agents/status [GET]",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")


# ============================================================
# 사용자 시나리오
# ============================================================

class DashboardUser(FastHttpUser):
    """
    대시보드 사용자 시뮬레이션

    주로 읽기 작업, 주기적인 데이터 폴링
    """
    wait_time = between(1, 3)
    weight = 5  # 50% 트래픽

    @task(10)
    def view_dashboard(self):
        """대시보드 뷰 (다중 API 호출)"""
        # 병렬로 여러 API 호출 시뮬레이션
        self.client.get("/api/v1/sensors/current", name="[Dashboard] sensors")
        self.client.get("/api/v1/monitoring/kpi", name="[Dashboard] kpi")
        self.client.get("/api/v1/monitoring/anomaly", name="[Dashboard] anomaly")

    @task(5)
    def view_predictions(self):
        """예측 페이지"""
        sensor_data = generate_sensor_data()
        self.client.post(
            "/api/v1/predictions/moisture",
            json=sensor_data,
            name="[Dashboard] predict"
        )

    @task(3)
    def view_monitoring(self):
        """모니터링 페이지"""
        self.client.get("/api/v1/monitoring/health", name="[Dashboard] health")
        self.client.get("/api/v1/monitoring/alerts", name="[Dashboard] alerts")


class OperatorUser(FastHttpUser):
    """
    운영자 시뮬레이션

    읽기 + 제어 작업
    """
    wait_time = between(2, 5)
    weight = 3  # 30% 트래픽

    @task(5)
    def monitor_process(self):
        """공정 모니터링"""
        self.client.get("/api/v1/sensors/process-state", name="[Operator] process")
        self.client.get("/api/v1/monitoring/anomaly", name="[Operator] anomaly")

    @task(3)
    def optimize_control(self):
        """제어 최적화"""
        process_state = generate_process_state()
        self.client.post(
            "/api/v1/control/optimize",
            json=process_state,
            name="[Operator] optimize"
        )

    @task(1)
    def run_whatif(self):
        """What-if 시뮬레이션"""
        params = generate_simulation_params()
        self.client.post(
            "/api/v1/simulation/run",
            json=params,
            name="[Operator] simulate",
            timeout=60
        )


class EdgeDeviceUser(FastHttpUser):
    """
    엣지 디바이스 시뮬레이션

    고빈도 센서 데이터 전송 및 예측 요청
    """
    wait_time = between(0.1, 0.5)  # 빠른 요청
    weight = 2  # 20% 트래픽

    @task(10)
    def send_sensor_data(self):
        """센서 데이터 전송"""
        sensor_data = generate_sensor_data()
        self.client.post(
            "/api/v1/sensors/ingest",
            json=sensor_data,
            name="[Edge] ingest",
            headers={"X-API-Key": "edge_dev_key_12345678901234567890"}
        )

    @task(5)
    def request_prediction(self):
        """실시간 예측 요청"""
        sensor_data = generate_sensor_data()
        self.client.post(
            "/api/v1/predictions/realtime",
            json=sensor_data,
            name="[Edge] realtime-predict",
            headers={"X-API-Key": "edge_dev_key_12345678901234567890"}
        )


# ============================================================
# 이벤트 훅
# ============================================================

@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    """테스트 시작 시"""
    print("=" * 60)
    print("KAIST Sludge AI - Performance Benchmark Started")
    print("=" * 60)
    print(f"Host: {environment.host}")
    print(f"Users: {environment.parsed_options.num_users if hasattr(environment, 'parsed_options') else 'N/A'}")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """테스트 종료 시"""
    print("\n" + "=" * 60)
    print("Performance Benchmark Completed")
    print("=" * 60)

    # 결과 요약
    stats = environment.stats
    print(f"\nTotal Requests: {stats.total.num_requests}")
    print(f"Total Failures: {stats.total.num_failures}")
    print(f"Failure Rate: {stats.total.fail_ratio * 100:.2f}%")
    print(f"Avg Response Time: {stats.total.avg_response_time:.2f}ms")
    print(f"Median Response Time: {stats.total.median_response_time}ms")
    print(f"95th Percentile: {stats.total.get_response_time_percentile(0.95)}ms")
    print(f"99th Percentile: {stats.total.get_response_time_percentile(0.99)}ms")
    print(f"Requests/sec: {stats.total.total_rps:.2f}")


@events.request.add_listener
def on_request(request_type, name, response_time, response_length, exception, **kwargs):
    """요청 완료 시 (커스텀 메트릭 수집용)"""
    # 느린 요청 로깅
    if response_time > 1000:  # 1초 초과
        print(f"[SLOW] {name}: {response_time:.0f}ms")


# ============================================================
# 메인 실행
# ============================================================

if __name__ == "__main__":
    import os
    os.system("locust -f tests/performance/locustfile.py --host=http://localhost:8000")
