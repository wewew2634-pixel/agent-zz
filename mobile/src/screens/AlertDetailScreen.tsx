// =============================================================================
// Alert Detail Screen
// =============================================================================

import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { RootStackParamList } from '../navigation/RootNavigator';

type Props = NativeStackScreenProps<RootStackParamList, 'AlertDetail'>;

export function AlertDetailScreen({ route }: Props) {
  const { alertId } = route.params;

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Alert ID: {alertId}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#111827',
    padding: 16,
  },
  title: {
    fontSize: 18,
    color: '#FFFFFF',
  },
});
