import { useEffect, useState } from 'react'
import { api, money } from './api'
import MapPicker from './MapPicker'
import { ProductForm } from './staff'
import { Field, Modal, State, run, useData } from './ui'

function Qty({ qty, max, onChange }) {
  return (
    <div className="qty">
      <button className="btn ghost" disabled={qty === 0} onClick={() => onChange(qty - 1)} aria-label="Ayirish">−</button>
      <b>{qty}</b>
      <button className="btn ghost" disabled={qty >= max} onClick={() => onChange(qty + 1)} aria-label="Qo'shish">+</button>
    </div>
  )
}

export function Search({ user, cart, setCart }) {
  const [q, setQ] = useState('')
  const [category, setCategory] = useState('')
  const [editing, setEditing] = useState(null)
  const { data, error, reload } = useData(`/products?q=${encodeURIComponent(q)}`)
  const categories = [...new Set((data || []).map((p) => p.category).filter(Boolean))]
  const shown = data?.filter((p) => !category || p.category === category)
  const staff = user.role !== 'customer'

  return (
    <>
      <input className="search" placeholder="Mahsulotlarni qidirish…" value={q} onChange={(e) => setQ(e.target.value)} />
      {categories.length > 0 && (
        <div className="chips">
          {['', ...categories].map((c) => (
            <button key={c} className={`chip ${c === category ? 'on' : ''}`} onClick={() => setCategory(c)}>{c || 'Hammasi'}</button>
          ))}
        </div>
      )}
      <State data={shown} error={error} empty="Mahsulot topilmadi">
        <div className="grid">
          {shown?.map((p) => (
            <article className="card product" key={p.id}>
              {p.image_url ? <img src={p.image_url} alt={p.name} loading="lazy" /> : <div className="noimg">📦</div>}
              <h3>{p.name}</h3>
              <b>{money(p.sale_price)}</b>
              {staff ? (
                <>
                  <span className={p.stock_qty <= p.low_stock_threshold ? 'warn' : 'muted'}>Qoldiq: {p.stock_qty}</span>
                  <button className="btn ghost" onClick={() => setEditing(p)}>✎ Tahrirlash</button>
                </>
              ) : p.stock_qty === 0 ? (
                <span className="warn">Tugagan</span>
              ) : (
                <Qty qty={cart[p.id]?.qty || 0} max={Math.min(p.stock_qty, 1000)}
                  onChange={(qty) => setCart((c) => {
                    const next = { ...c, [p.id]: { product: p, qty } }
                    if (!qty) delete next[p.id]
                    return next
                  })} />
              )}
            </article>
          ))}
        </div>
      </State>
      {editing && (
        <Modal title="Mahsulotni tahrirlash" onClose={() => setEditing(null)}>
          <ProductForm product={editing} onDone={() => { setEditing(null); reload() }} />
        </Modal>
      )}
    </>
  )
}

export function Cart({ user, cart, setCart }) {
  const [form, setForm] = useState({
    recipient_name: `${user.first_name} ${user.last_name}`.trim(), recipient_phone: user.phone, address_text: '',
  })
  const [point, setPoint] = useState(null)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState('')
  // Savatchadagi narx va qoldiqni yangilaydi
  useEffect(() => {
    api('/products').then((list) => setCart((c) => Object.fromEntries(Object.entries(c).map(([id, line]) => {
      const product = list.find((p) => p.id === line.product.id)
      return [id, product ? { ...line, product } : line]
    })))).catch(() => {})
  }, [setCart])
  const lines = Object.values(cart)
  const total = lines.reduce((sum, l) => sum + l.qty * l.product.sale_price, 0)
  const bind = (key) => ({ value: form[key], onChange: (e) => setForm({ ...form, [key]: e.target.value }) })

  const submit = async (e) => {
    e.preventDefault()
    if (!point) return run(() => { throw new Error('Xaritadan manzilni tanlang') })
    setBusy(true)
    await run(async () => {
      const order = await api('/orders', {
        method: 'POST',
        body: { ...form, ...point, items: lines.map((l) => ({ product_id: l.product.id, qty: l.qty })) },
      })
      setCart({})
      setDone(order.order_code)
    })
    setBusy(false)
  }

  if (done && !lines.length) return <div className="card"><h2>Buyurtma qabul qilindi ✓</h2><p>Buyurtma ID: <b>{done}</b></p></div>
  if (!lines.length) return <p className="muted">Savatcha bo'sh</p>
  return (
    <form onSubmit={submit} className="narrow">
      <div className="card">
        {lines.map(({ product, qty }) => (
          <div className="row between line" key={product.id}>
            <div><b>{product.name}</b><div className="muted">{money(product.sale_price)} × {qty}</div></div>
            <Qty qty={qty} max={Math.min(product.stock_qty, 1000)} onChange={(n) => setCart((c) => {
              const next = { ...c, [product.id]: { product, qty: n } }
              if (!n) delete next[product.id]
              return next
            })} />
          </div>
        ))}
        <h3>Jami: {money(total)}</h3>
      </div>
      <div className="card">
        <Field label="Qabul qiluvchi" {...bind('recipient_name')} />
        <Field label="Telefon" type="tel" minLength={7} {...bind('recipient_phone')} />
        <Field label="Yetkazib berish manzili" minLength={3} {...bind('address_text')} />
        <MapPicker value={point} onChange={setPoint} />
        <button className="btn wide" disabled={busy}>Buyurtma berish</button>
      </div>
    </form>
  )
}
