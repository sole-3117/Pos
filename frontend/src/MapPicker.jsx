import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { toast } from './ui'

export default function MapPicker({ value, onChange }) {
  const box = useRef(null)
  const map = useRef(null)
  const marker = useRef(null)
  const change = useRef(onChange)
  change.current = onChange

  useEffect(() => {
    map.current = L.map(box.current).setView([41.3111, 69.2797], 12)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '© OpenStreetMap',
    }).addTo(map.current)
    map.current.on('click', (e) => {
      const p = e.latlng.wrap()
      change.current({ lat: p.lat, lng: p.lng })
    })
    return () => { map.current.remove(); marker.current = null }
  }, [])

  useEffect(() => {
    if (!value) return
    if (!marker.current) marker.current = L.circleMarker(value, { radius: 10, color: '#0f766e', fillOpacity: 0.8 }).addTo(map.current)
    else marker.current.setLatLng(value)
  }, [value])

  const locate = () => navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      const p = { lat: coords.latitude, lng: coords.longitude }
      map.current.setView(p, 16)
      change.current(p)
    },
    () => toast('Joylashuv aniqlanmadi, xaritadan tanlang'),
  )

  return (
    <div>
      <div ref={box} className="map" />
      <button type="button" className="btn ghost" onClick={locate}>📍 Mening joylashuvim</button>
      <span className="muted">{value ? ' Nuqta tanlandi ✓' : ' Xaritadan nuqtani bosing'}</span>
    </div>
  )
}
