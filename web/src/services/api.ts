/**
 * KAIST Sludge AI Dashboard - API Service
 */

import axios, { AxiosInstance, AxiosError } from 'axios';
import type {
  ApiResponse,
  SensorData,
  ProcessState,
  MoisturePrediction,
  ControlAction,
  AnomalyResult,
  AgentStatus,
  SimulationParams,
  SimulationResult,
  SystemHealth,
  KPI,
  Alert,
  PaginatedResponse,
} from '@/types';

// ============================================================
// API Client Setup
// ============================================================

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

const apiClient: AxiosInstance = axios.create({
  baseURL: `${API_BASE_URL}/api/v1`,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor (인증 토큰 추가)
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('accessToken');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor (에러 처리)
apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    if (error.response?.status === 401) {
      // 토큰 갱신 시도
      try {
        const refreshToken = localStorage.getItem('refreshToken');
        if (refreshToken) {
          const response = await axios.post(`${API_BASE_URL}/api/v1/auth/refresh`, {
            refresh_token: refreshToken,
          });
          const { access_token } = response.data;
          localStorage.setItem('accessToken', access_token);

          // 원래 요청 재시도
          if (error.config) {
            error.config.headers.Authorization = `Bearer ${access_token}`;
            return apiClient.request(error.config);
          }
        }
      } catch {
        // 리프레시 실패 - 로그아웃
        localStorage.removeItem('accessToken');
        localStorage.removeItem('refreshToken');
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

// ============================================================
// Sensor & Process Data
// ============================================================

export const sensorApi = {
  /**
   * 현재 센서 데이터 조회
   */
  getCurrent: async (): Promise<SensorData> => {
    const response = await apiClient.get<ApiResponse<SensorData>>('/sensors/current');
    return response.data.data;
  },

  /**
   * 센서 데이터 이력 조회
   */
  getHistory: async (
    startTime: string,
    endTime: string,
    interval?: string
  ): Promise<SensorData[]> => {
    const response = await apiClient.get<ApiResponse<SensorData[]>>('/sensors/history', {
      params: { start_time: startTime, end_time: endTime, interval },
    });
    return response.data.data;
  },

  /**
   * 공정 상태 조회
   */
  getProcessState: async (): Promise<ProcessState> => {
    const response = await apiClient.get<ApiResponse<ProcessState>>('/sensors/process-state');
    return response.data.data;
  },
};

// ============================================================
// Predictions
// ============================================================

export const predictionApi = {
  /**
   * 수분함량 예측
   */
  getMoisturePrediction: async (sensorData?: SensorData): Promise<MoisturePrediction> => {
    const response = await apiClient.post<ApiResponse<MoisturePrediction>>(
      '/predictions/moisture',
      sensorData || {}
    );
    return response.data.data;
  },

  /**
   * 예측 이력 조회
   */
  getPredictionHistory: async (
    startTime: string,
    endTime: string
  ): Promise<{
    timestamps: string[];
    actual: number[];
    predicted: number[];
  }> => {
    const response = await apiClient.get('/predictions/history', {
      params: { start_time: startTime, end_time: endTime },
    });
    return response.data.data;
  },

  /**
   * 모델 성능 메트릭 조회
   */
  getModelMetrics: async (): Promise<{
    mape: number;
    rmse: number;
    r2: number;
    lastUpdated: string;
  }> => {
    const response = await apiClient.get('/predictions/metrics');
    return response.data.data;
  },
};

// ============================================================
// Control
// ============================================================

export const controlApi = {
  /**
   * 최적 제어 행동 조회
   */
  getOptimalAction: async (currentState: ProcessState): Promise<ControlAction> => {
    const response = await apiClient.post<ApiResponse<ControlAction>>(
      '/control/optimize',
      currentState
    );
    return response.data.data;
  },

  /**
   * 제어 행동 실행
   */
  executeAction: async (action: ControlAction): Promise<{ success: boolean }> => {
    const response = await apiClient.post('/control/execute', action);
    return response.data.data;
  },

  /**
   * 제어 이력 조회
   */
  getControlHistory: async (
    startTime: string,
    endTime: string
  ): Promise<ControlAction[]> => {
    const response = await apiClient.get('/control/history', {
      params: { start_time: startTime, end_time: endTime },
    });
    return response.data.data;
  },

  /**
   * 자동 제어 모드 설정
   */
  setAutoMode: async (enabled: boolean): Promise<{ success: boolean }> => {
    const response = await apiClient.post('/control/auto-mode', { enabled });
    return response.data.data;
  },
};

// ============================================================
// Monitoring & Anomaly Detection
// ============================================================

export const monitoringApi = {
  /**
   * 현재 이상 상태 조회
   */
  getAnomalyStatus: async (): Promise<AnomalyResult> => {
    const response = await apiClient.get<ApiResponse<AnomalyResult>>('/monitoring/anomaly');
    return response.data.data;
  },

  /**
   * 알림 목록 조회
   */
  getAlerts: async (
    page: number = 1,
    pageSize: number = 20
  ): Promise<PaginatedResponse<Alert>> => {
    const response = await apiClient.get('/monitoring/alerts', {
      params: { page, page_size: pageSize },
    });
    return response.data.data;
  },

  /**
   * 알림 확인 처리
   */
  acknowledgeAlert: async (alertId: string): Promise<{ success: boolean }> => {
    const response = await apiClient.post(`/monitoring/alerts/${alertId}/acknowledge`);
    return response.data.data;
  },

  /**
   * 시스템 상태 조회
   */
  getSystemHealth: async (): Promise<SystemHealth> => {
    const response = await apiClient.get<ApiResponse<SystemHealth>>('/monitoring/health');
    return response.data.data;
  },

  /**
   * KPI 조회
   */
  getKPI: async (): Promise<KPI> => {
    const response = await apiClient.get<ApiResponse<KPI>>('/monitoring/kpi');
    return response.data.data;
  },
};

// ============================================================
// Agents
// ============================================================

export const agentApi = {
  /**
   * 에이전트 상태 목록 조회
   */
  getAgentStatus: async (): Promise<AgentStatus[]> => {
    const response = await apiClient.get<ApiResponse<AgentStatus[]>>('/agents/status');
    return response.data.data;
  },

  /**
   * 에이전트 실행
   */
  executeAgent: async (
    agentId: string,
    context?: Record<string, unknown>
  ): Promise<{ taskId: string }> => {
    const response = await apiClient.post(`/agents/${agentId}/execute`, context || {});
    return response.data.data;
  },

  /**
   * 에이전트 실행 결과 조회
   */
  getAgentResult: async (taskId: string): Promise<{
    status: 'pending' | 'running' | 'completed' | 'failed';
    result?: Record<string, unknown>;
  }> => {
    const response = await apiClient.get(`/agents/tasks/${taskId}`);
    return response.data.data;
  },
};

// ============================================================
// Simulation
// ============================================================

export const simulationApi = {
  /**
   * 시뮬레이션 실행
   */
  runSimulation: async (params: SimulationParams): Promise<SimulationResult> => {
    const response = await apiClient.post<ApiResponse<SimulationResult>>(
      '/simulation/run',
      params
    );
    return response.data.data;
  },

  /**
   * What-if 시나리오 저장
   */
  saveScenario: async (
    name: string,
    params: SimulationParams
  ): Promise<{ id: string }> => {
    const response = await apiClient.post('/simulation/scenarios', { name, params });
    return response.data.data;
  },

  /**
   * 시나리오 목록 조회
   */
  getScenarios: async (): Promise<{
    id: string;
    name: string;
    createdAt: string;
  }[]> => {
    const response = await apiClient.get('/simulation/scenarios');
    return response.data.data;
  },
};

// ============================================================
// Auth
// ============================================================

export const authApi = {
  /**
   * 로그인
   */
  login: async (email: string, password: string): Promise<{
    access_token: string;
    refresh_token: string;
    user: { id: string; email: string; name: string; role: string };
  }> => {
    const response = await apiClient.post('/auth/login', { email, password });
    return response.data.data;
  },

  /**
   * 로그아웃
   */
  logout: async (): Promise<void> => {
    await apiClient.post('/auth/logout');
    localStorage.removeItem('accessToken');
    localStorage.removeItem('refreshToken');
  },

  /**
   * 현재 사용자 정보
   */
  getCurrentUser: async (): Promise<{
    id: string;
    email: string;
    name: string;
    role: string;
  }> => {
    const response = await apiClient.get('/auth/me');
    return response.data.data;
  },
};

export default apiClient;
