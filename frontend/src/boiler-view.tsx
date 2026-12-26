import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Rotate3D, RotateCcw } from 'lucide-react'
import { systems, type System } from './replay'
import type { View } from './scene'

export function BoilerView({
  system,
  onSelect,
  fixed = false,
  compact = false,
  overlay,
}: {
  system: System
  onSelect?: (value: System) => void
  fixed?: boolean
  compact?: boolean
  overlay?: ReactNode
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [ready, setReady] = useState(false)
  const [changed, setChanged] = useState(false)
  const [mobile, setMobile] = useState(() => matchMedia('(max-width: 640px)').matches)
  const drag = useRef<{ startX: number; startY: number; yaw: number; tilt: number } | null>(null)
  const view = useRef<View>({ phase: 0, paused: true, tilt: 0, yaw: 0, sensor: 0, active: false })
  const selected = systems.findIndex((item) => item.key === system)
  view.current.sensor = selected === 3 ? 0 : 7 + selected
  view.current.highlight = compact && !fixed ? '' : (systems[selected]?.part ?? '')
  useEffect(() => {
    const media = matchMedia('(max-width: 640px)')
    const resize = () => setMobile(media.matches)
    media.addEventListener('change', resize)
    return () => media.removeEventListener('change', resize)
  }, [])
  useEffect(() => {
    if (mobile) return
    const surface = canvas.current!
    let loaded = false,
      cancelled = false
    let cleanup: (() => void) | null = null
    const observe = new IntersectionObserver(
      (entries) => {
        const active = entries[0].isIntersecting
        view.current.active = active
        if (active && !loaded) {
          loaded = true
          import('./scene')
            .then(({ mount }) => {
              if (!cancelled) cleanup = mount(surface, false, view.current, () => setReady(true))
            })
            .catch(() => setReady(false))
        }
      },
      { rootMargin: '100px' },
    )
    const lost = () => {
      cleanup?.()
      cleanup = null
      setReady(false)
    }
    observe.observe(surface)
    surface.addEventListener('webglcontextlost', lost)
    return () => {
      cancelled = true
      observe.disconnect()
      surface.removeEventListener('webglcontextlost', lost)
      cleanup?.()
    }
  }, [mobile])
  return (
    <div
      className={'boiler-view' + (compact ? ' compact' : '')}
      aria-label="Conceptual boiler schematic"
    >
      <picture className="boiler-poster" style={{ visibility: ready && !mobile ? 'hidden' : 'visible' }}>
        <img
          src={compact ? '/media/closing-end.webp' : '/boiler-0.webp'}
          alt="Conceptual steam boiler showing the drum, internal tubes and inspection platform"
          loading="lazy"
        />
      </picture>
      {!mobile && (
        <canvas
          ref={canvas}
          style={{ visibility: ready ? 'visible' : 'hidden' }}
          aria-hidden="true"
          className={fixed ? '' : 'orbit-canvas'}
          onPointerDown={(event) => {
            if (fixed) return
            event.currentTarget.setPointerCapture(event.pointerId)
            drag.current = {
              startX: event.clientX,
              startY: event.clientY,
              yaw: view.current.yaw,
              tilt: view.current.tilt,
            }
          }}
          onPointerMove={(event) => {
            const start = drag.current
            if (!start) return
            view.current.yaw = start.yaw - (event.clientX - start.startX) * 0.008
            view.current.tilt = Math.max(
              -0.52,
              Math.min(0.62, start.tilt + (event.clientY - start.startY) * 0.006),
            )
            setChanged(true)
          }}
          onLostPointerCapture={() => (drag.current = null)}
        />
      )}
      {!mobile &&
        onSelect &&
        systems.map((item, i) => (
          <button
            key={item.key}
            data-anchor={i + 7}
            hidden={!ready}
            type="button"
            className="boiler-anchor"
            title={item.label}
            aria-label={'Inspect ' + item.label}
            aria-pressed={item.key === system}
            onClick={() => onSelect(item.key)}
          />
        ))}
      <span className="schematic-badge">Conceptual boiler schematic</span>
      {!mobile && !onSelect && fixed && (
        <span
          data-anchor={selected + 7}
          hidden={!ready}
          className="equipment-warning"
          aria-hidden="true"
        />
      )}
      {ready && !mobile && !fixed && (
        <div className="boiler-orbit">
          {changed ? (
            <button
              className="lg-quiet"
              onClick={() => {
                view.current.yaw = 0
                view.current.tilt = 0
                setChanged(false)
              }}
            >
              <RotateCcw size={14} /> Reset view
            </button>
          ) : (
            <span>
              <Rotate3D size={15} /> Drag to rotate
            </span>
          )}
        </div>
      )}
      {overlay}
    </div>
  )
}
