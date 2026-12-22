import { useState } from 'react'
import { api, money, token } from './api'
import { Field, ImagePick, Modal, Password, State, run, useData } from './ui'

const PERSON = { avatar_url: null, first_name: '', last_name: '', phone: '', email: '', password: '' }

export function PersonForm({ submitLabel, onSubmit, withAvatar }) {
  const [form, setForm] = useState(PERSON)
  const bind = (key) => ({ value: form[key], onChange: (e) => setForm({ ...form, [key]: e.target.value }) })
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSubmit(form, () => setForm(PERSON)) }}>
      {withAvatar && <ImagePick value={form.avatar_url} onChange={(avatar_url) => setForm((f) => ({ ...f, avatar_url }))} />}
      <Field label="Ism" {...bind('first_name')} />
      <Field label="Familiya" {...bind('last_name')} />
      <Field label="Telefon" type="tel" minLength={7} {...bind('phone')} />
      <Field label="Elektron pochta" type="email" {...bind('email')} />
      <Password minLength={8} {...bind('password')} />
      <button className="btn wide">{submitLabel}</button>
    </form>
  )
}

export function Account({ user, setUser, logout }) {
  const [edit, setEdit] = useState(null)
  const [policy, setPolicy] = useState(false)
  const [link, setLink] = useState('')
  const bind = (key) => ({ value: edit[key], onChange: (e) => setEdit({ ...edit, [key]: e.target.value }) })
  const save = async (changes) => {
    const body = Object.fromEntries(['first_name', 'last_name', 'phone', 'avatar_url'].map((k) => [k, changes[k]]))
    // Seed qilingan adminda familiya/telefon bo'sh bo'lishi mumkin
    return run(async () => setUser(await api('/me', { method: 'PATCH', body })), 'Saqlandi')
  }
  const connect = () => run(async () => {
    const { url } = await api('/me/telegram-link', { method: 'POST' })
    setLink(url)
  })

  return (
    <>
      <div className="card narrow">
        <div className="row between">
          {user.avatar_url ? <img className="avatar" src={user.avatar_url} alt="" /> : <div className="avatar">👤</div>}
          <button className="btn ghost" onClick={() => setEdit(edit ? null : user)} aria-label="Tahrirlash">✎</button>
        </div>
        {edit ? (
          <form onSubmit={async (e) => { e.preventDefault(); if (await save(edit)) setEdit(null) }}>
            <ImagePick value={edit.avatar_url} onChange={(avatar_url) => setEdit((f) => ({ ...f, avatar_url }))} />
            <Field label="Ism" {...bind('first_name')} />
            <Field label="Familiya" {...bind('last_name')} />
            <Field label="Telefon" type="tel" minLength={7} {...bind('phone')} />
            <button className="btn wide">Saqlash</button>
          </form>
        ) : (
          <>
            <h2>{user.first_name} {user.last_name}</h2>
            <p>{user.phone || '—'}<br /><span className="muted">{user.email}</span></p>
          </>
        )}
        {user.role !== 'customer' && (
          <>
            <p>{user.telegram_linked ? '✅ Telegram ulangan' : 'Buyurtma xabarlari uchun Telegramni ulang.'}</p>
            {link ? (
              <div className="row wrap">
                <a className="btn" href={link} target="_blank" rel="noreferrer">Botni ochish</a>
                <button className="btn ghost" onClick={() => run(async () => setUser(await api('/me')))}>Tekshirish</button>
              </div>
            ) : <button className="btn ghost" onClick={connect}>Telegramni ulash</button>}
          </>
        )}
        <div className="row wrap">
          <button className="btn ghost" onClick={() => setPolicy(true)}>Maxfiylik siyosati</button>
          <button className="btn danger" onClick={() => { token.set(null); logout() }}>Chiqish</button>
        </div>
      </div>
      {user.role === 'admin' && <AdminPanel />}
      {policy && (
        <Modal title="Maxfiylik siyosati" onClose={() => setPolicy(false)}>
          <p>Ism, familiya, telefon, email, rasm, yetkazib berish manzili va xaritadagi nuqta faqat buyurtmani rasmiylashtirish va yetkazish uchun saqlanadi.</p>
          <p>Buyurtma ma'lumotlari sotuvchilarga Telegram bot orqali yuboriladi. Xarita OpenStreetMap xizmatidan yuklanadi.</p>
          <p>Harakatlar tarixi nazorat maqsadida saqlanadi. Ma'lumotlaringiz bo'yicha do'kon administratoriga murojaat qiling.</p>
        </Modal>
      )}
    </>
  )
}

const FLAGS = [
  ['allow_return_by_order_id', "Buyurtma ID bo'yicha qaytarish"],
  ['allow_manual_return', 'Erkin miqdorda qaytarish'],
]

function AdminPanel() {
  const stats = useData('/admin/stats')
  const sellers = useData('/admin/sellers')
  const settings = useData('/admin/settings')
  const [offset, setOffset] = useState(0)
  const logs = useData(`/admin/logs?offset=${offset}`)
  const [adding, setAdding] = useState(false)

  const change = async (path, method, body, message) => {
    await run(() => api(path, { method, body }), message)
    sellers.reload(); settings.reload(); logs.reload()
  }

  return (
    <>
      <h2>Admin boshqaruvi</h2>
      {stats.data && (
        <div className="grid stats">
          {[['Jami buyurtmalar', stats.data.orders], ['Sotuvlar', money(stats.data.sales)],
            ['Kam qolgan mahsulotlar', stats.data.low_stock], ['Vazvratlar', stats.data.returns]].map(([k, v]) => (
            <div className="card" key={k}><span className="muted">{k}</span><h2>{v}</h2></div>
          ))}
        </div>
      )}
      <div className="card">
        <h3>Vazvrat sozlamalari</h3>
        {FLAGS.map(([key, label]) => (
          <label className="row between line" key={key}>
            <span>{label}<br /><small className="muted">{key}</small></span>
            <input type="checkbox" className="switch" checked={!!settings.data?.[key]} disabled={!settings.data}
              onChange={(e) => change('/admin/settings', 'PATCH', { [key]: e.target.checked }, 'Saqlandi')} />
          </label>
        ))}
      </div>
      <div className="card">
        <div className="row between"><h3>Sotuvchilar</h3><button className="btn" onClick={() => setAdding(true)}>+ Sotuvchi yaratish</button></div>
        <State {...sellers} empty="Sotuvchi yo'q">
          {sellers.data?.map((s) => (
            <div className="row between wrap line" key={s.id}>
              <div className="row">
                {s.avatar_url && <img className="thumb" src={s.avatar_url} alt="" />}
                <div>
                  <b>{s.first_name} {s.last_name}</b>
                  <div className="muted">{s.email} · {s.role === 'admin' ? 'Admin' : 'Sotuvchi'}{!s.is_active && ' · o‘chirilgan'}</div>
                </div>
              </div>
              {s.role === 'seller' && s.is_active && (
                <div className="row">
                  <button className="btn ghost" onClick={() => confirm(`${s.first_name} admin qilinsinmi?`) &&
                    change(`/admin/sellers/${s.id}/promote`, 'POST', undefined, 'Admin qilindi')}>Admin qilish</button>
                  <button className="btn danger" onClick={() => confirm(`${s.first_name} o'chirilsinmi?`) &&
                    change(`/admin/sellers/${s.id}`, 'DELETE', undefined, "O'chirildi")}>O'chirish</button>
                </div>
              )}
            </div>
          ))}
        </State>
      </div>
      <div className="card">
        <h3>Audit loglari</h3>
        <State {...logs} empty="Yozuv yo'q">
          {logs.data?.map((l) => (
            <details className="line" key={l.id}>
              <summary><b>{l.action}</b> · {l.actor} · <span className="muted">{new Date(l.created_at).toLocaleString('ru-RU')}</span></summary>
              <pre>{l.entity_type} #{l.entity_id ?? '—'} {JSON.stringify(l.payload, null, 1)}</pre>
            </details>
          ))}
        </State>
        <div className="row">
          <button className="btn ghost" disabled={!offset} onClick={() => setOffset(offset - 50)}>← Yangiroq</button>
          <button className="btn ghost" disabled={(logs.data?.length || 0) < 50} onClick={() => setOffset(offset + 50)}>Eskiroq →</button>
        </div>
      </div>
      {adding && (
        <Modal title="Sotuvchi yaratish" onClose={() => setAdding(false)}>
          <PersonForm withAvatar submitLabel="Yaratish" onSubmit={async (body, reset) => {
            if (await run(() => api('/admin/sellers', { method: 'POST', body }), 'Sotuvchi yaratildi')) {
              reset(); setAdding(false); sellers.reload(); logs.reload()
            }
          }} />
        </Modal>
      )}
    </>
  )
}
