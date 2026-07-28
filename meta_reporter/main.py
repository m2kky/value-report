from __future__ import annotations

import base64
import secrets
from os import getenv
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .db import BASE_DIR, init_db
from .services import (
    add_client_token,
    create_client,
    create_sync_job,
    discover_and_save_assets,
    get_client_bundle,
    get_job,
    get_job_live_state,
    get_job_results,
    list_clients,
    run_sync_job,
    store_webhook_event,
    update_selected_assets,
    validate_client_token,
)
from .reports import build_job_report_pptx
from .ai_chat import ask_openrouter, create_chat, curated_models, get_chat, list_chats, source_catalog


app = FastAPI(title="Meta Reporter MVP")
templates = Jinja2Templates(directory=str(BASE_DIR / "meta_reporter" / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "meta_reporter" / "static")), name="static")
WEBHOOK_VERIFY_TOKEN = getenv("META_WEBHOOK_VERIFY_TOKEN", "meta-reporter")
AUTH_USERNAME = getenv("META_REPORTER_AUTH_USERNAME", "")
AUTH_PASSWORD = getenv("META_REPORTER_AUTH_PASSWORD", "")


@app.middleware("http")
async def optional_basic_auth(request: Request, call_next):
    public_paths = {"/healthz", "/webhooks/meta"}
    if AUTH_USERNAME and AUTH_PASSWORD and request.url.path not in public_paths:
        header = request.headers.get("authorization", "")
        valid = False
        if header.lower().startswith("basic "):
            try:
                decoded = base64.b64decode(header.split(" ", 1)[1]).decode("utf-8")
                username, password = decoded.split(":", 1)
                valid = secrets.compare_digest(username, AUTH_USERNAME) and secrets.compare_digest(password, AUTH_PASSWORD)
            except (ValueError, UnicodeDecodeError):
                valid = False
        if not valid:
            return Response(
                "Authentication required",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="Meta Reporter"'},
            )
    return await call_next(request)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "clients": list_clients()})


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/documentation")
def documentation(request: Request):
    return templates.TemplateResponse("documentation.html", {"request": request, "title": "Documentation"})


@app.get("/clients/new")
def new_client(request: Request):
    return templates.TemplateResponse("client_new.html", {"request": request})


@app.post("/clients/new")
async def create_client_route(request: Request):
    form = await request.form()
    client_id = create_client(
        name=str(form.get("name", "")),
        token=str(form.get("token", "")),
        token_type=str(form.get("token_type", "user")),
        notes=str(form.get("notes", "")),
    )
    return RedirectResponse(f"/clients/{client_id}", status_code=303)


@app.get("/clients/{client_id}")
def client_detail(request: Request, client_id: int, notice: str | None = None):
    bundle = get_client_bundle(client_id)
    if not bundle:
        raise HTTPException(404, "Client not found")
    return templates.TemplateResponse("client_detail.html", {"request": request, **bundle, "notice": notice})


@app.post("/clients/{client_id}/validate")
def validate_token_route(client_id: int):
    validate_client_token(client_id)
    return RedirectResponse(f"/clients/{client_id}?notice=Token validated", status_code=303)


@app.post("/clients/{client_id}/tokens")
async def add_token_route(request: Request, client_id: int):
    form = await request.form()
    add_client_token(
        client_id=client_id,
        token=str(form.get("token", "")),
        token_type=str(form.get("token_type", "user")),
        label=str(form.get("label", "")),
    )
    return RedirectResponse(f"/clients/{client_id}?notice=Token added", status_code=303)


@app.post("/clients/{client_id}/discover")
def discover_assets_route(client_id: int):
    discover_and_save_assets(client_id)
    return RedirectResponse(f"/clients/{client_id}?notice=Assets discovered", status_code=303)


@app.post("/clients/{client_id}/assets")
async def save_assets_route(request: Request, client_id: int):
    form = await request.form()
    selected = [int(value) for value in form.getlist("asset_id")]
    update_selected_assets(client_id, selected)
    return RedirectResponse(f"/clients/{client_id}?notice=Asset selection saved", status_code=303)


@app.get("/clients/{client_id}/jobs/new")
def new_job(request: Request, client_id: int):
    bundle = get_client_bundle(client_id)
    if not bundle:
        raise HTTPException(404, "Client not found")
    return templates.TemplateResponse("job_new.html", {"request": request, **bundle})


@app.post("/clients/{client_id}/jobs/new")
async def create_job_route(request: Request, background_tasks: BackgroundTasks, client_id: int):
    form = await request.form()
    date_from = str(form.get("date_from", ""))
    date_to = str(form.get("date_to", ""))
    data_types = [str(value) for value in form.getlist("data_types")]
    if not date_from or not date_to or not data_types:
        return RedirectResponse(f"/clients/{client_id}/jobs/new", status_code=303)
    job_id = create_sync_job(client_id, date_from, date_to, data_types)
    background_tasks.add_task(run_sync_job, job_id)
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


@app.get("/jobs/{job_id}")
def job_detail(request: Request, job_id: int):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return templates.TemplateResponse("job_detail.html", {"request": request, "job": job})


@app.get("/jobs/{job_id}/live")
def job_live(job_id: int, after_log_id: int = 0):
    state = get_job_live_state(job_id, after_log_id)
    if not state:
        raise HTTPException(404, "Job not found")
    return state


@app.post("/jobs/{job_id}/retry")
def retry_job_route(background_tasks: BackgroundTasks, job_id: int):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    new_job_id = create_sync_job(int(job["client_id"]), job["date_from"], job["date_to"], job["data_types"])
    background_tasks.add_task(run_sync_job, new_job_id)
    return RedirectResponse(f"/jobs/{new_job_id}", status_code=303)


@app.get("/jobs/{job_id}/results")
def results(request: Request, job_id: int):
    data = get_job_results(job_id)
    if not data:
        raise HTTPException(404, "Job not found")
    return templates.TemplateResponse("results.html", {"request": request, **data})


@app.get("/jobs/{job_id}/ai")
def ai_state(job_id: int):
    try:
        return {
            "models": curated_models(),
            "sources": source_catalog(job_id),
            "chats": list_chats(job_id),
        }
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/jobs/{job_id}/ai/chats")
def new_ai_chat(job_id: int):
    try:
        return create_chat(job_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/jobs/{job_id}/ai/chats/{chat_id}")
def ai_chat_detail(job_id: int, chat_id: int):
    try:
        chat = get_chat(job_id, chat_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if not chat:
        raise HTTPException(404, "Chat not found")
    return chat


@app.post("/jobs/{job_id}/ai/chats/{chat_id}/messages")
async def send_ai_message(request: Request, job_id: int, chat_id: int):
    payload = await request.json()
    try:
        return await ask_openrouter(
            job_id=job_id,
            chat_id=chat_id,
            prompt=str(payload.get("message", "")),
            model=str(payload.get("model", "")),
            sources=[str(item) for item in payload.get("sources", [])],
            include_raw=bool(payload.get("include_raw", False)),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        status = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status, str(exc)) from exc


@app.get("/jobs/{job_id}/results.csv")
def results_csv(job_id: int):
    data = get_job_results(job_id)
    if not data:
        raise HTTPException(404, "Job not found")
    csv_path: Path = data["csv_path"]
    if not csv_path.exists():
        raise HTTPException(404, "CSV export not ready")
    return FileResponse(csv_path, media_type="text/csv", filename=csv_path.name)


@app.get("/jobs/{job_id}/report.pptx")
def report_pptx(job_id: int, lang: str = "en"):
    data = get_job_results(job_id)
    if not data:
        raise HTTPException(404, "Job not found")
    language = "ar" if lang == "ar" else "en"
    pptx_path = build_job_report_pptx(data, language)
    return FileResponse(
        pptx_path,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=pptx_path.name,
    )


@app.get("/webhooks/meta")
def verify_meta_webhook(request: Request):
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    if mode == "subscribe" and token == WEBHOOK_VERIFY_TOKEN and challenge:
        return PlainTextResponse(challenge)
    raise HTTPException(403, "Webhook verification failed")


@app.post("/webhooks/meta")
async def receive_meta_webhook(request: Request):
    payload = await request.json()
    event_id = store_webhook_event(payload)
    return {"ok": True, "event_id": event_id}
