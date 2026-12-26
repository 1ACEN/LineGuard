import { useEffect, useState } from 'react'
import { ArrowRight, ArrowUpRight, Database, Layers3, LineChart, Network } from 'lucide-react'
import { Link, useNavigation } from './navigation'
import { REPOSITORY, fixed, request, type Dataset } from './replay'

const pages = [
  {
    key: 'architecture',
    title: 'Architecture',
    icon: Network,
    description: 'Follow a source sample through training, deployment and review.',
  },
  {
    key: 'datasets',
    title: 'Datasets',
    icon: Database,
    description: 'Inspect source provenance, units and sampling.',
  },
  {
    key: 'models',
    title: 'Models',
    icon: Layers3,
    description: 'See how each model was selected and where it applies.',
  },
  {
    key: 'benchmarks',
    title: 'Benchmarks',
    icon: LineChart,
    description: 'Review held-out results, baselines and operational checks.',
  },
]
const stages = [
  [
    'Verify source',
    'The source service verifies archive identity, authenticates the schema by matching all 30 expected fields and preserves missing measurements and source timestamps.',
    'lineguard/telemetry.py',
    'A missing or mismatched archive leaves source endpoints unavailable.',
  ],
  [
    'Prepare data',
    'The training pipeline keeps the source archive intact. It splits chronologically and forward fills prepared model inputs, using training medians for leading gaps.',
    'lineguard/data.py',
    'Schema and time checks stop the build when columns or sample intervals change.',
  ],
  [
    'Select models',
    'DVC tracks reproducible training stages. MLflow tracks evaluation. The validation period selects the forecasting model before the held-out test.',
    'lineguard/train.py',
    'Failed release checks flag the candidate before promotion.',
  ],
  [
    'Serve & replay',
    'Versioned artifacts drive the FastAPI replay, forecast and anomaly endpoints. Docker packages the development services.',
    'lineguard/service.py',
    'Missing versions and failed reliability checks withhold active guidance.',
  ],
  [
    'Monitor',
    'Prometheus gathers request and latency metrics, Grafana visualises them, and the replay can compare input drift against the reference window.',
    'monitoring',
    'A connection issue leaves timestamped evidence visible and pauses playback.',
  ],
] as const
const datasets = [
  [
    'LG-D01',
    'Industrial boiler',
    'Recorded',
    '86,400 timestamps · 30 sensors · 5 s cadence',
    'CC0 1.0 · No confirmed fault labels',
    'https://doi.org/10.6084/m9.figshare.28868849.v1',
  ],
  [
    'LG-D02',
    'Steam turbine and boiler',
    'Recorded',
    '50,091 samples · 55 fields · 10 min cadence',
    'CC0 1.0 · Experimental empirical twin',
    'https://www.kaggle.com/datasets/pavanjitsubash/power-plant-data-steam-turbine-and-boiler-metrics',
  ],
  [
    'LG-D03',
    'Shipboard steam plant',
    'Simulated',
    '60 runs · 0.5 s simulation step',
    'CC BY 4.0 · Independent test campaign',
    'https://zenodo.org/records/23892913',
  ],
  [
    'LG-D04',
    'LBNL boiler plant',
    'Simulated',
    '17 severity scenarios · 1 min source interval',
    'CC BY 4.0 · Chronological holdout within each scenario',
    'https://faultdetection.lbl.gov/dataset/simulated-boiler-plant/',
  ],
  [
    'LG-D06',
    'SLIDe steam-line benchmark',
    'Simulated',
    'Separate defensive monitoring study',
    'Public competition repository',
    'https://tulaut.github.io/ds_slide',
  ],
]
type Score = { test_mae: number; validation_mae: number }
type Report = {
  split_rows: number[]
  window_readings: number
  horizon_seconds: number
  forecast_scores: Record<string, Score>
  anomaly_injection_benchmark: { PCA: { injected_recall: number; unmodified_alarm_fraction: number } }
  'fault_benchmark.json': { test_runs: number; test_macro_f1: number; majority_test_macro_f1: number }
  'severity_benchmark.json': { test_macro_f1: number }
  'twin_benchmark.json': { efficiency_test_r2: number; coal_flow_test_r2: number }
  'deep_benchmark.json': Record<string, Score>
  'promotion_gates.json': { all_passed: boolean; gates: Record<string, boolean> }
}
const sourceLink = (file: string, commit?: string) =>
  REPOSITORY + '/blob/' + (commit || 'main') + '/' + file
function Source({
  file,
  data,
  label = 'Source report',
}: {
  file: string
  data: Dataset | null
  label?: string
}) {
  return (
    <a className="lg-quiet" href={sourceLink(file, data?.manifest.reportCommit)}>
      {label} <ArrowUpRight size={15} />
    </a>
  )
}
export function Engineering({ data }: { data: Dataset | null }) {
  const { location } = useNavigation()
  const page = location.pathname.split('/')[2]
  const active = pages.find((item) => item.key === page)
  const [report, setReport] = useState<Report | null>(null)
  const [failed, setFailed] = useState(false)
  const [stage, setStage] = useState(0)
  const [filter, setFilter] = useState('All')
  const [search, setSearch] = useState('')
  useEffect(() => {
    const abort = new AbortController()
    request<Report>('/demo/benchmarks.json', abort.signal)
      .then((result) => {
        if (!abort.signal.aborted) setReport(result)
      })
      .catch(() => {
        if (!abort.signal.aborted) setFailed(true)
      })
    return () => abort.abort()
  }, [])
  const ridge = report?.forecast_scores.ridge.test_mae
  const baseline = report?.forecast_scores.persistence.test_mae
  const reduction = ridge !== undefined && baseline ? fixed(100 * (1 - ridge / baseline), 1) : null
  return (
    <div className="lg-width engineering">
      <p className="lg-kicker">
        <i /> ENGINEERING CASE STUDY
      </p>
      <h1>{active?.title ?? 'The evidence behind LineGuard.'}</h1>
      <p className="page-lede">
        Read-only decision support for steam boiler operations, evaluated on a chronological holdout from
        the LG-D01 archive.
      </p>
      <nav className="engineering-nav" aria-label="Engineering pages">
        {pages.map((item) => (
          <Link
            aria-current={item.key === page ? 'page' : undefined}
            href={'/engineering/' + item.key}
            key={item.key}
          >
            {item.title}
          </Link>
        ))}
      </nav>
      {!active && (
        <>
          <section className="lg-card benchmark-hero">
            <div>
              <span>Reduction in held-out mean absolute error</span>
              <strong>{reduction === null ? '—' : reduction + '%'}</strong>
            </div>
            <div>
              <h2>One-minute steam temperature forecast</h2>
              <p>
                Ridge reached {fixed(ridge, 4)} °C MAE. Persistence reached {fixed(baseline, 4)} °C MAE
                on the same test split.
              </p>
              <Source file="reports/benchmark.json" data={data} />
            </div>
          </section>
          <div className="engineering-grid">
            {pages.map(({ key, title, icon: Icon, description }) => (
              <Link className="lg-card engineering-card" key={key} href={'/engineering/' + key}>
                <Icon />
                <h2>{title}</h2>
                <p>{description}</p>
                <ArrowRight />
              </Link>
            ))}
          </div>
        </>
      )}
      {page === 'architecture' && (
        <section className="lg-card architecture-flow">
          <div className="lg-tabs">
            {stages.map(([name], i) => (
              <button aria-pressed={i === stage} key={name} onClick={() => setStage(i)}>
                {name}
              </button>
            ))}
          </div>
          <h2>{stages[stage][0]}</h2>
          <p>{stages[stage][1]}</p>
          <p className="lg-muted">{stages[stage][3]}</p>
          <Source file={stages[stage][2]} data={data} label="Repository path" />
          <p className="lg-muted">
            The frontend matches prepared replay to measured archive values by source time and version.
            Raw source gaps remain visible.
          </p>
        </section>
      )}
      {page === 'datasets' && (
        <>
          <div className="lg-tabs">
            {['All', 'Recorded', 'Simulated'].map((name) => (
              <button aria-pressed={name === filter} key={name} onClick={() => setFilter(name)}>
                {name}
              </button>
            ))}
          </div>
          <div className="engineering-grid">
            {datasets
              .filter((item) => filter === 'All' || item[2] === filter)
              .map(([id, name, origin, summary, licence, url]) => (
                <section className="lg-card" key={id}>
                  <span className="lg-badge cyan">
                    {id} · {origin}
                  </span>
                  <h2>{name}</h2>
                  <p>{summary}</p>
                  <p className="lg-muted">{licence}</p>
                  <a className="lg-quiet" href={url}>
                    Dataset source <ArrowUpRight size={14} />
                  </a>
                </section>
              ))}
          </div>
          <section className="lg-card dictionary">
            <div className="lg-card-heading">
              <h2>LG-D01 sensor dictionary</h2>
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                aria-label="Filter sensor dictionary"
                placeholder="Filter by tag or label"
              />
            </div>
            <p>
              Source {data?.manifest.source ?? 'unavailable'} · 86,400 rows verified · Source time zone
              unspecified.
            </p>
            <div className="input-table">
              <table>
                <thead>
                  <tr>
                    <th>Tag</th>
                    <th>Label</th>
                    <th>Units</th>
                  </tr>
                </thead>
                <tbody>
                  {data?.dictionary
                    .filter((item) =>
                      (item.tag + ' ' + item.description)
                        .toLowerCase()
                        .includes(search.trim().toLowerCase()),
                    )
                    .map((item) => (
                      <tr key={item.tag}>
                        <td>
                          <code>{item.tag}</code>
                        </td>
                        <td>{item.description}</td>
                        <td>
                          {item.unit === 'unverified'
                            ? 'Source units unverified'
                            : item.unit === 'degC'
                              ? '°C'
                              : item.unit}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
      {page === 'models' && (
        <>
          <div className="engineering-grid">
            {[
              [
                'Persistence',
                'Uses the latest measured outlet temperature as the forecast. Reference baseline for a 60-second horizon.',
              ],
              ['Moving average', 'Averages the recent outlet-temperature window as a comparison.'],
              [
                'Ridge regression',
                'Uses 24 consecutive temperatures and was selected on validation MAE. The serving interval is estimated from validation residuals.',
              ],
              [
                'PCA anomaly monitor',
                'Scores residual deviations across the 30 LG-D01 fields. An alert identifies a deviation that requires review.',
              ],
            ].map(([name, description]) => (
              <section className="lg-card" key={name}>
                <h2>{name}</h2>
                <p>{description}</p>
              </section>
            ))}
          </div>
          <section className="lg-card">
            <h2>Model experiments</h2>
            <p>
              The LG-D02 twin produced held-out efficiency R² of{' '}
              {fixed(report?.['twin_benchmark.json'].efficiency_test_r2, 4)}. It remains experimental.
            </p>
            <details className="lg-details">
              <summary>Neural forecasting comparisons</summary>
              <ul>
                {Object.entries(report?.['deep_benchmark.json'] ?? {}).map(([name, score]) => (
                  <li key={name}>
                    {name} · {fixed(score.test_mae, 4)} °C held-out MAE
                  </li>
                ))}
              </ul>
            </details>
            <Source file="reports/deep_benchmark.json" data={data} />
          </section>
        </>
      )}
      {page === 'benchmarks' && report && (
        <div className="engineering-grid benchmarks">
          <section className="lg-card">
            <h2>LG-D01 temperature forecast</h2>
            <p>
              Chronological split of{' '}
              {report.split_rows.map((v) => v.toLocaleString('en-IN')).join(' / ')} train, validation and
              test samples.
            </p>
            <table>
              <thead>
                <tr>
                  <th>Model</th>
                  <th>Validation MAE</th>
                  <th>Test MAE</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(report.forecast_scores).map(([name, score]) => (
                  <tr key={name}>
                    <td>{name}</td>
                    <td>{fixed(score.validation_mae, 4)} °C</td>
                    <td>{fixed(score.test_mae, 4)} °C</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <details className="lg-details">
              <summary>How the {reduction}% reduction is calculated</summary>
              <p>
                Mean absolute error averages the absolute error at each {report.horizon_seconds}-second
                target. The improvement is 100 × (1 − Ridge MAE / persistence MAE), using unrounded test
                results.
              </p>
            </details>
            <Source file="reports/benchmark.json" data={data} />
          </section>
          <section className="lg-card">
            <h2>LG-D01 anomaly monitor</h2>
            <p>
              {fixed(report.anomaly_injection_benchmark.PCA.injected_recall * 100)}% sample recall on
              injected offsets.{' '}
              {fixed(report.anomaly_injection_benchmark.PCA.unmodified_alarm_fraction * 100)}% of
              unmodified samples were flagged.
            </p>
            <details className="lg-details">
              <summary>Evaluation limits</summary>
              <p>
                The remaining historical observations lack confirmed fault labels. The unmodified alarm
                fraction measures review load.
              </p>
            </details>
            <Source file="reports/benchmark.json" data={data} />
          </section>
          <section className="lg-card">
            <h2>LG-D03 scaling classification</h2>
            <p>
              Macro-F1 {fixed(report['fault_benchmark.json'].test_macro_f1, 3)} vs{' '}
              {fixed(report['fault_benchmark.json'].majority_test_macro_f1, 3)} for the majority
              baseline, across {report['fault_benchmark.json'].test_runs} independent test runs.
            </p>
            <Source file="reports/fault_benchmark.json" data={data} />
          </section>
          <section className="lg-card">
            <h2>LG-D04 fault severity</h2>
            <p>
              Macro-F1 {fixed(report['severity_benchmark.json'].test_macro_f1, 3)} on chronological
              splits across 17 simulated scenarios. Performance on unseen plants remains open.
            </p>
            <Source file="reports/severity_benchmark.json" data={data} />
          </section>
          <section className="lg-card">
            <h2>Release and operational checks</h2>
            <p>
              {report['promotion_gates.json'].all_passed
                ? 'All gates passed in the captured report.'
                : 'The captured report shows one or more failed gates.'}{' '}
              Source alignment and service checks are included in the verification scripts.
            </p>
            <Source file="reports/promotion_gates.json" data={data} label="Promotion gates" />
            <Source file="reports/demo_verification.json" data={data} label="Service verification" />
          </section>
        </div>
      )}
      {failed && (
        <div role="status" className="quality notice">
          Benchmark report unavailable.
        </div>
      )}
    </div>
  )
}
