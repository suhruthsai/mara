'use client'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useTopics } from './Topic'

const LINKS = [['/', 'Ask'], ['/evidence', 'Evidence'], ['/evaluation', 'Evaluation']]

export default function Nav() {
  const path = usePathname()
  const { topics, topic, choose } = useTopics()
  return (
    <header className="border-b border-line bg-card">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3">
        <div className="flex items-center gap-3">
          <Link href="/" className="font-semibold">MARA</Link>
          {topic && <select aria-label="Medical topic" value={topic.id} onChange={e => choose(e.target.value)}
            className="rounded-md border border-soft/50 bg-card px-2 py-1 text-sm">
            {topics.map(t => <option key={t.id} value={t.id}>{t.condition[0].toUpperCase() + t.condition.slice(1)}</option>)}
          </select>}
        </div>
        <nav className="flex gap-1">
          {LINKS.map(([href, name]) => (
            <Link key={href} href={href} aria-current={path === href ? 'page' : undefined}
              className={`rounded-md px-3 py-1.5 text-sm ${path === href ? 'bg-tint font-medium text-brand' : 'text-soft hover:text-ink'}`}>
              {name}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  )
}
