import { useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Check,
  ChevronDown,
  CircleHelp,
  Clock3,
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
} from 'lucide-react'
import { Chart, SteamChart } from './chart'
import { BoilerView } from './boiler-view'
import { Link } from './navigation'
import {
  TARGET,
  clock,
  connectedIncident,
  fixed,
  interval,
  intervalLabel,
  nextMinute,
  replayPreview,
  request,
  scenarios,
  systems,
  type Incident,
  type IncidentSummary,
  type Scenario,
} from './replay'
import type { Replay } from './state'
import type { ReactNode } from 'react'

export const scenarioLabels: Record<Scenario, string> = {
  historical: 'Historical',
  missing: 'Missing',
  frozen: 'Frozen',
  bias: 'Bias ramp',
  offset: '+2 °C offset',
}
const reasons: Record<string, string> = {
  missing: 'The window contains a missing outlet temperature reading.',
  frozen: 'The outlet temperature stayed constant for an unusually long period.',
  'abrupt step': 'A recent temperature jump exceeds the training limit.',
  'excessive change': 'The five-minute temperature change exceeds the training range.',
  'suspected offset': 'A sustained jump was detected. Compare the sensor with a trusted reference before resuming.',
  'offset unresolved': 'The onset check could not establish the offset. An independent reference is needed.',
  'distribution shift': 'The average temperature moved outside the model’s reference range.',
  'within reference': 'The window met the input quality checks.',
}

export function DataBadge({ replay }: { replay: Replay }) {
  return (
    <span className={'lg-badge ' + (replay.status === 'lost' ? 'caution' : 'cyan')}>
      <i />
      {replay.connection
        ? replay.status === 'lost'
          ? 'Connection lost'
          : 'Connected replay'
        : 'Recorded example'}{' '}
      · LG-D01
    </span>
  )
}
export function ReliabilityVerdict({ replay }: { replay: Replay }) {
  const { sample, scenario, status } = replay
  const quality = sample?.quality
  const available = quality?.guidance_available && scenario === 'historical' && sample?.forecast
  if (status === 'checking')
    return (
      <div className="quality notice" role="status">
        <Clock3 />
        <div>
          <strong>Checking input</strong>
          <p>Waiting for the current source window.</p>
        </div>
      </div>
    )
  if (available)
    return (
      <div className="quality pass" role="status">
        <Check />
        <div>
          <strong>Guidance available</strong>
          <p>{reasons[quality.status]} This check evaluates the sensor input.</p>
        </div>
      </div>
    )
  return (
    <div className="quality stop" role="status">
      <AlertTriangle />
      <div>
        <strong>Guidance suspended</strong>
        <p>
          {status === 'lost'
            ? 'The current window could not be verified. Reconnect or switch to the recorded example.'
            : quality
              ? quality.guidance_available
                ? 'This simulated input passed the reliability check. Forward guidance is available after restoring historical input.'
                : (reasons[quality.status] ?? quality.status)
              : 'This check requires 60 consecutive readings in the current window.'}
        </p>
      </div>
    </div>
  )
}
export function ScenarioSelector({ replay }: { replay: Replay }) {
  return (
    <div className="scenario-controls">
      <div className="lg-tabs" aria-label="Sensor input">
        {scenarios.map((scenario) => (
          <button
            key={scenario}
            aria-pressed={replay.scenario === scenario}
            onClick={() => {
              replay.play(false)
              replay.update({ scenario })
            }}
          >
            {scenarioLabels[scenario]}
          </button>
        ))}
      </div>
      {replay.scenario !== 'historical' && (
        <button className="lg-quiet" onClick={() => replay.update({ scenario: 'historical' })}>
          <RotateCcw size={15} /> Restore historical input
        </button>
      )}
    </div>
  )
}

export function ForecastCard({ replay }: { replay: Replay }) {
  const current = replay.sample?.rows.at(-1)
  const estimate = replay.sample?.forecast
  const allowed =
    replay.scenario === 'historical' && replay.sample?.quality?.guidance_available && estimate && current
  return (
    <section className="lg-card future-card">
      <div className="lg-card-heading">
        <h3>Next minute</h3>
        <Activity size={17} />
      </div>
      {allowed ? (
        <>
          <div className="forecast-value">
            {fixed(estimate.temperature_c)} <small>°C</small>
          </div>
          <p>
            <time dateTime={nextMinute(current.date)}>{clock(nextMinute(current.date))}</time> ·{' '}
            {estimate.model}
          </p>
          <div className="interval-value">
            {interval(estimate).map((v) => fixed(v)).join(' – ')} °C{' '}
            <span>{intervalLabel(estimate)}</span>
          </div>
        </>
      ) : (
        <p className="lg-muted">
          The estimate appears once historical input passes the reliability check.
        </p>
      )}
      <ReliabilityVerdict replay={replay} />
    </section>
  )
}

export function SensorView({ replay, showTags = false }: { replay: Replay; showTags?: boolean }) {
  const data = replay.data!
  const item = systems.find((s) => s.key === replay.system)!
  const group = data.graph[item.key]
  const labelId = 'sensor-' + item.key
  const [override, choose] = useState<{ system: string; tag: string } | null>(null)
  const tag = override?.system === item.key ? override.tag : item.tag
  const tagOffset = data.tags.indexOf(tag)
  const sensor = data.dictionary.find((candidate) => candidate.tag === tag)
  const sample = replay.sample ?? replay.previous
  const rows = sample?.rows ?? []
  const raw = rows.at(-1)?.raw[tagOffset]
  const score = rows.at(-1)?.scores?.[Object.keys(data.graph).indexOf(item.key)]
  const unit = sensor?.unit === 'degC' ? '°C' : ''
  return (
    <div className="signal-layout">
      <section className="lg-card equipment-panel">
        <BoilerView system={replay.system} onSelect={(system) => replay.update({ system })} />
        <div className="equipment-list" aria-label="Boiler subsystems">
          {systems.map((system) => (
            <button
              key={system.key}
              aria-pressed={system.key === item.key}
              onClick={() => replay.update({ system: system.key })}
            >
              <i />
              {system.label}
            </button>
          ))}
        </div>
      </section>
      <section className="lg-card selected-signal" aria-labelledby={labelId}>
        <div className="lg-card-heading">
          <h3 id={labelId}>{item.label}</h3>
          <span className="lg-badge cyan">Measured archive</span>
        </div>
        {showTags && (
          <label className="tag-select">
            Sensor tag{' '}
            <select value={tag} onChange={(e) => choose({ system: item.key, tag: e.target.value })}>
              {group.tags.map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
            <ChevronDown size={15} />
          </label>
        )}
        <div className="sensor-value">
          {fixed(raw)} <small>{unit}</small>
        </div>
        <p>
          {sensor?.description ?? tag} · <code>{tag}</code>
        </p>
        <p className="lg-muted">
          {rows.length ? clock(rows.at(-1)!.date) : 'Waiting for source time'} · Time zone unknown
        </p>
        {raw == null && rows.length > 0 && <p className="lg-muted">Missing source sample.</p>}
        <Chart
          label="Recorded trace"
          unit={unit || 'Source units unverified'}
          rows={rows.slice(-72)}
          series={[
            {
              name: 'Measured · LG-D01',
              values: rows.slice(-72).map((row) => row.raw[tagOffset] ?? null),
              color: '#89c6d2',
            },
          ]}
        />
        {score !== undefined && (
          <p className="lg-muted">{fixed(score * 100, 1)}% of model residuals at the selected sample.</p>
        )}
        {tag === TARGET && replay.sample?.forecast && (
          <p>60-second estimate · {fixed(replay.sample.forecast.temperature_c)} °C</p>
        )}
      </section>
    </div>
  )
}

export function Overview({ replay, overlay }: { replay: Replay; overlay?: ReactNode }) {
  const sample = replay.sample ?? replay.previous
  const current = sample?.rows.at(-1)
  return (
    <div className="overview-layout">
      <section className="lg-card overview-scope">
        <div className="lg-card-heading">
          <h3>Boiler overview</h3>
          <DataBadge replay={replay} />
        </div>
        <BoilerView
          compact
          system={replay.system}
          onSelect={(system) => replay.update({ system })}
          overlay={overlay}
        />
        <div className="overview-subsystem">
          <select
            aria-label="Overview subsystem"
            value={replay.system}
            onChange={(event) => {
              const system = systems.find((item) => item.key === event.target.value)
              if (system) replay.update({ system: system.key })
            }}
          >
            {systems.map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </select>
          <time dateTime={current?.date}>{current ? clock(current.date) : 'Waiting for replay'}</time>
        </div>
        <SteamChart rows={sample?.rows ?? []} forecast={replay.sample?.forecast} />
      </section>
      <aside className="overview-aside" aria-label="Evidence summary">
        <ForecastCard replay={replay} />
        <section className="lg-card alert-summary">
          <h3>Incidents</h3>
          {current && sample && (
            <div className="score-line">
              <span>Current anomaly score</span>
              <b>{fixed(current.anomaly_score, 3)}</b>
            </div>
          )}
          <p>Review a recorded excursion and the sensors that contributed to its score.</p>
          <Link href={replay.link('/app/incidents')} className="lg-quiet">
            Open incident review <ArrowRight size={16} />
          </Link>
        </section>
      </aside>
    </div>
  )
}

export function IncidentReview({ replay, compact = false }: { replay: Replay; compact?: boolean }) {
  const data = replay.data!
  const connection = compact ? null : replay.connection
  const [available, setAvailable] = useState<IncidentSummary[] | null>(null)
  const [live, setLive] = useState<Incident | null>(null)
  const [reviewError, setError] = useState('')
  const [attempt, retry] = useState(0)
  const item = available?.find((event) => event.started === replay.incidentId) ?? available?.[0]
  useEffect(() => {
    if (!connection) return
    const abort = new AbortController()
    setAvailable(null)
    setError('')
    request<IncidentSummary[]>('/api/incidents', abort.signal)
      .then((items) => {
        if (!abort.signal.aborted)
          setAvailable(
            [...items].sort(
              (a, b) =>
                Number(b.review_priority === 'high') - Number(a.review_priority === 'high') ||
                b.started.localeCompare(a.started),
            ),
          )
      })
      .catch((error) => {
        if (!abort.signal.aborted)
          setError(error instanceof Error ? error.message : 'Incident list unavailable.')
      })
    return () => abort.abort()
  }, [connection, attempt])
  useEffect(() => {
    if (!connection || !item) return
    const abort = new AbortController()
    setLive(null)
    setError('')
    connectedIncident(connection, item, abort.signal)
      .then((event) => {
        if (!abort.signal.aborted) setLive(event)
      })
      .catch((error) => {
        if (!abort.signal.aborted)
          setError(error instanceof Error ? error.message : 'Incident evidence unavailable.')
      })
    return () => abort.abort()
  }, [connection, item])
  const incident = connection
    ? live?.started === item?.started
      ? live
      : null
    : data.incidents[replay.eventIndex]
  const choices = connection ? (available ?? []) : data.incidents
  const [seek, setSeek] = useState<{ event: string; index: number } | null>(null)
  function choose(eventKey: string) {
    const event = choices.find((candidate) => candidate.started === eventKey)
    if (!event) return
    replay.update({ event: event.started, system: event.affected_subsystem })
  }
  const selector = (
    <label className="incident-select">
      Alert window
      <select value={item?.started ?? incident?.started ?? ''} onChange={(e) => choose(e.target.value)}>
        {choices.map((event) => (
          <option value={event.started} key={event.started}>
            {event.review_priority === 'high' ? 'High priority' : 'Standard'} · {clock(event.started)} ·{' '}
            {event.subsystem_label}
          </option>
        ))}
      </select>
    </label>
  )
  if (!incident)
    return (
      <section className="lg-card incident-loading">
        <h3>Recorded excursions</h3>
        {!!choices.length && selector}
        <p role="status">
          {reviewError ||
            (available?.length === 0
              ? 'This release has no grouped alerts.'
              : 'Loading incident evidence…')}
        </p>
        {reviewError && (
          <button className="lg-secondary" onClick={() => retry((value) => value + 1)}>
            Retry incident review
          </button>
        )}
      </section>
    )
  const rows = incident.window.rows
  const start = incident.startIndex - incident.window.start
  const end = incident.endIndex - incident.window.start
  const peak = incident.peakIndex - incident.window.start
  const inspect = seek?.event === incident.started ? seek.index : peak
  const current = rows[inspect]
  const top = incident.evidence.map(({ tag, share }) => ({
    tag,
    share,
    label: data.dictionary.find((item) => item.tag === tag)?.description,
  }))
  return (
    <div className={'incident-grid' + (compact ? ' compact' : '')}>
      <section className="lg-card">
        <div className="lg-card-heading">
          <h3>Recorded excursion</h3>
          <span className="lg-badge caution">Historical review</span>
        </div>
        {selector}
        <p className="lg-muted">
          This chart shows the complete historical interval around the selected alert.
        </p>
        <SteamChart rows={rows} alert={[start, end]} cursor={inspect} />
        <Chart
          label="Anomaly score"
          unit="PCA residual"
          rows={rows}
          series={[{ name: 'Score', values: rows.map((r) => r.anomaly_score), color: '#e58077' }]}
          threshold={data.manifest.threshold}
          alert={[start, end]}
          cursor={inspect}
        />
        {!compact && (
          <div className="incident-cursor">
            <label>
              Review time{' '}
              <input
                type="range"
                value={inspect}
                min={0}
                max={rows.length - 1}
                onChange={(event) => setSeek({ event: incident.started, index: +event.target.value })}
              />
            </label>
            <button
              className="lg-quiet"
              onClick={() => setSeek({ event: incident.started, index: peak })}
            >
              Jump to peak
            </button>
          </div>
        )}
        <p className="lg-mono">
          {clock(current.date)} · {fixed(current.temperature_c)} °C · score{' '}
          {fixed(current.anomaly_score, 3)}
        </p>
      </section>
      <section className="lg-card incident-evidence">
        <div className="lg-card-heading">
          <h3>Evidence at the peak</h3>
          <AlertTriangle size={17} />
        </div>
        <BoilerView compact fixed system={incident.affected_subsystem} />
        <p className="lg-mono">
          {clock(rows[peak].date)} · {incident.samples} samples · {incident.samples * 5} s
        </p>
        <h4>{incident.subsystem_label}</h4>
        <div className="score-line">
          <span>Peak / threshold</span>
          <b>
            {fixed(incident.peak, 3)} / {fixed(data.manifest.threshold, 3)}
          </b>
        </div>
        <p>Leading sensor deviations from the model’s reference behaviour</p>
        <ol className="residual-list">
          {top.map(({ tag, share, label }) => (
            <li key={tag}>
              <div>
                <span>{label ?? tag}</span>
                <b>{fixed(100 * share, 1)}%</b>
              </div>
              <code>{tag}</code>
              <i style={{ width: 100 * share + '%' }} />
            </li>
          ))}
        </ol>
        {incident.peak > data.manifest.threshold && (
          <>
            <p>
              <strong>Probable cause</strong> {incident.probable_cause}
            </p>
            <p>
              <strong>Advisory check</strong> {incident.recommendation}
            </p>
            <p className="lg-muted">
              Model uncertainty {fixed(incident.uncertainty, 2)}. This archive has no confirmed equipment
              fault labels.
            </p>
          </>
        )}
      </section>
    </div>
  )
}

export function ReliabilityTest({ replay }: { replay: Replay }) {
  const historical = replay.sample ?? replay.previous
  const rows = historical?.rows ?? []
  const quality = replay.sample?.quality
  const preview = replay.sample ? replayPreview(rows, replay.scenario) : []
  return (
    <div className="overview-layout reliability-layout">
      <section className="lg-card">
        <div className="lg-card-heading">
          <h3>Sensor reliability test</h3>
          <span className={'lg-badge ' + (replay.scenario === 'historical' ? 'cyan' : 'amber')}>
            {replay.scenario === 'historical' ? 'Historical input' : 'Simulated input'}
          </span>
        </div>
        <ScenarioSelector replay={replay} />
        <SteamChart rows={rows.slice(-120)} forecast={replay.sample?.forecast} preview={preview} />
        <p className="lg-muted">
          The offset test adds 2 °C to the last 60 readings and compares them with up to 60 earlier
          readings. A jump can also reflect a process change. A bias present from startup needs an
          independent reference. The historical series is preserved.
        </p>
      </section>
      <aside className="overview-aside">
        <ForecastCard replay={replay} />
        <section className="lg-card">
          <h3>Input quality</h3>
          <dl className="data-pairs">
            <dt>Sensor</dt>
            <dd>
              <code>{TARGET}</code>
            </dd>
            <dt>Scenario</dt>
            <dd>{scenarioLabels[replay.scenario]}</dd>
            <dt>Reference shift</dt>
            <dd>
              {fixed(quality?.mean_shift_sd)}
              {quality?.mean_shift_sd != null ? ' SD' : ''}
            </dd>
          </dl>
        </section>
      </aside>
    </div>
  )
}

export function Predictions({ replay }: { replay: Replay }) {
  const rows = (replay.sample ?? replay.previous)?.rows ?? []
  const inputs = rows.slice(-24)
  return (
    <div className="overview-layout">
      <section className="lg-card">
        <div className="lg-card-heading">
          <h3>Target-aligned temperature history</h3>
          <DataBadge replay={replay} />
        </div>
        <SteamChart rows={rows} forecast={replay.sample?.forecast} />
        <details className="lg-details">
          <summary>Forecast inputs · {inputs.length} / 24 readings</summary>
          <p>Five-second cadence. Historical forecasts are plotted at their target times.</p>
          <div className="input-table">
            <table>
              <thead>
                <tr>
                  <th>Source time</th>
                  <th>Prepared temperature</th>
                </tr>
              </thead>
              <tbody>
                {inputs.map((row) => (
                  <tr key={row.date}>
                    <td>{clock(row.date)}</td>
                    <td>{fixed(row.temperature_c)} °C</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>
      <aside className="overview-aside">
        <ForecastCard replay={replay} />
      </aside>
    </div>
  )
}

export function DriftPanel({ replay }: { replay: Replay }) {
  const drift = replay.sample?.drift
  return (
    <section className="lg-card drift-card">
      <div className="lg-card-heading">
        <h3>Distribution monitoring</h3>
        <CircleHelp size={18} />
      </div>
      {drift ? (
        <>
          <p>Historical 300-sample window compared with the release reference.</p>
          <dl className="data-pairs">
            <dt>Drifted features</dt>
            <dd>
              {drift.drifted_columns_count} / {drift.columns_checked}
            </dd>
            <dt>Maximum scaled distance</dt>
            <dd>{fixed(drift.max_wasserstein_sd, 3)}</dd>
            <dt>Dataset verdict</dt>
            <dd>
              {drift.dataset_drift_detected ? 'Drift detected' : 'Reference threshold not exceeded'}
            </dd>
          </dl>
        </>
      ) : (
        <p className="lg-muted">
          {replay.cursor < 299
            ? 'Move to a window with at least 300 observations.'
            : 'A distribution check is unavailable at this cursor. Recorded checks are captured every 10 samples from sample 300.'}
        </p>
      )}
    </section>
  )
}

export function Playback({ replay }: { replay: Replay }) {
  const ready = replay.status !== 'lost' && replay.scenario === 'historical'
  return (
    <div className="lg-card playback" aria-label="Historical playback">
      <div className="transport">
        <button
          className="lg-icon"
          aria-label="Reset playback"
          onClick={() => {
            replay.play(false)
            replay.update({ cursor: replay.data!.manifest.reference })
          }}
        >
          <RotateCcw />
        </button>
        <button
          className="lg-icon"
          aria-label="Step back five seconds"
          disabled={replay.cursor === 0}
          onClick={() => {
            replay.play(false)
            replay.update({ cursor: replay.cursor - 1 })
          }}
        >
          <SkipBack />
        </button>
        <button
          className="lg-icon play-button"
          aria-label={replay.playing ? 'Pause replay' : 'Play replay'}
          disabled={!ready || replay.cursor >= replay.max}
          onClick={() => replay.play(!replay.playing)}
        >
          {replay.playing ? <Pause /> : <Play />}
        </button>
        <button
          className="lg-icon"
          aria-label="Step forward five seconds"
          disabled={replay.cursor >= replay.max}
          onClick={() => {
            replay.play(false)
            replay.update({ cursor: replay.cursor + 1 })
          }}
        >
          <SkipForward />
        </button>
      </div>
      <label className="scrub">
        <span>
          Sample {replay.cursor + 1} of {replay.max + 1}
        </span>
        <input
          type="range"
          aria-label="Replay position"
          min={0}
          max={replay.max}
          value={replay.cursor}
          onChange={(event) => {
            replay.play(false)
            replay.update({ cursor: +event.target.value })
          }}
        />
      </label>
      <label className="speed">
        Speed{' '}
        <select value={replay.speed} onChange={(e) => replay.setSpeed(+e.target.value)}>
          {[1, 5, 20].map((speed) => (
            <option key={speed} value={speed}>
              {speed}×
            </option>
          ))}
        </select>
      </label>
    </div>
  )
}
