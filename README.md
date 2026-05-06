# Meta Reporter MVP

A local Python/FastAPI app for onboarding clients, discovering Meta assets, running date-range reporting jobs, storing raw API responses, and displaying results in a Meta-like breakdown.

## What this MVP does

- Create clients and store their Meta access token.
- Validate a token with `/me` and discover:
  - Facebook Pages
  - linked Instagram Business accounts
  - Ad Accounts
  - Businesses, WhatsApp Business Accounts, and phone numbers where available
- Save selected assets per client.
- Run a reporting job for a date range.
- Store raw Meta API responses under `storage/clients/<client_id>/raw/<job_id>/`.
- Show results grouped by Ads, Facebook, Instagram, WhatsApp, and raw calls.
- Show Meta-style result visuals: KPI cards, daily trend charts, campaign ranking, content tiles, organic metric bars, and raw drilldowns.
- Generate client-ready PPTX reports in English or Arabic with ValueIMS branding, KPI pages, native charts, comparisons, examples, and data coverage slides.
- Pull account-level and campaign-level Ads insights directly so parity checks do not rely on summing non-additive metrics such as reach.
- Build an Instagram Results view from the same sources Meta Business Suite uses for the visible cards: Instagram account total-value insights plus Instagram-platform Ads link clicks.
- Retry insights metrics one-by-one when Meta rejects a changed/deprecated metric, so a single invalid metric does not fail the whole report.
- Use discovered Page Access Tokens for Facebook Page endpoints and linked Instagram assets when Meta requires them.
- Show live job status and logs on the job page through `/jobs/<job_id>/live`.

## Run locally

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn meta_reporter.main:app --reload --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000.

Optional:

```bash
set META_GRAPH_VERSION=v24.0
```

## Documentation

The app includes an in-app documentation page at:

```text
http://127.0.0.1:8000/documentation
```

It is a user-facing Arabic guide for token setup, client onboarding, asset selection, report jobs, PPTX exports, troubleshooting, and safety notes.

## Deploy online

The app can run on any host that supports Python or Docker. For online use, configure persistent storage for the SQLite database and generated files.

Required production settings:

```text
META_REPORTER_DB_PATH=/data/meta_reporter.db
META_REPORTER_STORAGE_DIR=/data/storage
META_REPORTER_REPORT_DIR=/data/storage/reports
META_REPORTER_AUTH_USERNAME=admin
META_REPORTER_AUTH_PASSWORD=use-a-long-random-password
META_WEBHOOK_VERIFY_TOKEN=use-a-long-random-token
META_GRAPH_VERSION=v24.0
```

Docker build and run:

```bash
docker build -t meta-reporter .
docker run --rm -p 8000:8000 --env-file .env -v meta-reporter-data:/data meta-reporter
```

Health check:

```text
/healthz
```

## Notes before production

- Tokens are stored in plaintext SQLite for the MVP. Move them to a secret manager or encrypted column before using this with real client data at scale.
- `meta_reporter.db` and `storage/` are local/generated data and are intentionally ignored for public GitHub repositories because they can contain access tokens, raw messages, comments, and client report exports.
- Set `META_REPORTER_AUTH_USERNAME` and `META_REPORTER_AUTH_PASSWORD` before exposing the app publicly.
- `/webhooks/meta` remains publicly reachable for Meta webhook delivery and is protected by `META_WEBHOOK_VERIFY_TOKEN`.
- WhatsApp and message history are restricted by Meta APIs. For ongoing Messenger, Instagram DM, and WhatsApp messages, add webhooks and store events from the moment the client is connected.
- Meta UI numbers can differ from API numbers because of attribution settings, timezone, estimated metrics, delayed processing, and product-specific reporting differences.
