import { useEffect, useState } from 'react'
import { api, money } from './api'
import { Field, ImagePick, State, run, useData } from './ui'

const STATUS = {
  new: 'Yangi', assigned: 'Biriktirilgan', in_progress: 'Jarayonda',
  delivered: 'Yetkazildi', cancelled: 'Bekor qilindi', returned: 'Qaytarildi',
}

export function Orders({ user }) {
  const { data, error, reload } = useData('/orders')
  const [sellers, setSellers] = useState([])
  useEffect(() => {
    if (user.role === 'admin') run(async () => setSellers((await api('/admin/sellers')).filter((s) => s.is_active)))
    const timer = setInterval(reload, 15000)
    return () => clearInterval(timer)
  }, [user.role, reload])

  const act = async (path, method, body, message) => {
    await run(() => api(path, { method, body }), message)
    reload()
  }

  return (
    <State data={data} error={error} empty="Buyurtma yo'q">
      <div className="list">
        {data?.map((o) => {
          const open = ['new', 'assigned', 'in_progress'].includes(o.status)
          const mine = user.role === 'admin' || o.assigned_seller_id === user.id
          const status = (s, label, cls = '') => (
            <button className={`btn ${cls}`} onClick={() => {
              if (s !== 'cancelled' || confirm(`${o.order_code} bekor qilinsinmi?`))
                act(`/orders/${o.id}/status`, 'PATCH', { status: s }, 'Holat yangilandi')
            }}>{label}</button>
          )
          return (
            <article className="card" key={o.id}>
              <div className="row between"><h3>{o.order_code}</h3><span className={`badge ${o.status}`}>{STATUS[o.status]}</span></div>
              <div>{o.recipient_name} · <a href={`tel:${o.recipient_phone}`}>{o.recipient_phone}</a></div>
              <div className="muted">{o.address_text} · <a href={o.map_url} target="_blank" rel="noreferrer">Xarita</a></div>
              <ul>{o.items.map((i) => <li key={i.product_id}>{i.qty} × {i.name}{i.returned > 0 && ` (qaytgan: ${i.returned})`}</li>)}</ul>
              <b>{money(o.total_amount)}</b>
              <div className="muted">Sotuvchi: {o.seller_name || '—'}</div>
              <div className="row wrap">
                {o.status === 'new' && !o.assigned_seller_id && (
                  <button className="btn" onClick={() => act(`/orders/${o.id}/accept`, 'POST', undefined, 'Qabul qilindi')}>Qabul qilish</button>
                )}
                {mine && o.status === 'assigned' && status('in_progress', 'Jarayonga olish')}
                {mine && o.status === 'in_progress' && status('delivered', 'Yetkazildi')}
                {mine && open && status('cancelled', 'Bekor qilish', 'danger')}
                {user.role === 'admin' && open && (
                  <select value="" aria-label="Buyurtma ko'chirish" onChange={(e) =>
                    act(`/orders/${o.id}/transfer`, 'POST', { to_seller_id: Number(e.target.value) }, "Ko'chirildi")}>
                    <option value="" disabled>Buyurtma ko'chirish…</option>
                    {sellers.filter((s) => s.id !== o.assigned_seller_id).map((s) => (
                      <option key={s.id} value={s.id}>{s.first_name} {s.last_name}</option>
                    ))}
                  </select>
                )}
              </div>
            </article>
          )
        })}
      </div>
    </State>
  )
}

const EMPTY = { name: '', category: '', image_url: null, cost_price: '', sale_price: '', stock_qty: '', low_stock_threshold: '', note: '' }

export function ProductForm({ product, onDone }) {
  const [form, setForm] = useState(() => (product ? { ...product } : EMPTY))
  const [busy, setBusy] = useState(false)
  const bind = (key) => ({ value: form[key], onChange: (e) => setForm({ ...form, [key]: e.target.value }) })
  const number = { type: 'number', min: 0, step: 1, inputMode: 'numeric' }

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    const body = Object.fromEntries(Object.keys(EMPTY).map((k) => [k, form[k]]))
    // Qoldiq o'zgartirilmagan bo'lsa yuborilmaydi: parallel sotuvlar yo'qolmasin
    if (product && Number(form.stock_qty) === product.stock_qty) delete body.stock_qty
    const ok = await run(
      () => api(product ? `/products/${product.id}` : '/products', { method: product ? 'PATCH' : 'POST', body }),
      'Saqlandi',
    )
    setBusy(false)
    if (!ok) return
    if (!product) setForm(EMPTY)
    onDone?.()
  }

  return (
    <form onSubmit={submit} className="narrow">
      <ImagePick value={form.image_url} onChange={(image_url) => setForm((f) => ({ ...f, image_url }))} />
      <Field label="Nomi" {...bind('name')} />
      <Field label="Kelish narxi" {...number} {...bind('cost_price')} />
      <Field label="Sotilish narxi" {...number} min={1} {...bind('sale_price')} />
      <Field label="Mahsulot turi" required={false} {...bind('category')} />
      <Field label="Eslatma (mahsulot haqida)" required={false} {...bind('note')} />
      <Field label="Miqdori" {...number} {...bind('stock_qty')} />
      <Field label="Qancha qolganda eslatsin" {...number} {...bind('low_stock_threshold')} />
      <button className="btn wide" disabled={busy}>Saqlash</button>
    </form>
  )
}

export function AddProduct() {
  const low = useData('/products/low-stock')
  return (
    <>
      <div className="card"><h2>Mahsulot qo'shish</h2><ProductForm onDone={low.reload} /></div>
      {low.data?.length > 0 && (
        <div className="card">
          <h3 className="warn">⚠️ Kam qolgan mahsulotlar</h3>
          {low.data.map((p) => <div key={p.id}>{p.name} — {p.stock_qty} dona</div>)}
        </div>
      )}
    </>
  )
}

export function Returns() {
  const modes = useData('/returns/modes')
  const [picked, setPicked] = useState('')
  const allowed = [
    modes.data?.allow_return_by_order_id && ['by_order_id', "Buyurtma ID bo'yicha"],
    modes.data?.allow_manual_return && ['manual', 'Erkin miqdor'],
  ].filter(Boolean)
  const mode = allowed.some(([k]) => k === picked) ? picked : allowed[0]?.[0]

  if (!modes.data) return <State {...modes} />
  if (!mode) return <p className="muted">Vazvrat rejimlari admin tomonidan o'chirilgan</p>
  return (
    <div className="narrow">
      <div className="chips">
        {allowed.map(([k, label]) => <button key={k} className={`chip ${k === mode ? 'on' : ''}`} onClick={() => setPicked(k)}>{label}</button>)}
      </div>
      <ReturnForm key={mode} mode={mode} />
    </div>
  )
}

function ReturnForm({ mode }) {
  const byOrder = mode === 'by_order_id'
  const orders = useData('/orders')
  const products = useData('/products')
  const [code, setCode] = useState('')
  const [productId, setProductId] = useState('')
  const [qty, setQty] = useState(1)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  const order = orders.data?.find((o) => o.order_code === code.trim().toUpperCase())
  const options = byOrder
    ? (order?.items || []).map((i) => [i.product_id, `${i.name} (qaytarish mumkin: ${i.qty - i.returned})`])
    : (products.data || []).map((p) => [p.id, p.name])

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    await run(async () => {
      const res = await api('/returns', {
        method: 'POST',
        body: { mode, order_code: byOrder ? code : null, product_id: Number(productId), qty: Number(qty), reason },
      })
      setProductId(''); setQty(1); setReason('')
      orders.reload()
      alert(`Qaytarildi. Qaytariladigan summa: ${money(res.refund_amount)}`)
    })
    setBusy(false)
  }

  return (
    <form className="card" onSubmit={submit}>
      {byOrder && <Field label="Buyurtma ID" placeholder="ORD-1001" value={code} onChange={(e) => { setCode(e.target.value); setProductId('') }} />}
      <label className="field">
        <span>Mahsulot</span>
        <select required value={productId} onChange={(e) => setProductId(e.target.value)}>
          <option value="" disabled>Tanlang…</option>
          {options.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </label>
      <Field label="Miqdor" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} />
      <Field label="Sabab" required={false} value={reason} onChange={(e) => setReason(e.target.value)} />
      <button className="btn wide" disabled={busy}>Vazvrat qilish</button>
    </form>
  )
}
