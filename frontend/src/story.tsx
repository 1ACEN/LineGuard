import { useCallback, useEffect, useRef, useState, type MouseEvent, type RefObject } from 'react'
import {
  Activity,
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  FastForward,
  Gauge,
  Pause,
  Play,
  Waves,
} from 'lucide-react'
import { Link } from './navigation'
import { DataBadge, IncidentReview, Overview, ReliabilityTest, SensorView } from './evidence'
import { Energy, useEnergy } from './energy'
import type { Replay } from './state'

type FilmName = 'opening' | 'closing'
function useScrollFilm(ref: RefObject<HTMLElement | null>, motion: boolean) {
  const [position, setPosition] = useState(0)
  const [near, setNear] = useState(false)
  useEffect(() => {
    const element = ref.current
    if (!element || !motion) return
    let frame = 0
    const sync = () => {
      frame = 0
      const rect = element.getBoundingClientRect()
      setPosition(Math.max(0, Math.min(1, -rect.top / Math.max(1, rect.height - innerHeight))))
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(sync)
    }
    const observe = new IntersectionObserver((entries) => setNear(entries[0].isIntersecting), {
      rootMargin: '140px',
    })
    observe.observe(element)
    sync()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule)
    return () => {
      observe.disconnect()
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
    }
  }, [motion, ref])
  return { position, near }
}
function Film({
  name,
  position,
  active,
  playback = false,
  manual = false,
  onEnded,
  children,
}: {
  name: FilmName
  position: number
  active: boolean
  playback?: boolean
  manual?: boolean
  onEnded?: () => void
  children?: React.ReactNode
}) {
  const video = useRef<HTMLVideoElement>(null)
  const [ready, setReady] = useState(false)
  const poster = name === 'opening' ? '/media/boiler-hall.webp' : '/media/closing-end.webp'
  useEffect(() => {
    const media = video.current
    if (!media) return
    if (playback) media.play().catch(() => onEnded?.())
    else media.pause()
  }, [playback, active, onEnded])
  useEffect(() => {
    const media = video.current
    if (!media || manual || !ready || !isFinite(media.duration)) return
    const seek = Math.min(media.duration - 0.05, position * media.duration)
    if (Math.abs(media.currentTime - seek) > 0.055) media.currentTime = Math.max(seek, 0)
  }, [ready, position, manual])
  return (
    <div className={'lg-film ' + name + (ready && active && (position > 0 || manual) ? ' visible' : '')}>
      <img
        className="film-poster"
        src={poster}
        alt=""
        fetchPriority={name === 'opening' ? 'high' : undefined}
        loading={name === 'closing' ? 'lazy' : undefined}
      />
      {active && (
        <video
          ref={video}
          muted
          playsInline
          preload="auto"
          aria-hidden="true"
          onLoadedData={() => {
            setReady(true)
            if (playback) video.current?.play().catch(() => onEnded?.())
          }}
          onError={() => {
            setReady(false)
            onEnded?.()
          }}
          onEnded={onEnded}
        >
          <source src={'/media/' + name + '.mp4'} type="video/mp4" />
          <source src={'/media/' + name + '.webm'} type="video/webm" />
        </video>
      )}
      {children}
    </div>
  )
}

export function Story({
  replay,
  motion,
  energy,
}: {
  replay: Replay
  motion: boolean
  energy: ReturnType<typeof useEnergy>
}) {
  const intro = useRef<HTMLElement>(null)
  const entrance = useRef<HTMLElement>(null)
  const opening = useScrollFilm(intro, motion)
  const closing = useScrollFilm(entrance, motion)
  const [playing, setPlay] = useState(false)
  const [started, setStarted] = useState(false)
  const [path, setPath] = useState<'recorded' | 'quality'>('recorded')
  const openFilm = motion && opening.near && (started || opening.position > 0.004)
  const closeFilm = motion && closing.near && closing.position > 0.005 && closing.position < 0.92
  const stop = useCallback(() => setPlay(false), [])
  useEffect(() => {
    if (!started || !motion) return
    const scroll = () => {
      setStarted(false)
      stop()
    }
    window.addEventListener('wheel', scroll, { passive: true, once: true })
    return () => window.removeEventListener('wheel', scroll)
  }, [started, motion, stop])
  function follow() {
    stop()
    document.querySelector('#signals')?.scrollIntoView({ behavior: motion ? 'smooth' : 'instant' })
  }
  function rememberEntry(event: MouseEvent<HTMLAnchorElement>) {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
    window.history.replaceState(window.history.state, '', replay.link('/#enter'))
  }
  const selectedIncident = replay.data?.incidents[replay.eventIndex]
  return (
    <div className={'lg-story' + (motion ? '' : ' reduce-motion')}>
      <section
        ref={intro}
        id="intro"
        data-scene="01"
        className="story-intro"
        aria-labelledby="intro-title"
      >
        <div className="hero">
          <Film
            name="opening"
            position={opening.position}
            active={openFilm}
            manual={started}
            playback={playing && motion}
            onEnded={stop}
          />
          <div className="hero-wash" />
          <div className="hero-inner lg-width">
            <div className="hero-copy">
              <div className="lg-kicker">
                <i /> INDUSTRIAL INTELLIGENCE
              </div>
              <h1 id="intro-title">
                The intelligence
                <br />
                behind industry<span>.</span>
              </h1>
              <p>
                Forecast steam temperature, investigate unusual readings and explore the cost of boiler
                performance.
              </p>
              <div className="hero-actions">
                <Link className="lg-primary" href={replay.link('/app/overview')}>
                  Launch Command Centre <ArrowUpRight size={18} />
                </Link>
                <button onClick={follow} className="lg-secondary">
                  Follow the signal <ArrowDown size={16} />
                </button>
              </div>
            </div>
            <div className="hero-bottom">
              <span>
                <i /> Historical replay · LG-D01
              </span>
              {motion && (
                <div>
                  <button
                    className="lg-quiet"
                    onClick={() => {
                      setStarted(true)
                      setPlay(!playing)
                    }}
                  >
                    {playing ? <Pause size={15} /> : <Play size={15} />}
                    {playing ? 'Pause cinematic' : 'Play cinematic'}
                  </button>
                  <button className="lg-quiet" onClick={follow}>
                    <FastForward size={15} /> Skip intro
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>
      <section
        id="signals"
        data-scene="03"
        className="story-section lg-width"
        aria-labelledby="signals-title"
      >
        <div className="section-intro">
          <div>
            <div className="lg-kicker">
              <Activity size={16} /> SIGNALS
            </div>
            <h2 id="signals-title">Every machine has a signal.</h2>
          </div>
          <p>
            Explore measured signals from a coal-fired steam boiler. The source clock and missing values
            are preserved.
          </p>
        </div>
        <div className="source-strip">
          <DataBadge replay={replay} />
          <span>
            <b>86,400</b> timestamps
          </span>
          <span>
            <b>30</b> sensors
          </span>
          <span>
            <b>5 s</b> intervals
          </span>
        </div>
        {replay.data && <SensorView replay={replay} />}
        <div className="section-links">
          <Link href="/equipment" className="lg-quiet">
            Explore the boiler and reactor animations <ArrowUpRight size={16} />
          </Link>
          <Link
            className="lg-secondary"
            href={replay.link(
              '/#incident',
              selectedIncident ? { system: selectedIncident.affected_subsystem } : undefined,
            )}
            onClick={() => setPath('recorded')}
          >
            Investigate an alert <ArrowRight size={17} />
          </Link>
        </div>
      </section>
      <section
        id="incident"
        data-scene="05"
        className="story-section lg-width"
        aria-labelledby="incident-title"
      >
        <div className="section-intro">
          <div>
            <div className="lg-kicker">
              <Waves size={17} /> INCIDENT REVIEW
            </div>
            <h2 id="incident-title">When normal stops being normal.</h2>
          </div>
          <p>Is the boiler behaving differently, or has the measurement become unreliable?</p>
        </div>
        <div className="lg-tabs story-tabs" aria-label="Investigation mode">
          <button aria-pressed={path === 'recorded'} onClick={() => setPath('recorded')}>
            Recorded excursion
          </button>
          <button aria-pressed={path === 'quality'} onClick={() => setPath('quality')}>
            Sensor reliability test
          </button>
        </div>
        {replay.data &&
          (path === 'recorded' ? (
            <IncidentReview replay={replay} compact />
          ) : (
            <ReliabilityTest replay={replay} />
          ))}
        <div className="section-links">
          <p>What would a change in efficiency cost over a year?</p>
          <Link className="lg-secondary" href={replay.link('/#impact')}>
            Explore the fuel scenario <ArrowRight size={17} />
          </Link>
        </div>
      </section>
      <section
        id="impact"
        data-scene="06"
        className="story-section lg-width"
        aria-labelledby="impact-title"
      >
        <div className="section-intro">
          <div>
            <div className="lg-kicker">
              <Gauge size={17} /> FUEL ECONOMICS
            </div>
            <h2 id="impact-title">Every percentage point has a cost.</h2>
          </div>
          <p>
            Compare two efficiency assumptions at the same steam demand. This scenario uses its own
            assumptions about fuel and operating hours.
          </p>
        </div>
        <Energy state={energy} connected={!!replay.connection} />
        <div className="section-links">
          <Link href="/engineering/benchmarks" className="lg-quiet">
            See measured model performance <ArrowUpRight size={16} />
          </Link>
          <Link href={replay.link('/app/energy')} className="lg-secondary">
            Open energy workspace <ArrowRight size={17} />
          </Link>
        </div>
      </section>
      <section
        ref={entrance}
        id="enter"
        data-scene="07"
        className="story-entry"
        aria-labelledby="enter-title"
      >
        <div className="entry-frame lg-width">
          <div className="entry-heading">
            <div>
              <div className="lg-kicker">
                <i /> COMMAND CENTRE
              </div>
              <h2 id="enter-title">Enter the Command Centre.</h2>
            </div>
            <div className="entry-actions">
              <Link className="lg-primary" href={replay.link('/app/overview')} onClick={rememberEntry}>
                Enter workspace <ArrowUpRight size={18} />
              </Link>
              {motion && (
                <Link href={replay.link('/app/overview')} onClick={rememberEntry} className="lg-quiet">
                  <FastForward size={16} /> Skip transition
                </Link>
              )}
            </div>
          </div>
          {replay.data && (
            <Overview
              replay={replay}
              overlay={
                closeFilm ? (
                  <div
                    className="closing-overlay"
                    style={{
                      opacity: Math.min(1, (0.92 - closing.position) * 8, closing.position * 12),
                    }}
                  >
                    <Film name="closing" position={closing.position} active />
                  </div>
                ) : null
              }
            />
          )}
        </div>
      </section>
      <footer className="story-footer">
        <div className="lg-width">
          <span>LineGuard · Independent industrial analytics project</span>
          <Link href="/engineering">
            Engineering <ArrowUpRight size={14} />
          </Link>
        </div>
      </footer>
    </div>
  )
}
