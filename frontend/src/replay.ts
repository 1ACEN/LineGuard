import calibration from './calibration.json'
export const TARGET = 'TE_8332A.AV_0#'
export const REPOSITORY = 'https://github.com/1ACEN/LineGuard'
export const systems = [
  { key: 'upper_furnace', label: 'Upper furnace', tag: 'PT_8313A.AV_0#', part: 'Combustion chamber' },
  { key: 'air_combustion', label: 'Air preheater & fans', tag: 'FT_8301.AV_0#', part: 'Air preheater' },
  { key: 'economizer_flue', label: 'Economizer', tag: 'AIR_8301A.AV_0#', part: 'Economizer' },
  { key: 'steam_outlet', label: 'Steam drum & outlet', tag: TARGET, part: 'Outlet instrumentation' },
  { key: 'desuperheater', label: 'Desuperheater', tag: 'TV_8329ZC.AV_0#', part: 'Steam outlet' },
  { key: 'induced_draft', label: 'Induced draft fan', tag: 'YFJ3_ZD1.AV_0#', part: 'Exhaust duct' },
] as const
export type System = (typeof systems)[number]['key']
export const scenarios = ['historical', 'missing', 'frozen', 'bias', 'offset'] as const
export type Scenario = (typeof scenarios)[number]
export type Row = {
  date: string
  temperature_c: number
  forecast_c: number | null
  anomaly_score: number
  raw: (number | null)[]
  scores?: number[]
}
export type Quality = {
  scenario: Scenario
  status: string
  guidance_available: boolean
  mean_shift_sd: number | null
}
export type Forecast = {
  temperature_c: number
  horizon_s: number
  model: string
  validation_interval90_c: [number, number]
  prediction_interval90_c?: [number, number]
  interval_method?: string
}
export type Drift = {
  columns_checked: number
  drifted_columns_count: number
  drift_share: number
  max_wasserstein_sd: number
  dataset_drift_detected: boolean
  scenario: string
}
export type Evidence = { tag: string; share: number }
export type Assessment = {
  status: string
  score: number
  threshold: number
  evidence: Evidence[]
  recommendation?: string
  probable_cause?: string
  affected_subsystem?: System
  uncertainty?: number
}
export type Window = {
  start: number
  rows: Row[]
  snapshots: Record<
    string,
    { quality: Record<Scenario, Quality>; forecast: Forecast; drift: Drift | null }
  >
}
export type IncidentSummary = {
  started: string
  ended: string
  samples: number
  peak: number
  leading_tag: string
  review_priority: string
  affected_subsystem: System
  subsystem_label: string
  recommendation: string
  probable_cause: string
  uncertainty: number
}
export type Incident = IncidentSummary & {
  startIndex: number
  endIndex: number
  peakIndex: number
  evidence: Evidence[]
  window: Window
}
export type Sensor = { tag: string; description: string; unit: string; source: string }
export type Dataset = {
  manifest: {
    source: string
    release: string
    date: string
    reportCommit: string
    total: number
    reference: number
    threshold: number
    licence: string
    dataset: string
    model: string
  }
  tags: string[]
  dictionary: Sensor[]
  graph: Record<System, { label: string; tags: string[] }>
  reference: Window
  incidents: Incident[]
}
export type Sample = {
  cursor: number
  rows: Row[]
  quality: Quality | null
  forecast: Forecast | null
  drift: Drift | null
  assessment: Assessment | null
  threshold: number
}
type Health = { status: string; version: string }
type Archive = { source_version: string; first_event_time: string; total: number }
const seconds = (value: string) => Date.parse(value.replace(' ', 'T').replace(/Z$/, '') + 'Z')
export const clock = (value: string) => value.slice(0, 19).replace('T', ' ')
export const nextMinute = (value: string) => new Date(seconds(value) + 60000).toISOString().slice(0, 19)
export const fixed = (value: number | null | undefined, digits = 2) =>
  value == null ? '—' : value.toFixed(digits)
export const range = (integer: number, min: number, max: number) => Math.max(min, Math.min(max, integer))

export async function request<T>(path: string, signal?: AbortSignal, payload?: unknown): Promise<T> {
  const timer = AbortSignal.timeout(10000)
  const response = await fetch(path, {
    signal: signal ? AbortSignal.any([signal, timer]) : timer,
    ...(payload
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        }
      : {}),
  })
  if (!response.ok)
    throw new Error(
      response.status === 422
        ? 'This request needs a complete replay window.'
        : `Service returned HTTP ${response.status}.`,
    )
  return (await response.json()) as T
}

export const interval = (f: Forecast) => f.prediction_interval90_c ?? f.validation_interval90_c
export const intervalLabel = (f: Forecast) =>
  f.interval_method?.startsWith('adaptive ') ? 'Adaptive 90% prediction interval' : 'Fixed 90% prediction interval'

export function recorded(data: Dataset, cursor: number, scenario: Scenario): Sample {
  const position = cursor - data.reference.start
  const snapshot = data.reference.snapshots[cursor]
  const compatible = calibration.release === data.manifest.release
  const width = compatible ? calibration.width[cursor] : null
  const flagged = compatible && calibration.offsetAlerts.includes(cursor)
  const estimate = snapshot?.forecast
  const offsetCheck: Quality = {
    scenario: 'offset', guidance_available: false, mean_shift_sd: null,
    status: flagged ? 'suspected offset' : 'offset unresolved',
  }
  return {
    cursor,
    rows: data.reference.rows.slice(Math.max(0, position - 159), position + 1),
    quality: snapshot && scenario === 'offset' ? offsetCheck : snapshot?.quality[scenario] ?? null,
    forecast:
      scenario === 'historical' && snapshot?.quality.historical.guidance_available
        ? width && estimate
          ? { ...estimate, interval_method: 'adaptive replay',
              prediction_interval90_c: [estimate.temperature_c - width, estimate.temperature_c + width] }
          : snapshot.forecast
        : null,
    drift: snapshot?.drift ?? null,
    assessment: null,
    threshold: data.manifest.threshold,
  }
}

export type Connection = { archive: Archive; version: string; initialTime: string; total: number }

export async function connect(data: Dataset, signal: AbortSignal): Promise<Connection> {
  const [status, model, archive, replay] = await Promise.all([
    request<Health>('/api/health', signal),
    request<{ version: string; training_source?: string; horizon_seconds?: number; window_readings?: number; forecast_selected?: string }>('/api/models', signal),
    request<Archive>('/source/v1/telemetry/schema', signal),
    request<{ trace: Row[]; total: number }>('/api/replay?offset=0&count=1', signal),
  ])
  if (
    status.status !== 'ready' ||
    (status.version !== data.manifest.release &&
      !(model.training_source === data.manifest.source && model.horizon_seconds === 60 &&
        model.window_readings === 24 && model.forecast_selected === data.manifest.model &&
        replay.total === data.manifest.total)) ||
    model.version !== status.version ||
    archive.source_version !== data.manifest.source ||
    replay.trace[0]?.date !== data.reference.rows[0]?.date
  ) {
    throw Error('The connected source or model differs from this demo release.')
  }
  return { archive, version: status.version, initialTime: replay.trace[0].date, total: replay.total }
}

export async function connectedSample(
  source: Connection,
  data: Dataset,
  cursor: number,
  scenario: Scenario,
  signal: AbortSignal,
  withDrift: boolean,
): Promise<Sample> {
  const offset = Math.max(0, cursor - 159)
  const count = cursor - offset + 1
  const rawSequence =
    (seconds(source.initialTime) - seconds(source.archive.first_event_time)) / 5000 + offset
  if (!Number.isInteger(rawSequence) || rawSequence < 0 || rawSequence + count > source.archive.total)
    throw Error('The raw archive and replay clocks do not align.')
  const rawQuery = new URLSearchParams({
    after: String(rawSequence - 1),
    limit: String(count),
    source_version: source.archive.source_version,
  })
  const [replay, raw, quality, subsystems, drift] = await Promise.all([
    request<{ trace: Row[]; last_reading: Record<string, number> }>(
      '/api/replay?offset=' + offset + '&count=' + count,
      signal,
    ),
    request<{
      source_version: string
      events: { event_time: string; sensors: Record<string, number | null> }[]
    }>('/source/v1/telemetry/events?' + rawQuery, signal),
    cursor >= 59
      ? request<Quality>('/api/reliability?offset=' + (cursor - 59) + '&scenario=' + scenario, signal)
      : null,
    request<{ threshold: number; subsystems: { key: System; residual_share: number }[] }>(
      '/api/subsystems?offset=' + cursor,
      signal,
    ),
    withDrift && cursor >= 299
      ? request<Drift>('/api/aiops/drift?offset=' + (cursor - 299), signal)
      : null,
  ])
  if (quality && quality.scenario !== scenario)
    throw Error('The reliability response is for a different scenario.')
  if (raw.source_version !== source.archive.source_version || replay.trace.length !== count)
    throw Error('The data window changed. Reconnect to continue.')
  const byTime = new Map(raw.events.map((item) => [clock(item.event_time), item.sensors]))
  const scores = Object.keys(data.graph).map(
    (key) => subsystems.subsystems.find((s) => s.key === key)?.residual_share ?? 0,
  )
  const rows = replay.trace.map((row, i) => ({
    ...row,
    raw: data.tags.map((tag) => byTime.get(clock(row.date))?.[tag] ?? null),
    ...(i === count - 1 ? { scores } : {}),
  }))
  const temperatures = rows.slice(-24).map((r) => r.temperature_c)
  const [forecast, assessment] = await Promise.all([
    scenario === 'historical' &&
    quality?.guidance_available &&
    temperatures.length === 24 &&
    temperatures.every(Number.isFinite)
      ? request<Forecast>('/api/predict/forecast', signal, { temperature_c: temperatures, replay_offset: cursor })
      : null,
    request<Assessment>('/api/predict/anomaly', signal, { sensors: replay.last_reading }),
  ])
  const status = await request<Health>('/api/health', signal)
  if (status.version !== source.version) throw Error('The active model changed. Reconnect to continue.')
  return { cursor, rows, quality, forecast, drift, assessment, threshold: subsystems.threshold }
}

export async function connectedIncident(
  source: Connection,
  event: IncidentSummary,
  signal: AbortSignal,
): Promise<Incident> {
  const origin = seconds(source.initialTime)
  const startIndex = (seconds(event.started) - origin) / 5000
  const endIndex = (seconds(event.ended) - origin) / 5000
  if (
    !Number.isInteger(startIndex) ||
    !Number.isInteger(endIndex) ||
    startIndex < 0 ||
    endIndex >= source.total ||
    startIndex > endIndex
  )
    throw Error('The event times cannot be matched to this replay.')
  const start = Math.max(0, startIndex - 40)
  const end = Math.min(source.total - 1, endIndex + 36)
  const pages = []
  for (let offset = start; offset <= end; offset += 720) {
    pages.push(
      request<{ trace: Row[] }>(
        '/api/replay?offset=' + offset + '&count=' + Math.min(720, end - offset + 1),
        signal,
      ),
    )
  }
  const rows = (await Promise.all(pages)).flatMap((page) => page.trace)
  let peakIndex = startIndex
  for (let index = startIndex + 1; index <= endIndex; index++) {
    if (rows[index - start].anomaly_score > rows[peakIndex - start].anomaly_score) peakIndex = index
  }
  const peak = rows[peakIndex - start]
  if (!peak || Math.abs(peak.anomaly_score - event.peak) > 1e-7)
    throw Error('The captured peak and the replay score disagree.')
  const { last_reading } = await request<{ last_reading: Record<string, number> }>(
    '/api/replay?offset=' + peakIndex + '&count=1',
    signal,
  )
  const evidence = await request<Assessment>('/api/predict/anomaly', signal, { sensors: last_reading })
  const status = await request<Health>('/api/health', signal)
  if (status.version !== source.version || evidence.evidence[0]?.tag !== event.leading_tag)
    throw Error('The event no longer matches the active release.')
  return {
    ...event,
    startIndex,
    endIndex,
    peakIndex,
    evidence: evidence.evidence,
    window: { start, rows, snapshots: {} },
  }
}

export function replayPreview(rows: Row[], scenario: Scenario): (number | null)[] {
  const values = rows.slice(-60).map((row) => row.temperature_c)
  if (values.length < 60 || scenario === 'historical') return []
  if (scenario === 'frozen') return values.map(() => values[0])
  if (scenario === 'offset') return values.map((v) => v + 2)
  if (scenario === 'missing') return values.map((v, i) => (i === 59 ? null : v))
  return values.map((v, i) => v + (i * 20) / 59)
}
