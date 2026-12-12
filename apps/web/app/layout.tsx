import type { Metadata } from 'next';
import AppShell from '@/components/AppShell';
import { DialogProvider } from '@/components/Dialogs';
import { SiteBrandingProvider } from '@/components/SiteBranding';
import WebsiteAssistant from '@/components/WebsiteAssistant';
import './globals.css';
export const metadata: Metadata = {title: 'Sloty — Your knowledge, in conversation', description: 'Build, train, and deploy an AI agent grounded in your own documents, store, or website.'};
export default function RootLayout({children}: Readonly<{children: React.ReactNode}>) {
  return <html lang="en"><body><SiteBrandingProvider><DialogProvider><AppShell>{children}</AppShell><WebsiteAssistant /></DialogProvider></SiteBrandingProvider></body></html>;
}
