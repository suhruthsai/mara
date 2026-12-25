export const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'
export const WS = API.replace(/^http/, 'ws') + '/ws/ask'

export type TopicInfo = {
  id: string; condition: string; placeholder: string; examples: string[]; papers: number
  example: { question: string; saved: string; sentence: Sentence; passage: Passage } | null
}
export type Passage = {
  id: string; paper_id: string; section: string; text: string; title: string; year: number; journal: string
  url: string; authors: string; study_type: string; sample_size: number | null; grade: number; grade_label: string
}
export type Sentence = {
  text: string; verdict: 'supported' | 'partly' | 'unsupported'; reason: string; sources: string[]
  quotes: { source: string; text: string }[]
}
export type Side = { claim: string; sources: string[] }
export type Result = {
  question: string; outcome: 'answered' | 'not_enough_evidence' | 'out_of_scope' | 'topic_only'; message: string; suggestions?: string[]
  answer: Sentence[] | null; removed: Sentence[] | null
  disagreements: { topic: string; side_a: Side; side_b: Side; possible_reason: string }[] | null
  passages: Passage[] | null; evidence: { papers: number; strong_papers: number } | null
  usage: { calls: number; tokens: number }
}
export type Paper = {
  id: string; title: string; authors: string; year: number; journal: string; url: string; group: string
  study_type: string; sample_size: number | null; cited_by: number; grade: number
}

export async function getJson<T>(path: string): Promise<T> {
  const r = await fetch(API + path)
  if (!r.ok) throw new Error(`HTTP ${r.status}`)
  return r.json()
}
export const OFFLINE = `The backend is not running at ${API}. Start it, then reload this page.`
