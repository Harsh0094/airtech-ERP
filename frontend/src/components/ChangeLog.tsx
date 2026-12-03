// Master change log (DD-015): who, when, and old → new for each change.
import { describeChange } from '../lib/accessoryMaster'
import { formatDateTime } from '../lib/format'
import { Card } from './ui'

interface Entry {
  event_id: string
  action: string
  actor_name: string | null
  occurred_at: string
  before_data: Record<string, unknown> | null
  after_data: Record<string, unknown>
  entity?: string
}

const ENTITY: Record<string, string> = { compatibility: 'Compatibility', standard_set: 'Standard set', kit: 'Kit' }

export function ChangeLog({ entries, title = 'Change history' }: { entries: Entry[] | null; title?: string }) {
  if (!entries || entries.length === 0) return null
  return (
    <Card title={title} className="mt-6">
      <ul className="space-y-3 text-sm">
        {entries.map((h) => (
          <li key={h.event_id}>
            <div>
              {h.entity && <span className="mr-1 font-medium text-slate-900">{ENTITY[h.entity] ?? h.entity}:</span>}
              <span className="font-medium">{h.action.replace(/_/g, ' ')}</span> by {h.actor_name ?? 'unknown'} ·{' '}
              {formatDateTime(h.occurred_at)}
            </div>
            <ul className="ml-4 list-disc text-slate-600">
              {describeChange(h).map((line, i) => (
                <li key={i} className="break-words">
                  {line}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </Card>
  )
}
