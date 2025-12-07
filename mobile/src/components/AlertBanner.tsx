// =============================================================================
// AlertBanner Component
// =============================================================================

import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';

interface Alert {
  id: string;
  type: 'info' | 'warning' | 'error' | 'success';
  title: string;
  message: string;
}

interface AlertBannerProps {
  alerts: Alert[];
}

export function AlertBanner({ alerts }: AlertBannerProps) {
  const criticalAlerts = alerts.filter((a) => a.type === 'error' || a.type === 'warning');

  if (criticalAlerts.length === 0) return null;

  const primaryAlert = criticalAlerts[0];
  const alertColor = primaryAlert.type === 'error' ? '#EF4444' : '#F59E0B';

  return (
    <TouchableOpacity style={[styles.container, { backgroundColor: alertColor }]}>
      <Text style={styles.icon}>
        {primaryAlert.type === 'error' ? '🚨' : '⚠️'}
      </Text>
      <View style={styles.content}>
        <Text style={styles.title}>{primaryAlert.title}</Text>
        <Text style={styles.message} numberOfLines={1}>
          {primaryAlert.message}
        </Text>
      </View>
      {criticalAlerts.length > 1 && (
        <View style={styles.badge}>
          <Text style={styles.badgeText}>+{criticalAlerts.length - 1}</Text>
        </View>
      )}
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  icon: {
    fontSize: 24,
    marginRight: 12,
  },
  content: {
    flex: 1,
  },
  title: {
    fontSize: 14,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  message: {
    fontSize: 12,
    color: 'rgba(255, 255, 255, 0.8)',
    marginTop: 2,
  },
  badge: {
    backgroundColor: 'rgba(0, 0, 0, 0.2)',
    borderRadius: 12,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  badgeText: {
    fontSize: 12,
    fontWeight: '600',
    color: '#FFFFFF',
  },
});
