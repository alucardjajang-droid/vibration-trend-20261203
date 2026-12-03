# Vibration Trend Classification and Onset Estimation

[![make.fun · u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![rank](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/alucardjajang-droid/vibration-trend-20261203/rank.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![reward](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/alucardjajang-droid/vibration-trend-20261203/reward.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)

Classify an irregularly sampled vibration series and estimate when its
baseline changed. Labels: `sustained_rise`, `step_stable`, `spike_recovery`,
`no_change`, `insufficient_data`.

## Run

```sh
MAKEFUN_INPUT_DIR=/input MAKEFUN_OUTPUT_DIR=/output python3 main.py
```

Reads the single `.in` file (`{"timestamps": [...], "values": [...]}`) and
writes the matching `.out` file (`{"label": ..., "onset_time": ...}`).

## Method

Robust, deterministic, stdlib-only Python:

- Drops low "floor" readings logged during inactive periods.
- Applies the brief's rules A/B (too few active readings or too short a
  span means `insufficient_data`).
- Summarises the series with window medians and a 5-point rolling median,
  so glitches, cycles and recurring operating levels do not trigger a
  false departure. The baseline comes from the first two windows and a
  departure must clear a spread-aware threshold.
- Locates the onset at the first sustained elevation, then refines it with
  a second pass that re-estimates the baseline from the pure pre-onset
  period (so gradual rises are located accurately).
- Applies rule C (a departure seen only in the last 2-5 readings) and the
  confirmation requirements, then separates spike / step / sustained rise
  by recovery fraction and rise duration.

## Results

Scores 8/8 on the public dev examples (official checker), with every onset
within 1 day of the reference. A 30,000-reading series runs in ~0.15 s,
well inside the 1.2 s cap. The classifier was also stress-tested on 14
synthetic edge cases (gap-crossing steps, two-stage rises, short spikes,
tail-only departures, restart transients, heavy noise) — all 14 correct.

## License

MIT
