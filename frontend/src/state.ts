import { useCallback, useEffect, useState } from 'react'
import { useNavigation } from './navigation'
import {
  connect,
  connectedSample,
  range,
  recorded,
  request,
  scenarios,
  systems,
  type Connection,
  type Dataset,
  type Sample,
  type Scenario,
  type System,
} from './replay'

export function useReplay(data: Dataset | null) {
  const { location, go } = useNavigation()
  const [playing, play] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [connection, setConnection] = useState<Connection | null>(null)
  const [connecting, setConnecting] = useState(false)
  const [connectError, setConnectError] = useState('')
  const [result, setResult] = useState<{ key: string; sample: Sample | null; error: string } | null>(
    null,
  )
  const [previous, setPrevious] = useState<Sample | null>(null)
  const [attempt, retry] = useState(0)
  const params = location.searchParams
  const wantsConnection = params.get('mode') === 'connected'
  const max = connection ? connection.total - 1 : (data?.reference.rows.length ?? 1) - 1
  const fallback = data?.manifest.reference ?? 0
  const rawCursor = params.get('at')
  const cursor =
    rawCursor !== null && /^\d+$/.test(rawCursor) ? range(Number(rawCursor), 0, max) : fallback
  const rawSystem = params.get('system')
  const system = systems.find((item) => item.key === rawSystem)?.key ?? 'steam_outlet'
  const scenario = scenarios.find((value) => value === params.get('test')) ?? 'historical'
  const review = data?.incidents.findIndex((event) => event.started === params.get('event')) ?? -1
  const eventIndex = review === -1 ? 0 : review
  const incidentId = params.get('event') ?? data?.incidents[0]?.started
  const drift = location.pathname === '/app/reliability'
  const key = [cursor, scenario, drift, attempt].join('/')
  const status = connection
    ? result?.key === key
      ? result.error
        ? 'lost'
        : 'ready'
      : 'checking'
    : 'recorded'
  const sample = connection
    ? result?.key === key
      ? result.sample
      : null
    : data
      ? recorded(data, cursor, scenario)
      : null

  useEffect(() => {
    if (!connection || !data) return
    const abort = new AbortController()
    const timer = window.setTimeout(() => {
      connectedSample(connection, data, cursor, scenario, abort.signal, drift)
        .then((sample) => {
          if (abort.signal.aborted) return
          setResult({ key, sample, error: '' })
          setPrevious(sample)
        })
        .catch((error) => {
          if (abort.signal.aborted) return
          setResult({
            key,
            sample: null,
            error: error instanceof Error ? error.message : 'Service unavailable.',
          })
          play(false)
        })
    }, 130)
    return () => {
      clearTimeout(timer)
      abort.abort()
    }
  }, [connection, data, cursor, scenario, drift, key])

  function toggleConnection() {
    play(false)
    const query = new URLSearchParams(location.search)
    if (wantsConnection && !connectError) {
      query.delete('mode')
      if (cursor >= (data?.reference.rows.length ?? 0) && data)
        query.set('at', String(data.manifest.reference))
    } else if (wantsConnection) {
      setConnectAttempt((n) => n + 1)
      return
    } else query.set('mode', 'connected')
    go(location.pathname + '?' + query + location.hash, true)
  }
  const [connectAttempt, setConnectAttempt] = useState(0)
  useEffect(() => {
    if (!wantsConnection) {
      setConnection(null)
      setPrevious(null)
      setConnecting(false)
      setConnectError('')
      return
    }
    if (!data) return
    const abort = new AbortController()
    setConnecting(true)
    setConnectError('')
    connect(data, abort.signal)
      .then((value) => {
        if (abort.signal.aborted) return
        setResult(null)
        setConnection(value)
      })
      .catch((error) => {
        if (!abort.signal.aborted)
          setConnectError(error instanceof Error ? error.message : 'Service unavailable.')
      })
      .finally(() => {
        if (!abort.signal.aborted) setConnecting(false)
      })
    return () => abort.abort()
  }, [data, wantsConnection, connectAttempt])
  const update = useCallback(
    (patch: { cursor?: number; system?: System; scenario?: Scenario; event?: string }) => {
      const query = new URLSearchParams(location.search)
      if (patch.cursor !== undefined) query.set('at', String(range(patch.cursor, 0, max)))
      if (patch.system) query.set('system', patch.system)
      if (patch.scenario) query.set('test', patch.scenario)
      if (patch.event) query.set('event', patch.event)
      go(location.pathname + '?' + query + location.hash, true)
    },
    [location, go, max],
  )
  useEffect(() => {
    if (!playing || status === 'checking') return
    if (cursor >= max || status === 'lost') {
      play(false)
      return
    }
    const timer = window.setTimeout(() => update({ cursor: cursor + 1 }), 5000 / speed)
    return () => clearTimeout(timer)
  }, [playing, speed, cursor, max, status, update])
  useEffect(() => {
    function hidden() {
      if (document.hidden) play(false)
    }
    document.addEventListener('visibilitychange', hidden)
    return () => document.removeEventListener('visibilitychange', hidden)
  }, [])
  useEffect(() => {
    play(false)
  }, [location.pathname, scenario])

  function link(path: string, patch: { cursor?: number; system?: System; scenario?: Scenario } = {}) {
    const [base, hash] = path.split('#')
    const next = new URLSearchParams({
      system: patch.system ?? system,
      test: patch.scenario ?? scenario,
    })
    if (data || rawCursor || patch.cursor !== undefined) next.set('at', String(patch.cursor ?? cursor))
    if (wantsConnection) next.set('mode', 'connected')
    if (incidentId) next.set('event', incidentId)
    return base + '?' + next + (hash ? '#' + hash : '')
  }
  return {
    data,
    cursor,
    system,
    scenario,
    eventIndex,
    incidentId,
    max,
    playing,
    play,
    speed,
    setSpeed,
    sample,
    previous,
    status,
    connection,
    connecting,
    connectError,
    error: result?.key === key ? result.error : '',
    retry: () => retry((n) => n + 1),
    toggleConnection,
    update,
    link,
  }
}
export type Replay = ReturnType<typeof useReplay>

export function useDataset() {
  const [data, setData] = useState<Dataset | null>(null)
  const [error, setError] = useState(false)
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const abort = new AbortController()
    request<Dataset>('/demo/replay.json', abort.signal)
      .then((result) => {
        if (!result.reference?.rows?.length || !result.incidents?.length)
          throw Error('Missing replay data')
        if (!abort.signal.aborted) setData(result)
      })
      .catch(() => {
        if (!abort.signal.aborted) setError(true)
      })
    return () => abort.abort()
  }, [attempt])
  return {
    data,
    error,
    retry: () => {
      setError(false)
      retry((n) => n + 1)
    },
  }
}
