# LineGuard ML validation

**2 January 2027 · 1ACEN/LineGuard · base revision 458fd20**

**Decision.** The one-minute Ridge forecast has strong evidence on the measured source boiler. Refit and validate for each additional asset. Keep operator review in place. The stress tests exposed sensitivity to persistent bias, and the nominal 90% prediction interval covered only 87.73% of the held-out outcomes.

[Machine-readable results](validation.json) · [Python runner](../lineguard/validation/) · [Regression tests](../tests/test_validation.py) · [Dataset register](../data/metadata/dataset_registry.csv)

> **Follow-up.** [Sensor bias, equipment adaptation and interval calibration](followup.md) evaluates the changes made after this baseline. The figures below describe the original validation.

## Scope and outcomes

All nine requested investigations ran. The primary subject is the LG-D01 forecast and its monitoring path. The study includes additional classifier, reliability and transfer checks. Evidence for a new physical installation remains open.

| Check | Finding |
|---|---|
| Leakage | No shared timestamps across partitions. No test feature rows or exact 24-input-plus-label sequences matched training. Overwriting the test period left fitted parameters, thresholds and pre-test features unchanged. Three issues in auxiliary workflows were corrected. |
| Walk-forward | Ridge beat persistence and the trailing six-reading mean in all five folds. Mean MAE was 0.1298 °C against 0.4991 °C for persistence. |
| Statistical significance | The paired difference in absolute error favoured Ridge by 0.3876 °C. The two-sided dependence-adjusted test gave p < 0.001 at all three bandwidths. |
| Confidence intervals | Ridge MAE 0.1345 °C, 95% interval 0.1275–0.1416 °C. Relative improvement 74.23%, 95% interval 71.68–76.39%. |
| Residuals | Bias −0.00050 °C, RMSE 0.1745 °C, 95th percentile absolute error 0.3451 °C. Lag-one correlation 0.877. |
| Ablation | Removing the older half of the temperature history raised MAE to 0.1562 °C. Removing the shipboard service counters lowered macro-F1 from 0.727 to 0.686. |
| Sensor failure | With the revised check, 175 of 175 previously accepted windows were blocked after a short freeze or a sudden +5 °C spike. A constant +2 °C bias triggered a new block in only 14. |
| Concept drift | The conditional error test gave p = 0.519. The same test detected an imposed +1 °C label shift. Five days give limited evidence about long-term drift. |
| Equipment transfer | The unchanged Ridge model lost to persistence on simulated steam-line telemetry. A separate test between two simulated boilers was inconclusive. |

## 1. Data and leakage audit

The original [Zhejiang boiler archive](https://doi.org/10.6084/m9.figshare.28868849.v1) passed its publisher checksum. The read-only telemetry API verified 86,400 rows, 30 sensor tags and matching stream IDs. The source clock spans 27 March to 1 April 2022 with five-second spacing. The 30 missing cells occur outside the target. Forward fill is causal, with training medians as fallback. The target is `TE_8332A.AV_0#`. This run used the original incomplete archive. The Kaggle mirror is a fallback for validation only and counts as the same asset.

| Partition | Raw positions, inclusive | Rows | Eligible forecasts |
|---|---|---:|---:|
| Fit | 0–60,479 | 60,480 | 60,445 |
| Select and calibrate | 60,480–73,439 | 12,960 | 12,925 |
| Final chronological evaluation | 73,440–86,399 | 12,960 | 12,925 |

Windows are built separately within each partition. Each window has 24 readings and a label 12 steps after its last reading. This removes 35 candidate positions per partition. Tests check every origin and label index. The forecast uses the outlet history alone. The extra process features and full-record profiles are diagnostics. A second perturbation check changed future inputs within training and verified that the earlier engineered features stayed unchanged.

The selection function now sees only training and validation data. PCA scaling and components use training, and the anomaly threshold uses validation. The prior code computed test scores before returning the winner but selected by validation MAE. Reordering isolates the decision without changing the measured result.

| Auxiliary path | Audit finding | Change and scope |
|---|---|---|
| LG-D03 | The CNN treated 12 validation runs as one series. That allowed 165 windows to cross run boundaries. | Split at every run boundary, leaving 9,420 valid validation windows. Validation macro-F1 changed from 0.7782 to 0.7698 in this environment. The selected Random Forest retained 0.7270 test macro-F1. |
| LG-D02 | Stored simulator defaults used whole-record medians. | Defaults now use training rows only. The regressors already trained on the first 70%. The two held-out R² values remain slightly negative. |
| LG-D06 | Stress magnitudes depended on test standard deviations. | Save training scales during fit and use those scales when constructing the evaluation. The recorded detection and clean alarm fractions reproduced. |

The original test interval has been examined before. These are retrospective replications and exploratory experiments. The existing promotion checks also inspect test results. Repeated releases need a fresh, locked time period or a separate plant for independent confirmation. The revised sensor check was designed after reviewing the first stress results.

## 2. Expanding-window evaluation

Each fold refits the same Ridge specification with alpha 1. The evaluation blocks are disjoint and end before the last 15% of rows. Each has 7,344 raw rows and 7,309 forecasts. Model history is rebuilt within each block. Training can include earlier fold observations once their labels have matured.

| Fold | Training rows | Ridge MAE °C | Persistence MAE °C | Moving mean MAE °C |
|---:|---:|---:|---:|---:|
| 1 | 36,720 | 0.1286 | 0.5100 | 0.6137 |
| 2 | 44,064 | 0.1429 | 0.5478 | 0.6586 |
| 3 | 51,408 | 0.1285 | 0.4724 | 0.5682 |
| 4 | 58,752 | 0.1190 | 0.4580 | 0.5515 |
| 5 | 66,096 | 0.1303 | 0.5073 | 0.6101 |

## 3–4. Statistical significance and confidence intervals

For every final-period origin, subtract Ridge absolute error from persistence absolute error. Positive values favour Ridge. The primary comparison uses a two-sided mean-loss differential test with a Newey–West standard error, Bartlett weights and 119 lags. Its asymptotic z statistic is 13.01. The 95% intervals below are percentile intervals from 5,000 paired circular block resamples, seed 271828. Each draw keeps the same time positions for both models. Paired resampling also applies to the percentage reduction.

| Block duration | Ridge MAE 95% interval, °C | Absolute gain 95% interval, °C | Relative gain 95% interval |
|---|---|---|---|
| 5 min | 0.1284–0.1410 | 0.3403–0.4365 | 71.99–76.20% |
| 10 min, primary | 0.1275–0.1416 | 0.3317–0.4464 | 71.68–76.39% |
| 30 min | 0.1257–0.1436 | 0.3103–0.4672 | 70.70–76.81% |

These estimates condition on the fitted model and the observed time period. They do not cover training uncertainty, new plants or all seasonal regimes. The comparisons beyond the primary contrast are exploratory. Overlapping forecasts make an independent-row t-test inappropriate.

## 5. Forecast errors and interval coverage

Errors are measured minus forecast. The absolute error reached 0.5152 °C at the 99th percentile and 0.7935 °C at maximum. Residual correlation fell from 0.877 at five seconds to 0.017 at one minute. MAE at low, middle and high steam flow was 0.1372, 0.1304 and 0.1365 °C, respectively. The group cutoffs use training flow quantiles and group membership is known at the forecast origin.

The validation-based prediction band was ±0.2598 °C. Coverage was 87.73% overall and ranged from 82.22% to 92.06% across six consecutive test intervals. This is individual prediction coverage. The interval for mean error above answers a different question. Recalibrate on new observations and evaluate on another untouched period before promising 90% coverage.

## 6. Feature ablation

All variants were refit on identical training rows and scored on identical forecast origins. Keeping 24, 12, 6 or 2 recent readings gave MAE of 0.1345, 0.1562, 0.1686 and 0.3221 °C. Retaining six spaced readings gave 0.1417 °C. Removing the previous five lags while retaining the current observation gave 0.1389 °C. The full history remains the strongest tested choice.

For [LG-D03](https://zenodo.org/records/23892913), the same 64-tree Random Forest was evaluated on 24 separately seeded simulated test runs, with 48 training and 12 validation runs in development. The latent degradation variable was excluded. Entire runs were resampled together 5,000 times for pooled macro-F1 intervals.

| Feature group | Macro-F1 | 95% interval |
|---|---:|---|
| All 13 observable inputs | 0.727 | 0.609–0.827 |
| Nine signals without service counters | 0.686 | 0.572–0.788 |
| Six raw measurements | 0.683 | 0.566–0.784 |
| Four service counters alone | 0.717 | 0.629–0.797 |

The majority baseline scored 0.405. The paired run-bootstrap interval for improvement with all inputs was 0.196–0.429. Counters account for much of the predictive signal, so performance on different maintenance schedules needs separate study.

## 7. Sensor failures

Each scenario used 180 disjoint 60-reading histories and unchanged future labels. Five unmodified histories were already blocked, leaving 175 eligible for measuring new blocks. The updated reliability endpoint checks trailing equal readings, the maximum recent step and the five-minute change in addition to missing values, complete freezes and distribution shifts. Limits come from training. They are statistical checks, not physical operating limits.

| Injected fault | New blocks before | New blocks after |
|---|---:|---:|
| Missing last reading | 175 | 175 |
| Complete freeze | 175 | 175 |
| Last 12 readings identical | 0 | 175 |
| Constant +2 °C bias | 14 | 14 |
| Gradual 0 to +20 °C shift | 147 | 169 |
| Final +5 °C spike | 1 | 175 |
| Gaussian noise, SD 0.2 °C | 0 | 174 |

On all 12,901 overlapping historical windows the blocked count rose from 346 to 357. These additional flags have no confirmed fault labels. A steady offset can look plausible in a single stream. Validate it against an independent sensor or physical reference. The raw forecast endpoint remains a numerical estimator. Clients must consult the reliability result before presenting guidance. Existing bundles retain prior behaviour until retraining. The bundled frontend recording is unchanged.

All 30 single-channel missing-value probes returned the data-quality verdict. For initially clear PCA samples, newly flagged fractions at +1, +2, +4 and +8 training standard deviations were 1.59%, 14.03%, 88.86% and 96.22%. These isolated probes use a different protocol from the existing 94.83% sample recall on injected offset events. Neither measures real-world fault recall.

## 8. Concept drift

Outlet temperature shifted by 0.511 training standard deviations in Wasserstein distance. Validation MAE was 0.1247 °C and final MAE was 0.1345 °C. An exploratory Wald test compared the intercept and slope of mature residuals against the previous minute's temperature change across the two periods. With separate HAC covariance estimates, the statistic was 1.311 on two degrees of freedom, p = 0.519. A positive control adding 1 °C to test labels triggered the test at p < 0.001.

This check found no significant change in those two conditional moments. It has limited power for other relationships, slow deterioration or changes beyond these five days. Track both error and interval coverage after outcomes arrive.

## 9. Equipment transfer

Each destination was evaluated on its last 15%. The local comparator used the destination's first 70%. No destination data were used to fit the transfer model. Rows below involve different temperatures and tasks, so compare only within a row.

| Test | Forecasts | Transfer MAE | Persistence MAE | Local Ridge MAE |
|---|---:|---:|---:|---:|
| LG-D01 → LG-D06 simulated TS42, 60 seconds, °C | 2,557 | 0.12437 | 0.05733 | 0.05050 |
| LG-D01 → LG-D02, 10 minutes, °C | 7,490 | 0.37157 | 0.29868 | 0.17130 |
| LG-D04 simulated boiler 1 → boiler 2, 1 minute, native temperature units | 78,807 | 0.002426 | 0.002460 | 0.003773 |

Only the first row uses the unchanged source model. The [SLIDe series](https://github.com/asztyber/DXC25_SLIDe) was sampled every fifth second. Transfer was significantly worse than persistence, with a 95% gain interval of −0.07094 to −0.06330 °C. The [LG-D02 record](https://www.kaggle.com/datasets/pavanjitsubash/power-plant-data-steam-turbine-and-boiler-metrics) has uncertain provenance. Its coarser comparison refits a 10-minute source model from 480 examples.

The [LBNL experiment](https://faultdetection.lbl.gov/dataset/simulated-boiler-plant/) uses distinct simulated hot-water boilers in one shared plant and a separate one-step model. The overall gain interval includes zero. Only 2,210 origins had boiler 2 active. In that subset the transfer and persistence errors were 0.05668 and 0.06859. Idle periods dominate the overall mean. This evidence cannot validate field deployment on an independent physical boiler.

## Reproduce from the repository root

Use the project environment or install the validation dependencies below. The restore step verifies the archives and keeps them in the ignored data directory. The runner reads the raw archives and the tracked benchmark. It does not train or deploy a production bundle.

```sh
python -m pip install numpy pandas scipy scikit-learn threadpoolctl fastapi
python -m scripts.restore_validation
python -m lineguard.validation --output reports/validation.json
python -m pytest -q
```

The full test suite also needs the project's runtime dependencies, pytest and httpx. Run `python -m lineguard.train` with the training dependencies and original Figshare archive to build the updated reliability bundle. For the full source check, run `python scripts/verify_telemetry.py --full` while the local telemetry service is running.

Two runs of the study produced byte-identical JSON on Python 3.12.16 with NumPy 2.3.5, pandas 2.2.3, SciPy 1.17.0 and scikit-learn 1.8.0. The local Python test suite passed 25 tests including nine new regression tests. Two dependency deprecation warnings remained. Retraining auxiliary benchmarks with different library versions can change last digits and tree-based scores. No raw operational data or trained model binaries are committed.
