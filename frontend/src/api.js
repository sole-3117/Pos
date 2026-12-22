export const token = {
  get: () => localStorage.getItem('token'),
  set: (t) => (t ? localStorage.setItem('token', t) : localStorage.removeItem('token')),
}

export async function api(path, { method = 'GET', body } = {}) {
  const headers = {}
  if (token.get()) headers.Authorization = `Bearer ${token.get()}`
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(body)
  }
  const res = await fetch(`/api${path}`, { method, headers, body })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith('/auth/')) {
      token.set(null)
      location.reload()
    }
    const detail = Array.isArray(data.detail)
      ? "Maydonlarni tekshiring: " + data.detail.map((d) => d.loc.at(-1)).join(', ')
      : data.detail
    throw new Error(detail || `Xatolik (${res.status})`)
  }
  return data
}

// Rasmni yuklashdan oldin kichraytiradi
export async function uploadImage(file) {
  const img = await createImageBitmap(file)
  const scale = Math.min(1, 900 / Math.max(img.width, img.height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(img.width * scale)
  canvas.height = Math.round(img.height * scale)
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#fff'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
  const blob = await new Promise((r) => canvas.toBlob(r, 'image/jpeg', 0.82))
  const form = new FormData()
  form.append('file', blob, 'image.jpg')
  return (await api('/images', { method: 'POST', body: form })).url
}

export const money = (v) => `${Number(v).toLocaleString('ru-RU')} so'm`
