// =============================================================================
// API Service - Backend Communication
// =============================================================================

import axios, { AxiosInstance } from 'axios';

const BASE_URL = process.env.EXPO_PUBLIC_API_URL || 'https://api.sludge-ai.kaist.ac.kr';

class ApiService {
  private client: AxiosInstance;

  constructor() {
    this.client = axios.create({
      baseURL: BASE_URL,
      timeout: 10000,
      headers: {
        'Content-Type': 'application/json',
      },
    });

    // Request interceptor
    this.client.interceptors.request.use(
      (config) => {
        // Add auth token if available
        const token = this.getAuthToken();
        if (token) {
          config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
      },
      (error) => Promise.reject(error)
    );

    // Response interceptor
    this.client.interceptors.response.use(
      (response) => response,
      (error) => {
        if (error.response?.status === 401) {
          // Handle unauthorized
          this.handleUnauthorized();
        }
        return Promise.reject(error);
      }
    );
  }

  private getAuthToken(): string | null {
    // Implement token retrieval from secure storage
    return null;
  }

  private handleUnauthorized(): void {
    // Implement logout and navigation to login
  }

  // ==========================================================================
  // System Status
  // ==========================================================================

  async getSystemStatus() {
    try {
      const response = await this.client.get('/api/v1/monitoring/status');
      return response.data;
    } catch (error) {
      // Return mock data for development
      return {
        system_health: 'healthy',
        current_moisture: 35.2,
        target_moisture: 25.0,
        drying_temperature: 85.5,
        energy_consumption: 42.8,
        moisture_trend: 'decreasing',
        temperature_trend: 'stable',
        energy_trend: 'decreasing',
        active_alerts: [],
        recent_events: [
          { time: '14:32', type: 'info', message: '최적화 완료 - 에너지 12% 절감' },
          { time: '13:45', type: 'warning', message: '수분함량 센서 보정 필요' },
        ],
      };
    }
  }

  // ==========================================================================
  // Predictions
  // ==========================================================================

  async getLatestPredictions() {
    try {
      const response = await this.client.get('/api/v1/predictions/latest');
      return response.data;
    } catch (error) {
      return {
        moisture_history: [45, 42, 38, 35, 32, 30],
        timestamps: ['1h', '2h', '3h', '4h', '5h', '6h'],
      };
    }
  }

  async getPredictions(timeRange: string) {
    try {
      const response = await this.client.get(`/api/v1/predictions?range=${timeRange}`);
      return response.data;
    } catch (error) {
      return {
        completion_time: '2시간 35분',
        total_energy: 156.8,
        optimal_temperature: 82,
        accuracy: 96.5,
        moisture_predictions: [35, 33, 31, 29, 27, 26, 25],
        moisture_upper_bound: [37, 35, 33, 31, 29, 28, 27],
        moisture_lower_bound: [33, 31, 29, 27, 25, 24, 23],
        energy_predictions: [45, 42, 38, 35, 33, 30, 28],
        timestamps: ['0h', '1h', '2h', '3h', '4h', '5h', '6h'],
      };
    }
  }

  async getModelMetrics() {
    try {
      const response = await this.client.get('/api/v1/models/metrics');
      return response.data;
    } catch (error) {
      return {
        lstm_mape: 3.2,
        inference_time: 8.5,
        model_version: 'v2.1.0',
        last_update: '2분 전',
      };
    }
  }

  // ==========================================================================
  // Control
  // ==========================================================================

  async getControlSettings() {
    try {
      const response = await this.client.get('/api/v1/control/settings');
      return response.data;
    } catch (error) {
      return {
        mode: 'auto',
        temperature: 85,
        airflow: 75,
        humidity: 40,
        energySavingMode: false,
        autoOptimize: true,
        autoSafety: true,
        actualTemperature: 83.5,
        actualAirflow: 72,
        actualHumidity: 38,
        energyNow: 42.5,
      };
    }
  }

  async getAIRecommendation() {
    try {
      const response = await this.client.get('/api/v1/control/recommendation');
      return response.data;
    } catch (error) {
      return {
        temperature: 82,
        airflow: 78,
        humidity: 35,
        expected_savings: 15,
      };
    }
  }

  async applyControlSettings(settings: {
    mode: string;
    temperature: number;
    airflow: number;
    humidity: number;
  }) {
    const response = await this.client.post('/api/v1/control/apply', settings);
    return response.data;
  }

  async emergencyStop() {
    const response = await this.client.post('/api/v1/control/emergency-stop');
    return response.data;
  }

  // ==========================================================================
  // Monitoring
  // ==========================================================================

  async getSensorData() {
    try {
      const response = await this.client.get('/api/v1/monitoring/sensors');
      return response.data;
    } catch (error) {
      return {
        totalSensors: 24,
        healthySensors: 22,
        warningSensors: 1,
        errorSensors: 1,
        dryerTemp: 85.2,
        inletMoisture: 75.5,
        outletMoisture: 32.1,
        airPressure: 1.2,
        powerConsumption: 42.8,
        exhaustTemp: 65.3,
        temperatureHistory: [82, 83, 84, 85, 84, 85],
      };
    }
  }

  async getAlerts() {
    try {
      const response = await this.client.get('/api/v1/monitoring/alerts');
      return response.data;
    } catch (error) {
      return [
        {
          id: '1',
          type: 'warning',
          title: '송풍 압력 상승',
          message: '송풍 압력이 설정값보다 15% 높습니다.',
          time: '5분 전',
          acknowledged: false,
        },
      ];
    }
  }

  async getAnomalyData() {
    try {
      const response = await this.client.get('/api/v1/monitoring/anomaly');
      return response.data;
    } catch (error) {
      return {
        hasAnomaly: false,
        lastCheck: '방금 전',
        overallScore: 0.12,
        temperatureScore: 0.08,
        pressureScore: 0.35,
        energyScore: 0.15,
      };
    }
  }

  // ==========================================================================
  // Reports (LLM Integration)
  // ==========================================================================

  async generateReport(type: 'daily' | 'weekly' | 'custom', params?: Record<string, unknown>) {
    const response = await this.client.post('/api/v1/reports/generate', {
      type,
      ...params,
    });
    return response.data;
  }

  async getReportHistory() {
    try {
      const response = await this.client.get('/api/v1/reports/history');
      return response.data;
    } catch (error) {
      return [];
    }
  }
}

export const api = new ApiService();
