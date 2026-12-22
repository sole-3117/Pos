import { useCallback, useEffect, useState } from 'react'
import { api, uploadImage } from './api'

export function useData(path) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const reload = useCallback(
    () => api(path).then((d) => { setData(d); setError('') }).catch((e) => setError(e.message)),
    [path],
  )
  useEffect(() => { reload() }, [reload])
  return { data, error, reload }
}

export function toast(text) {
  window.dispatchEvent(new CustomEvent('toast', { detail: text }))
}

export function Toast() {
  const [text, setText] = useState('')
  useEffect(() => {
    let timer
    const show = (e) => {
      setText(e.detail)
      clearTimeout(timer)
      timer = setTimeout(() => setText(''), 3500)
    }
    window.addEventListener('toast', show)
    return () => window.removeEventListener('toast', show)
  }, [])
  return text ? <div className="toast" role="status">{text}</div> : null
}

export async function run(fn, success) {
  try {
    await fn()
    if (success) toast(success)
    return true
  } catch (e) {
    toast(e.message)
    return false
  }
}

export function Field({ label, ...props }) {
  return <label className="field"><span>{label}</span><input required {...props} /></label>
}

export function Password(props) {
  const [show, setShow] = useState(false)
  return (
    <label className="field">
      <span>Parol</span>
      <div className="row">
        <input type={show ? 'text' : 'password'} required {...props} />
        <button type="button" className="btn ghost" aria-label="Parolni ko'rsatish" onClick={() => setShow(!show)}>
          {show ? '🙈' : '👁'}
        </button>
      </div>
    </label>
  )
}

export function ImagePick({ value, onChange, label = 'Rasm' }) {
  const pick = (e) => {
    const file = e.target.files[0]
    if (file) run(async () => onChange(await uploadImage(file)))
  }
  return (
    <label className="field">
      <span>{label}</span>
      {value && <img className="thumb" src={value} alt="" />}
      <input type="file" accept="image/*" onChange={pick} />
    </label>
  )
}

export function Modal({ title, onClose, children }) {
  return (
    <div className="overlay" onClick={onClose}>
      <div className="modal card" onClick={(e) => e.stopPropagation()}>
        <div className="row between">
          <h2>{title}</h2>
          <button className="btn ghost" onClick={onClose} aria-label="Yopish">✕</button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function State({ data, error, empty, children }) {
  if (error) return <p className="muted">{error}</p>
  if (!data) return <p className="muted">Yuklanmoqda…</p>
  if (data.length === 0) return <p className="muted">{empty}</p>
  return children
}
