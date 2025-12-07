// =============================================================================
// Settings Screen - 앱 설정
// =============================================================================

import React from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Switch,
} from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';

import { useSettingsStore } from '../store/settingsStore';

export function SettingsScreen() {
  const {
    notifications,
    darkMode,
    autoRefresh,
    refreshInterval,
    hapticFeedback,
    setNotifications,
    setDarkMode,
    setAutoRefresh,
    setHapticFeedback,
  } = useSettingsStore();

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.contentContainer}
    >
      {/* 프로필 */}
      <View style={styles.profileSection}>
        <LinearGradient
          colors={['#3B82F6', '#8B5CF6']}
          style={styles.profileAvatar}
        >
          <Text style={styles.profileInitial}>K</Text>
        </LinearGradient>
        <View style={styles.profileInfo}>
          <Text style={styles.profileName}>KAIST 운영자</Text>
          <Text style={styles.profileEmail}>operator@kaist.ac.kr</Text>
        </View>
        <TouchableOpacity style={styles.editButton}>
          <Text style={styles.editButtonText}>편집</Text>
        </TouchableOpacity>
      </View>

      {/* 알림 설정 */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>알림</Text>

        <View style={styles.settingItem}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>푸시 알림</Text>
            <Text style={styles.settingDesc}>중요 이벤트 알림 받기</Text>
          </View>
          <Switch
            value={notifications.push}
            onValueChange={(value) => setNotifications({ ...notifications, push: value })}
            trackColor={{ false: '#374151', true: '#3B82F6' }}
            thumbColor="#FFFFFF"
          />
        </View>

        <View style={styles.settingItem}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>이상 감지 알림</Text>
            <Text style={styles.settingDesc}>이상 감지 시 즉시 알림</Text>
          </View>
          <Switch
            value={notifications.anomaly}
            onValueChange={(value) => setNotifications({ ...notifications, anomaly: value })}
            trackColor={{ false: '#374151', true: '#3B82F6' }}
            thumbColor="#FFFFFF"
          />
        </View>

        <View style={styles.settingItem}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>일일 리포트</Text>
            <Text style={styles.settingDesc}>매일 오전 9시 요약 리포트</Text>
          </View>
          <Switch
            value={notifications.dailyReport}
            onValueChange={(value) => setNotifications({ ...notifications, dailyReport: value })}
            trackColor={{ false: '#374151', true: '#3B82F6' }}
            thumbColor="#FFFFFF"
          />
        </View>
      </View>

      {/* 앱 설정 */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>앱 설정</Text>

        <View style={styles.settingItem}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>다크 모드</Text>
            <Text style={styles.settingDesc}>어두운 테마 사용</Text>
          </View>
          <Switch
            value={darkMode}
            onValueChange={setDarkMode}
            trackColor={{ false: '#374151', true: '#3B82F6' }}
            thumbColor="#FFFFFF"
          />
        </View>

        <View style={styles.settingItem}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>자동 새로고침</Text>
            <Text style={styles.settingDesc}>데이터 자동 갱신</Text>
          </View>
          <Switch
            value={autoRefresh}
            onValueChange={setAutoRefresh}
            trackColor={{ false: '#374151', true: '#3B82F6' }}
            thumbColor="#FFFFFF"
          />
        </View>

        <View style={styles.settingItem}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>햅틱 피드백</Text>
            <Text style={styles.settingDesc}>터치 시 진동 피드백</Text>
          </View>
          <Switch
            value={hapticFeedback}
            onValueChange={setHapticFeedback}
            trackColor={{ false: '#374151', true: '#3B82F6' }}
            thumbColor="#FFFFFF"
          />
        </View>

        <TouchableOpacity style={styles.settingItemArrow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>새로고침 간격</Text>
            <Text style={styles.settingDesc}>{refreshInterval}초</Text>
          </View>
          <Text style={styles.arrowIcon}>›</Text>
        </TouchableOpacity>

        <TouchableOpacity style={styles.settingItemArrow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>언어</Text>
            <Text style={styles.settingDesc}>한국어</Text>
          </View>
          <Text style={styles.arrowIcon}>›</Text>
        </TouchableOpacity>
      </View>

      {/* 서버 연결 */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>서버 연결</Text>

        <TouchableOpacity style={styles.settingItemArrow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>API 서버</Text>
            <Text style={styles.settingDesc}>api.sludge-ai.kaist.ac.kr</Text>
          </View>
          <View style={styles.connectionStatus}>
            <View style={styles.connectionDot} />
            <Text style={styles.connectionText}>연결됨</Text>
          </View>
        </TouchableOpacity>

        <TouchableOpacity style={styles.settingItemArrow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>WebSocket</Text>
            <Text style={styles.settingDesc}>실시간 데이터 스트림</Text>
          </View>
          <View style={styles.connectionStatus}>
            <View style={styles.connectionDot} />
            <Text style={styles.connectionText}>활성</Text>
          </View>
        </TouchableOpacity>

        <TouchableOpacity style={styles.settingItemArrow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>Edge 디바이스</Text>
            <Text style={styles.settingDesc}>3개 연결됨</Text>
          </View>
          <Text style={styles.arrowIcon}>›</Text>
        </TouchableOpacity>
      </View>

      {/* 정보 */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>정보</Text>

        <TouchableOpacity style={styles.settingItemArrow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>앱 버전</Text>
            <Text style={styles.settingDesc}>1.0.0 (빌드 100)</Text>
          </View>
          <Text style={styles.arrowIcon}>›</Text>
        </TouchableOpacity>

        <TouchableOpacity style={styles.settingItemArrow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>개인정보 처리방침</Text>
          </View>
          <Text style={styles.arrowIcon}>›</Text>
        </TouchableOpacity>

        <TouchableOpacity style={styles.settingItemArrow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>서비스 이용약관</Text>
          </View>
          <Text style={styles.arrowIcon}>›</Text>
        </TouchableOpacity>

        <TouchableOpacity style={styles.settingItemArrow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>오픈소스 라이선스</Text>
          </View>
          <Text style={styles.arrowIcon}>›</Text>
        </TouchableOpacity>
      </View>

      {/* 로그아웃 */}
      <TouchableOpacity style={styles.logoutButton}>
        <Text style={styles.logoutText}>로그아웃</Text>
      </TouchableOpacity>

      {/* 앱 정보 */}
      <View style={styles.appInfo}>
        <Text style={styles.appInfoText}>KAIST AI Sludge Drying Optimization</Text>
        <Text style={styles.appInfoText}>© 2024 KAIST. All rights reserved.</Text>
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
  profileSection: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
  },
  profileAvatar: {
    width: 56,
    height: 56,
    borderRadius: 28,
    alignItems: 'center',
    justifyContent: 'center',
  },
  profileInitial: {
    fontSize: 24,
    fontWeight: '700',
    color: '#FFFFFF',
  },
  profileInfo: {
    flex: 1,
    marginLeft: 16,
  },
  profileName: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  profileEmail: {
    fontSize: 13,
    color: '#9CA3AF',
    marginTop: 2,
  },
  editButton: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    backgroundColor: '#374151',
    borderRadius: 8,
  },
  editButtonText: {
    fontSize: 13,
    color: '#FFFFFF',
    fontWeight: '500',
  },
  section: {
    backgroundColor: '#1F2937',
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: '#9CA3AF',
    marginBottom: 12,
    textTransform: 'uppercase',
  },
  settingItem: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#374151',
  },
  settingItemArrow: {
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
    fontSize: 15,
    color: '#FFFFFF',
  },
  settingDesc: {
    fontSize: 13,
    color: '#6B7280',
    marginTop: 2,
  },
  arrowIcon: {
    fontSize: 20,
    color: '#6B7280',
  },
  connectionStatus: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  connectionDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: '#10B981',
  },
  connectionText: {
    fontSize: 13,
    color: '#10B981',
  },
  logoutButton: {
    backgroundColor: '#EF4444',
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    marginBottom: 24,
  },
  logoutText: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  appInfo: {
    alignItems: 'center',
  },
  appInfoText: {
    fontSize: 12,
    color: '#6B7280',
    marginBottom: 4,
  },
});
