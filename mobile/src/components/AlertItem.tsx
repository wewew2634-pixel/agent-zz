// =============================================================================
// AlertItem Component
// =============================================================================

import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';

interface Alert {
  id: string;
  type: 'info' | 'warning' | 'error' | 'success';
  title: string;
  message: string;
  time: string;
  acknowledged: boolean;
}

interface AlertItemProps {
  alert: Alert;
  onPress?: () => void;
}

export function AlertItem({ alert, onPress }: AlertItemProps) {
  const getTypeConfig = () => {
    switch (alert.type) {
      case 'success': return { color: '#10B981', icon: '✅' };
      case 'warning': return { color: '#F59E0B', icon: '⚠️' };
      case 'error': return { color: '#EF4444', icon: '🚨' };
      default: return { color: '#3B82F6', icon: 'ℹ️' };
    }
  };

  const config = getTypeConfig();

  return (
    <TouchableOpacity
      style={[styles.container, !alert.acknowledged && styles.unread]}
      onPress={onPress}
    >
      <View style={[styles.iconContainer, { backgroundColor: `${config.color}20` }]}>
        <Text style={styles.icon}>{config.icon}</Text>
      </View>
      <View style={styles.content}>
        <View style={styles.header}>
          <Text style={styles.title}>{alert.title}</Text>
          <Text style={styles.time}>{alert.time}</Text>
        </View>
        <Text style={styles.message} numberOfLines={2}>{alert.message}</Text>
      </View>
      {!alert.acknowledged && <View style={[styles.unreadDot, { backgroundColor: config.color }]} />}
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    backgroundColor: '#1F2937',
    borderRadius: 12,
    padding: 16,
    alignItems: 'flex-start',
  },
  unread: {
    backgroundColor: '#1F2937',
  },
  iconContainer: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  icon: {
    fontSize: 20,
  },
  content: {
    flex: 1,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  title: {
    fontSize: 14,
    fontWeight: '600',
    color: '#FFFFFF',
    flex: 1,
  },
  time: {
    fontSize: 12,
    color: '#6B7280',
    marginLeft: 8,
  },
  message: {
    fontSize: 13,
    color: '#9CA3AF',
    lineHeight: 18,
  },
  unreadDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginLeft: 8,
    marginTop: 4,
  },
});
