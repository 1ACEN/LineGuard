import { lazy, Suspense, useEffect, useState } from 'react'
import { ArrowLeft, ArrowUpRight, GitBranch, Menu, X } from 'lucide-react'
import { Link, useNavigation } from './navigation'
import { Story } from './story'
import { Demo, Workspace } from './workspace'
import { Engineering } from './engineering'
import { useDataset, useReplay } from './state'
import { useEnergy } from './energy'
import { REPOSITORY } from './replay'
import '@fontsource-variable/space-grotesk'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import './lineguard.css'

const Tour = lazy(() => import('./main'))
const media = matchMedia('(prefers-reduced-motion: reduce)')
function useMotion() {
  const [motion, setMotion] = useState(() => !media.matches && localStorage.getItem('motion') !== 'off')
  useEffect(() => {
    const change = () => setMotion(!media.matches && localStorage.getItem('motion') !== 'off')
    media.addEventListener('change', change)
    return () => media.removeEventListener('change', change)
  }, [])
  return [
    motion,
    () =>
      setMotion((prev) => {
        localStorage.setItem('motion', prev ? 'off' : 'on')
        return !prev
      }),
  ] as const
}
export default function App() {
  const { location, go } = useNavigation()
  const dataset = useDataset()
  const replay = useReplay(dataset.data)
  const energy = useEnergy()
  const [motion, toggleMotion] = useMotion()
  const [menu, setMenu] = useState(false)
  const path = location.pathname.replace(/\/$/, '') || '/'
  const home = path === '/'
  const equipment = path === '/equipment'
  const workspace = path === '/app' || path.startsWith('/app/')
  const demo = path === '/demo'
  const engineering = path === '/engineering' || path.startsWith('/engineering/')
  useEffect(() => {
    if (path === '/app') go(replay.link('/app/overview'), true)
    setMenu(false)
    document.title =
      (home
        ? 'Industrial Intelligence'
        : equipment
          ? 'Equipment tours'
          : demo
            ? 'Guided demo'
            : engineering
              ? 'Engineering'
              : 'Command Centre') + ' | LineGuard'
  }, [path])
  if (equipment)
    return (
      <div className="equipment-tour">
        <Suspense fallback={<p className="site-status">Loading equipment tours…</p>}>
          <Tour />
        </Suspense>
      </div>
    )
  return (
    <div
      className={'lineguard' + (motion ? '' : ' motion-disabled') + (workspace ? ' workspace-site' : '')}
    >
      <a href="#site-content" className="skip-content">
        Skip to content
      </a>
      <header className="site-header">
        <div className="site-navigation">
          <Link href="/" className="site-logo">
            <img src="/mark.svg" width="30" height="30" alt="" />
            LineGuard
          </Link>
          <button
            className="lg-icon mobile-menu"
            aria-label={menu ? 'Close navigation' : 'Open navigation'}
            aria-expanded={menu}
            onClick={() => setMenu(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
          <nav className={menu ? 'open' : ''} aria-label="Site navigation">
            <Link
              href={replay.link('/demo')}
              aria-current={demo ? 'page' : undefined}
              onClick={() => setMenu(false)}
            >
              Guided demo
            </Link>
            <Link
              href="/engineering"
              aria-current={engineering ? 'page' : undefined}
              onClick={() => setMenu(false)}
            >
              Engineering
            </Link>
            <Link href="/equipment" onClick={() => setMenu(false)}>
              Equipment tours
            </Link>
            <a className="github-link" href={REPOSITORY} aria-label="GitHub repository">
              <GitBranch size={19} />
            </a>
            <button className="lg-quiet motion-toggle" aria-pressed={!motion} onClick={toggleMotion}>
              Motion {motion ? 'on' : 'off'}
            </button>
            <Link
              className="lg-secondary launch-link"
              href={replay.link('/app/overview')}
              onClick={() => setMenu(false)}
            >
              Launch app <ArrowUpRight size={16} />
            </Link>
          </nav>
        </div>
      </header>
      <main id="site-content" tabIndex={-1}>
        {dataset.error && (
          <div className="site-status" role="status">
            Recorded replay is unavailable.{' '}
            <button className="lg-quiet" onClick={dataset.retry}>
              Retry
            </button>
          </div>
        )}
        {!home && !engineering && !dataset.data && !dataset.error && (
          <p className="site-status" role="status">
            Loading recorded replay…
          </p>
        )}
        {home && <Story replay={replay} motion={motion} energy={energy} />}
        {workspace && <Workspace replay={replay} energy={energy} />}
        {demo && <Demo replay={replay} energy={energy} />}
        {engineering && <Engineering data={dataset.data} />}
        {!home && !workspace && !demo && !engineering && (
          <div className="lg-width engineering">
            <h1>Page unavailable</h1>
            <Link href="/" className="lg-secondary">
              <ArrowLeft size={17} /> Return to LineGuard
            </Link>
          </div>
        )}
      </main>
    </div>
  )
}
