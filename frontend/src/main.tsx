import { useEffect, useRef, useState } from 'react'
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  Box,
  ChevronRight,
  CircleAlert,
  Maximize,
  Minimize,
  Mouse,
  Pause,
  Play,
  RotateCcw,
  Rotate3D,
  X,
  Gauge,
  FlaskConical,
} from 'lucide-react'
import type { View } from './scene'
import { machines, chapters, readings } from './content'
import { Link } from './navigation'
import '@fontsource-variable/space-grotesk'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import './style.css'

const reduced = matchMedia('(prefers-reduced-motion: reduce)')
const last = chapters.length - 1
const clamp = (n: number, max = last) => Math.max(0, Math.min(max, n))

function Archive() {
  type Event = { event_time: string; sensors: Record<string, number | null> }
  const [events, setEvents] = useState<Event[]>([])
  const [failed, fail] = useState(false)
  const [cursor, seek] = useState(0)
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 15000)
    let active = true
    fetch('/v1/telemetry/events?limit=120', { signal: controller.signal })
      .then(async (r) => {
        if (!r.ok) throw Error()
        const data = await r.json()
        if (
          !data.events?.length ||
          !data.events.every(
            (e: Event & { data_origin: string; dataset_id: string }) =>
              e.data_origin === 'measured_historical_replay' &&
              e.dataset_id === 'LG-D01' &&
              e.event_time &&
              e.sensors,
          )
        )
          throw Error()
        if (active) setEvents(data.events)
      })
      .catch(() => {
        if (active) fail(true)
      })
      .finally(() => clearTimeout(timer))
    return () => {
      active = false
      clearTimeout(timer)
      controller.abort()
    }
  }, [attempt])
  const event = events[cursor]
  const value = event?.sensors['TE_8332A.AV_0#']
  return (
    <section className="archive">
      <small>Historical replay · LG-D01</small>
      {failed ? (
        <>
          <p>Archive unavailable. Start the local LineGuard API to read recorded samples.</p>
          <button
            onClick={() => {
              fail(false)
              retry(attempt + 1)
            }}
          >
            Retry connection
          </button>
        </>
      ) : !event ? (
        <p>Loading recorded samples…</p>
      ) : (
        <>
          <p>Outlet steam temperature</p>
          <strong>{typeof value === 'number' ? value.toFixed(2) + ' °C' : 'Missing sample'}</strong>
          <input
            aria-label="Recorded sample"
            type="range"
            min={0}
            max={events.length - 1}
            value={cursor}
            onChange={(e) => seek(+e.target.value)}
          />
          <p>{event.event_time.replace('T', ' ')} · Time zone unknown</p>
          <small>TE_8332A.AV_0# · 5 s intervals</small>
        </>
      )}
    </section>
  )
}

export default function EquipmentTour() {
  const [id, select] = useState(0)
  const [step, setStep] = useState(0)
  const [chosen, choose] = useState<number | null>(null)
  const [playing, play] = useState(false)
  const [paused, pause] = useState(() => localStorage.getItem('motion') === 'off' || reduced.matches)
  const [full, fullscreen] = useState(false)
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  const [tick, setTick] = useState(0)
  const [history, showArchive] = useState(false)
  const [rotated, rotate] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const drag = useRef<{ x: number; y: number; yaw: number; tilt: number } | null>(null)
  const view = useRef<View>({ phase: 0, yaw: 0, tilt: 0, paused, sensor: 0 })
  const machine = machines[id]
  const [line1, line2, copy] = machine.text[step]
  const sensor = chosen ?? machine.markers[step]
  const values = readings(id, tick, step === 5)
  const reading = values[sensor]
  view.current.sensor = sensor
  view.current.paused = paused

  function reset() {
    view.current.yaw = view.current.tilt = 0
    rotate(false)
  }
  function go(n: number) {
    play(false)
    const target = clamp(n)
    window.scrollTo({
      top: (target * (document.documentElement.scrollHeight - innerHeight)) / last,
      behavior: paused ? 'instant' : 'smooth',
    })
  }
  function toggleTour() {
    if (playing) {
      play(false)
      return
    }
    if (step === last) window.scrollTo({ top: 0, behavior: 'instant' })
    pause(false)
    play(true)
  }
  function inspect() {
    play(false)
    showArchive(false)
    dialog.current?.showModal()
  }
  useEffect(() => {
    let active = true
    let dispose: (() => void) | undefined
    const el = canvas.current!
    function lost() {
      setReady(false)
      setFailed(true)
      dispose?.()
      dispose = undefined
    }
    el.addEventListener('webglcontextlost', lost)
    import('./scene')
      .then(({ mount }) => {
        if (!active) return
        const cleanup = mount(el, !!id, view.current, () => setReady(true))
        if (cleanup) dispose = cleanup
        else lost()
      })
      .catch((e) => {
        console.error(e)
        if (active) lost()
      })
    return () => {
      active = false
      el.removeEventListener('webglcontextlost', lost)
      dispose?.()
    }
  }, [id])
  useEffect(() => {
    const changed = () => fullscreen(!!document.fullscreenElement)
    const motion = () => {
      pause(reduced.matches)
      play(false)
    }
    document.addEventListener('fullscreenchange', changed)
    reduced.addEventListener('change', motion)
    return () => {
      document.removeEventListener('fullscreenchange', changed)
      reduced.removeEventListener('change', motion)
    }
  }, [])
  useEffect(() => {
    if (paused) return
    const timer = setInterval(() => setTick((n) => n + 1), 1800)
    return () => clearInterval(timer)
  }, [paused])
  useEffect(() => {
    function sync() {
      const position = clamp((scrollY / (document.documentElement.scrollHeight - innerHeight)) * last)
      view.current.phase = paused ? Math.round(position) : position
      setStep(Math.round(position))
    }
    sync()
    window.addEventListener('scroll', sync)
    window.addEventListener('resize', sync)
    return () => {
      window.removeEventListener('scroll', sync)
      window.removeEventListener('resize', sync)
    }
  }, [paused])
  useEffect(() => {
    choose(null)
    reset()
  }, [step, id])
  useEffect(() => {
    if (!playing) return
    let req = 0,
      prev = 0,
      position = view.current.phase
    function frame(ms: number) {
      if (prev && !document.hidden) position += Math.min(1000, ms - prev) / 7500
      prev = ms
      window.scrollTo({
        top: (position * (document.documentElement.scrollHeight - innerHeight)) / last,
        behavior: 'instant',
      })
      if (position < last) req = requestAnimationFrame(frame)
      else play(false)
    }
    const stop = () => play(false)
    window.addEventListener('wheel', stop)
    window.addEventListener('touchstart', stop)
    req = requestAnimationFrame(frame)
    return () => {
      cancelAnimationFrame(req)
      window.removeEventListener('wheel', stop)
      window.removeEventListener('touchstart', stop)
    }
  }, [playing])
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (dialog.current?.open || e.metaKey || e.altKey || e.ctrlKey) return
      if (
        [
          'ArrowRight',
          'ArrowLeft',
          'ArrowUp',
          'ArrowDown',
          'PageUp',
          'PageDown',
          'Home',
          'End',
        ].includes(e.key)
      ) {
        e.preventDefault()
        go(
          e.key === 'Home'
            ? 0
            : e.key === 'End'
              ? last
              : step + (['ArrowRight', 'ArrowDown', 'PageDown'].includes(e.key) ? 1 : -1),
        )
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })

  return (
    <main className={paused ? 'paused' : ''}>
      <div className="screen">
        <header>
          <Link href="/#signals" className="brand" aria-label="Back to LineGuard story">
            <img src="/mark.svg" alt="" />
            LineGuard
          </Link>
          <nav aria-label="Equipment">
            {machines.map((item, i) => (
              <button
                key={i}
                aria-pressed={id === i}
                onClick={() => {
                  if (i === id) return
                  setReady(false)
                  setFailed(false)
                  select(i)
                  play(false)
                  showArchive(false)
                }}
              >
                {i ? <FlaskConical /> : <Gauge />}
                {item.name}
              </button>
            ))}
          </nav>
          <div className="tools">
            <button onClick={inspect} className="telemetry" aria-label="Open telemetry">
              <Activity />
              <span>Telemetry</span>
              <ArrowUpRight />
            </button>
            {document.fullscreenEnabled && (
              <button
                className="icon expand"
                aria-label={full ? 'Exit fullscreen' : 'Enter fullscreen'}
                onClick={() =>
                  full ? document.exitFullscreen() : document.documentElement.requestFullscreen()
                }
              >
                {full ? <Minimize /> : <Maximize />}
              </button>
            )}
          </div>
        </header>
        <div className="body">
          <article aria-live="polite">
            <div className="kicker">
              <i /> DIGITAL TWIN <span>/</span> 0{id + 1}
            </div>
            <h1 key={line1}>
              {line1}
              <br />
              {line2}
              <em>.</em>
            </h1>
            <p key={copy}>{copy}</p>
            <div className="actions">
              <button className="primary" onClick={toggleTour} onTouchStart={(e) => e.stopPropagation()}>
                {playing ? (
                  <Pause fill="currentColor" />
                ) : step === last ? (
                  <RotateCcw />
                ) : (
                  <Play fill="currentColor" />
                )}
                {playing ? 'Pause tour' : step === last ? 'Replay tour' : 'Play tour'}
              </button>
              <button className="scroll" onClick={() => go(step === last ? 0 : step + 1)}>
                <Mouse />
                {step === last ? 'Back to start' : 'Scroll to explore'}
              </button>
            </div>
          </article>
          <section className={'stage' + (ready ? ' ready' : '')} aria-label={machine.name + ' model'}>
            <div className="grid" />
            <div className="shadow" />
            {!ready && (
              <img
                className="poster"
                src={'/' + (id ? 'reactor' : 'boiler') + '-' + (step === last ? 0 : step) + '.webp'}
                alt={machine.name + ' · ' + chapters[step]}
              />
            )}
            <canvas
              key={id}
              ref={canvas}
              aria-label={'3D ' + machine.name + ', drag to rotate'}
              onPointerDown={(e) => {
                play(false)
                e.currentTarget.setPointerCapture(e.pointerId)
                drag.current = {
                  x: e.clientX,
                  y: e.clientY,
                  yaw: view.current.yaw,
                  tilt: view.current.tilt,
                }
              }}
              onPointerMove={(e) => {
                if (!drag.current) return
                const { x, y, yaw, tilt } = drag.current
                view.current.yaw = yaw - (e.clientX - x) * 0.009
                view.current.tilt = clamp(tilt + (e.clientY - y) * 0.006 + 0.79, 1.49) - 0.79
                rotate(true)
              }}
              onLostPointerCapture={() => (drag.current = null)}
            />
            <button
              className={'marker' + (reading.warning ? ' warning' : '')}
              aria-label={reading.label + ' details'}
              onClick={inspect}
            >
              <i />
              <svg width="98" height="40" viewBox="0 0 98 40">
                <path d="M0 40L36 4H98" />
              </svg>
              <span>
                {reading.label}
                <b>
                  {reading.value} <small>{reading.unit}</small>
                </b>
              </span>
            </button>
            <div className="orbit">
              {failed ? (
                <span>Static view</span>
              ) : rotated ? (
                <button onClick={reset}>
                  <RotateCcw />
                  Reset view
                </button>
              ) : (
                <span>
                  <Rotate3D />
                  Drag to rotate
                </span>
              )}
            </div>
          </section>
          <div className={'status' + (step === 5 ? ' warning' : '')}>
            {step === 5 ? <CircleAlert /> : <i />}
            {step === 5 ? 'Simulated anomaly' : 'Simulated telemetry'}
          </div>
        </div>
        <footer>
          <div className="counter">
            0{step + 1}
            <span>/ 0{last + 1}</span>
          </div>
          <div className="track" aria-label="Tour chapters">
            {chapters.map((chapter, i) => (
              <button
                key={chapter}
                aria-current={step === i ? 'step' : undefined}
                className={i <= step ? 'visited' : ''}
                onClick={() => go(i)}
              >
                <i />
                <span>{chapter}</span>
              </button>
            ))}
          </div>
          <div className="arrows">
            <button
              className="icon"
              aria-label="Previous chapter"
              disabled={!step}
              onClick={() => go(step - 1)}
            >
              <ArrowLeft />
            </button>
            <button
              className="icon"
              aria-label={step === last ? 'Restart' : 'Next chapter'}
              onClick={() => go(step === last ? 0 : step + 1)}
            >
              {step === last ? <RotateCcw /> : <ArrowRight />}
            </button>
          </div>
        </footer>
      </div>
      <dialog
        ref={dialog}
        onClick={(e) => {
          if (e.target === dialog.current) dialog.current.close()
        }}
        aria-label="Telemetry"
      >
        <div className="panel">
          <div className="panel-head">
            <h2>Telemetry</h2>
            <button
              className="icon"
              aria-label="Close telemetry"
              onClick={() => dialog.current?.close()}
            >
              <X />
            </button>
          </div>
          <p>{machine.name} · Simulated readings</p>
          {values.map(({ label, value, unit, points, warning }, i) => (
            <button
              className={'metric' + (warning ? ' warning' : '')}
              aria-pressed={sensor === i}
              key={i}
              onClick={() => {
                choose(i)
                dialog.current?.close()
              }}
            >
              <span>
                {warning && <CircleAlert />}
                {label}
              </span>
              <svg viewBox="0 0 82 28">
                <polyline points={points} />
              </svg>
              <b>
                {value} {unit}
              </b>
              <ChevronRight />
            </button>
          ))}
          <div className="panel-actions">
            <button
              onClick={() => {
                pause(!paused)
                localStorage.setItem('motion', paused ? 'on' : 'off')
              }}
            >
              {paused ? <Play /> : <Pause />}
              {paused ? 'Enable motion' : 'Reduce motion'}
            </button>
            {!id && (
              <button onClick={() => showArchive(!history)}>
                <Activity />
                {history ? 'Hide replay' : 'Historical replay'}
              </button>
            )}
          </div>
          {history && <Archive />}
          <p className="notice">
            <Box />
            Conceptual model · Read-only demonstration
          </p>
        </div>
      </dialog>
    </main>
  )
}
