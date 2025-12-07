'use client';

import { useState, useEffect } from 'react';
import { Bell, Search, User, Moon, Sun, Wifi, WifiOff, RefreshCw } from 'lucide-react';
import { format } from 'date-fns';
import { ko } from 'date-fns/locale';
import { clsx } from 'clsx';

export function Header() {
  const [currentTime, setCurrentTime] = useState(new Date());
  const [isDark, setIsDark] = useState(false);
  const [isConnected, setIsConnected] = useState(true);
  const [unreadAlerts, setUnreadAlerts] = useState(3);

  // 시간 업데이트
  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date());
    }, 1000);

    return () => clearInterval(timer);
  }, []);

  // 다크모드 토글
  const toggleDarkMode = () => {
    setIsDark(!isDark);
    document.documentElement.classList.toggle('dark');
  };

  return (
    <header className="header h-16 flex items-center justify-between px-6">
      {/* 왼쪽: 검색 */}
      <div className="flex items-center gap-4">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
          <input
            type="text"
            placeholder="검색..."
            className="w-64 pl-10 pr-4 py-2 text-sm bg-muted rounded-lg border-none focus:ring-2 focus:ring-primary-500 focus:outline-none"
          />
        </div>
      </div>

      {/* 가운데: 시간 및 상태 */}
      <div className="flex items-center gap-6">
        {/* 연결 상태 */}
        <div
          className={clsx(
            'connection-indicator',
            isConnected ? 'connected' : 'disconnected'
          )}
        >
          <span className="dot" />
          <span className="text-muted-foreground">
            {isConnected ? '실시간 연결됨' : '연결 끊김'}
          </span>
          {isConnected ? (
            <Wifi className="w-4 h-4 text-success-500" />
          ) : (
            <WifiOff className="w-4 h-4 text-danger-500" />
          )}
        </div>

        {/* 현재 시간 */}
        <div className="text-sm text-muted-foreground font-numeric">
          {format(currentTime, 'yyyy년 MM월 dd일 (EEE) HH:mm:ss', { locale: ko })}
        </div>
      </div>

      {/* 오른쪽: 액션 버튼들 */}
      <div className="flex items-center gap-2">
        {/* 새로고침 */}
        <button
          className="p-2 rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
          title="새로고침"
        >
          <RefreshCw className="w-5 h-5" />
        </button>

        {/* 다크모드 토글 */}
        <button
          onClick={toggleDarkMode}
          className="p-2 rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
          title={isDark ? '라이트 모드' : '다크 모드'}
        >
          {isDark ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
        </button>

        {/* 알림 */}
        <button className="relative p-2 rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground transition-colors">
          <Bell className="w-5 h-5" />
          {unreadAlerts > 0 && (
            <span className="absolute top-1 right-1 flex items-center justify-center w-4 h-4 text-[10px] font-bold rounded-full bg-danger-500 text-white">
              {unreadAlerts}
            </span>
          )}
        </button>

        {/* 사용자 */}
        <button className="flex items-center gap-2 p-2 rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground transition-colors">
          <div className="w-8 h-8 rounded-full bg-primary-500 flex items-center justify-center text-white text-sm font-medium">
            AI
          </div>
        </button>
      </div>
    </header>
  );
}
