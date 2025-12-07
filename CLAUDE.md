# KAIST AI 슬러지 건조 최적화 MVP

---

## 울트라 딥씽킹 모드 (항상 활성화)

### 기본 동작 원칙
모든 작업에서 다음을 **자동 실행**합니다:

1. **mcp__thinking__sequentialthinking**: 복잡한 작업시 8단계 연쇄추론
2. **병렬 에이전트**: Task tool로 Explore, Plan 동시 실행
3. **MCP 풀스택 활용**:
   - mcp__context7: 라이브러리 최신 문서 참조
   - mcp__memory: 프로젝트 지식 그래프 저장/조회
   - WebSearch: 최신 기술 트렌드 검색
4. **TodoWrite**: 모든 작업 진행상황 추적

### ㄱ 트리거 시스템
- `ㄱ` 입력 = 다음 단계 자동 실행
- 각 단계 완료 후 다음 작업 자동 제안
- 반복 개선 루프 (완벽해질 때까지)

### 품질 기준
- 모든 수치는 **실제 출처 인용** (학술논문, 정부통계)
- 2026 AI 기술 트렌드 반영 (Edge AI, LLM, RL)
- 코드는 **실제 동작 가능**하게 작성
- 문서는 **최대 분량**으로 상세하게

---

## 프로젝트 개요

KAIST 기술 기반 **AI 슬러지 건조 최적화 시스템** MVP입니다.

### 핵심 기술 스택

| 영역 | 기술 | 버전 |
|------|------|------|
| AI/ML | PyTorch, TorchRL | 2.x |
| 백엔드 | FastAPI, Uvicorn | 0.100+ |
| Edge AI | ONNX Runtime | 1.16+ |
| 시뮬레이션 | SciPy, NumPy | - |
| 프론트엔드 | React, Recharts | 18+ |
| 인프라 | Docker, K8s | - |

### 아키텍처 개요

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
│                    AI Engine Layer                           │
│  ┌──────────────┬──────────────┬──────────────────────────┐ │
│  │ LSTM         │ RL Controller│ Autoencoder              │ │
│  │ Predictor    │ (PPO/SAC)    │ (Anomaly Detection)      │ │
│  └──────────────┴──────────────┴──────────────────────────┘ │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                  Digital Twin Simulation                     │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ Physics-based Sludge Drying Model + Data-driven ML   │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                    Edge AI (ONNX Runtime)                    │
│                   10ms Real-time Inference                   │
└─────────────────────────────────────────────────────────────┘
```

---

## 8개 전문 에이전트 시스템

| ID | 에이전트 | 역할 | 주요 기능 |
|----|---------|------|----------|
| 1 | **PredictorAgent** | 예측 | 수분함량, 에너지 소비 예측 (LSTM) |
| 2 | **ControllerAgent** | 제어 | 온도, 풍량 최적 제어 (RL) |
| 3 | **MonitorAgent** | 모니터링 | 이상탐지, 경보 (Autoencoder) |
| 4 | **OptimizerAgent** | 최적화 | 에너지 효율 최적화 (PSO, GA) |
| 5 | **SimulatorAgent** | 시뮬레이션 | 디지털 트윈, What-if 분석 |
| 6 | **SchedulerAgent** | 스케줄링 | 배치 스케줄링, 전력 피크 관리 |
| 7 | **MaintenanceAgent** | 유지보수 | 예지보전, 장비 수명 예측 |
| 8 | **ReportAgent** | 리포팅 | 일일/월간 보고서 자동 생성 |

---

## 실행 방법

### 개발 환경 설정

```bash
# uv 패키지 매니저 사용
uv sync

# 개발 서버 실행
uv run uvicorn api.main:app --reload --port 8000

# AI 모델 학습
uv run python -m ai.training.train_lstm
uv run python -m ai.training.train_rl
```

### Docker 실행

```bash
# 전체 스택 실행
docker-compose up -d

# 개별 서비스
docker-compose up api -d
docker-compose up edge -d
```

---

## 주요 API 엔드포인트

| Method | Endpoint | 설명 |
|--------|----------|------|
| POST | `/api/v1/predictions/moisture` | 수분함량 예측 |
| POST | `/api/v1/control/optimize` | 최적 제어값 계산 |
| GET | `/api/v1/monitoring/status` | 시스템 상태 조회 |
| WebSocket | `/ws/realtime` | 실시간 데이터 스트림 |
| POST | `/api/v1/simulation/run` | 시뮬레이션 실행 |

---

## 성능 목표

| 지표 | 목표값 | 현재 |
|------|--------|------|
| 수분함량 예측 정확도 (MAPE) | < 5% | - |
| 제어 응답 시간 | < 10ms | - |
| 에너지 절감률 | > 30% | - |
| 이상탐지 정밀도 | > 95% | - |
| 시스템 가용성 | 99.9% | - |

---

## 참고 자료

- 환경부 하수도 통계 (2024)
- K-water 슬러지 처리 가이드라인
- Gartner Digital Twin Report 2024
- KAIST AI Lab 연구 논문
