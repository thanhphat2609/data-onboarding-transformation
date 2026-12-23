# data-onboarding-transformation

Transformation layer for onboarded data: **dbt models on DuckDB (dbt-duckdb)** that read the raw Parquet landed in ADLS Gen2 by [data-onboarding-ingestion](https://github.com/thanhphat2609/data-onboarding-ingestion) and write deduplicated, tested, analytics-ready Parquet to the transformation container.

## Status

**v0.1.0, prototype.** Models for the CRM and shop customers (staging, intermediate, one mart each), run by Airflow after each ingestion ([demo](#demo-video)).

## How it fits

![Architecture](docs/assets/architecture.svg)

## Demo Video

[![Orchestration + Ingestion + Transformation demo](https://img.youtube.com/vi/mqt1bk2nVeQ/0.jpg)](https://youtu.be/mqt1bk2nVeQ)

End-to-end demo across the three repos: [data-onboarding-orchestration](https://github.com/thanhphat2609/data-onboarding-orchestration) (Airflow), [data-onboarding-ingestion](https://github.com/thanhphat2609/data-onboarding-ingestion) (Flink), and [data-onboarding-transformation](https://github.com/thanhphat2609/data-onboarding-transformation) (dbt).

```
data-onboarding-ingestion                      data-onboarding-transformation (this repo)
  Flink job ─▶ abfss://raw@<account>/parquet/<system>/<schema>/<table>/ingest_date=YYYY-MM-DD/part-*
                                   │
                                   ▼ read_parquet (DuckDB azure extension)
                             staging views ─▶ marts ─▶ abfss://transformation@<account>/dbt/<model>.parquet
```

- Each `ingest_date` partition is one full snapshot of the source table (ingestion ADR-0004). Sources read only `part-*` files, so `_SUCCESS`, `_manifest.json` and `_staging/` are never picked up.
- DuckDB is only the compute engine. The output lives in the lake as Parquet; the `.duckdb` file is a disposable working database.

## Layout

```
dbt_project.yml        project config: staging = views, marts = external Parquet
profiles.yml           targets local (lake under .lake/) and azure (ADLS Gen2); secrets from env vars
models/
  staging/<system>/    _<system>__sources.yml, stg_<system>__<table>.sql
  marts/<system>/      models written to the transformation container
macros/                latest_snapshot(): rows of the most recent ingest day
scripts/               sample_lake.py: sample data for a local or CI run
analyses/ seeds/ snapshots/
```

## Getting started

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # Linux/macOS: .venv/bin/pip
python scripts/sample_lake.py                     # sample data under .lake/, no storage account needed
dbt build                                         # DBT_TARGET=local is the default
```

| Variable | Meaning |
|---|---|
| `DBT_TARGET` | `local` (lake under `.lake/`), `azure` (`az login` or service principal) or `azure_key` (account key) |
| `ADLS_STORAGE_ACCOUNT` | ADLS Gen2 account used by ingestion (same name as in data-onboarding-ingestion) |
| `ADLS_ACCOUNT_KEY` | Account key, only for `DBT_TARGET=azure_key` (GitHub secret of the same name). With it use `azure://` paths, e.g. `LAKE_RAW_ROOT=azure://raw/parquet`: the key does not work with `abfss://` |
| `LAKE_RAW_ROOT` | e.g. `abfss://raw@<account>.dfs.core.windows.net/parquet` |
| `LAKE_CURATED_ROOT` | e.g. `abfss://transformation@<account>.dfs.core.windows.net/dbt` |
| `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` | Service principal for CI; empty = use `az login` |

To read the real lake, copy `.env.example` to `.env`, fill it in, load it and run `dbt debug`, then `dbt build`. The sample needs a `data_type` on every source column (`_<system>__sources.yml`); a table that already has local data is kept.

On Windows, if `pip install` fails with a missing file under `metricflow_semantic_interfaces`, the path is too long: create the venv in a short path or enable long paths.

## Prod

This repository has no application of its own on VM 1: data-onboarding-orchestration's Airflow mounts the project
read-only and runs `dbt build` straight from it (ADR-0004 there), so "deploying" this repo is only ever getting the
checkout on the VM current. The Deploy workflow does exactly that: on a green CI run on `main`, it SSHes to VM 1 and
fast-forwards the checkout — no build, no container restart, no click needed.

**Once, on VM 1:** the repository is already cloned at `/opt/data-onboarding-transformation` (next to
data-onboarding-orchestration and data-onboarding-ingestion, `TRANSFORMATION_REPO_DIR` there).

**Enable it:** set the repository variable `PROD_DEPLOY_ENABLED` to `true` (`false` while the VM is stopped, same
convention as data-onboarding-orchestration). Everything else is a secret or variable of this repository, same names
and values as there and as data-onboarding-ingestion (the SSH values repeat across all three): `PROD_SSH_PRIVATE_KEY`,
`PROD_SSH_KNOWN_HOSTS`, `PROD_SSH_USER`, `PROD_VM1_HOST` (secrets); `PROD_SSH_PORT` (default `22`),
`PROD_TRANSFORMATION_DIR` (default `/opt/data-onboarding-transformation`) (variables).

A merge whose fast-forward fails (the VM's checkout has a commit `main` doesn't) stops the workflow instead of
discarding it silently; nothing should ever commit there by hand.

## Roadmap

| Phase | Content | Depends on |
|---|---|---|
| 0 – Setup | dbt project, profiles, first models (**v0.1.0**) | |
| 1 – Azure dev run | `dbt build --target azure` against the dev storage account; transformation container and permissions | Dev ADLS access (ingestion Phase 0) |
| 2 – Models per onboarded table | Staging + marts for each ingestion job; tests and docs | Ingestion jobs landing data |
| 3 – Airflow DAG (**done**) | One DAG per file in `pipelines/transformations/` of data-onboarding-orchestration, run when its ingestion has published (ADR-0004 there) | |
| 4 – CI (**done**) | `dbt build` on a sample lake in pull requests | |

## Conventions

Same as [data-onboarding-ingestion/CONTRIBUTING.md](https://github.com/thanhphat2609/data-onboarding-ingestion/blob/main/CONTRIBUTING.md): English only, Conventional Commits, Semantic Versioning with annotated tags on `main`, no secrets in files.
