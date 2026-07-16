import type { Metadata } from 'next'
import { IBM_Plex_Sans, Source_Serif_4 } from 'next/font/google'
import { AuthProvider } from '@/context/AuthContext'
import { LearningProfileProvider } from '@/context/LearningProfileContext'
import './globals.css'

const sans = IBM_Plex_Sans({
  subsets: ['latin'],
  variable: '--font-sans',
  weight: ['400', '500', '600'],
})

const display = Source_Serif_4({
  subsets: ['latin'],
  variable: '--font-display',
  weight: ['600', '700'],
})

export const metadata: Metadata = {
  title: 'MacroAnalytics · BCRP',
  description: 'MacroAnalytics — indicadores macroeconómicos del Banco Central de Reserva del Perú',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={`${sans.variable} ${display.variable}`}>
      <body className="font-sans">
        <AuthProvider>
          <LearningProfileProvider>{children}</LearningProfileProvider>
        </AuthProvider>
      </body>
    </html>
  )
}
