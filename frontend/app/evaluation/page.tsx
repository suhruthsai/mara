'use client'
import { useEffect, useState } from 'react'
import { useTopic } from '@/components/Topic'
import { getJson, OFFLINE } from '@/lib/api'

type Mode = { hit_rate: number; mrr: number; recall: number; missed: string[] }
type System = { supported_claims: number | null; answered: [number, number]; correctly_refused: [number, number]; ai_calls: number; tokens: number }
type Data = {
  search: { questions: number; modes: Record<string, Mode> } | null
  answers: { model: string; judge: string; completed: number; planned: number; systems: Record<string, System> } | null
}
const MODES: Record<string, string> = { keyword: 'Keyword only', semantic: 'Meaning only', hybrid: 'Both combined', hybrid_synonyms: 'Both, with medical synonyms' }
const SYSTEMS: Record<string, string> = { single_prompt: 'AI from memory', basic_rag: 'Search, then one AI call', agents: 'Six agents (this app)' }
const pct = (n: number) => `${Math.round(n * 100)}%`

export default function Evaluation() {
  const topic = useTopic()
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { getJson<Data>(`/evaluation?topic=${topic.id}`).then(setData).catch(() => setError(OFFLINE)) }, [topic.id])
  if (error) return <p role="alert" className="text-bad">{error}</p>
  if (!data) return <p className="text-soft">Loading results…</p>
  const { search, answers } = data
  const missed = search?.modes.hybrid_synonyms?.missed ?? []
  return (
    <>
      <h1 className="font-read text-3xl">How well does it work?</h1>
      <section className="mt-8">
        <h2 className="text-xl font-semibold">Finding the right papers</h2>
        {search ? <>
          <p className="mt-2 max-w-prose text-soft">{search.questions} everyday questions, each with the papers that should be found. The app reads the top 8 passages.</p>
          <Table head={['Search method', 'Found a right paper', 'Right papers found', 'Rank score (1 is best)']}
            rows={Object.entries(search.modes).map(([k, m]) => [MODES[k], pct(m.hit_rate), pct(m.recall), m.mrr.toFixed(2)])} strong={MODES.hybrid_synonyms} />
          {missed.length > 0 && <div className="mt-4 text-sm"><p className="font-medium">Questions where the app’s search found no right paper</p>
            <ul className="mt-1 list-disc pl-5 text-soft">{missed.map(q => <li key={q}>{q}</li>)}</ul></div>}
        </> : <p className="mt-2 text-soft">Not measured yet. Run the search evaluation to see results here.</p>}
      </section>
      <section className="mt-12">
        <h2 className="text-xl font-semibold">Are six agents worth it?</h2>
        {answers ? <>
          <p className="mt-2 max-w-prose text-soft">
            {answers.completed} of {answers.planned} planned questions completed. All three systems use {answers.model}. A different model, {answers.judge}, compares each answer with the papers.
          </p>
          <Table head={['System', 'Claims supported by papers', 'Answerable questions answered', 'Correctly refused', 'AI requests', 'Tokens']}
            rows={Object.entries(answers.systems).map(([k, s]) => [SYSTEMS[k], s.supported_claims === null ? 'None graded' : pct(s.supported_claims),
              s.answered.join(' of '), s.correctly_refused.join(' of '), String(s.ai_calls), s.tokens.toLocaleString()])} strong={SYSTEMS.agents} />
          <p className="mt-3 max-w-prose text-sm text-soft">&ldquo;AI from memory&rdquo; never sees the papers, so a true claim that is missing from them counts as unsupported.</p>
        </> : <p className="mt-2 max-w-prose text-soft">Not measured yet. This test compares the six agents with two simpler systems on the same questions.</p>}
      </section>
    </>
  )
}

function Table({ head, rows, strong }: { head: string[]; rows: string[][]; strong: string }) {
  return (
    <div className="mt-4 overflow-x-auto rounded-lg border border-line bg-card">
      <table className="w-full min-w-[36rem] text-left tabular-nums">
        <thead><tr className="border-b border-line text-sm text-soft">{head.map(h => <th key={h} scope="col" className="px-4 py-3 font-medium">{h}</th>)}</tr></thead>
        <tbody>{rows.map(r => <tr key={r[0]} className={`border-b border-line last:border-0 ${r[0] === strong ? 'bg-tint font-medium' : ''}`}>
          {r.map((c, i) => i ? <td key={i} className="px-4 py-3">{c}</td> : <th key={i} scope="row" className="px-4 py-3 font-medium">{c}</th>)}</tr>)}</tbody>
      </table>
    </div>
  )
}
