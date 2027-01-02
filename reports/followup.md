# LineGuard follow-up validation

**2 January 2027 · Sensor bias, equipment transfer and 90% prediction intervals**

LineGuard now flags sustained temperature jumps, accepts an optional reference sensor and updates prediction intervals as observations arrive. On the simulated steam line, choosing among simple forecasts using past errors beat applying the original model unchanged. For another installation, collect a site history and validate a local forecast before relying on it.

[Results](followup.json) · [Original study](validation.md) · [Methods](../lineguard/calibration.py) · [Runner](../lineguard/validation/followup.py) · [Tests](../tests/test_calibration.py)

This is a retrospective follow-up using the same time periods examined in the first study. It measures whether the changes address the earlier findings. Independent confirmation still requires new operating periods, a calibrated reference and another physical boiler.

## 1. What happens if the outlet sensor shifts?

The original check blocked 14 of 175 previously accepted windows after an injected +2 °C offset. An offset across the entire input can resemble a plausible temperature. Two checks now address different situations.

- **Visible onset.** Compare up to 120 five-second readings. A single jump must exceed 0.54 °C on this boiler, and the medians of the three readings on either side must show a change in the same direction above that threshold. A process transition may produce the same signal. Flag it for review.
- **Paired readings.** Compare the latest 60 measurements with 60 simultaneous readings from an independent, trusted sensor. Require a median difference above the site tolerance in magnitude and at least 48 differences beyond it in the same direction. The default 0.5 °C is an experimental setting. Set it from instrument specifications and operating conditions before use.

The 175 windows come from the same 180 historical test cases as the first study. Five had already failed the input checks. One of the 175 lacked 60 earlier readings, leaving 174 for the onset test. The paired experiment used a **simulated** reference made from the original readings plus Gaussian noise with standard deviation 0.20 °C and seed 403.

| Injected change | Prior history shows onset, out of 174 | Already shifted, onset check only, out of 174 | Paired simulated reference, out of 175 |
|---|---:|---:|---:|
| −2 °C | 174 | 0 | 175 |
| −1 °C | 171 | 0 | 175 |
| −0.5 °C | 45 | 0 | 0 |
| Unchanged | 0 | 0 | 0 |
| +0.5 °C | 39 | 0 | 0 |
| +1 °C | 172 | 0 | 175 |
| +2 °C | 174 | 0 | 175 |

The onset rule added zero blocks across 12,841 overlapping, unmodified 120-reading windows. These windows lack confirmed fault labels. The reference check missed every shared offset when both sensors shifted together. Once the jump falls outside the history, a single stream cannot confirm absolute accuracy. Preserve unresolved incidents for operator review.

**Could the other sensors substitute for a reference?** A standardized Ridge model fitted on the first 70% used the other 29 contemporaneous sensors and excluded outlet temperature and all its lags. Its test MAE was 2.264 °C. The validation 99th percentile of the absolute 60-reading median residual was 7.771 °C. At that threshold it flagged 5 of 175 windows with +2 °C and 2 of 175 unchanged windows. This proxy stays out of the guidance decision.

## 2. How well does the forecast transfer?

Each destination uses disjoint chronological 70% training, 15% validation and 15% test partitions. All forecast inputs and targets stay within their partition. Compare values within each row. Lower mean absolute error (MAE) is better.

| Destination and horizon | Test forecasts | Source model | Last reading | Online selection | Locally selected model |
|---|---:|---:|---:|---:|---:|
| LG-D06 simulated TS42, 60 s, °C | 2,557 | 0.12437 | 0.05733 | **0.04564** | 0.05050 |
| LG-D02 main steam, 600 s, °C | 7,490 | 0.37157 | 0.29868 | 0.29868 | **0.17130** |
| LG-D04 simulated boiler 2, 60 s, native units | 78,807 | 0.002426 | 0.002460 | 0.002409 | 0.002460 |

**Local selection** trains Ridge on the destination training partition. It must reduce validation MAE by at least 2% relative to repeating the latest measurement, otherwise the profile uses that baseline. LG-D06 and LG-D02 chose Ridge. LG-D04 chose the baseline. The rule uses validation performance only.

**Online selection** starts with the last reading. After 24 outcomes become available, it ranks the source forecast, last reading, six-reading mean and 24-reading mean using up to 720 already observed absolute errors. A 12-step forecast receives feedback only 12 steps after issuance. The API returns the experimental online estimate separately from the local profile.

- **LG-D06** is the only test of the unchanged one-minute LG-D01 model. Online selection lowered MAE by 20.38% versus the last reading. The paired 95% interval for the reduction was 0.01027–0.01299 °C. The selector chose the last reading 35 times and moving averages 2,522 times. It never chose the original Ridge forecast. This result supports adaptation. Unchanged transfer performed poorly.
- **LG-D02** uses a separate ten-minute model fitted on subsampled LG-D01. The local model lowered MAE by 42.65% versus the last reading, with a 95% reduction interval of 0.12117–0.13389 °C. The dataset's provenance remains uncertain.
- **LG-D04** compares two simulated hot-water boilers sharing a plant. The online gain interval spans zero (−0.000036 to +0.000147). Only 2,210 origins had boiler 2 active. On those origins the source, last reading and online MAEs were 0.05668, 0.06859 and 0.05960 respectively. Idle periods dominate the overall average.

## 3. Does the 90% prediction interval cover 90% of outcomes?

The 60-second point forecast is unchanged. Each interval starts with the 90th percentile of absolute validation errors as its initial half-width. At each five-second origin, LineGuard scores the forecast issued 12 steps ago against its original interval. It adds 3.6% of the initial half-width after a miss and subtracts 0.4% after a hit, with a floor of 4% of the initial half-width. Missing feedback leaves it unchanged.

| LG-D01, 12,925 forecasts | Coverage | 95% interval for measured coverage | Mean full width | Mean interval score |
|---|---:|---:|---:|---:|
| Fixed | 87.73% | 85.84–89.59% | 0.520 °C | 0.7600 |
| Adaptive | **89.98%** | **88.89–91.04%** | 0.577 °C | 0.7538 |

Coverage increased by 2.25 percentage points and the mean full width increased by 0.058 °C. The interval score adds a penalty of 20 times the distance outside the band to its width. Lower is better. Coverage was 90.15% for the 12,532 origins that also passed the 60-reading quality and onset checks. Calibration uses all mature replay errors, including periods when user guidance is withheld.

Five earlier walk-forward evaluations used a fresh fit, 7,200 readings for calibration and 7,309 forecasts per evaluation. Adaptive coverage ranged from 89.78% to 90.12%. Across six consecutive parts of the final test period it ranged from 88.95% to 90.62%. These are empirical averages. Individual operating regimes and future sites may differ.

All reported confidence intervals use 5,000 circular block bootstrap draws, seed 271828. Blocks contain 120 forecasts for LG-D01 and LG-D06, 144 for LG-D02 and 1,440 for LG-D04. Gain comparisons use the same time blocks for both forecasts.

## Run and inspect

From the repository root with the project dependencies installed, run the following commands.

```sh
python -m scripts.restore_validation
python -m lineguard.validation.followup --export-profiles
python -m scripts.calibrate_recording
python -m pytest -q
```

The publisher archive was unavailable for this run. The runner verified the [LG-D01 mirror](https://www.kaggle.com/datasets/nikitamanaenkov/time-series-of-industrial-boiler-operations) against its pinned SHA-256, tag order, timestamps, missing counts and all 30 sensor profiles. The original validation reproduced the primary, equipment and shipboard sections exactly. The mirror represents the same asset. The follow-up JSON records the source and external archive hashes. Training and the raw telemetry service retain the publisher checksum requirement.

Open **Command Centre → Reliability → +2 °C offset** at sample 300. The recorded demonstration works offline. Restore historical input to display the adaptive interval again. Run `python -m lineguard.train` with the original data and training dependencies for a fresh connected bundle with the learned step threshold. Older bundles can lack that threshold.

| API | Input and meaning |
|---|---|
| `POST /reliability/bias` | Send 60–120 chronological `temperature_c` readings, optionally 60 aligned `reference_c` readings and a positive `tolerance_c`. Read the onset, reference and guidance fields together. |
| `POST /predict/forecast` | Send exactly 24 `temperature_c` values. For adaptation add either a matching `replay_offset` or 12–86,376 contiguous `prior_temperature_c` values immediately preceding those 24. With neither, the response uses the fixed interval. Read `prediction_interval90_c` and `interval_method`. |
| `POST /predict/equipment` | Export profiles first. Send `asset_id`, `sample_seconds` and 24 chronological `readings`. Optional `prior_readings` of 1–731 contiguous values enable an online comparison. The supported pairs are `D01_to_D06_60s` at 5 s, `D01_to_D02_600s` at 600 s and `D04_boiler1_to_boiler2_60s` at 60 s. |

Requests are stateless. The caller must preserve ordering, spacing, units and sensor identity. The raw forecast endpoint computes an estimate. Check sensor reliability before showing guidance. Exported profiles are local benchmark artifacts and do not replace the active LG-D01 bundle.
