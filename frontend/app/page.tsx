'use client'
import Link from 'next/link'
import { useEffect, useRef, useState } from 'react'
import Source from '@/components/Source'
import { useTopic } from '@/components/Topic'
import { OFFLINE, WS, type Result, type Side, type TopicInfo } from '@/lib/api'

const STEPS: Record<string, string> = {
  search: 'Searching the papers', critic: 'Grading the evidence', reflection: 'Checking if there is enough evidence',
  synthesis: 'Combining the findings', writer: 'Writing the answer', verifier: 'Checking every sentence',
}

export default function Ask() {
  const topic = useTopic()
  const [question, setQuestion] = useState('')
  const [step, setStep] = useState('')
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState('')
  const [picked, setPicked] = useState(0)
  const socket = useRef<WebSocket | null>(null)
  const source = useRef<HTMLElement | null>(null)
  useEffect(() => () => socket.current?.close(), [])

  function ask(text: string) {
    const q = text.trim()
    if (step || q.length < 5) return
    setQuestion(q); setResult(null); setError(''); setPicked(0); setStep('search')
    const ws = new WebSocket(WS)
    socket.current = ws
    let done = false
    const stop = (message = '') => {
      if (done || socket.current !== ws) return
      done = true; setStep(''); setError(message)
    }
    ws.onopen = () => ws.send(JSON.stringify({ question: q, topic: topic.id }))
    ws.onmessage = e => {
      const data = JSON.parse(e.data)
      if (data.type === 'started') setStep(data.agent)
      if (data.type === 'error') stop(data.message)
      if (data.type === 'result') { setResult(data); stop() }
    }
    ws.onerror = () => stop(OFFLINE)
    ws.onclose = () => stop('The connection closed before the answer was ready. Please try again.')
  }

  function pick(i: number) {
    setPicked(i)
    // on a phone the source sits below the answer, so bring it into view
    if (window.innerWidth < 1024) source.current?.scrollIntoView({ block: 'start' })
  }

  const answer = result?.answer ?? [], passages = result?.passages ?? [], removed = result?.removed ?? []
  const fresh = !result && !step && !error
  return (
    <>
      <section className={fresh ? 'max-w-3xl pt-4 sm:pt-8' : 'max-w-3xl'}>
        {fresh && <>
          <h1 className="font-read text-4xl leading-tight text-balance">What does the research say about treating {topic.condition}?</h1>
          <p className="mt-4 max-w-prose text-soft">Answers come only from {topic.papers} published papers. Every sentence is checked against its source, and you can see the exact words behind it.</p>
        </>}
        <form onSubmit={e => { e.preventDefault(); ask(question) }} className={`flex flex-col gap-2 sm:flex-row ${fresh ? 'mt-8' : ''}`}>
          <label htmlFor="q" className="sr-only">Your question</label>
          <input id="q" value={question} onChange={e => setQuestion(e.target.value)} maxLength={300} autoComplete="off" placeholder={topic.placeholder}
            className="min-w-0 flex-1 rounded-lg border border-soft/50 bg-card px-4 py-3" />
          <button disabled={!!step || question.trim().length < 5} className="rounded-lg bg-brand px-6 py-3 font-medium text-white hover:brightness-110 disabled:opacity-50">Ask</button>
        </form>
        {fresh && <ul className="mt-6 space-y-2">
          {topic.examples.map(x => <li key={x}><AskButton text={x} ask={ask} /></li>)}
        </ul>}
      </section>
      {fresh && topic.example && <Example example={topic.example} />}

      <div aria-live="polite">
        {step && <ol className="mt-8 space-y-2">
          {Object.entries(STEPS).map(([id, name], i) => {
            const now = Object.keys(STEPS).indexOf(step)
            return <li key={id} className={i === now ? 'font-medium text-brand' : i < now ? 'text-ink' : 'text-soft/70'}>{name}{i < now ? ': done' : i === now ? '…' : ''}</li>
          })}
        </ol>}
        {error && <p role="alert" className="mt-8 max-w-3xl rounded-lg border border-bad/40 bg-card p-4 text-bad">{error}</p>}
        {result?.outcome === 'topic_only' && (
          <section className="mt-8 max-w-3xl rounded-lg border border-line bg-card p-6">
            <h2 className="text-xl font-semibold">What do you want to know?</h2>
            <p className="mt-2">{result.message}</p>
            <ul className="mt-4 space-y-2">{result.suggestions?.map(x => <li key={x}><AskButton text={x} ask={ask} /></li>)}</ul>
            <p className="mt-5 text-sm text-soft">Looking for a list of papers? <Link href="/evidence" className="text-brand underline underline-offset-4">Browse the {topic.papers} papers</Link>.</p>
          </section>
        )}
        {result && result.outcome !== 'answered' && result.outcome !== 'topic_only' && (
          <section className="mt-8 max-w-3xl rounded-lg border border-line bg-card p-6">
            <h2 className="text-xl font-semibold">{result.outcome === 'out_of_scope' ? 'Outside this topic' : 'Not enough evidence'}</h2>
            <p className="mt-2">{result.message}</p>
          </section>
        )}
      </div>

      {result?.outcome === 'answered' && <>
        <div className="mt-8 grid items-start gap-8 lg:grid-cols-[1.1fr_1fr]">
          <section>
            <h2 className="text-sm font-medium text-soft">Select a sentence to see its source</h2>
            <div className="mt-3 space-y-1 font-read text-xl leading-relaxed">
              {answer.map((s, i) => (
                <button key={i} onClick={() => pick(i)} aria-pressed={picked === i}
                  className={`block w-full rounded-lg px-3 py-2 text-left ${picked === i ? (s.verdict === 'partly' ? 'bg-partly-tint' : 'bg-tint') : 'hover:bg-card'}`}>
                  {s.text}{s.verdict === 'partly' && <span className="ml-2 font-sans text-sm text-partly">Partly supported</span>}
                </button>
              ))}
            </div>
            {result.evidence && <p className="mt-6 px-3 text-sm text-soft">Based on {result.evidence.papers} papers, {result.evidence.strong_papers} of them trials or systematic reviews. Used {result.usage.calls} AI requests.</p>}
            {removed.length > 0 && (
              <details className="mt-4 px-3">
                <summary className="cursor-pointer text-sm font-medium">{removed.length} {removed.length === 1 ? 'sentence was' : 'sentences were'} removed by the source check</summary>
                <ul className="mt-2 space-y-3 text-sm">{removed.map((s, i) => <li key={i}><s className="text-soft">{s.text}</s><br />{s.reason}</li>)}</ul>
              </details>
            )}
          </section>
          <aside ref={source} aria-label="Source" className="rounded-lg border border-line bg-card p-5 lg:sticky lg:top-4"><Source sentence={answer[picked]} passages={passages} /></aside>
        </div>
        {(result.disagreements ?? []).map((d, i) => (
          <section key={i} className="mt-10 border-t border-line pt-6">
            <h2 className="text-xl font-semibold">Papers disagree: {d.topic}</h2>
            <div className="mt-4 grid gap-4 md:grid-cols-2">{[d.side_a, d.side_b].map((side, n) => <SideCard key={n} side={side} result={result} />)}</div>
            <p className="mt-3 max-w-prose text-soft">Possible reason, suggested by AI: {d.possible_reason}</p>
          </section>
        ))}
      </>}
    </>
  )
}

function AskButton({ text, ask }: { text: string; ask: (text: string) => void }) {
  return <button onClick={() => ask(text)} className="text-left text-brand underline decoration-line underline-offset-4 hover:decoration-brand">{text}</button>
}

/** One real answer saved earlier, so visitors see the difference from a list of papers before they ask. */
function Example({ example }: { example: NonNullable<TopicInfo['example']> }) {
  return (
    <section className="mt-12 border-t border-line pt-6">
      <h2 className="text-xl font-semibold">A search site gives you papers to read. MARA shows you the words that answer your question.</h2>
      <div className="mt-5 grid items-start gap-6 lg:grid-cols-[1fr_1.1fr]">
        <div>
          <p className="text-sm text-soft">Saved example</p>
          <p className="mt-1 font-medium">{example.question}</p>
          <p className="mt-3 rounded-lg bg-tint px-4 py-3 font-read text-xl leading-relaxed">{example.sentence.text}</p>
          <p className="mt-2 text-sm text-soft">One sentence from a MARA answer. The highlighted words are what it is based on.</p>
        </div>
        <div className="rounded-lg border border-line bg-card p-5"><Source sentence={example.sentence} passages={[example.passage]} short /></div>
      </div>
    </section>
  )
}

function SideCard({ side, result }: { side: Side; result: Result }) {
  const papers = [...new Map((result.passages ?? []).filter(p => side.sources.includes(p.id)).map(p => [p.paper_id, p])).values()]
  return (
    <div className="rounded-lg border border-line bg-card p-4">
      <p className="font-read text-lg">{side.claim}</p>
      <ul className="mt-3 space-y-1 text-sm">{papers.map(p => <li key={p.id}><a href={p.url} target="_blank" rel="noopener noreferrer" className="underline decoration-line underline-offset-4">{p.title}</a> <span className="text-soft">({p.study_type}, {p.year})</span></li>)}</ul>
    </div>
  )
}
