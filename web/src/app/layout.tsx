import type { Metadata } from 'next';
import { Inter } from 'next/font/google';
import './globals.css';
import { Providers } from './providers';
import { Sidebar } from '@/components/dashboard/Sidebar';
import { Header } from '@/components/dashboard/Header';

const inter = Inter({ subsets: ['latin'] });

export const metadata: Metadata = {
  title: 'KAIST Sludge AI | Dashboard',
  description: 'AI-powered Sludge Drying Optimization System',
  keywords: ['KAIST', 'AI', 'Sludge', 'Drying', 'Optimization', 'Dashboard'],
  authors: [{ name: 'KAIST AI Lab' }],
  icons: {
    icon: '/favicon.ico',
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="ko" suppressHydrationWarning>
      <body className={inter.className}>
        <Providers>
          <div className="flex h-screen overflow-hidden">
            {/* 사이드바 */}
            <Sidebar />

            {/* 메인 콘텐츠 */}
            <div className="flex-1 flex flex-col overflow-hidden">
              {/* 헤더 */}
              <Header />

              {/* 페이지 콘텐츠 */}
              <main className="flex-1 overflow-auto bg-muted/30 p-6">
                {children}
              </main>
            </div>
          </div>
        </Providers>
      </body>
    </html>
  );
}
