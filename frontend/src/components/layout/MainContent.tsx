import type { ReactNode } from 'react';
import { NotificationArea } from './NotificationArea';

interface MainContentProps {
  children: ReactNode;
}

export function MainContent({ children }: MainContentProps) {
  return (
    <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 p-4 sm:p-6">
      <NotificationArea />
      {children}
    </main>
  );
}
