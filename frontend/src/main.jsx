import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Account, PersonForm } from './account'
import { api, token, uploadImage } from './api'
import { Cart, Search } from './shop'
import { AddProduct, Orders, Returns } from './staff'
import { Field, Password, Toast, run } from './ui'
import './style.css'

window.Telegram?.WebApp?.ready()
window.Telegram?.WebApp?.expand()

function Auth({ onUser }) {
  const [register, setRegister] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [avatar, setAvatar] = useState(null)

  const enter = (path, body) => run(async () => {
    const res = await api(path, { method: 'POST', body })
    token.set(res.token)
    let user = res.user
    if (register && avatar) {
      // Rasm yuklash uchun token kerak, shuning uchun hisob ochilgandan keyin
      await run(async () => {
        const avatar_url = await uploadImage(avatar)
        const { first_name, last_name, phone } = user
        user = await api('/me', { method: 'PATCH', body: { first_name, last_name, phone, avatar_url } })
      })
    }
    onUser(user)
  })

  return (
    <div className="auth card">
      <h1>Sotuv paneli</h1>
      {register ? (
        <>
          <label className="field"><span>Rasm</span><input type="file" accept="image/*" onChange={(e) => setAvatar(e.target.files[0])} /></label>
          <PersonForm submitLabel="Ro'yxatdan o'tish" onSubmit={(body) => enter('/auth/register', body)} />
        </>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); enter('/auth/login', { email, password }) }}>
          <Field label="Elektron pochta" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <Password value={password} onChange={(e) => setPassword(e.target.value)} />
          <button className="btn wide">Kirish</button>
        </form>
      )}
      <button className="btn ghost wide" onClick={() => setRegister(!register)}>{register ? 'Kirishga qaytish' : 'Hisob yaratish'}</button>
    </div>
  )
}

const TABS = {
  customer: [['search', '🔍', 'Qidiruv'], ['cart', '🛒', 'Savatcha'], ['account', '👤', 'Hisob']],
  staff: [['search', '🔍', 'Qidiruv'], ['orders', '📋', 'Buyurtmalar'], ['add', '➕', "Qo'shish"],
    ['returns', '↩️', 'Vazvrat'], ['account', '👤', 'Hisob']],
}

function Shop({ user, setUser }) {
  const [tab, setTab] = useState('search')
  const [cart, setCart] = useState(() => {
    try { return JSON.parse(localStorage.getItem(`cart:${user.id}`)) || {} } catch { return {} }
  })
  useEffect(() => localStorage.setItem(`cart:${user.id}`, JSON.stringify(cart)), [cart, user.id])
  // Rol o'zgarsa (admin qilish) menyu o'zi yangilanadi
  useEffect(() => {
    const timer = setInterval(() => api('/me').then(setUser).catch(() => {}), 30000)
    return () => clearInterval(timer)
  }, [setUser])

  const tabs = TABS[user.role === 'customer' ? 'customer' : 'staff']
  const current = tabs.some(([k]) => k === tab) ? tab : 'search'
  const count = Object.values(cart).reduce((n, l) => n + l.qty, 0)
  const pages = {
    search: <Search user={user} cart={cart} setCart={setCart} />,
    cart: <Cart user={user} cart={cart} setCart={setCart} />,
    orders: <Orders user={user} />,
    add: <AddProduct />,
    returns: <Returns />,
    account: <Account user={user} setUser={setUser} logout={() => setUser(null)} />,
  }

  return (
    <div className="layout">
      <nav>
        <strong className="brand">SOTUV PANELI</strong>
        {tabs.map(([key, icon, label]) => (
          <button key={key} className={key === current ? 'on' : ''} onClick={() => setTab(key)}>
            <span>{icon}</span>{label}{key === 'cart' && count > 0 && ` (${count})`}
          </button>
        ))}
      </nav>
      <main>{pages[current]}</main>
    </div>
  )
}

function App() {
  const [user, setUser] = useState(undefined)
  const [error, setError] = useState('')
  const load = () => {
    setError('')
    if (!token.get()) return setUser(null)
    api('/me').then(setUser).catch((e) => setError(e.message))
  }
  useEffect(load, [])
  if (error) return <div className="auth card"><p>{error}</p><button className="btn" onClick={load}>Qayta urinish</button></div>
  if (user === undefined) return null
  return user ? <Shop key={user.id} user={user} setUser={setUser} /> : <Auth onUser={setUser} />
}

createRoot(document.getElementById('root')).render(<><App /><Toast /></>)
