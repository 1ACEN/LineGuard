import { useState } from 'react'
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Box,
  ChartNoAxesCombined,
  FlaskConical,
  Gauge,
  LayoutDashboard,
  PanelLeft,
  RotateCcw,
  ShieldCheck,
  TriangleAlert,
} from 'lucide-react'
import { Link, useNavigation } from './navigation'
import {
  DataBadge,
  DriftPanel,
  IncidentReview,
  Overview,
  Playback,
  Predictions,
  ReliabilityTest,
  SensorView,
} from './evidence'
import { Energy, useEnergy } from './energy'
import { clock } from './replay'
import type { Replay } from './state'

export const workspaces = [
  { key: 'overview', name: 'Overview', icon: LayoutDashboard },
  { key: 'equipment', name: 'Equipment', icon: Box },
  { key: 'predictions', name: 'Predictions', icon: ChartNoAxesCombined },
  { key: 'incidents', name: 'Incidents', icon: TriangleAlert },
  { key: 'energy', name: 'Energy', icon: Gauge },
  { key: 'reliability', name: 'Reliability', icon: ShieldCheck },
  { key: 'simulation', name: 'Simulation', icon: FlaskConical },
]

export function Workspace({ replay, energy }: { replay: Replay; energy: ReturnType<typeof useEnergy> }) {
  const { location } = useNavigation()
  const [collapsed, collapse] = useState(false)
  const route = location.pathname.split('/')[2]
  const active = workspaces.find((item) => item.key === route) ?? workspaces[0]
  const timestamp = (replay.sample ?? replay.previous)?.rows.at(-1)?.date
  return (
    <div className={'workspace' + (collapsed ? ' collapsed' : '')}>
      <aside className="workspace-rail">
        <button
          className="lg-quiet rail-toggle"
          onClick={() => collapse(!collapsed)}
          aria-expanded={!collapsed}
          aria-label="Toggle workspace navigation"
        >
          <PanelLeft size={18} />
          <span>Workspace</span>
        </button>
        <nav aria-label="Workspace sections">
          {workspaces.map(({ key, name, icon: Icon }) => (
            <Link
              key={key}
              href={replay.link('/app/' + key)}
              title={name}
              aria-label={name}
              aria-current={key === active.key ? 'page' : undefined}
            >
              <Icon size={17} />
              <span>{name}</span>
            </Link>
          ))}
        </nav>
        <Link href={replay.link('/#enter')} className="rail-back" title="Back to story">
          <ArrowLeft size={17} />
          <span>Back to story</span>
        </Link>
      </aside>
      <div className="workspace-body">
        <div className="workspace-top">
          <div>
            <DataBadge replay={replay} />
            <span className="lg-mono workspace-clock">
              {timestamp ? clock(timestamp) : 'Waiting for replay'} · Time zone unknown
            </span>
          </div>
          <div>
            <span className="lg-mono release">Model {replay.data?.manifest.release ?? '—'}</span>
            <button
              className="lg-secondary"
              onClick={replay.toggleConnection}
              disabled={replay.connecting}
            >
              <Activity size={15} />
              {replay.connecting
                ? 'Connecting…'
                : replay.connection
                  ? 'Use recorded example'
                  : 'Connect local API'}
            </button>
          </div>
        </div>
        {!replay.connection && replay.connectError && (
          <p className="api-feedback" role="status">
            {replay.connectError} Showing the captured replay.
          </p>
        )}
        {replay.status === 'lost' && (
          <div className="api-feedback" role="status">
            {replay.error} Active guidance is suspended.{' '}
            <button className="lg-quiet" onClick={replay.retry}>
              Retry connection
            </button>
          </div>
        )}
        <header className="workspace-title">
          <div>
            <p className="lg-kicker">
              <i /> COMMAND CENTRE
            </p>
            <h1>{active.name}</h1>
          </div>
          <span className="lg-muted">Read-only decision support</span>
        </header>
        {replay.data && (
          <>
            {active.key === 'overview' && <Overview replay={replay} />}
            {active.key === 'equipment' && <SensorView replay={replay} showTags />}
            {active.key === 'predictions' && <Predictions replay={replay} />}
            {active.key === 'incidents' && <IncidentReview replay={replay} />}
            {active.key === 'energy' && <Energy state={energy} connected={!!replay.connection} />}
            {active.key === 'reliability' && (
              <>
                <ReliabilityTest replay={replay} />
                <DriftPanel replay={replay} />
              </>
            )}
            {active.key === 'simulation' && <ReliabilityTest replay={replay} />}
            {!['energy', 'incidents'].includes(active.key) && <Playback replay={replay} />}
          </>
        )}
        <p className="workspace-footer">
          Recorded example captured {replay.data?.manifest.date ?? '—'} · Model inputs are prepared,
          including imputation where needed. Source timestamps have no verified time zone.
        </p>
      </div>
    </div>
  )
}
const steps = [
  [
    'Observe',
    'A boiler sends a new reading every five seconds. What happens when one of those readings stops changing?',
  ],
  ['Simulate', 'Select Frozen to test a sensor that stops updating. The recorded trace stays visible.'],
  ['Detect', 'Inspect the reliability verdict and see what happens to the next-minute estimate.'],
  ['Diagnose', 'Review an independent historical alert. The evidence is ranked at its recorded peak.'],
  ['Evaluate', 'Change one efficiency or fuel price assumption and review the annual cost difference.'],
  ['Protect', 'Review the withheld forecast before an operator relies on the frozen sensor.'],
  ['Recover', 'Restore historical input. The estimate returns after a passing reliability check.'],
]
export function Demo({ replay, energy }: { replay: Replay; energy: ReturnType<typeof useEnergy> }) {
  const { location, go } = useNavigation()
  const stepValue = location.searchParams.get('step')
  const step = stepValue && /^[0-6]$/.test(stepValue) ? Number(stepValue) : 0
  function jump(value: number) {
    const next = Math.max(0, Math.min(6, value))
    const url = new URL(
      replay.link('/demo', {
        cursor: replay.data!.manifest.reference,
        ...(next === 0
          ? { scenario: 'historical' as const }
          : next === 2 || next === 5
            ? { scenario: 'frozen' as const }
            : {}),
      }),
      window.location.origin,
    )
    url.searchParams.set('step', String(next))
    go(url.pathname + url.search)
  }
  return (
    <div className="lg-width guided-demo">
      <div className="lg-kicker">
        <Activity size={17} /> GUIDED DEMO
      </div>
      <div className="demo-head">
        <div>
          <h1>{steps[step][0]}</h1>
          <p className="page-lede">{steps[step][1]}</p>
        </div>
        <DataBadge replay={replay} />
      </div>
      {replay.data && (
        <>
          <div className="lg-tabs demo-steps" aria-label="Guided demo steps">
            {steps.map(([label], i) => (
              <button key={label} aria-current={step === i ? 'step' : undefined} onClick={() => jump(i)}>
                {label}
              </button>
            ))}
          </div>
          {step === 0 && <Overview replay={replay} />}
          {[1, 2, 5, 6].includes(step) && <ReliabilityTest replay={replay} />}
          {step === 3 && <IncidentReview replay={replay} />}
          {step === 4 && <Energy state={energy} connected={!!replay.connection} />}
          <div className="demo-actions">
            <div>
              <button className="lg-secondary" disabled={step === 0} onClick={() => jump(step - 1)}>
                <ArrowLeft size={16} /> Back
              </button>
              <button className="lg-quiet" onClick={() => jump(0)}>
                <RotateCcw size={16} /> Restart
              </button>
            </div>
            <div>
              <Link href={replay.link('/app/overview')} className="lg-quiet">
                Exit to app
              </Link>
              {step < 6 ? (
                <button className="lg-primary" onClick={() => jump(step + 1)}>
                  Next <ArrowRight size={16} />
                </button>
              ) : (
                <Link className="lg-primary" href="/engineering/benchmarks">
                  Model comparison <ArrowRight size={16} />
                </Link>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  )
}
