import { useState } from 'react'
import { authApi } from '../api/auth'
import { enquiriesApi } from '../api/enquiries'
import type { Enquiry, User } from '../api/types'
import { notifyEnquiriesChanged } from '../lib/events'
import { useAction, useAsync } from '../lib/useAsync'
import { Button, ErrorBanner, Field, Loading, Modal, Select } from './ui'

/** Assign or reassign an enquiry to a Sales employee (PATCH /enquiries/{id}/assign). */
export function AssignModal({
  enquiry,
  onClose,
  onAssigned,
}: {
  enquiry: Enquiry
  onClose: () => void
  onAssigned: (updated: Enquiry) => void
}) {
  // Mounted only while open, so state starts fresh for each enquiry.
  const load = useAsync<User[]>(() => authApi.users('Sales'))
  const [selected, setSelected] = useState('')
  const save = useAction()

  async function submit() {
    if (!selected) return
    const updated = await save.run(() => enquiriesApi.assign(enquiry.enquiry_id, selected))
    if (updated) {
      notifyEnquiriesChanged()
      onAssigned(updated)
    }
  }

  const options = (load.data ?? [])
    .filter((u) => u.user_id !== enquiry.assigned_to_user_id)
    .map((u) => ({ value: u.user_id, label: `${u.name} — ${u.email}` }))

  return (
    <Modal
      open
      title={enquiry.assigned_to_user_id ? 'Reassign enquiry' : 'Assign enquiry'}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} loading={save.pending} disabled={!selected}>
            {enquiry.assigned_to_user_id ? 'Reassign' : 'Assign'}
          </Button>
        </>
      }
    >
      <p className="text-sm text-slate-600">
        <span className="font-medium text-slate-900">{enquiry.enquiry_number}</span> · {enquiry.customer_name}
        {enquiry.assigned_to_name && (
          <>
            <br />
            Currently assigned to <span className="font-medium">{enquiry.assigned_to_name}</span>
          </>
        )}
      </p>
      <ErrorBanner error={load.error ?? save.error} />
      {load.loading ? (
        <Loading label="Loading sales team…" />
      ) : (
        <Field label="Sales employee" required hint="The assignee is notified in-app.">
          <Select value={selected} onChange={(e) => setSelected(e.target.value)} options={options} placeholder="Select…" />
        </Field>
      )}
    </Modal>
  )
}
