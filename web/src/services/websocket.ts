/**
 * KAIST Sludge AI Dashboard - WebSocket Service
 * 실시간 데이터 스트리밍
 */

import { io, Socket } from 'socket.io-client';
import type { SensorData, AnomalyResult, Alert, ControlAction } from '@/types';

// ============================================================
// Types
// ============================================================

type MessageHandler<T> = (data: T) => void;

interface WebSocketHandlers {
  onSensorData?: MessageHandler<SensorData>;
  onPrediction?: MessageHandler<{ moisture: number; confidence: number }>;
  onAnomaly?: MessageHandler<AnomalyResult>;
  onAlert?: MessageHandler<Alert>;
  onControl?: MessageHandler<ControlAction>;
  onConnect?: () => void;
  onDisconnect?: () => void;
  onError?: (error: Error) => void;
}

// ============================================================
// WebSocket Manager
// ============================================================

class WebSocketManager {
  private socket: Socket | null = null;
  private handlers: WebSocketHandlers = {};
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;
  private reconnectDelay = 1000;
  private isConnected = false;

  /**
   * WebSocket 연결
   */
  connect(handlers: WebSocketHandlers): void {
    const WS_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';
    this.handlers = handlers;

    // 이미 연결되어 있으면 무시
    if (this.socket?.connected) {
      return;
    }

    this.socket = io(WS_URL, {
      path: '/ws/realtime',
      transports: ['websocket', 'polling'],
      autoConnect: true,
      reconnection: true,
      reconnectionAttempts: this.maxReconnectAttempts,
      reconnectionDelay: this.reconnectDelay,
      timeout: 10000,
    });

    this.setupEventListeners();
  }

  /**
   * 이벤트 리스너 설정
   */
  private setupEventListeners(): void {
    if (!this.socket) return;

    // 연결 성공
    this.socket.on('connect', () => {
      console.log('[WebSocket] Connected');
      this.isConnected = true;
      this.reconnectAttempts = 0;
      this.handlers.onConnect?.();

      // 구독 요청
      this.subscribe(['sensor_data', 'prediction', 'anomaly', 'alert', 'control']);
    });

    // 연결 해제
    this.socket.on('disconnect', (reason) => {
      console.log('[WebSocket] Disconnected:', reason);
      this.isConnected = false;
      this.handlers.onDisconnect?.();
    });

    // 연결 에러
    this.socket.on('connect_error', (error) => {
      console.error('[WebSocket] Connection error:', error);
      this.reconnectAttempts++;
      this.handlers.onError?.(error);

      if (this.reconnectAttempts >= this.maxReconnectAttempts) {
        console.error('[WebSocket] Max reconnect attempts reached');
        this.disconnect();
      }
    });

    // 센서 데이터
    this.socket.on('sensor_data', (data: SensorData) => {
      this.handlers.onSensorData?.(data);
    });

    // 예측 결과
    this.socket.on('prediction', (data: { moisture: number; confidence: number }) => {
      this.handlers.onPrediction?.(data);
    });

    // 이상 탐지
    this.socket.on('anomaly', (data: AnomalyResult) => {
      this.handlers.onAnomaly?.(data);
    });

    // 알림
    this.socket.on('alert', (data: Alert) => {
      this.handlers.onAlert?.(data);
    });

    // 제어 명령
    this.socket.on('control', (data: ControlAction) => {
      this.handlers.onControl?.(data);
    });

    // Ping/Pong (연결 유지)
    this.socket.on('ping', () => {
      this.socket?.emit('pong');
    });
  }

  /**
   * 채널 구독
   */
  subscribe(channels: string[]): void {
    if (!this.socket?.connected) {
      console.warn('[WebSocket] Not connected, cannot subscribe');
      return;
    }

    this.socket.emit('subscribe', { channels });
  }

  /**
   * 채널 구독 해제
   */
  unsubscribe(channels: string[]): void {
    if (!this.socket?.connected) return;
    this.socket.emit('unsubscribe', { channels });
  }

  /**
   * 메시지 전송
   */
  send(event: string, data: unknown): void {
    if (!this.socket?.connected) {
      console.warn('[WebSocket] Not connected, cannot send');
      return;
    }

    this.socket.emit(event, data);
  }

  /**
   * 연결 해제
   */
  disconnect(): void {
    if (this.socket) {
      this.socket.removeAllListeners();
      this.socket.disconnect();
      this.socket = null;
    }
    this.isConnected = false;
    this.reconnectAttempts = 0;
  }

  /**
   * 연결 상태 확인
   */
  getConnectionStatus(): boolean {
    return this.isConnected;
  }

  /**
   * 재연결
   */
  reconnect(): void {
    this.disconnect();
    this.connect(this.handlers);
  }
}

// 싱글톤 인스턴스
export const wsManager = new WebSocketManager();

// ============================================================
// React Hook for WebSocket
// ============================================================

import { useEffect, useCallback, useState } from 'react';

export function useWebSocket(handlers: WebSocketHandlers) {
  const [isConnected, setIsConnected] = useState(false);

  const connect = useCallback(() => {
    wsManager.connect({
      ...handlers,
      onConnect: () => {
        setIsConnected(true);
        handlers.onConnect?.();
      },
      onDisconnect: () => {
        setIsConnected(false);
        handlers.onDisconnect?.();
      },
    });
  }, [handlers]);

  const disconnect = useCallback(() => {
    wsManager.disconnect();
    setIsConnected(false);
  }, []);

  useEffect(() => {
    connect();
    return () => disconnect();
  }, [connect, disconnect]);

  return {
    isConnected,
    reconnect: wsManager.reconnect.bind(wsManager),
    send: wsManager.send.bind(wsManager),
    subscribe: wsManager.subscribe.bind(wsManager),
    unsubscribe: wsManager.unsubscribe.bind(wsManager),
  };
}

export default wsManager;
