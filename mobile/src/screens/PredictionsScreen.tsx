// =============================================================================
// Predictions Screen - AI 예측 결과 조회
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
import { LineChart, BarChart } from 'react-native-chart-kit';
import { useQuery } from '@tanstack/react-query';

import { api } from '../services/api';
import { PredictionCard } from '../components/PredictionCard';

const { width: SCREEN_WIDTH } = Dimensions.get('window');

type TimeRange = '1h' | '6h' | '24h' | '7d';

export function PredictionsScreen() {
  const [timeRange, setTimeRange] = useState<TimeRange>('6h');

  const { data: predictions } = useQuery({
    queryKey: ['predictions', timeRange],
    queryFn: () => api.getPredictions(timeRange),
    refetchInterval: 30000,
  });

  const { data: modelMetrics } = useQuery({
    queryKey: ['modelMetrics'],
    queryFn: api.getModelMetrics,
  });

  // 수분함량 예측 차트 데이터
  const moistureChartData = {
    labels: predictions?.timestamps || ['0h', '1h', '2h', '3h', '4h', '5h', '6h'],
    datasets: [
      {
        data: predictions?.moisture_predictions || [35, 33, 31, 29, 27, 26, 25],
        color: (opacity = 1) => `rgba(59, 130, 246, ${opacity})`,
        strokeWidth: 2,
      },
      {
        data: predictions?.moisture_upper_bound || [37, 35, 33, 31, 29, 28, 27],
        color: (opacity = 1) => `rgba(59, 130, 246, ${opacity * 0.3})`,
        strokeWidth: 1,
      },
      {
        data: predictions?.moisture_lower_bound || [33, 31, 29, 27, 25, 24, 23],
        color: (opacity = 1) => `rgba(59, 130, 246, ${opacity * 0.3})`,
        strokeWidth: 1,
      },
    ],
  };

  // 에너지 예측 차트 데이터
  const energyChartData = {
    labels: ['현재', '+1h', '+2h', '+3h', '+4h', '+5h', '+6h'],
    datasets: [
      {
        data: predictions?.energy_predictions || [45, 42, 38, 35, 33, 30, 28],
      },
    ],
  };

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.contentContainer}
    >
      {/* 시간 범위 선택 */}
      <View style={styles.timeRangeContainer}>
        {(['1h', '6h', '24h', '7d'] as TimeRange[]).map((range) => (
          <TouchableOpacity
            key={range}
            style={[
              styles.timeRangeButton,
              timeRange === range && styles.timeRangeButtonActive,
            ]}
            onPress={() => setTimeRange(range)}
          >
            <Text
              style={[
                styles.timeRangeText,
                timeRange === range && styles.timeRangeTextActive,
              ]}
            >
              {range}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      {/* 핵심 예측 카드 */}
      <View style={styles.predictionCards}>
        <PredictionCard
          title="예상 완료 시간"
          value={predictions?.completion_time || '2시간 35분'}
          subtext="목표 수분함량 25% 기준"
          icon="⏱️"
          gradient={['#3B82F6', '#1E40AF']}
        />
        <PredictionCard
          title="예상 에너지 소비"
          value={`${predictions?.total_energy || 156.8} kWh`}
          subtext="현재 대비 15% 절감 예상"
          icon="⚡"
          gradient={['#10B981', '#047857']}
        />
        <PredictionCard
          title="최적 건조 온도"
          value={`${predictions?.optimal_temperature || 82}°C`}
          subtext="AI 권장 설정값"
          icon="🌡️"
          gradient={['#F59E0B', '#D97706']}
        />
        <PredictionCard
          title="예측 정확도"
          value={`${predictions?.accuracy || 96.5}%`}
          subtext="MAPE 기준"
          icon="🎯"
          gradient={['#8B5CF6', '#6D28D9']}
        />
      </View>

      {/* 수분함량 예측 차트 */}
      <View style={styles.chartSection}>
        <View style={styles.chartHeader}>
          <Text style={styles.chartTitle}>수분함량 예측</Text>
          <View style={styles.legendContainer}>
            <View style={styles.legendItem}>
              <View style={[styles.legendDot, { backgroundColor: '#3B82F6' }]} />
              <Text style={styles.legendText}>예측값</Text>
            </View>
            <View style={styles.legendItem}>
              <View style={[styles.legendDot, { backgroundColor: 'rgba(59, 130, 246, 0.3)' }]} />
              <Text style={styles.legendText}>신뢰구간</Text>
            </View>
          </View>
        </View>
        <LineChart
          data={moistureChartData}
          width={SCREEN_WIDTH - 48}
          height={220}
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
              stroke: '#3B82F6',
            },
          }}
          bezier
          style={styles.chart}
        />
      </View>

      {/* 에너지 소비 예측 */}
      <View style={styles.chartSection}>
        <Text style={styles.chartTitle}>시간별 에너지 소비 예측 (kWh)</Text>
        <BarChart
          data={energyChartData}
          width={SCREEN_WIDTH - 48}
          height={200}
          yAxisLabel=""
          yAxisSuffix=""
          chartConfig={{
            backgroundColor: '#1F2937',
            backgroundGradientFrom: '#1F2937',
            backgroundGradientTo: '#111827',
            decimalPlaces: 0,
            color: (opacity = 1) => `rgba(16, 185, 129, ${opacity})`,
            labelColor: (opacity = 1) => `rgba(156, 163, 175, ${opacity})`,
            barPercentage: 0.6,
          }}
          style={styles.chart}
        />
      </View>

      {/* 모델 성능 지표 */}
      <View style={styles.metricsSection}>
        <Text style={styles.sectionTitle}>AI 모델 성능</Text>
        <View style={styles.metricsGrid}>
          <View style={styles.metricItem}>
            <Text style={styles.metricValue}>
              {modelMetrics?.lstm_mape || 3.2}%
            </Text>
            <Text style={styles.metricLabel}>LSTM MAPE</Text>
          </View>
          <View style={styles.metricItem}>
            <Text style={styles.metricValue}>
              {modelMetrics?.inference_time || 8.5}ms
            </Text>
            <Text style={styles.metricLabel}>추론 시간</Text>
          </View>
          <View style={styles.metricItem}>
            <Text style={styles.metricValue}>
              {modelMetrics?.model_version || 'v2.1.0'}
            </Text>
            <Text style={styles.metricLabel}>모델 버전</Text>
          </View>
          <View style={styles.metricItem}>
            <Text style={styles.metricValue}>
              {modelMetrics?.last_update || '2분 전'}
            </Text>
            <Text style={styles.metricLabel}>마지막 학습</Text>
          </View>
        </View>
      </View>

      {/* What-if 분석 버튼 */}
      <TouchableOpacity style={styles.whatIfButton}>
        <LinearGradient
          colors={['#8B5CF6', '#6D28D9']}
          start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 0 }}
          style={styles.whatIfGradient}
        >
          <Text style={styles.whatIfIcon}>🔬</Text>
          <View>
            <Text style={styles.whatIfTitle}>What-if 시뮬레이션</Text>
            <Text style={styles.whatIfSubtext}>
              파라미터 변경 시 예측 결과 확인
            </Text>
          </View>
        </LinearGradient>
      </TouchableOpacity>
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
  timeRangeContainer: {
    flexDirection: 'row',
    backgroundColor: '#1F2937',
    borderRadius: 12,
    padding: 4,
    marginBottom: 16,
  },
  timeRangeButton: {
    flex: 1,
    paddingVertical: 10,
    alignItems: 'center',
    borderRadius: 8,
  },
  timeRangeButtonActive: {
    backgroundColor: '#3B82F6',
  },
  timeRangeText: {
    fontSize: 14,
    color: '#9CA3AF',
    fontWeight: '500',
  },
  timeRangeTextActive: {
    color: '#FFFFFF',
  },
  predictionCards: {
    marginBottom: 16,
  },
  chartSection: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
  },
  chartHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  chartTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  legendContainer: {
    flexDirection: 'row',
    gap: 12,
  },
  legendItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  legendDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  legendText: {
    fontSize: 11,
    color: '#9CA3AF',
  },
  chart: {
    borderRadius: 12,
    marginVertical: 8,
  },
  metricsSection: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
    marginBottom: 16,
  },
  metricsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
  },
  metricItem: {
    width: '48%',
    backgroundColor: '#111827',
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    marginBottom: 12,
  },
  metricValue: {
    fontSize: 20,
    fontWeight: '700',
    color: '#3B82F6',
    marginBottom: 4,
  },
  metricLabel: {
    fontSize: 12,
    color: '#9CA3AF',
  },
  whatIfButton: {
    borderRadius: 16,
    overflow: 'hidden',
  },
  whatIfGradient: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 20,
    gap: 16,
  },
  whatIfIcon: {
    fontSize: 32,
  },
  whatIfTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  whatIfSubtext: {
    fontSize: 12,
    color: 'rgba(255, 255, 255, 0.7)',
    marginTop: 2,
  },
});
