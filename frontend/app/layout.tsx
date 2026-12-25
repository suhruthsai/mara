import type { Metadata } from 'next'
import Nav from '@/components/Nav'
import { TopicPages, TopicProvider } from '@/components/Topic'
import './globals.css'

export const metadata: Metadata = {
  title: 'MARA: medical evidence',
  description: 'Answers from published medical papers, with every sentence checked against its source.',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col antialiased">
        <TopicProvider>
        <Nav />
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8"><TopicPages>{children}</TopicPages></main>
        </TopicProvider>
        <footer className="border-t border-line px-4 py-4 text-center text-sm text-soft">
          A research tool, not medical advice. Talk to a doctor before changing any treatment.
        </footer>
      </body>
    </html>
  )
}
