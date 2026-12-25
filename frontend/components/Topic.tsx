'use client'
import { createContext, useContext, useEffect, useState } from 'react'
import { getJson, OFFLINE, type TopicInfo } from '@/lib/api'

const Context = createContext<{ topics: TopicInfo[]; topic: TopicInfo | null; error: string; choose: (id: string) => void }>(
  { topics: [], topic: null, error: '', choose: () => {} })
export const useTopics = () => useContext(Context)

/** Pages are only shown once a topic is loaded, so they can rely on it. */
export function useTopic(): TopicInfo {
  const { topic } = useContext(Context)
  if (!topic) throw new Error('useTopic needs a loaded topic')
  return topic
}

export function TopicProvider({ children }: { children: React.ReactNode }) {
  const [topics, setTopics] = useState<TopicInfo[]>([])
  const [id, setId] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    getJson<TopicInfo[]>('/topics').then(list => {
      setTopics(list)
      setId(localStorage.getItem('topic') ?? '')
      if (!list.length) setError('No topic has any papers yet. Build one first.')
    }).catch(() => setError(OFFLINE))
  }, [])
  const choose = (next: string) => { localStorage.setItem('topic', next); setId(next) }
  const topic = topics.find(t => t.id === id) ?? topics[0] ?? null
  return <Context.Provider value={{ topics, topic, error, choose }}>{children}</Context.Provider>
}

/** The key makes every page start fresh when the topic changes, so answers never mix. */
export function TopicPages({ children }: { children: React.ReactNode }) {
  const { topic, error } = useTopics()
  if (error) return <p role="alert" className="text-bad">{error}</p>
  if (!topic) return <p className="text-soft">Loading…</p>
  return <div key={topic.id}>{children}</div>
}
