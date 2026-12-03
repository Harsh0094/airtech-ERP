import type { ReactNode } from 'react'

export interface TimelineEntry {
  key: string
  title: ReactNode
  meta?: ReactNode
  body?: ReactNode
  tone?: 'default' | 'success' | 'danger' | 'warning'
}

const dotTone = {
  default: 'bg-indigo-500',
  success: 'bg-emerald-500',
  danger: 'bg-rose-500',
  warning: 'bg-amber-500',
}

/** Vertical timeline, oldest first. */
export function Timeline({ entries }: { entries: TimelineEntry[] }) {
  return (
    <ol className="relative ml-2 border-l border-slate-200">
      {entries.map((e) => (
        <li key={e.key} className="mb-5 ml-5 last:mb-0">
          <span className={`absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full ring-4 ring-white ${dotTone[e.tone ?? 'default']}`} />
          <div className="text-sm font-medium text-slate-900">{e.title}</div>
          {e.meta && <div className="mt-0.5 text-xs text-slate-500">{e.meta}</div>}
          {e.body && <div className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{e.body}</div>}
        </li>
      ))}
    </ol>
  )
}
