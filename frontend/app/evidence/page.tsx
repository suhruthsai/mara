'use client'
import { useEffect, useMemo, useState } from 'react'
import Grade from '@/components/Grade'
import { useTopic } from '@/components/Topic'
import { getJson, OFFLINE, type Paper } from '@/lib/api'

type Data = { papers: Paper[]; passages: number; study_types: Record<string, number>; groups: Record<string, number> }
const SHOW = 30

export default function Evidence() {
  const topic = useTopic()
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [text, setText] = useState('')
  const [group, setGroup] = useState('')
  const [type, setType] = useState('')
  const [limit, setLimit] = useState(SHOW)
  useEffect(() => { getJson<Data>(`/papers?topic=${topic.id}`).then(setData).catch(() => setError(OFFLINE)) }, [topic.id])

  const papers = useMemo(() => (data?.papers ?? [])
    .filter(p => (!group || p.group === group) && (!type || p.study_type === type) && p.title.toLowerCase().includes(text.trim().toLowerCase()))
    .sort((a, b) => b.grade - a.grade || b.cited_by - a.cited_by), [data, group, type, text])

  if (error) return <p role="alert" className="text-bad">{error}</p>
  if (!data) return <p className="text-soft">Loading papers…</p>
  const field = 'min-w-0 rounded-lg border border-soft/50 bg-card px-3 py-2'
  return (
    <>
      <h1 className="font-read text-3xl">The papers behind the answers</h1>
      <p className="mt-3 max-w-prose text-soft">
        {data.papers.length} open-access papers, split into {data.passages.toLocaleString()} searchable passages. Each paper is graded by its study design: systematic reviews are strongest, then randomized trials, then observational studies.
      </p>
      <div className="mt-6 grid gap-2 sm:grid-cols-[1fr_auto_auto]">
        <input aria-label="Search titles" placeholder="Search titles" value={text} onChange={e => { setText(e.target.value); setLimit(SHOW) }} className={field} />
        <select aria-label="Treatment" value={group} onChange={e => { setGroup(e.target.value); setLimit(SHOW) }} className={field}>
          <option value="">All treatments</option>{Object.entries(data.groups).map(([g, n]) => <option key={g} value={g}>{g} ({n})</option>)}
        </select>
        <select aria-label="Study type" value={type} onChange={e => { setType(e.target.value); setLimit(SHOW) }} className={field}>
          <option value="">All study types</option>{Object.entries(data.study_types).map(([t, n]) => <option key={t} value={t}>{t} ({n})</option>)}
        </select>
      </div>
      <p className="mt-4 text-sm text-soft" aria-live="polite">{papers.length} {papers.length === 1 ? 'paper' : 'papers'}</p>
      <ul className="mt-2 divide-y divide-line border-y border-line">
        {papers.slice(0, limit).map(p => (
          <li key={p.id} className="py-4">
            <a href={p.url} target="_blank" rel="noopener noreferrer" className="font-medium underline decoration-line underline-offset-4 hover:decoration-brand">{p.title}</a>
            <p className="mt-1 text-sm text-soft">{p.journal}, {p.year}. Cited {p.cited_by.toLocaleString()} times{p.sample_size ? `. About ${p.sample_size.toLocaleString()} people` : ''}</p>
            <div className="mt-1"><Grade grade={p.grade} type={p.study_type} /></div>
          </li>
        ))}
      </ul>
      {!papers.length && <p className="py-6">No papers match. Try fewer filters.</p>}
      {papers.length > limit && <button onClick={() => setLimit(limit + SHOW)} className="mt-4 rounded-lg border border-soft/50 bg-card px-4 py-2 hover:border-brand">Show more papers</button>}
    </>
  )
}
