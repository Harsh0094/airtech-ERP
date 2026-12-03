import { useState, type FormEvent } from 'react'
import { authApi } from '../../api/auth'
import type { User } from '../../api/types'
import { Button, Card, ErrorBanner, Input, Loading, PageHeader, Table, Td, Th } from '../../components/ui'
import { useAction, useAsync } from '../../lib/useAsync'

// DD-014: Admin edits each active user's mobile and tel (quotation closing block and email signature).

export function UsersPage() {
  const users = useAsync(() => authApi.users(), [])
  const { pending, error, run } = useAction()
  const [editing, setEditing] = useState<{ id: string; mobile: string; tel: string } | null>(null)

  async function save(ev: FormEvent) {
    ev.preventDefault()
    if (!editing) return
    const saved = await run(() =>
      authApi.updateUser(editing.id, { mobile: editing.mobile.trim() || null, tel: editing.tel.trim() || null }),
    )
    if (saved) {
      setEditing(null)
      void users.reload()
    }
  }

  const start = (u: User) => setEditing({ id: u.user_id, mobile: u.mobile ?? '', tel: u.tel ?? '' })

  return (
    <>
      <PageHeader title="Users" subtitle="Contact numbers printed under the sender's name in quotations and emails." />
      <ErrorBanner error={users.error ?? error} className="mb-4" />
      {users.loading && !users.data ? (
        <Loading />
      ) : (
        <Card bodyClassName="p-0">
          <form onSubmit={save}>
            <Table>
              <thead>
                <tr>
                  <Th>Name</Th>
                  <Th>Role</Th>
                  <Th>Email</Th>
                  <Th>Mobile</Th>
                  <Th>Telephone</Th>
                  <Th />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(users.data ?? []).map((u) =>
                  editing?.id === u.user_id ? (
                    <tr key={u.user_id}>
                      <Td>{u.name}</Td>
                      <Td>{u.role}</Td>
                      <Td>{u.email}</Td>
                      <Td>
                        <Input
                          aria-label="Mobile"
                          value={editing.mobile}
                          onChange={(e) => setEditing({ ...editing, mobile: e.target.value })}
                          maxLength={40}
                          autoFocus
                        />
                      </Td>
                      <Td>
                        <Input
                          aria-label="Telephone"
                          value={editing.tel}
                          onChange={(e) => setEditing({ ...editing, tel: e.target.value })}
                          maxLength={80}
                        />
                      </Td>
                      <Td align="right" className="whitespace-nowrap">
                        <Button size="sm" variant="secondary" onClick={() => setEditing(null)}>
                          Cancel
                        </Button>{' '}
                        <Button size="sm" type="submit" loading={pending}>
                          Save
                        </Button>
                      </Td>
                    </tr>
                  ) : (
                    <tr key={u.user_id}>
                      <Td>{u.name}</Td>
                      <Td>{u.role}</Td>
                      <Td>{u.email}</Td>
                      <Td>{u.mobile || '—'}</Td>
                      <Td>{u.tel || '—'}</Td>
                      <Td align="right">
                        <Button size="sm" variant="secondary" onClick={() => start(u)} disabled={!!editing}>
                          Edit
                        </Button>
                      </Td>
                    </tr>
                  ),
                )}
              </tbody>
            </Table>
          </form>
        </Card>
      )}
    </>
  )
}
