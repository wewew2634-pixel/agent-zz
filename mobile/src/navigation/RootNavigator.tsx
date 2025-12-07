// =============================================================================
// Root Navigator - Tab-based Navigation
// =============================================================================

import React from 'react';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { View, Text, StyleSheet } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';

// Screens
import { DashboardScreen } from '../screens/DashboardScreen';
import { PredictionsScreen } from '../screens/PredictionsScreen';
import { ControlScreen } from '../screens/ControlScreen';
import { MonitoringScreen } from '../screens/MonitoringScreen';
import { SettingsScreen } from '../screens/SettingsScreen';
import { AlertDetailScreen } from '../screens/AlertDetailScreen';

// Types
export type RootTabParamList = {
  Dashboard: undefined;
  Predictions: undefined;
  Control: undefined;
  Monitoring: undefined;
  Settings: undefined;
};

export type RootStackParamList = {
  Main: undefined;
  AlertDetail: { alertId: string };
};

const Tab = createBottomTabNavigator<RootTabParamList>();
const Stack = createNativeStackNavigator<RootStackParamList>();

// Custom Tab Bar Icon Component
const TabIcon = ({ name, focused }: { name: string; focused: boolean }) => {
  const icons: Record<string, string> = {
    Dashboard: '📊',
    Predictions: '🔮',
    Control: '🎛️',
    Monitoring: '👁️',
    Settings: '⚙️',
  };

  return (
    <View style={[styles.iconContainer, focused && styles.iconContainerActive]}>
      <Text style={styles.iconEmoji}>{icons[name]}</Text>
      {focused && (
        <LinearGradient
          colors={['#3B82F6', '#8B5CF6']}
          start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 0 }}
          style={styles.activeIndicator}
        />
      )}
    </View>
  );
};

// Tab Navigator
function TabNavigator() {
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        tabBarIcon: ({ focused }) => (
          <TabIcon name={route.name} focused={focused} />
        ),
        tabBarLabel: ({ focused }) => (
          <Text style={[styles.tabLabel, focused && styles.tabLabelActive]}>
            {route.name}
          </Text>
        ),
        tabBarStyle: styles.tabBar,
        headerStyle: styles.header,
        headerTitleStyle: styles.headerTitle,
        headerTintColor: '#FFFFFF',
      })}
    >
      <Tab.Screen
        name="Dashboard"
        component={DashboardScreen}
        options={{ title: '대시보드' }}
      />
      <Tab.Screen
        name="Predictions"
        component={PredictionsScreen}
        options={{ title: '예측' }}
      />
      <Tab.Screen
        name="Control"
        component={ControlScreen}
        options={{ title: '제어' }}
      />
      <Tab.Screen
        name="Monitoring"
        component={MonitoringScreen}
        options={{ title: '모니터링' }}
      />
      <Tab.Screen
        name="Settings"
        component={SettingsScreen}
        options={{ title: '설정' }}
      />
    </Tab.Navigator>
  );
}

// Root Stack Navigator
export function RootNavigator() {
  return (
    <Stack.Navigator
      screenOptions={{
        headerShown: false,
      }}
    >
      <Stack.Screen name="Main" component={TabNavigator} />
      <Stack.Screen
        name="AlertDetail"
        component={AlertDetailScreen}
        options={{
          headerShown: true,
          title: '알림 상세',
          headerStyle: styles.header,
          headerTintColor: '#FFFFFF',
        }}
      />
    </Stack.Navigator>
  );
}

const styles = StyleSheet.create({
  tabBar: {
    backgroundColor: '#1F2937',
    borderTopColor: '#374151',
    borderTopWidth: 1,
    height: 85,
    paddingTop: 8,
    paddingBottom: 20,
  },
  tabLabel: {
    fontSize: 11,
    color: '#9CA3AF',
    marginTop: 4,
  },
  tabLabelActive: {
    color: '#3B82F6',
    fontWeight: '600',
  },
  header: {
    backgroundColor: '#111827',
  },
  headerTitle: {
    color: '#FFFFFF',
    fontSize: 18,
    fontWeight: '600',
  },
  iconContainer: {
    alignItems: 'center',
    justifyContent: 'center',
    width: 40,
    height: 40,
  },
  iconContainerActive: {
    transform: [{ scale: 1.1 }],
  },
  iconEmoji: {
    fontSize: 24,
  },
  activeIndicator: {
    position: 'absolute',
    bottom: -4,
    width: 20,
    height: 3,
    borderRadius: 2,
  },
});
