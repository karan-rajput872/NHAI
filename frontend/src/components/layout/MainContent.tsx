import type { ReactNode } from 'react';
import { NotificationArea } from './NotificationArea';

interface MainContentProps {
  children: ReactNode;
}

export function MainContent({ children }: MainContentProps) {
  return (
    <main className="mx-auto w-full max-w-7xl min-w-0 flex-1 space-y-4 p-4 sm:p-5">
      <NotificationArea />
      {children}
    </main>
  );
}
