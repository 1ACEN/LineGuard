import { useId } from 'react'
import { clock, fixed, nextMinute, type Forecast, type Row } from './replay'

type Series = { name: string; values: (number | null)[]; color: string; dash?: string }
const cyan = '#89c6d2'
const amber = '#e99a46'
const red = '#e58077'
const W = 680,
  H = 210,
  x0 = 56,
  x1 = 654,
  y0 = 15,
  y1 = 172

export function Chart({
  label,
  unit,
  rows,
  series,
  forecast,
  alert,
  threshold,
  cursor,
}: {
  label: string
  unit: string
  rows: Row[]
  series: Series[]
  forecast?: Forecast | null
  alert?: [number, number]
  threshold?: number
  cursor?: number
}) {
  const title = useId()
  if (!rows.length) return <p className="chart-empty">No samples in this window.</p>
  const values = series.flatMap((line) =>
    line.values.filter((value): value is number => typeof value === 'number'),
  )
  if (threshold !== undefined) values.push(threshold)
  if (forecast) values.push(forecast.temperature_c, ...forecast.validation_interval90_c)
  if (!values.length)
    return <p className="chart-empty">No recorded values for this sensor in the selected window.</p>
  const max = Math.max(...values),
    min = Math.min(...values)
  const pad = Math.max(
    (max - min) * 0.095,
    max === min ? Math.max(0.05, Math.abs(max) * 0.01) : 0.000001,
  )
  const bottom = min - pad,
    top = max + pad
  const current = rows.length - 1,
    end = current + (forecast ? 12 : 0)
  const x = (i: number) => x0 + (i / Math.max(end, 1)) * (x1 - x0)
  const y = (v: number) => y1 - ((v - bottom) / (top - bottom)) * (y1 - y0)
  const last = rows[current]
  const focused = cursor === undefined ? current : Math.max(0, Math.min(current, cursor))
  const path = (line: Series) => {
    let previous = false
    return line.values
      .map((value, i) => {
        if (value === null) {
          previous = false
          return ''
        }
        const segment = (previous ? 'L' : 'M') + x(i).toFixed(2) + ',' + y(value).toFixed(2)
        previous = true
        return segment
      })
      .join(' ')
  }
  const fmt = (v: number) => Number(v.toPrecision(5)).toString()
  const tickIndices = Array.from(
    new Set([0, Math.round(current / 2), ...(forecast ? [end] : current ? [current] : [])]),
  )
  return (
    <figure className="lg-chart">
      <figcaption id={title}>
        {label}
        <small>{unit}</small>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={title} preserveAspectRatio="none">
        <rect x={x0} width={x1 - x0} y={y0} height={y1 - y0} fill="#0d1115" />
        {alert && (
          <rect
            x={x(Math.max(0, alert[0] - 0.5))}
            width={Math.max(3, x(Math.min(current, alert[1] + 0.5)) - x(Math.max(0, alert[0] - 0.5)))}
            y={y0}
            height={y1 - y0}
            fill="#d962552b"
          />
        )}
        {[0, 0.25, 0.5, 0.75, 1].map((r) => {
          const n = bottom + (top - bottom) * r
          return (
            <g key={r}>
              <line x1={x0} x2={x1} y1={y(n)} y2={y(n)} stroke="#2c353c" />
              <text x={x0 - 8} y={y(n) + 4} textAnchor="end">
                {fmt(n)}
              </text>
            </g>
          )
        })}
        {tickIndices.map((i, position) => (
          <g key={i}>
            <line x1={x(i)} x2={x(i)} y1={y0} y2={y1} stroke="#272f36" />
            <text x={x(i)} y={y1 + 22} textAnchor={!position ? 'start' : i === end ? 'end' : 'middle'}>
              {clock(rows[i]?.date ?? nextMinute(last.date)).slice(11)}
            </text>
          </g>
        ))}
        {threshold !== undefined && (
          <line
            x1={x0}
            x2={x(current)}
            y1={y(threshold)}
            y2={y(threshold)}
            stroke={red}
            strokeDasharray="4 5"
          />
        )}
        {cursor !== undefined && (
          <line x1={x(focused)} x2={x(focused)} y1={y0} y2={y1} stroke="#e4b285" strokeDasharray="2 4" />
        )}
        {series.map((line) => (
          <g key={line.name}>
            <path
              d={path(line)}
              fill="none"
              stroke={line.color}
              strokeWidth="1.8"
              vectorEffect="non-scaling-stroke"
              strokeDasharray={line.dash}
            />
            {line.values.map((value, i) =>
              value !== null &&
              (i === focused || (line.values[i - 1] == null && line.values[i + 1] == null)) ? (
                <circle key={i} cx={x(i)} cy={y(value)} r="3" fill={line.color} />
              ) : null,
            )}
          </g>
        ))}
        {forecast && (
          <g>
            <path
              d={`M${x(current)},${y(last.temperature_c)}L${x(end)},${y(forecast.validation_interval90_c[1])}V${y(forecast.validation_interval90_c[0])}Z`}
              fill="#e99a4637"
            />
            <line
              x1={x(current)}
              y1={y(last.temperature_c)}
              x2={x(end)}
              y2={y(forecast.temperature_c)}
              strokeWidth="2"
              stroke={amber}
              strokeDasharray="5 4"
            />
            <circle cx={x(end)} cy={y(forecast.temperature_c)} r="3.5" fill={amber} />
          </g>
        )}
      </svg>
      <div className="chart-legend">
        {series.map((line) => (
          <span key={line.name}>
            <i style={{ background: line.color }} />
            {line.name}
          </span>
        ))}
        {forecast && (
          <span>
            <i style={{ background: amber }} />
            60 s forecast · 90% validation interval
          </span>
        )}
        {threshold !== undefined && (
          <span>
            <i style={{ background: red }} />
            Threshold {fixed(threshold, 3)}
          </span>
        )}
        {alert && (
          <span>
            <i style={{ background: '#a05c55' }} />
            Alert interval
          </span>
        )}
      </div>
      <details className="lg-details">
        <summary>Values at {clock(rows[focused].date).slice(11)}</summary>
        <ul>
          {series.map((line) => (
            <li key={line.name}>
              {line.name} · {fixed(line.values[focused], 4)} {unit}
            </li>
          ))}
          {forecast && (
            <li>
              Forecast at {clock(nextMinute(last.date))} · {fixed(forecast.temperature_c)} °C
            </li>
          )}
        </ul>
      </details>
    </figure>
  )
}
export function SteamChart({
  rows,
  forecast,
  preview = [],
  alert,
  cursor,
}: {
  rows: Row[]
  forecast?: Forecast | null
  preview?: (number | null)[]
  alert?: [number, number]
  cursor?: number
}) {
  const series: Series[] = [
    { name: 'Prepared historical input', values: rows.map((row) => row.temperature_c), color: cyan },
    {
      name: 'Historical forecast at target time',
      values: rows.map((row) => row.forecast_c),
      color: '#a6a9b5',
      dash: '6 5',
    },
  ]
  if (preview.length)
    series.push({
      name: 'Simulated input preview',
      values: [...Array<null>(rows.length - preview.length).fill(null), ...preview],
      color: amber,
      dash: '3 3',
    })
  return (
    <Chart
      label="Outlet steam temperature"
      unit="°C"
      rows={rows}
      series={series}
      forecast={forecast}
      alert={alert}
      cursor={cursor}
    />
  )
}
