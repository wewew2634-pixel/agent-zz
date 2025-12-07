// =============================================================================
// Monitoring Screen - 실시간 모니터링 및 알림
// =============================================================================

import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Dimensions,
} from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { LineChart } from 'react-native-chart-kit';
import { useQuery } from '@tanstack/react-query';

import { api } from '../services/api';
import { SensorCard } from '../components/SensorCard';
import { AlertItem } from '../components/AlertItem';

const { width: SCREEN_WIDTH } = Dimensions.get('window');

type TabType = 'sensors' | 'alerts' | 'anomaly';

export function MonitoringScreen() {
  const [activeTab, setActiveTab] = useState<TabType>('sensors');

  // 센서 데이터 조회
  const { data: sensorData } = useQuery({
    queryKey: ['sensorData'],
    queryFn: api.getSensorData,
    refetchInterval: 5000,
  });

  // 알림 목록 조회
  const { data: alerts } = useQuery({
    queryKey: ['alerts'],
    queryFn: api.getAlerts,
    refetchInterval: 10000,
  });

  // 이상탐지 결과 조회
  const { data: anomalyData } = useQuery({
    queryKey: ['anomalyDetection'],
    queryFn: api.getAnomalyData,
    refetchInterval: 15000,
  });

  // 센서 히스토리 차트 데이터
  const temperatureHistory = {
    labels: ['5m', '4m', '3m', '2m', '1m', 'Now'],
    datasets: [
      {
        data: sensorData?.temperatureHistory || [82, 83, 84, 85, 84, 85],
        color: (opacity = 1) => `rgba(245, 158, 11, ${opacity})`,
        strokeWidth: 2,
      },
    ],
  };

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.contentContainer}
    >
      {/* 탭 네비게이션 */}
      <View style={styles.tabContainer}>
        {(['sensors', 'alerts', 'anomaly'] as TabType[]).map((tab) => (
          <TouchableOpacity
            key={tab}
            style={[styles.tab, activeTab === tab && styles.tabActive]}
            onPress={() => setActiveTab(tab)}
          >
            <Text style={[styles.tabText, activeTab === tab && styles.tabTextActive]}>
              {tab === 'sensors' && '센서'}
              {tab === 'alerts' && `알림 (${alerts?.length || 0})`}
              {tab === 'anomaly' && '이상탐지'}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      {/* 센서 탭 */}
      {activeTab === 'sensors' && (
        <>
          {/* 센서 상태 개요 */}
          <View style={styles.sensorOverview}>
            <View style={styles.overviewItem}>
              <Text style={styles.overviewValue}>
                {sensorData?.totalSensors || 24}
              </Text>
              <Text style={styles.overviewLabel}>전체</Text>
            </View>
            <View style={styles.overviewDivider} />
            <View style={styles.overviewItem}>
              <Text style={[styles.overviewValue, { color: '#10B981' }]}>
                {sensorData?.healthySensors || 22}
              </Text>
              <Text style={styles.overviewLabel}>정상</Text>
            </View>
            <View style={styles.overviewDivider} />
            <View style={styles.overviewItem}>
              <Text style={[styles.overviewValue, { color: '#F59E0B' }]}>
                {sensorData?.warningSensors || 1}
              </Text>
              <Text style={styles.overviewLabel}>주의</Text>
            </View>
            <View style={styles.overviewDivider} />
            <View style={styles.overviewItem}>
              <Text style={[styles.overviewValue, { color: '#EF4444' }]}>
                {sensorData?.errorSensors || 1}
              </Text>
              <Text style={styles.overviewLabel}>오류</Text>
            </View>
          </View>

          {/* 주요 센서 */}
          <View style={styles.sensorSection}>
            <Text style={styles.sectionTitle}>주요 센서</Text>
            <View style={styles.sensorGrid}>
              <SensorCard
                name="건조기 온도"
                value={sensorData?.dryerTemp || 85.2}
                unit="°C"
                status="normal"
                trend="stable"
                icon="🌡️"
              />
              <SensorCard
                name="입구 수분"
                value={sensorData?.inletMoisture || 75.5}
                unit="%"
                status="normal"
                trend="stable"
                icon="💧"
              />
              <SensorCard
                name="출구 수분"
                value={sensorData?.outletMoisture || 32.1}
                unit="%"
                status="normal"
                trend="decreasing"
                icon="💧"
              />
              <SensorCard
                name="송풍 압력"
                value={sensorData?.airPressure || 1.2}
                unit="bar"
                status="warning"
                trend="increasing"
                icon="💨"
              />
              <SensorCard
                name="전력 소비"
                value={sensorData?.powerConsumption || 42.8}
                unit="kW"
                status="normal"
                trend="stable"
                icon="⚡"
              />
              <SensorCard
                name="배기 온도"
                value={sensorData?.exhaustTemp || 65.3}
                unit="°C"
                status="normal"
                trend="stable"
                icon="🔥"
              />
            </View>
          </View>

          {/* 온도 트렌드 */}
          <View style={styles.chartSection}>
            <Text style={styles.sectionTitle}>온도 트렌드 (5분)</Text>
            <LineChart
              data={temperatureHistory}
              width={SCREEN_WIDTH - 48}
              height={180}
              chartConfig={{
                backgroundColor: '#1F2937',
                backgroundGradientFrom: '#1F2937',
                backgroundGradientTo: '#111827',
                decimalPlaces: 1,
                color: (opacity = 1) => `rgba(255, 255, 255, ${opacity})`,
                labelColor: (opacity = 1) => `rgba(156, 163, 175, ${opacity})`,
                propsForDots: {
                  r: '4',
                  strokeWidth: '2',
                  stroke: '#F59E0B',
                },
              }}
              bezier
              style={styles.chart}
            />
          </View>
        </>
      )}

      {/* 알림 탭 */}
      {activeTab === 'alerts' && (
        <View style={styles.alertsSection}>
          {(alerts || [
            {
              id: '1',
              type: 'warning',
              title: '송풍 압력 상승',
              message: '송풍 압력이 설정값보다 15% 높습니다.',
              time: '5분 전',
              acknowledged: false,
            },
            {
              id: '2',
              type: 'info',
              title: '모델 업데이트 완료',
              message: 'LSTM 모델이 v2.1.1로 업데이트되었습니다.',
              time: '15분 전',
              acknowledged: true,
            },
            {
              id: '3',
              type: 'success',
              title: '목표 수분함량 달성',
              message: '배치 #2024-001이 목표 수분함량에 도달했습니다.',
              time: '1시간 전',
              acknowledged: true,
            },
            {
              id: '4',
              type: 'error',
              title: '센서 연결 끊김',
              message: '온도 센서 T-05의 연결이 끊어졌습니다.',
              time: '2시간 전',
              acknowledged: false,
            },
          ]).map((alert) => (
            <AlertItem key={alert.id} alert={alert} />
          ))}
        </View>
      )}

      {/* 이상탐지 탭 */}
      {activeTab === 'anomaly' && (
        <>
          {/* 이상탐지 상태 */}
          <LinearGradient
            colors={
              anomalyData?.hasAnomaly
                ? ['#EF4444', '#B91C1C']
                : ['#10B981', '#047857']
            }
            style={styles.anomalyStatus}
          >
            <Text style={styles.anomalyIcon}>
              {anomalyData?.hasAnomaly ? '⚠️' : '✅'}
            </Text>
            <View>
              <Text style={styles.anomalyTitle}>
                {anomalyData?.hasAnomaly ? '이상 감지됨' : '정상 운영 중'}
              </Text>
              <Text style={styles.anomalySubtext}>
                마지막 검사: {anomalyData?.lastCheck || '방금 전'}
              </Text>
            </View>
          </LinearGradient>

          {/* 이상탐지 점수 */}
          <View style={styles.anomalyScores}>
            <Text style={styles.sectionTitle}>이상탐지 점수</Text>
            <View style={styles.scoreGrid}>
              <View style={styles.scoreItem}>
                <Text style={styles.scoreValue}>
                  {anomalyData?.overallScore || 0.12}
                </Text>
                <Text style={styles.scoreLabel}>종합 점수</Text>
                <View style={styles.scoreBar}>
                  <View
                    style={[
                      styles.scoreProgress,
                      {
                        width: `${(anomalyData?.overallScore || 0.12) * 100}%`,
                        backgroundColor: '#10B981',
                      },
                    ]}
                  />
                </View>
              </View>
              <View style={styles.scoreItem}>
                <Text style={styles.scoreValue}>
                  {anomalyData?.temperatureScore || 0.08}
                </Text>
                <Text style={styles.scoreLabel}>온도 이상도</Text>
                <View style={styles.scoreBar}>
                  <View
                    style={[
                      styles.scoreProgress,
                      {
                        width: `${(anomalyData?.temperatureScore || 0.08) * 100}%`,
                        backgroundColor: '#3B82F6',
                      },
                    ]}
                  />
                </View>
              </View>
              <View style={styles.scoreItem}>
                <Text style={styles.scoreValue}>
                  {anomalyData?.pressureScore || 0.35}
                </Text>
                <Text style={styles.scoreLabel}>압력 이상도</Text>
                <View style={styles.scoreBar}>
                  <View
                    style={[
                      styles.scoreProgress,
                      {
                        width: `${(anomalyData?.pressureScore || 0.35) * 100}%`,
                        backgroundColor: '#F59E0B',
                      },
                    ]}
                  />
                </View>
              </View>
              <View style={styles.scoreItem}>
                <Text style={styles.scoreValue}>
                  {anomalyData?.energyScore || 0.15}
                </Text>
                <Text style={styles.scoreLabel}>에너지 이상도</Text>
                <View style={styles.scoreBar}>
                  <View
                    style={[
                      styles.scoreProgress,
                      {
                        width: `${(anomalyData?.energyScore || 0.15) * 100}%`,
                        backgroundColor: '#8B5CF6',
                      },
                    ]}
                  />
                </View>
              </View>
            </View>
          </View>

          {/* 이상탐지 모델 정보 */}
          <View style={styles.modelInfo}>
            <Text style={styles.sectionTitle}>이상탐지 모델</Text>
            <View style={styles.modelGrid}>
              <View style={styles.modelItem}>
                <Text style={styles.modelLabel}>모델 유형</Text>
                <Text style={styles.modelValue}>Autoencoder</Text>
              </View>
              <View style={styles.modelItem}>
                <Text style={styles.modelLabel}>임계값</Text>
                <Text style={styles.modelValue}>0.5</Text>
              </View>
              <View style={styles.modelItem}>
                <Text style={styles.modelLabel}>정밀도</Text>
                <Text style={styles.modelValue}>97.2%</Text>
              </View>
              <View style={styles.modelItem}>
                <Text style={styles.modelLabel}>재현율</Text>
                <Text style={styles.modelValue}>95.8%</Text>
              </View>
            </View>
          </View>
        </>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#111827',
  },
  contentContainer: {
    padding: 16,
    paddingBottom: 32,
  },
  tabContainer: {
    flexDirection: 'row',
    backgroundColor: '#1F2937',
    borderRadius: 12,
    padding: 4,
    marginBottom: 16,
  },
  tab: {
    flex: 1,
    paddingVertical: 10,
    alignItems: 'center',
    borderRadius: 8,
  },
  tabActive: {
    backgroundColor: '#3B82F6',
  },
  tabText: {
    fontSize: 14,
    color: '#9CA3AF',
    fontWeight: '500',
  },
  tabTextActive: {
    color: '#FFFFFF',
  },
  sensorOverview: {
    flexDirection: 'row',
    backgroundColor: '#1F2937',
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  overviewItem: {
    flex: 1,
    alignItems: 'center',
  },
  overviewValue: {
    fontSize: 24,
    fontWeight: '700',
    color: '#FFFFFF',
  },
  overviewLabel: {
    fontSize: 12,
    color: '#9CA3AF',
    marginTop: 4,
  },
  overviewDivider: {
    width: 1,
    backgroundColor: '#374151',
    marginHorizontal: 8,
  },
  sensorSection: {
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
    marginBottom: 12,
  },
  sensorGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
  },
  chartSection: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
  },
  chart: {
    borderRadius: 12,
    marginTop: 8,
  },
  alertsSection: {
    gap: 12,
  },
  anomalyStatus: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: 16,
    padding: 20,
    gap: 16,
    marginBottom: 16,
  },
  anomalyIcon: {
    fontSize: 36,
  },
  anomalyTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  anomalySubtext: {
    fontSize: 12,
    color: 'rgba(255, 255, 255, 0.8)',
    marginTop: 2,
  },
  anomalyScores: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
  },
  scoreGrid: {
    gap: 16,
  },
  scoreItem: {
    backgroundColor: '#111827',
    borderRadius: 12,
    padding: 16,
  },
  scoreValue: {
    fontSize: 24,
    fontWeight: '700',
    color: '#FFFFFF',
  },
  scoreLabel: {
    fontSize: 12,
    color: '#9CA3AF',
    marginTop: 4,
    marginBottom: 12,
  },
  scoreBar: {
    height: 6,
    backgroundColor: '#374151',
    borderRadius: 3,
  },
  scoreProgress: {
    height: '100%',
    borderRadius: 3,
  },
  modelInfo: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
  },
  modelGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
  },
  modelItem: {
    width: '48%',
    backgroundColor: '#111827',
    borderRadius: 12,
    padding: 12,
    marginBottom: 12,
  },
  modelLabel: {
    fontSize: 11,
    color: '#9CA3AF',
    marginBottom: 4,
  },
  modelValue: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
  },
});
