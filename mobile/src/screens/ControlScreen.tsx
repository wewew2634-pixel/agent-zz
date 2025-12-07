// =============================================================================
// Control Screen - 제어 파라미터 조정
// =============================================================================

import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Switch,
  Alert,
} from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import * as Haptics from 'expo-haptics';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from '../services/api';
import { ControlSlider } from '../components/ControlSlider';
import { ControlModeCard } from '../components/ControlModeCard';

type ControlMode = 'auto' | 'semi-auto' | 'manual';

export function ControlScreen() {
  const queryClient = useQueryClient();

  const [mode, setMode] = useState<ControlMode>('auto');
  const [temperature, setTemperature] = useState(85);
  const [airflow, setAirflow] = useState(75);
  const [humidity, setHumidity] = useState(40);

  // 현재 설정 조회
  const { data: currentSettings } = useQuery({
    queryKey: ['controlSettings'],
    queryFn: api.getControlSettings,
  });

  // AI 권장값 조회
  const { data: aiRecommendation } = useQuery({
    queryKey: ['aiRecommendation'],
    queryFn: api.getAIRecommendation,
    refetchInterval: 30000,
  });

  // 설정 적용 mutation
  const applySettingsMutation = useMutation({
    mutationFn: api.applyControlSettings,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['controlSettings'] });
      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      Alert.alert('성공', '제어 설정이 적용되었습니다.');
    },
    onError: () => {
      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error);
      Alert.alert('오류', '설정 적용에 실패했습니다.');
    },
  });

  // AI 권장값 적용
  const applyAIRecommendation = () => {
    if (aiRecommendation) {
      setTemperature(aiRecommendation.temperature);
      setAirflow(aiRecommendation.airflow);
      setHumidity(aiRecommendation.humidity);
      Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
    }
  };

  // 설정 적용
  const handleApply = () => {
    applySettingsMutation.mutate({
      mode,
      temperature,
      airflow,
      humidity,
    });
  };

  // 비상 정지
  const handleEmergencyStop = () => {
    Alert.alert(
      '비상 정지',
      '정말로 비상 정지를 실행하시겠습니까?',
      [
        { text: '취소', style: 'cancel' },
        {
          text: '확인',
          style: 'destructive',
          onPress: () => {
            Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
            // api.emergencyStop();
          },
        },
      ]
    );
  };

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.contentContainer}
    >
      {/* 제어 모드 선택 */}
      <View style={styles.modeSection}>
        <Text style={styles.sectionTitle}>제어 모드</Text>
        <View style={styles.modeGrid}>
          <ControlModeCard
            title="자동"
            description="AI가 최적 제어"
            icon="🤖"
            isActive={mode === 'auto'}
            onPress={() => setMode('auto')}
          />
          <ControlModeCard
            title="반자동"
            description="AI 권장 + 수동 조정"
            icon="🎛️"
            isActive={mode === 'semi-auto'}
            onPress={() => setMode('semi-auto')}
          />
          <ControlModeCard
            title="수동"
            description="완전 수동 제어"
            icon="✋"
            isActive={mode === 'manual'}
            onPress={() => setMode('manual')}
          />
        </View>
      </View>

      {/* AI 권장값 배너 */}
      {mode !== 'auto' && aiRecommendation && (
        <TouchableOpacity
          style={styles.aiRecommendation}
          onPress={applyAIRecommendation}
        >
          <LinearGradient
            colors={['#3B82F6', '#8B5CF6']}
            start={{ x: 0, y: 0 }}
            end={{ x: 1, y: 0 }}
            style={styles.aiGradient}
          >
            <Text style={styles.aiIcon}>💡</Text>
            <View style={styles.aiContent}>
              <Text style={styles.aiTitle}>AI 권장값</Text>
              <Text style={styles.aiValues}>
                온도 {aiRecommendation.temperature}°C |
                풍량 {aiRecommendation.airflow}% |
                습도 {aiRecommendation.humidity}%
              </Text>
            </View>
            <Text style={styles.aiAction}>적용</Text>
          </LinearGradient>
        </TouchableOpacity>
      )}

      {/* 제어 파라미터 */}
      <View style={styles.controlSection}>
        <Text style={styles.sectionTitle}>제어 파라미터</Text>

        <ControlSlider
          label="건조 온도"
          value={temperature}
          min={50}
          max={120}
          unit="°C"
          icon="🌡️"
          color="#F59E0B"
          disabled={mode === 'auto'}
          onChange={setTemperature}
        />

        <ControlSlider
          label="송풍량"
          value={airflow}
          min={0}
          max={100}
          unit="%"
          icon="💨"
          color="#3B82F6"
          disabled={mode === 'auto'}
          onChange={setAirflow}
        />

        <ControlSlider
          label="목표 습도"
          value={humidity}
          min={20}
          max={80}
          unit="%"
          icon="💧"
          color="#10B981"
          disabled={mode === 'auto'}
          onChange={setHumidity}
        />
      </View>

      {/* 추가 설정 */}
      <View style={styles.additionalSettings}>
        <Text style={styles.sectionTitle}>추가 설정</Text>

        <View style={styles.settingItem}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>에너지 절약 모드</Text>
            <Text style={styles.settingDesc}>
              피크 시간대 에너지 사용량 제한
            </Text>
          </View>
          <Switch
            value={currentSettings?.energySavingMode || false}
            onValueChange={() => {}}
            trackColor={{ false: '#374151', true: '#10B981' }}
            thumbColor="#FFFFFF"
          />
        </View>

        <View style={styles.settingItem}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>자동 최적화</Text>
            <Text style={styles.settingDesc}>
              30분마다 자동으로 파라미터 최적화
            </Text>
          </View>
          <Switch
            value={currentSettings?.autoOptimize || true}
            onValueChange={() => {}}
            trackColor={{ false: '#374151', true: '#10B981' }}
            thumbColor="#FFFFFF"
          />
        </View>

        <View style={styles.settingItem}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>이상 자동 대응</Text>
            <Text style={styles.settingDesc}>
              이상 감지 시 자동으로 안전 모드 전환
            </Text>
          </View>
          <Switch
            value={currentSettings?.autoSafety || true}
            onValueChange={() => {}}
            trackColor={{ false: '#374151', true: '#10B981' }}
            thumbColor="#FFFFFF"
          />
        </View>
      </View>

      {/* 액션 버튼 */}
      <View style={styles.actionButtons}>
        <TouchableOpacity
          style={[styles.applyButton, applySettingsMutation.isPending && styles.buttonDisabled]}
          onPress={handleApply}
          disabled={applySettingsMutation.isPending}
        >
          <LinearGradient
            colors={['#10B981', '#047857']}
            start={{ x: 0, y: 0 }}
            end={{ x: 1, y: 0 }}
            style={styles.buttonGradient}
          >
            <Text style={styles.buttonText}>
              {applySettingsMutation.isPending ? '적용 중...' : '설정 적용'}
            </Text>
          </LinearGradient>
        </TouchableOpacity>

        <TouchableOpacity
          style={styles.emergencyButton}
          onPress={handleEmergencyStop}
        >
          <Text style={styles.emergencyIcon}>🚨</Text>
          <Text style={styles.emergencyText}>비상 정지</Text>
        </TouchableOpacity>
      </View>

      {/* 현재 상태 */}
      <View style={styles.currentStatus}>
        <Text style={styles.sectionTitle}>현재 상태</Text>
        <View style={styles.statusGrid}>
          <View style={styles.statusItem}>
            <Text style={styles.statusValue}>
              {currentSettings?.actualTemperature || 83.5}°C
            </Text>
            <Text style={styles.statusLabel}>실제 온도</Text>
          </View>
          <View style={styles.statusItem}>
            <Text style={styles.statusValue}>
              {currentSettings?.actualAirflow || 72}%
            </Text>
            <Text style={styles.statusLabel}>실제 풍량</Text>
          </View>
          <View style={styles.statusItem}>
            <Text style={styles.statusValue}>
              {currentSettings?.actualHumidity || 38}%
            </Text>
            <Text style={styles.statusLabel}>실제 습도</Text>
          </View>
          <View style={styles.statusItem}>
            <Text style={styles.statusValue}>
              {currentSettings?.energyNow || 42.5} kWh
            </Text>
            <Text style={styles.statusLabel}>현재 소비</Text>
          </View>
        </View>
      </View>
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
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
    marginBottom: 12,
  },
  modeSection: {
    marginBottom: 16,
  },
  modeGrid: {
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  aiRecommendation: {
    borderRadius: 12,
    overflow: 'hidden',
    marginBottom: 16,
  },
  aiGradient: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 16,
  },
  aiIcon: {
    fontSize: 24,
    marginRight: 12,
  },
  aiContent: {
    flex: 1,
  },
  aiTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  aiValues: {
    fontSize: 12,
    color: 'rgba(255, 255, 255, 0.8)',
    marginTop: 2,
  },
  aiAction: {
    fontSize: 14,
    fontWeight: '600',
    color: '#FFFFFF',
    backgroundColor: 'rgba(255, 255, 255, 0.2)',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  controlSection: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
  },
  additionalSettings: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
  },
  settingItem: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#374151',
  },
  settingInfo: {
    flex: 1,
    marginRight: 16,
  },
  settingLabel: {
    fontSize: 14,
    color: '#FFFFFF',
    fontWeight: '500',
  },
  settingDesc: {
    fontSize: 12,
    color: '#9CA3AF',
    marginTop: 2,
  },
  actionButtons: {
    flexDirection: 'row',
    gap: 12,
    marginBottom: 16,
  },
  applyButton: {
    flex: 1,
    borderRadius: 12,
    overflow: 'hidden',
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  buttonGradient: {
    paddingVertical: 16,
    alignItems: 'center',
  },
  buttonText: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  emergencyButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#EF4444',
    borderRadius: 12,
    paddingVertical: 16,
    paddingHorizontal: 20,
    gap: 8,
  },
  emergencyIcon: {
    fontSize: 18,
  },
  emergencyText: {
    fontSize: 14,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  currentStatus: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
  },
  statusGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
  },
  statusItem: {
    width: '48%',
    backgroundColor: '#111827',
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    marginBottom: 12,
  },
  statusValue: {
    fontSize: 18,
    fontWeight: '700',
    color: '#3B82F6',
    marginBottom: 4,
  },
  statusLabel: {
    fontSize: 12,
    color: '#9CA3AF',
  },
});
