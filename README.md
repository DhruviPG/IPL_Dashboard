# IPL Analytics & Prediction System

A Django + SQLite analytics workspace for IPL match data. It includes authenticated dashboard metrics, searchable match exploration, transactional CSV import, prediction history, and Django admin.

## Run locally

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Sign in at `/login/`. Staff users can import CSV files at `/import/`; the minimum match schema is `match_id,season,team1,team2,winner`. Delivery imports require `match_id,innings,over,ball,batter,bowler,batting_team,batsman_runs,extra_runs,total_runs,is_wicket`.

To populate the database with real IPL match and ball-by-ball records, run:

```powershell
python manage.py import_cricsheet
```

The command downloads Cricsheet's IPL JSON archive (2008–2026), imports matches and deliveries idempotently, and records its source attribution in the import history. It preserves unrelated existing records. Cricsheet data is licensed under the [Open Data Commons Attribution License (ODC-By 1.0)](https://opendatacommons.org/licenses/by/1-0/); source: [Cricsheet IPL downloads](https://cricsheet.org/downloads/). To import a previously downloaded archive, pass `--archive PATH`.

After importing at least 10 completed matches with both teams represented as winners, train the outcome model:

```powershell
python manage.py train_outcome_model
```

The command uses a chronological 80/20 split, reports evaluation metrics, and saves artifacts under `artifacts/`. It refuses to train when the dataset is too small or a split lacks both outcome classes.

## Demo data

If you do not have a dataset yet, load deterministic local demonstration data:

```powershell
python manage.py seed_demo_data
python manage.py train_outcome_model
```

The demo records are synthetic and are intended only to exercise the UI, imports, aggregations, and model workflow. They must not be presented as official IPL historical results.

The recommendations page uses an intentionally transparent score (`runs + wickets * 20`) and labels the result as historical-form guidance rather than an official lineup or fantasy-platform prediction.

## Quality checks

```powershell
python manage.py test
python manage.py check
```
