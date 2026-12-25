const LABELS: Record<number, string> = { 4: 'Strong', 3: 'Good', 2: 'Moderate', 1: 'Limited' }

export default function Grade({ grade, type }: { grade: number; type: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-soft">
      <span aria-hidden className="flex items-end gap-0.5">
        {[1, 2, 3, 4].map(n => <span key={n} style={{ height: 4 + n * 2 }} className={`w-1 rounded-sm ${n <= grade ? 'bg-brand' : 'bg-line'}`} />)}
      </span>
      {type} ({LABELS[grade].toLowerCase()} study design)
    </span>
  )
}
