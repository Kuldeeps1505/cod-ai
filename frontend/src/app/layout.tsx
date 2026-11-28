import type { Metadata } from 'next';
import { cookies } from 'next/headers';
import type { ReactNode } from 'react';
import '@fontsource-variable/inter';
import { ThemeProvider } from '@/components/layout/Theme';
import './globals.css';
import './workspace.css';

export const metadata: Metadata = {
  title: { default: 'CoD AI', template: '%s · CoD AI' },
  description: 'A studio for visual concepts, design reviews, and brand collaboration.',
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  const preference = (await cookies()).get('codai_theme')?.value;
  const theme = preference === 'light' || preference === 'dark' ? preference : 'system';
  return <html lang="en" data-theme={theme}><body><ThemeProvider initial={theme}>{children}</ThemeProvider></body></html>;
}
