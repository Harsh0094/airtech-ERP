import { useState, type FormEvent } from 'react'
import { authApi } from '../api/auth'
import { useAuth } from '../auth/AuthContext'
import { Button, Card, DescriptionList, ErrorBanner, Field, Input, Notice, PageHeader } from '../components/ui'
import { useAction } from '../lib/useAsync'

// DD-014: the signed-in user's mobile and tel, printed in the quotation closing block
// ("Mob. No" / "Tel No.") and the email signature.

export function ProfilePage() {
  const { user, replaceUser } = useAuth()
  const [mobile, setMobile] = useState(user?.mobile ?? '')
  const [tel, setTel] = useState(user?.tel ?? '')
  const [saved, setSaved] = useState(false)
  const { pending, error, run } = useAction()

  async function save(ev: FormEvent) {
    ev.preventDefault()
    setSaved(false)
    const updated = await run(() => authApi.updateMe({ mobile: mobile.trim() || null, tel: tel.trim() || null }))
    if (updated) {
      replaceUser(updated)
      setSaved(true)
    }
  }

  if (!user) return null
  return (
    <>
      <PageHeader title="My profile" subtitle="Your contact numbers appear under your name in quotations and emails." />
      <ErrorBanner error={error} className="mb-4" />
      {saved && (
        <div className="mb-4">
          <Notice tone="success">Saved. Draft quotations you created pick up the new numbers on their next save.</Notice>
        </div>
      )}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Account">
          <DescriptionList
            items={[
              { label: 'Name', value: user.name },
              { label: 'Email', value: user.email },
              { label: 'Role', value: user.role },
            ]}
          />
        </Card>
        <Card title="Contact numbers">
          <form onSubmit={save} className="space-y-4">
            <Field label="Mobile" hint='Printed as "Mob. No: …"'>
              <Input value={mobile} onChange={(e) => setMobile(e.target.value)} maxLength={40} />
            </Field>
            <Field label="Telephone" hint='Printed as "Tel No. …", e.g. +91 22 27895038 / 39'>
              <Input value={tel} onChange={(e) => setTel(e.target.value)} maxLength={80} />
            </Field>
            <div className="flex justify-end">
              <Button type="submit" loading={pending}>
                Save
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </>
  )
}
