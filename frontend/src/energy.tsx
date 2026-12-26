import { useEffect, useState } from 'react'
import { ArrowDownRight, RotateCcw } from 'lucide-react'
import { request } from './replay'

export const assumptions = [
  ['steam_tph', 'Steam output', 't/h', '10'],
  ['current_efficiency', 'Current efficiency', '%', '78'],
  ['alternative_efficiency', 'Alternative efficiency', '%', '85'],
  ['fuel_lhv_mj_kg', 'Fuel heating value (LHV)', 'MJ/kg', '25'],
  ['enthalpy_rise_kj_kg', 'Enthalpy rise', 'kJ/kg', '2450'],
  ['fuel_inr_kg', 'Fuel price', '₹/kg', '8'],
  ['annual_hours', 'Annual operating time', 'h', '8000'],
  ['emission_kg_co2_per_kg', 'CO₂ emission factor', 'kg CO₂/kg fuel', ''],
] as const
type Key = (typeof assumptions)[number][0]
type FieldValues = Record<Key, string> & { emissionBasis: string }
export type Cost = {
  thermal_output_mj_h: number
  current_fuel_kg_h: number
  alternative_fuel_kg_h: number
  fuel_saved_kg_year: number
  gross_savings_inr_year: number
  avoided_co2_kg_year: number | null
}
export const defaultValues = {
  ...Object.fromEntries(assumptions.map(([key, , , value]) => [key, value])),
  emissionBasis: '',
} as FieldValues

export function estimate(values: FieldValues) {
  const errors: Partial<Record<Key, string>> = {}
  const input = Object.fromEntries(
    assumptions.map(([key]) => {
      const text = values[key].trim()
      const value = Number(text)
      const isEfficiency = key.endsWith('efficiency')
      const optional = key === 'emission_kg_co2_per_kg'
      const nonnegative = optional || key === 'fuel_inr_kg'
      if (!text && optional) return [key, null]
      if (
        !text ||
        !Number.isFinite(value) ||
        (nonnegative ? value < 0 : value <= 0) ||
        (isEfficiency && value > 100) ||
        (key === 'annual_hours' && value > 8784)
      ) {
        errors[key] = isEfficiency
          ? 'Enter a value above 0 and up to 100.'
          : key === 'annual_hours'
            ? 'Enter up to 8,784 positive hours.'
            : nonnegative
              ? 'Enter zero or a positive number.'
              : 'Enter a positive number.'
      }
      return [key, optional && !values.emissionBasis.trim() ? null : isEfficiency ? value / 100 : value]
    }),
  ) as Record<Exclude<Key, 'emission_kg_co2_per_kg'>, number> & { emission_kg_co2_per_kg: number | null }
  if (Object.keys(errors).length) return { errors, input: null, cost: null }
  const duty = input.steam_tph * input.enthalpy_rise_kj_kg
  const current = duty / (input.current_efficiency * input.fuel_lhv_mj_kg)
  const alternative = duty / (input.alternative_efficiency * input.fuel_lhv_mj_kg)
  const difference = (current - alternative) * input.annual_hours
  const cost: Cost = {
    thermal_output_mj_h: duty,
    current_fuel_kg_h: current,
    alternative_fuel_kg_h: alternative,
    fuel_saved_kg_year: difference,
    gross_savings_inr_year: difference * input.fuel_inr_kg,
    avoided_co2_kg_year:
      input.emission_kg_co2_per_kg === null ? null : difference * input.emission_kg_co2_per_kg,
  }
  if (Object.values(cost).some((value) => value !== null && !Number.isFinite(value)))
    return {
      errors: { steam_tph: 'Use values within the calculator’s numeric range.' },
      input: null,
      cost: null,
    }
  return { errors, input, cost }
}
export function useEnergy() {
  const [values, setValues] = useState<FieldValues>(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem('lineguard-assumptions') ?? '{}')
      return {
        ...Object.fromEntries(
          assumptions.map(([key, , , value]) => [
            key,
            typeof saved?.[key] === 'string' ? saved[key] : value,
          ]),
        ),
        emissionBasis: typeof saved?.emissionBasis === 'string' ? saved.emissionBasis : '',
      } as FieldValues
    } catch {
      return defaultValues
    }
  })
  useEffect(() => sessionStorage.setItem('lineguard-assumptions', JSON.stringify(values)), [values])
  return { values, setValues }
}

const format = (value: number, decimals = 2) =>
  new Intl.NumberFormat('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value)

export function Energy({
  state,
  connected = false,
}: {
  state: ReturnType<typeof useEnergy>
  connected?: boolean
}) {
  const { values, setValues } = state
  const { errors, input, cost } = estimate(values)
  const inputKey = JSON.stringify(input)
  const [remote, setRemote] = useState<{ key: string; result: Cost | null } | null>(null)
  useEffect(() => {
    if (!connected || inputKey === 'null') return
    const abort = new AbortController()
    const timer = window.setTimeout(() => {
      request<Cost>('/api/calculate/cost', abort.signal, JSON.parse(inputKey))
        .then((result) => {
          if (!abort.signal.aborted) setRemote({ key: inputKey, result })
        })
        .catch(() => {
          if (!abort.signal.aborted) setRemote({ key: inputKey, result: null })
        })
    }, 220)
    return () => {
      clearTimeout(timer)
      abort.abort()
    }
  }, [inputKey, connected])
  const result = connected && remote?.key === inputKey ? (remote.result ?? cost) : cost
  return (
    <div className="energy-layout">
      <section className="lg-card energy-result" aria-label="Fuel comparison">
        <div className="lg-card-heading">
          <h3>Annual fuel cost</h3>
          <span className="lg-badge amber">Hypothetical</span>
        </div>
        {result ? (
          <>
            <div className="cost-value">
              <ArrowDownRight aria-hidden="true" />
              <strong>
                ₹{format(Math.abs(result.gross_savings_inr_year) / 100000)} <small>lakh / year</small>
              </strong>
            </div>
            <p>
              {result.gross_savings_inr_year < 0
                ? 'Additional annual cost'
                : result.gross_savings_inr_year === 0
                  ? 'No annual cost difference'
                  : 'Potential gross fuel savings'}
            </p>
            <div className="fuel-bars" aria-label="Current and alternative fuel rates">
              {(
                [
                  ['Current', result.current_fuel_kg_h],
                  ['Alternative', result.alternative_fuel_kg_h],
                ] as const
              ).map(([label, rate]) => (
                <div key={label}>
                  <div>
                    <span>{label}</span>
                    <strong>{format(rate)} kg/h</strong>
                  </div>
                  <i
                    style={{
                      width:
                        (rate / Math.max(result.current_fuel_kg_h, result.alternative_fuel_kg_h)) * 100 +
                        '%',
                    }}
                  />
                </div>
              ))}
            </div>
            <div className="energy-deltas">
              <span>
                {format(Math.abs(result.fuel_saved_kg_year) / 1000)} t/year{' '}
                {result.fuel_saved_kg_year < 0 ? 'more fuel' : 'fuel saved'}
              </span>
              <span>
                {result.avoided_co2_kg_year === null
                  ? 'CO₂ unavailable'
                  : format(Math.abs(result.avoided_co2_kg_year) / 1000) +
                    ' t CO₂/year ' +
                    (result.avoided_co2_kg_year < 0 ? 'additional' : 'avoided')}
              </span>
            </div>
            <details className="lg-details">
              <summary>Calculation and assumptions</summary>
              <p>
                Constant useful duty of {format(result.thermal_output_mj_h, 0)} MJ/h. Fuel rate is duty
                divided by efficiency and lower heating value. The difference in hourly fuel is
                multiplied by annual hours and price.
              </p>
              <p>
                {format(
                  (result.fuel_saved_kg_year / Number(values.annual_hours) / result.current_fuel_kg_h) *
                    100,
                )}
                % change in fuel use on a savings basis.{' '}
                {format(Number(values.alternative_efficiency) - Number(values.current_efficiency))}{' '}
                percentage-point efficiency change. Annual gross cost difference on a savings basis is ₹
                {format(result.gross_savings_inr_year)}.
              </p>
              <p>
                Capital and implementation costs are excluded. Efficiency and emissions factors are
                assumptions that require site-specific support.{' '}
                {connected && remote?.key === inputKey && remote.result
                  ? 'Calculated by LineGuard API.'
                  : 'Calculated locally from the displayed inputs.'}
              </p>
            </details>
          </>
        ) : (
          <p role="status">Review the highlighted fields to calculate a scenario.</p>
        )}
      </section>
      <section className="lg-card energy-inputs">
        <div className="lg-card-heading">
          <h3>Scenario inputs</h3>
          <button className="lg-quiet" onClick={() => setValues(defaultValues)}>
            <RotateCcw size={15} /> Reset
          </button>
        </div>
        <div className="fields">
          {assumptions.map(([key, label, unit]) => (
            <label key={key}>
              {label}
              <span>
                <input
                  type="number"
                  step="any"
                  value={values[key]}
                  aria-invalid={!!errors[key]}
                  aria-describedby={errors[key] ? 'error-' + key : undefined}
                  placeholder={key === 'emission_kg_co2_per_kg' ? 'Optional' : undefined}
                  onChange={(event) => setValues({ ...values, [key]: event.target.value })}
                />
                <small>{unit}</small>
              </span>
              {errors[key] && <em id={'error-' + key}>{errors[key]}</em>}
            </label>
          ))}
        </div>
        {values.emission_kg_co2_per_kg && (
          <label className="emission-basis">
            Emission factor source or basis
            <input
              type="text"
              value={values.emissionBasis}
              placeholder="Example: fuel supplier inventory"
              onChange={(e) => setValues({ ...values, emissionBasis: e.target.value })}
            />
            {!values.emissionBasis.trim() && <small>Provide a basis to calculate CO₂.</small>}
          </label>
        )}
      </section>
    </div>
  )
}
