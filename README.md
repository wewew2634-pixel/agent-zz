# 🌊 KAIST AI 슬러지 건조 최적화 시스템 MVP

**KAIST 기술 기반 AI 슬러지 건조 최적화 플랫폼**

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109+-green.svg)](https://fastapi.tiangolo.com/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.x-red.svg)](https://pytorch.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## 📋 개요

하수처리장 슬러지 건조 공정을 AI로 최적화하여 **에너지 30% 절감**, **탄소배출 40% 감소**를 달성하는 시스템입니다.

### 핵심 기술

| 기술 | 설명 | 성능 목표 |
|------|------|----------|
| **LSTM 예측** | 수분함량 24시간 ahead 예측 | MAPE < 5% |
| **강화학습 제어** | PPO 기반 최적 운전 제어 | 에너지 30% 절감 |
| **이상탐지** | VAE 기반 실시간 이상탐지 | 정밀도 > 95% |
| **디지털 트윈** | 물리+데이터 하이브리드 모델 | 정확도 > 90% |
| **Edge AI** | ONNX Runtime 실시간 추론 | 지연시간 < 10ms |

---

## 🏗 아키텍처

```
┌─────────────────────────────────────────────────────────────┐
│                      Web Dashboard                           │
│                    (React + Recharts)                        │
└─────────────────────────┬───────────────────────────────────┘
                          │ REST/WebSocket
┌─────────────────────────▼───────────────────────────────────┐
│                    FastAPI Backend                           │
│  ┌──────────────┬──────────────┬──────────────┬──────────┐  │
│  │ /predictions │ /control     │ /monitoring  │ /agents  │  │
│  └──────────────┴──────────────┴──────────────┴──────────┘  │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                   8 Specialized Agents                       │
│  Predictor | Controller | Monitor | Optimizer                │
│  Simulator | Scheduler  | Maintenance | Report               │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                    AI Engine Layer                           │
│  LSTM + Attention | PPO/SAC | VAE Anomaly Detection          │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                    Edge AI (ONNX Runtime)                    │
│                   10ms Real-time Inference                   │
└─────────────────────────────────────────────────────────────┘
```

---

## 🚀 빠른 시작

### 설치

```bash
# uv 패키지 매니저 사용 (권장)
uv sync

# 또는 pip
pip install -e ".[dev]"
```

### 서버 실행

```bash
# API 서버 실행
uv run sludge serve

# 또는
uv run uvicorn api.main:app --reload --port 8000
```

### CLI 사용

```bash
# 시스템 상태 확인
uv run sludge status

# 에이전트 목록
uv run sludge agents

# 시뮬레이션 실행
uv run sludge simulate --duration 120 --scenarios

# 벤치마크
uv run sludge benchmark model.onnx
```

### Docker

```bash
# 전체 스택 실행
cd docker && docker-compose up -d

# API만 실행
docker-compose up api -d
```

---

## 📁 프로젝트 구조

```
sludge-ai-mvp/
├── agents/                    # 8개 전문 에이전트
│   ├── base_agent.py         # 베이스 클래스
│   ├── predictor_agent.py    # LSTM 예측
│   ├── controller_agent.py   # RL 제어
│   ├── monitor_agent.py      # 이상탐지
│   ├── optimizer_agent.py    # 최적화
│   ├── simulator_agent.py    # 디지털 트윈
│   ├── scheduler_agent.py    # 스케줄링
│   ├── maintenance_agent.py  # 예지보전
│   └── report_agent.py       # 리포팅
│
├── ai/
│   └── models/
│       ├── lstm_predictor.py  # LSTM + Attention
│       ├── rl_controller.py   # PPO Controller
│       └── autoencoder.py     # VAE 이상탐지
│
├── api/
│   └── main.py               # FastAPI 애플리케이션
│
├── simulation/
│   └── digital_twin.py       # 물리 기반 시뮬레이션
│
├── edge/
│   └── onnx_runtime.py       # Edge AI 추론
│
├── cli/
│   └── main.py               # Typer CLI
│
├── docker/
│   ├── Dockerfile
│   └── docker-compose.yml
│
├── pyproject.toml            # 의존성 및 빌드 설정
├── CLAUDE.md                 # 울트라 딥씽킹 설정
└── README.md
```

---

## 🔌 API 엔드포인트

| Method | Endpoint | 설명 |
|--------|----------|------|
| GET | `/health` | 헬스 체크 |
| GET | `/agents` | 에이전트 목록 |
| POST | `/api/v1/predictions/moisture` | 수분함량 예측 |
| POST | `/api/v1/control/optimize` | 최적 제어값 |
| POST | `/api/v1/monitoring/detect` | 이상 탐지 |
| POST | `/api/v1/simulation/run` | 시뮬레이션 |
| POST | `/api/v1/optimization/run` | 최적화 |
| POST | `/api/v1/scheduling/plan` | 스케줄링 |
| POST | `/api/v1/maintenance/analyze` | 유지보수 분석 |
| POST | `/api/v1/reports/generate` | 보고서 생성 |
| WebSocket | `/ws/realtime` | 실시간 스트림 |

### 예시 요청

```bash
# 수분함량 예측
curl -X POST http://localhost:8000/api/v1/predictions/moisture \
  -H "Content-Type: application/json" \
  -d '{"sensor_data": [[80, 25, 200, 250, 1500, 500, 20, 60, 50, 80, 50, 100]], "prediction_horizon": 24}'

# 최적 제어
curl -X POST http://localhost:8000/api/v1/control/optimize \
  -H "Content-Type: application/json" \
  -d '{"current_state": [80,25,200,250,1500,500,20,60,50,80,50,100,200,250,1500,500], "target_moisture": 10}'
```

---

## 🧪 테스트

```bash
# 전체 테스트
uv run pytest

# 커버리지
uv run pytest --cov=.

# 특정 모듈
uv run pytest tests/test_agents.py -v
```

---

## 📊 성능 목표

| 지표 | 목표 | 현재 |
|------|------|------|
| 수분함량 예측 MAPE | < 5% | - |
| 제어 응답 시간 | < 10ms | - |
| 에너지 절감률 | > 30% | - |
| 이상탐지 정밀도 | > 95% | - |
| API 응답 시간 (P95) | < 100ms | - |

---

## 📚 기술 문서

- [기술 로드맵 2026](../sludge-ai-platform/docs/technology_roadmap_2026.md)
- [특허 전략](../sludge-ai-platform/docs/patent_strategy.md)
- [사업계획서](../sludge-ai-platform/docs/business_plan.md)
- [투자 피치덱](../sludge-ai-platform/docs/investor_pitch_deck.md)

---

## 🏛 라이선스

MIT License

Copyright (c) 2024 KAIST AI Lab

---

## 📞 문의

- **기술 문의**: KAIST AI Lab
- **사업 문의**: 창업팀
