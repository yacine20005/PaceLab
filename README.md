# PaceLab

**A production-minded data science project for forecasting Formula 1 pit-stop risk with public OpenF1 data.**

PaceLab predicts whether a driver is likely to enter the pit lane within the next two laps. The project combines atomic ingestion, PySpark feature engineering, leakage-safe model evaluation, and a clear analysis of operational limitations.

[Coverage report](docs/coverage.md) · [Model methodology](docs/model.md) · [English scientific report](report/report_en.pdf) · [Presentation PDF](report/presentation.pdf)

## Why this project matters

Most notebook projects stop at a strong-looking accuracy score. PaceLab goes further:

- **Builds a complete data pipeline:** OpenF1 JSON ingestion, SHA-256 provenance, deterministic cleaning, PySpark joins, and partitioned Parquet output.
- **Separates engineering and machine learning concerns:** three Jupyter notebooks cover data engineering, analytics, and modeling.
- **Prevents future information leakage:** features use event time, a fixed checkpoint, and strictly causal source joins.
- **Reports the right metrics:** average precision, conditional Top-3 hit rate, event recall, alert precision, and calibration are not conflated.
- **Treats 2026 as exploratory:** 2026 is evaluated with a frozen historical classifier, not presented as an independent, unseen test.
- **Stops short of unsupported claims:** the system is not described as an undercut detector or a live race assistant without the missing pit-release and publication-latency data.

## Project at a glance

| Area | Implementation |
|---|---|
| Data source | OpenF1: sessions, laps, pit, weather, race control, stints, and intervals |
| Coverage | 86 races, 2023–2026; 96,508 source laps; 92,728 observable labels |
| Storage | Partitioned Parquet datasets and local model artifacts |
| Data processing | Python 3.11, PySpark 3.5.7, PyArrow |
| Modeling | Logistic Regression, HistGradientBoosting, and CatBoost |
| Evaluation | 2023–2024 training, 2025 selection/calibration, 2026 exploratory evaluation |
| Validation | 17 unit tests plus Spark causal checks and end-to-end reproduction commands |

## Prediction target

At a source lap `n`, the target is:

```text
pit_within_2_laps = 1 if a recorded pit stop occurs after lap n
                     and within laps n+1 or n+2
```

A source lap is censored, rather than treated as negative, when the two-lap horizon is incomplete. The project also excludes future race-control messages, final lap boundaries, race distance, and final stint boundaries from features.

This is a **post-race surveillance ranking problem**, not a recommendation engine. It does not prove an undercut, optimize pit timing, or predict race outcomes.

## Data pipeline

```text
OpenF1 API
  -> atomic JSON collection with rate-limit locking and SHA-256 metadata
  -> race-control parsing and PySpark cleaning
  -> strictly causal stint and interval joins
  -> partitioned pit_risk_v2/ Parquet dataset
  -> descriptive analysis, calibration, ranking, and budget evaluation
```

The current `v2` dataset has 22 causal features. It adds tyre compound, stint-derived tyre age, interval to the car ahead, gap to the leader, lapped status, interval freshness, and interval delta to the 14-feature `v1` baseline.

Key causal rules:

- Stint data is joined only when `lap_start <= lap_number`.
- Interval data is forward-filled only when `interval_us <= end_us`.
- `lap_end` is never used as a feature.
- No nominal race distance or invented tyre compound is added.

## Technical architecture

The Python logic and quality controls remain in role-specific notebooks:

| Notebook | Responsibility |
|---|---|
| [Data Engineer](notebooks/01_data_engineer.ipynb) | OpenF1 collection, provenance, race-control parsing, PySpark preparation, unit tests, and causal checks |
| [Data Analyst](notebooks/02_data_analyst.ipynb) | Coverage, censoring, descriptive distributions, diagnostics, and surveillance outputs |
| [Data Scientist](notebooks/03_data_scientist.ipynb) | Model comparison, frozen-historical training, Platt calibration, Top-3 replay, and alert budgets |

Python code, comments, docstrings, and script messages are written in English. Project documentation and presentation materials are in French.

## Verified 2026 results

The project uses one clearly defined split:

- **Training:** 42,755 observable sources from 2023–2024
- **Selection and Platt calibration:** 25,264 observable sources from 2025
- **Exploratory evaluation:** 24,709 sources from 2026, with 1,620 positives

CatBoost was selected on 2025 and kept frozen; it was not retrained for the 2026 evaluation.

| Metric on 2026 | `v1` | `v2` | Result |
|---|---:|---:|---|
| Average precision | 0.163057 | **0.180059** | +0.017002 |
| F1-threshold precision | 17.42% | **18.50%** | 446 fewer false alerts |
| Platt-calibrated Brier score | 0.058657 | **0.058232** | Lower is better |
| Conditional Top-3 hit rate | 62.98% | **66.37%** | +3.39 points |

The conditional Top-3 score is averaged over exactly uniform choices among tied candidates at the Top-3 boundary. It is distinct from an illustrative deterministic replay and from event recall.

The same enriched model also found 121 of 840 observable pit-stop events with a 30%-precision threshold, but the 50%-precision threshold proved infeasible on 2025 data. Under a hard 15-alert-per-race replay, `v2` detected 37 of 840 events and achieved 15.55% precision on observable alerts. Binary automatic alerting is therefore not presented as deployment-ready.

See [docs/model.md](docs/model.md) for the full methodology and metric definitions.

## Repository structure

```text
PaceLab/
├── notebooks/
│   ├── 01_data_engineer.ipynb
│   ├── 02_data_analyst.ipynb
│   └── 03_data_scientist.ipynb
├── docs/
│   ├── coverage.md
│   └── model.md
├── report/
│   ├── report_en.pdf
│   ├── rapport_fr.pdf
│   ├── presentation.pdf
│   └── presentation_demarche.pdf
├── pyproject.toml
├── uv.lock
├── README.md
└── ROADMAP.md
```

Collected data, generated Parquet datasets, and model files remain local and ignored by Git.

## Setup

### Prerequisites

- macOS or Linux
- Python 3.11
- Java 17
- [`uv`](https://docs.astral.sh/uv/getting-started/)

### Environment

Run all commands from the repository root:

```bash
uv sync --locked --inexact
export JAVA_HOME=/opt/homebrew/opt/openjdk@17
export PYSPARK_PYTHON="$PWD/.venv/bin/python"
```

Register the project kernel:

```bash
uv run --locked python -m ipykernel install \
  --sys-prefix --name pacelab --display-name "Python (PaceLab)"
uv run --locked jupyter lab
```

The ingestion script uses `fcntl`, so it is not natively validated on Windows.

## Reproduce the project

### Run causal and unit checks

No collected data is overwritten:

```bash
PACELAB_RUN_SELF_TESTS=1 PACELAB_RUN_PIT_TESTS=1 \
  uv run --locked jupyter nbconvert --execute --inplace --to notebook \
  notebooks/01_data_engineer.ipynb
```

### Run the surveillance evaluation

This recalibrates no past-season classifier and uses the 2025-trained Platt mapping plus 2025-selected thresholds:

```bash
PACELAB_ANALYSE_PIT_SCORE=1 \
  uv run --locked jupyter nbconvert --execute --inplace --to notebook \
  --ExecutePreprocessor.timeout=1200 \
  notebooks/03_data_scientist.ipynb

PACELAB_ANALYSE_PIT_SCORE=1 \
  uv run --locked jupyter nbconvert --execute --inplace --to notebook \
  notebooks/02_data_analyst.ipynb
```

Optional notebook flags can retrain the classifier or rerun threshold diagnostics:

```text
PACELAB_TRAIN_PIT_RISK=1
PACELAB_DIAGNOSE_PIT_RISK=1
```

## Scope and limitations

- OpenF1 does not provide tyre wear or internal tyre temperature.
- `stints` lacks publication timestamps, and real endpoint publication latency is not independently verified.
- No physical tyre-degradation model or complete pit-out traffic simulation is included.
- 2026 was reviewed during project development and is not a pristine holdout.
- The 50% precision objective was not feasible under the 2025 threshold search.
- Public race-control labels are diagnostics, not a guarantee of every safety-car or red-flag event.
- A frozen model trained on public 2023–2024 data is not evidence of live or future-season performance.
- A pickle file must be loaded only from a trusted local source.

## Roadmap

The remaining work is tracked in [ROADMAP](ROADMAP.md). It includes:

- A sourced nominal-lap table for normalized strategy baselines.
- Independent publication-time validation.
- A reserved set of unseen races.
- A Streamlit interface only if it adds clear value after the academic presentation.

## License

This repository currently does not include a license file. Add a license before using or distributing the project outside personal evaluation.
