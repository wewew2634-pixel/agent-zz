'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useState } from 'react';
import { clsx } from 'clsx';
import {
  LayoutDashboard,
  LineChart,
  Sliders,
  AlertTriangle,
  Play,
  Settings,
  Bot,
  ChevronLeft,
  ChevronRight,
  Droplets,
} from 'lucide-react';

interface NavItem {
  name: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: number;
}

const navigation: NavItem[] = [
  { name: '대시보드', href: '/', icon: LayoutDashboard },
  { name: '예측', href: '/predictions', icon: LineChart },
  { name: '제어', href: '/control', icon: Sliders },
  { name: '모니터링', href: '/monitoring', icon: AlertTriangle, badge: 3 },
  { name: '시뮬레이션', href: '/simulation', icon: Play },
  { name: '에이전트', href: '/agents', icon: Bot },
  { name: '설정', href: '/settings', icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);

  return (
    <aside
      className={clsx(
        'flex flex-col h-full bg-card border-r transition-all duration-300',
        collapsed ? 'w-16' : 'w-64'
      )}
    >
      {/* 로고 */}
      <div className="flex items-center gap-3 px-4 h-16 border-b">
        <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-primary-500 text-white">
          <Droplets className="w-5 h-5" />
        </div>
        {!collapsed && (
          <div className="flex flex-col">
            <span className="font-bold text-sm">KAIST</span>
            <span className="text-xs text-muted-foreground">Sludge AI</span>
          </div>
        )}
      </div>

      {/* 네비게이션 */}
      <nav className="flex-1 py-4 overflow-y-auto">
        <ul className="space-y-1 px-2">
          {navigation.map((item) => {
            const isActive = pathname === item.href;
            const Icon = item.icon;

            return (
              <li key={item.name}>
                <Link
                  href={item.href}
                  className={clsx(
                    'flex items-center gap-3 px-3 py-2.5 rounded-lg transition-colors relative',
                    isActive
                      ? 'bg-primary-500 text-white'
                      : 'text-muted-foreground hover:bg-muted hover:text-foreground'
                  )}
                >
                  <Icon className="w-5 h-5 flex-shrink-0" />
                  {!collapsed && (
                    <>
                      <span className="text-sm font-medium">{item.name}</span>
                      {item.badge && (
                        <span className="ml-auto flex items-center justify-center w-5 h-5 text-xs font-bold rounded-full bg-danger-500 text-white">
                          {item.badge}
                        </span>
                      )}
                    </>
                  )}
                  {collapsed && item.badge && (
                    <span className="absolute top-1 right-1 w-2 h-2 rounded-full bg-danger-500" />
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      {/* 접기/펼치기 버튼 */}
      <div className="border-t p-2">
        <button
          onClick={() => setCollapsed(!collapsed)}
          className="flex items-center justify-center w-full py-2 rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
        >
          {collapsed ? (
            <ChevronRight className="w-5 h-5" />
          ) : (
            <>
              <ChevronLeft className="w-5 h-5 mr-2" />
              <span className="text-sm">접기</span>
            </>
          )}
        </button>
      </div>
    </aside>
  );
}
