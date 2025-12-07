// =============================================================================
// Dashboard Screen - Main Overview
// =============================================================================

import React from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  RefreshControl,
  TouchableOpacity,
  Dimensions,
} from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { LineChart } from 'react-native-chart-kit';
import { useQuery } from '@tanstack/react-query';

import { api } from '../services/api';
import { MetricCard } from '../components/MetricCard';
import { AlertBanner } from '../components/AlertBanner';
import { StatusIndicator } from '../components/StatusIndicator';

const { width: SCREEN_WIDTH } = Dimensions.get('window');

export function DashboardScreen() {
  // 실시간 상태 조회
  const { data: status, isLoading, refetch, isRefetching } = useQuery({
    queryKey: ['systemStatus'],
    queryFn: api.getSystemStatus,
    refetchInterval: 5000, // 5초마다 갱신
  });

  // 예측 데이터 조회
  const { data: predictions } = useQuery({
    queryKey: ['predictions'],
    queryFn: api.getLatestPredictions,
    refetchInterval: 10000,
  });

  // 차트 데이터
  const chartData = {
    labels: ['1h', '2h', '3h', '4h', '5h', '6h'],
    datasets: [
      {
        data: predictions?.moisture_history || [45, 42, 38, 35, 32, 30],
        color: (opacity = 1) => `rgba(59, 130, 246, ${opacity})`,
        strokeWidth: 2,
      },
    ],
  };

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.contentContainer}
      refreshControl={
        <RefreshControl
          refreshing={isRefetching}
          onRefresh={refetch}
          tintColor="#3B82F6"
        />
      }
    >
      {/* 상태 배너 */}
      <LinearGradient
        colors={['#1E3A8A', '#3B82F6']}
        start={{ x: 0, y: 0 }}
        end={{ x: 1, y: 1 }}
        style={styles.statusBanner}
      >
        <View style={styles.statusHeader}>
          <Text style={styles.statusTitle}>시스템 상태</Text>
          <StatusIndicator status={status?.system_health || 'healthy'} />
        </View>
        <Text style={styles.statusTime}>
          마지막 업데이트: {new Date().toLocaleTimeString('ko-KR')}
        </Text>
      </LinearGradient>

      {/* 알림 배너 */}
      {status?.active_alerts?.length > 0 && (
        <AlertBanner alerts={status.active_alerts} />
      )}

      {/* 핵심 지표 카드 */}
      <View style={styles.metricsGrid}>
        <MetricCard
          title="현재 수분함량"
          value={status?.current_moisture || 35.2}
          unit="%"
          trend={status?.moisture_trend || 'decreasing'}
          icon="💧"
          color="#3B82F6"
        />
        <MetricCard
          title="목표 수분함량"
          value={status?.target_moisture || 25.0}
          unit="%"
          icon="🎯"
          color="#10B981"
        />
        <MetricCard
          title="건조 온도"
          value={status?.drying_temperature || 85.5}
          unit="°C"
          trend={status?.temperature_trend || 'stable'}
          icon="🌡️"
          color="#F59E0B"
        />
        <MetricCard
          title="에너지 소비"
          value={status?.energy_consumption || 42.8}
          unit="kWh"
          trend={status?.energy_trend || 'decreasing'}
          icon="⚡"
          color="#8B5CF6"
        />
      </View>

      {/* 예측 차트 */}
      <View style={styles.chartContainer}>
        <Text style={styles.chartTitle}>수분함량 예측 (6시간)</Text>
        <LineChart
          data={chartData}
          width={SCREEN_WIDTH - 48}
          height={200}
          chartConfig={{
            backgroundColor: '#1F2937',
            backgroundGradientFrom: '#1F2937',
            backgroundGradientTo: '#111827',
            decimalPlaces: 1,
            color: (opacity = 1) => `rgba(255, 255, 255, ${opacity})`,
            labelColor: (opacity = 1) => `rgba(156, 163, 175, ${opacity})`,
            style: {
              borderRadius: 16,
            },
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

      {/* 빠른 액션 */}
      <View style={styles.quickActions}>
        <Text style={styles.sectionTitle}>빠른 실행</Text>
        <View style={styles.actionGrid}>
          <TouchableOpacity style={styles.actionButton}>
            <Text style={styles.actionIcon}>🔄</Text>
            <Text style={styles.actionText}>최적화 실행</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.actionButton}>
            <Text style={styles.actionIcon}>📊</Text>
            <Text style={styles.actionText}>리포트 생성</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.actionButton}>
            <Text style={styles.actionIcon}>🔧</Text>
            <Text style={styles.actionText}>수동 제어</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.actionButton}>
            <Text style={styles.actionIcon}>📱</Text>
            <Text style={styles.actionText}>알림 설정</Text>
          </TouchableOpacity>
        </View>
      </View>

      {/* 최근 이벤트 */}
      <View style={styles.recentEvents}>
        <Text style={styles.sectionTitle}>최근 이벤트</Text>
        {(status?.recent_events || [
          { time: '14:32', type: 'info', message: '최적화 완료 - 에너지 12% 절감' },
          { time: '13:45', type: 'warning', message: '수분함량 센서 보정 필요' },
          { time: '12:00', type: 'success', message: '목표 수분함량 달성' },
        ]).map((event, index) => (
          <View key={index} style={styles.eventItem}>
            <Text style={styles.eventTime}>{event.time}</Text>
            <View
              style={[
                styles.eventDot,
                { backgroundColor: getEventColor(event.type) },
              ]}
            />
            <Text style={styles.eventMessage}>{event.message}</Text>
          </View>
        ))}
      </View>
    </ScrollView>
  );
}

function getEventColor(type: string): string {
  switch (type) {
    case 'success':
      return '#10B981';
    case 'warning':
      return '#F59E0B';
    case 'error':
      return '#EF4444';
    default:
      return '#3B82F6';
  }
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
  statusBanner: {
    borderRadius: 16,
    padding: 20,
    marginBottom: 16,
  },
  statusHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  statusTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: '#FFFFFF',
  },
  statusTime: {
    fontSize: 12,
    color: 'rgba(255, 255, 255, 0.7)',
    marginTop: 8,
  },
  metricsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    marginBottom: 16,
  },
  chartContainer: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
  },
  chartTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
    marginBottom: 12,
  },
  chart: {
    borderRadius: 12,
  },
  quickActions: {
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
    marginBottom: 12,
  },
  actionGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
  },
  actionButton: {
    width: '48%',
    backgroundColor: '#1F2937',
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    marginBottom: 12,
  },
  actionIcon: {
    fontSize: 28,
    marginBottom: 8,
  },
  actionText: {
    fontSize: 13,
    color: '#9CA3AF',
  },
  recentEvents: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
  },
  eventItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#374151',
  },
  eventTime: {
    fontSize: 12,
    color: '#6B7280',
    width: 50,
  },
  eventDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginHorizontal: 12,
  },
  eventMessage: {
    fontSize: 14,
    color: '#D1D5DB',
    flex: 1,
  },
});
