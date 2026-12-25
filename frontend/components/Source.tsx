import { useEffect, useRef } from 'react'
import type { Passage, Sentence } from '@/lib/api'
import Grade from './Grade'

function highlight(text: string, quotes: string[]) {
  const spots = quotes.map(q => [text.indexOf(q), q.length]).filter(([at]) => at >= 0).sort((a, b) => a[0] - b[0])
  const parts: React.ReactNode[] = []
  let end = 0
  for (const [at, length] of spots) {
    parts.push(text.slice(end, at), <mark key={at} className="bg-mark text-ink">{text.slice(at, at + length)}</mark>)
    end = at + length
  }
  return [...parts, text.slice(end)]
}

export default function Source({ sentence, passages, short = false }: { sentence: Sentence; passages: Passage[]; short?: boolean }) {
  const box = useRef<HTMLQuoteElement | null>(null)
  useEffect(() => {
    // scroll only this box, so the highlighted words are visible without moving the page
    const mark = box.current?.querySelector('mark')
    if (box.current) box.current.scrollTop = mark ? mark.offsetTop - 48 : 0
  }, [sentence])
  const passage = passages.find(p => p.id === sentence.quotes[0]?.source)
  if (!passage) return null
  const quotes = sentence.quotes.filter(q => q.source === passage.id).map(q => q.text)
  const others = [...new Map(passages.filter(p => sentence.sources.includes(p.id) && p.paper_id !== passage.paper_id).map(p => [p.paper_id, p])).values()]
  return (
    <div>
      <p className={`text-sm font-medium ${sentence.verdict === 'partly' ? 'text-partly' : 'text-brand'}`}>
        {sentence.verdict === 'partly' ? 'Partly supported by this source' : 'Supported by this source'}
      </p>
      {sentence.verdict === 'partly' && <p className="mt-1 text-sm text-soft">{sentence.reason}</p>}
      <h3 className="mt-3 font-semibold leading-snug">
        <a href={passage.url} target="_blank" rel="noopener noreferrer" className="underline decoration-line underline-offset-4 hover:decoration-brand">{passage.title}</a>
      </h3>
      <p className="mt-1 text-sm text-soft">{passage.journal}, {passage.year}{passage.sample_size ? `, about ${passage.sample_size.toLocaleString()} people` : ''}</p>
      <div className="mt-2"><Grade grade={passage.grade} type={passage.study_type} /></div>
      <blockquote ref={box} tabIndex={0} aria-label="Words from the paper" className={`relative mt-4 ${short ? 'max-h-56' : 'max-h-96'} overflow-y-auto border-t border-line pt-4 font-read leading-relaxed`}>
        {highlight(passage.text, quotes)}
      </blockquote>
      <p className="mt-2 text-sm text-soft">From the section: {passage.section}</p>
      {others.length > 0 && (
        <div className="mt-4 border-t border-line pt-3 text-sm">
          <p className="text-soft">Also cited for this sentence</p>
          <ul className="mt-1 space-y-1">
            {others.map(p => <li key={p.id}><a href={p.url} target="_blank" rel="noopener noreferrer" className="underline decoration-line underline-offset-4">{p.title}</a> ({p.year})</li>)}
          </ul>
        </div>
      )}
    </div>
  )
}
