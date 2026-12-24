import { Analytics } from '@vercel/analytics/next'
import type { Metadata, Viewport } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'LETHEXA | Privacy Operations',
  description: 'Discover personal data, orchestrate data subject requests, and maintain a complete privacy audit trail with LETHEXA.',
  generator: 'v0.app',
  icons: {
    icon: '/lethexa-logo.png',
    apple: '/lethexa-logo.png',
  },
}

export const viewport: Viewport = {
  colorScheme: 'light',
  themeColor: '#050D1F',
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html lang="en">
      <body className="antialiased">
        {children}
        {process.env.NODE_ENV === 'production' && <Analytics />}
      </body>
    </html>
  )
}
