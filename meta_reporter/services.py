from __future__ import annotations

import csv
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .db import BASE_DIR, db, json_dumps, json_loads, utc_now
from .meta_client import MetaAPIError, MetaClient, MetaResponse


STORAGE_DIR = Path(os.getenv("META_REPORTER_STORAGE_DIR", str(BASE_DIR / "storage"))).expanduser()

ADS_FIELDS = [
    "account_id",
    "account_name",
    "campaign_id",
    "campaign_name",
    "adset_id",
    "adset_name",
    "ad_id",
    "ad_name",
    "impressions",
    "reach",
    "spend",
    "clicks",
    "inline_link_clicks",
    "ctr",
    "cpc",
    "cpm",
    "actions",
    "action_values",
    "date_start",
    "date_stop",
]

ADS_ACCOUNT_FIELDS = [
    "account_id",
    "account_name",
    "impressions",
    "reach",
    "spend",
    "clicks",
    "inline_link_clicks",
    "ctr",
    "cpc",
    "cpm",
    "actions",
    "action_values",
    "date_start",
    "date_stop",
]

ADS_CAMPAIGN_FIELDS = [
    "account_id",
    "account_name",
    "campaign_id",
    "campaign_name",
    "impressions",
    "reach",
    "spend",
    "clicks",
    "inline_link_clicks",
    "ctr",
    "cpc",
    "cpm",
    "actions",
    "action_values",
    "date_start",
    "date_stop",
]

FB_PAGE_METRICS = [
    "page_media_view",
    "page_follows",
    "page_post_engagements",
]

FB_POST_METRICS = [
    "page_media_view",
    "post_clicks",
    "post_engaged_users",
    "post_reactions_by_type_total",
]

IG_USER_METRICS = [
    "reach",
    "follower_count",
]

IG_RESULTS_TOTAL_VALUE_METRICS = [
    "views",
    "reach",
    "total_interactions",
    "profile_views",
    "profile_links_taps",
    "website_clicks",
    "accounts_engaged",
]

IG_RESULTS_TIME_SERIES_METRICS = [
    "follower_count",
]

IG_MEDIA_METRICS = [
    "views",
    "reach",
    "saved",
    "comments",
    "likes",
    "shares",
    "total_interactions",
    "plays",
    "follows",
    "profile_visits",
    "profile_activity",
]


def create_client(name: str, token: str, token_type: str = "user", notes: str = "") -> int:
    now = utc_now()
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO clients(name, notes, created_at) VALUES(?,?,?)",
            (name.strip(), notes.strip(), now),
        )
        client_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO client_tokens(client_id, label, token, token_type, is_primary, scopes_json, validation_json, created_at)
            VALUES(?,?,?,?,?,?,?,?)
            """,
            (client_id, f"{token_type} token", token.strip(), token_type, 1, "[]", "{}", now),
        )
    return client_id


def add_client_token(client_id: int, token: str, token_type: str, label: str = "") -> int:
    now = utc_now()
    with db() as conn:
        existing = conn.execute("SELECT COUNT(*) AS c FROM client_tokens WHERE client_id = ?", (client_id,)).fetchone()
        is_primary = 1 if not existing or int(existing["c"]) == 0 else 0
        cur = conn.execute(
            """
            INSERT INTO client_tokens(client_id, label, token, token_type, is_primary, scopes_json, validation_json, created_at)
            VALUES(?,?,?,?,?,?,?,?)
            """,
            (client_id, label.strip() or f"{token_type} token", token.strip(), token_type, is_primary, "[]", "{}", now),
        )
        return int(cur.lastrowid)


def list_clients() -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            """
            SELECT c.*, t.token_owner_name, t.last_validated_at,
                   COUNT(DISTINCT a.id) AS asset_count,
                   COUNT(DISTINCT j.id) AS job_count
            FROM clients c
            LEFT JOIN client_tokens t ON t.client_id = c.id AND t.is_primary = 1
            LEFT JOIN assets a ON a.client_id = c.id
            LEFT JOIN sync_jobs j ON j.client_id = c.id
            GROUP BY c.id
            ORDER BY c.created_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_client_bundle(client_id: int) -> dict[str, Any] | None:
    with db() as conn:
        client = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
        if not client:
            return None
        tokens = conn.execute("SELECT * FROM client_tokens WHERE client_id = ? ORDER BY is_primary DESC, created_at ASC, id ASC", (client_id,)).fetchall()
        assets = conn.execute(
            "SELECT * FROM assets WHERE client_id = ? ORDER BY platform, asset_type, name",
            (client_id,),
        ).fetchall()
        jobs = conn.execute(
            "SELECT * FROM sync_jobs WHERE client_id = ? ORDER BY created_at DESC LIMIT 20",
            (client_id,),
        ).fetchall()

    parsed_assets = []
    for asset in assets:
        item = dict(asset)
        item["metadata"] = json_loads(item.pop("metadata_json"), {})
        parsed_assets.append(item)

    parsed_tokens = []
    for token in tokens:
        item = dict(token)
        item["scopes"] = json_loads(item.pop("scopes_json"), [])
        item["validation"] = json_loads(item.pop("validation_json"), {})
        item["token_preview"] = mask_token(item.get("token", ""))
        item.pop("token", None)
        parsed_tokens.append(item)
    parsed_token = parsed_tokens[0] if parsed_tokens else {}

    parsed_jobs = []
    for job in jobs:
        item = dict(job)
        item["data_types"] = json_loads(item.pop("data_types_json"), [])
        item["summary"] = json_loads(item.pop("summary_json"), {})
        parsed_jobs.append(item)

    return {"client": dict(client), "token": parsed_token, "tokens": parsed_tokens, "assets": parsed_assets, "jobs": parsed_jobs}


def get_token(client_id: int) -> str:
    with db() as conn:
        row = conn.execute(
            "SELECT token FROM client_tokens WHERE client_id = ? ORDER BY is_primary DESC, created_at ASC, id ASC LIMIT 1",
            (client_id,),
        ).fetchone()
    if not row:
        raise ValueError("Client token not found")
    return str(row["token"])


def get_token_for_types(client_id: int, preferred_types: list[str]) -> str:
    tokens = get_tokens(client_id)
    for token_type in preferred_types:
        for row in tokens:
            if row.get("token_type") == token_type:
                return str(row["token"])
    if tokens:
        return str(tokens[0]["token"])
    raise ValueError("Client token not found")


def get_tokens(client_id: int) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM client_tokens WHERE client_id = ? ORDER BY is_primary DESC, created_at ASC, id ASC",
            (client_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def mask_token(token: str) -> str:
    if len(token) <= 12:
        return "*" * len(token)
    return f"{token[:6]}...{token[-6:]}"


def validate_client_token(client_id: int, token_id: int | None = None) -> dict[str, Any]:
    token_rows = get_tokens(client_id)
    if token_id is not None:
        token_rows = [row for row in token_rows if int(row["id"]) == token_id]
    results: dict[str, Any] = {"tokens": []}

    for token_row in token_rows:
        with MetaClient(token_row["token"]) as client:
            validation = client.validate_token()

        owner = validation.get("owner") or {}
        scopes = [
            item.get("permission")
            for item in validation.get("permissions", [])
            if item.get("status") in (None, "granted") and item.get("permission")
        ]
        with db() as conn:
            conn.execute(
                """
                UPDATE client_tokens
                SET token_owner_id = ?, token_owner_name = ?, scopes_json = ?,
                    last_validated_at = ?, validation_json = ?
                WHERE id = ? AND client_id = ?
                """,
                (
                    owner.get("id"),
                    owner.get("name"),
                    json_dumps(scopes),
                    utc_now(),
                    json_dumps(validation),
                    token_row["id"],
                    client_id,
                ),
            )
        results["tokens"].append({"id": token_row["id"], "validation": validation})

    return results


def discover_and_save_assets(client_id: int) -> dict[str, Any]:
    discoveries = []
    merged: dict[str, list[Any]] = {
        "facebook_pages": [],
        "instagram_accounts": [],
        "ad_accounts": [],
        "businesses": [],
        "whatsapp_business_accounts": [],
        "whatsapp_phone_numbers": [],
        "errors": [],
    }
    for token_row in get_tokens(client_id):
        with MetaClient(token_row["token"]) as client:
            discovery = client.discover_assets()
        discoveries.append({"token_id": token_row["id"], "token_type": token_row["token_type"], "discovery": discovery})
        for key in merged:
            if key == "errors":
                for error in discovery.get("errors", []):
                    merged["errors"].append({**error, "token_id": token_row["id"], "token_type": token_row["token_type"]})
            else:
                merged[key].extend(discovery.get(key, []))

    now = utc_now()
    groups = [
        "facebook_pages",
        "instagram_accounts",
        "ad_accounts",
        "businesses",
        "whatsapp_business_accounts",
        "whatsapp_phone_numbers",
    ]
    with db() as conn:
        for group in groups:
            for asset in merged.get(group, []):
                if not asset.get("meta_id"):
                    continue
                conn.execute(
                    """
                    INSERT INTO assets(client_id, platform, asset_type, meta_id, name, selected, metadata_json, discovered_at)
                    VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(client_id, platform, asset_type, meta_id) DO UPDATE SET
                        name = excluded.name,
                        metadata_json = excluded.metadata_json,
                        discovered_at = excluded.discovered_at
                    """,
                    (
                        client_id,
                        asset["platform"],
                        asset["asset_type"],
                        asset["meta_id"],
                        asset.get("name") or asset["meta_id"],
                        0,
                        json_dumps(asset.get("metadata", {})),
                        now,
                    ),
                )
    merged["discoveries"] = discoveries
    return merged


def update_selected_assets(client_id: int, selected_asset_ids: list[int]) -> None:
    selected = set(selected_asset_ids)
    with db() as conn:
        rows = conn.execute("SELECT id FROM assets WHERE client_id = ?", (client_id,)).fetchall()
        for row in rows:
            conn.execute(
                "UPDATE assets SET selected = ? WHERE id = ? AND client_id = ?",
                (1 if int(row["id"]) in selected else 0, int(row["id"]), client_id),
            )


def create_sync_job(client_id: int, date_from: str, date_to: str, data_types: list[str]) -> int:
    now = utc_now()
    with db() as conn:
        cur = conn.execute(
            """
            INSERT INTO sync_jobs(client_id, date_from, date_to, data_types_json, status, progress, created_at)
            VALUES(?,?,?,?,?,?,?)
            """,
            (client_id, date_from, date_to, json_dumps(data_types), "queued", "Waiting to start", now),
        )
        job_id = int(cur.lastrowid)
    add_job_log(job_id, "info", "Job queued", {"date_from": date_from, "date_to": date_to, "data_types": data_types})
    return job_id


def get_job(job_id: int) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute(
            """
            SELECT j.*, c.name AS client_name
            FROM sync_jobs j
            JOIN clients c ON c.id = j.client_id
            WHERE j.id = ?
            """,
            (job_id,),
        ).fetchone()
    if not row:
        return None
    job = dict(row)
    job["data_types"] = json_loads(job.pop("data_types_json"), [])
    job["summary"] = json_loads(job.pop("summary_json"), {})
    return job


def add_job_log(job_id: int, level: str, message: str, context: dict[str, Any] | None = None) -> None:
    with db() as conn:
        conn.execute(
            """
            INSERT INTO job_logs(job_id, level, message, context_json, created_at)
            VALUES(?,?,?,?,?)
            """,
            (job_id, level, message, json_dumps(_sanitize_log_context(context or {})), utc_now()),
        )


def get_job_logs(job_id: int, after_id: int = 0) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            """
            SELECT id, level, message, context_json, created_at
            FROM job_logs
            WHERE job_id = ? AND id > ?
            ORDER BY id ASC
            LIMIT 1000
            """,
            (job_id, after_id),
        ).fetchall()

    logs = []
    for row in rows:
        item = dict(row)
        item["context"] = json_loads(item.pop("context_json"), {})
        logs.append(item)
    return logs


def get_job_live_state(job_id: int, after_log_id: int = 0) -> dict[str, Any] | None:
    job = get_job(job_id)
    if not job:
        return None
    logs = get_job_logs(job_id, after_log_id)
    return {
        "job": job,
        "logs": logs,
        "last_log_id": logs[-1]["id"] if logs else after_log_id,
        "has_results": job["status"] == "completed",
    }


def run_sync_job(job_id: int) -> None:
    job = get_job(job_id)
    if not job:
        return

    client_id = int(job["client_id"])
    data_types = set(job["data_types"])
    summary = Counter()

    _update_job(job_id, status="running", progress="Starting Meta sync", started_at=utc_now())

    try:
        page_token = get_token_for_types(client_id, ["page", "user", "system_user"])
        business_token = get_token_for_types(client_id, ["user", "system_user", "page"])
        assets = _selected_assets(client_id)
        add_job_log(
            job_id,
            "info",
            "Loaded selected assets",
            {"selected_assets": len(assets), "data_types": sorted(data_types)},
        )
        add_job_log(
            job_id,
            "info",
            "Resolved token roles",
            {
                "page_token_preference": "page,user,system_user",
                "business_token_preference": "user,system_user,page",
            },
        )
        if "ads" in data_types:
            _update_job(job_id, progress="Pulling Ads Manager insights")
            with MetaClient(business_token) as meta:
                summary.update(_pull_ads(meta, job, assets))
        if "facebook" in data_types:
            _update_job(job_id, progress="Pulling Facebook page insights and content")
            summary.update(_pull_facebook(page_token, job, assets))
        if "instagram" in data_types:
            _update_job(job_id, progress="Pulling Instagram account and media insights")
            summary.update(_pull_instagram(page_token, job, assets))
        if "whatsapp" in data_types:
            _update_job(job_id, progress="Pulling WhatsApp business analytics")
            with MetaClient(business_token) as meta:
                summary.update(_pull_whatsapp(meta, job, assets))
        if "inbox" in data_types:
            _update_job(job_id, progress="Pulling Messenger and Instagram inbox conversations")
            summary.update(_pull_inbox(page_token, job, assets))
        if "webhooks" in data_types or "whatsapp" in data_types:
            _update_job(job_id, progress="Loading stored webhook events for date range")
            summary.update(_pull_stored_webhook_events(job))

        _update_job(job_id, progress="Writing CSV export")
        _write_results_csv(job_id)
        _update_job(
            job_id,
            status="completed",
            progress="Completed",
            completed_at=utc_now(),
            summary_json=json_dumps(dict(summary)),
        )
    except Exception as exc:  # The job page should show API errors instead of hiding them in logs.
        _update_job(job_id, status="failed", progress="Failed", error=str(exc), completed_at=utc_now())


def _update_job(job_id: int, **fields: Any) -> None:
    if not fields:
        return
    keys = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values())
    values.append(job_id)
    with db() as conn:
        conn.execute(f"UPDATE sync_jobs SET {keys} WHERE id = ?", values)

    if "error" in fields and fields.get("error"):
        add_job_log(job_id, "error", str(fields["error"]))
    elif "progress" in fields:
        add_job_log(job_id, "info", str(fields["progress"]))
    elif "status" in fields:
        add_job_log(job_id, "info", f"Status changed to {fields['status']}")


def _sanitize_log_context(value: Any) -> Any:
    if isinstance(value, dict):
        clean = {}
        for key, item in value.items():
            key_text = str(key)
            if "token" in key_text.lower() or "secret" in key_text.lower():
                clean[key_text] = "***"
            else:
                clean[key_text] = _sanitize_log_context(item)
        return clean
    if isinstance(value, list):
        return [_sanitize_log_context(item) for item in value]
    return value


def _selected_assets(client_id: int) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM assets WHERE client_id = ? AND selected = 1 ORDER BY platform, asset_type, name",
            (client_id,),
        ).fetchall()
    assets = []
    for row in rows:
        item = dict(row)
        item["metadata"] = json_loads(item.pop("metadata_json"), {})
        assets.append(item)
    return assets


def _asset_access_token(asset: dict[str, Any], assets: list[dict[str, Any]], default_token: str) -> str:
    metadata = asset.get("metadata") or {}
    token = metadata.get("access_token")
    if token:
        return str(token)

    facebook_page_id = metadata.get("facebook_page_id")
    if facebook_page_id:
        for candidate in assets:
            if (
                candidate.get("platform") == "facebook"
                and candidate.get("asset_type") == "page"
                and candidate.get("meta_id") == facebook_page_id
            ):
                page_token = (candidate.get("metadata") or {}).get("access_token")
                if page_token:
                    return str(page_token)

    return default_token


def _pull_ads(meta: MetaClient, job: dict[str, Any], assets: list[dict[str, Any]]) -> Counter:
    summary = Counter()
    ad_accounts = [asset for asset in assets if asset["asset_type"] == "ad_account"]
    add_job_log(int(job["id"]), "info", "Ads sync started", {"ad_accounts": len(ad_accounts)})
    for account in ad_accounts:
        add_job_log(int(job["id"]), "info", "Pulling ad account totals", {"name": account.get("name"), "meta_id": account.get("meta_id")})
        summary.update(
            _pull_ads_level(
                meta,
                job,
                account,
                level="account",
                fields=ADS_ACCOUNT_FIELDS,
                group_type="account_insight",
                summary_key="ads_account_rows",
            )
        )
        summary.update(
            _pull_ads_level(
                meta,
                job,
                account,
                level="account",
                fields=ADS_ACCOUNT_FIELDS,
                group_type="account_daily_insight",
                summary_key="ads_account_daily_rows",
                time_increment=1,
            )
        )
        summary.update(
            _pull_ads_level(
                meta,
                job,
                account,
                level="account",
                fields=ADS_ACCOUNT_FIELDS,
                group_type="platform_insight",
                summary_key="ads_platform_rows",
                breakdowns="publisher_platform",
            )
        )
        summary.update(
            _pull_ads_level(
                meta,
                job,
                account,
                level="campaign",
                fields=ADS_CAMPAIGN_FIELDS,
                group_type="campaign_insight",
                summary_key="ads_campaign_rows",
            )
        )
        summary.update(
            _pull_ads_level(
                meta,
                job,
                account,
                level="ad",
                fields=ADS_FIELDS,
                group_type="ad_insight",
                summary_key="ads_rows",
                time_increment=1,
            )
        )
        add_job_log(int(job["id"]), "info", "Ad account insights saved", {"name": account.get("name"), **dict(summary)})
    add_job_log(int(job["id"]), "info", "Ads sync finished", dict(summary))
    return summary


def _pull_ads_level(
    meta: MetaClient,
    job: dict[str, Any],
    account: dict[str, Any],
    level: str,
    fields: list[str],
    group_type: str,
    summary_key: str,
    time_increment: int | None = None,
    breakdowns: str | None = None,
) -> Counter:
    summary = Counter()
    params: dict[str, Any] = {
        "fields": ",".join(fields),
        "level": level,
        "time_range": json.dumps({"since": job["date_from"], "until": job["date_to"]}),
        "limit": 500,
    }
    if time_increment:
        params["time_increment"] = time_increment
    if breakdowns:
        params["breakdowns"] = breakdowns

    responses = _safe_paginate(meta, f"{account['meta_id']}/insights", params, source=f"ads_{group_type}", raise_errors=False)
    for response in responses:
        _store_raw(job, f"ads_{group_type}", account["meta_id"], response)
        if _store_api_error_result(job, "ads", "ads_error", account["meta_id"], account.get("name"), response.payload):
            summary["ads_errors"] += 1
            add_job_log(int(job["id"]), "warning", "Ads insights request returned an API error", {"name": account.get("name"), "level": level})
            continue
        rows = response.payload.get("data", [])
        for row in rows:
            meta_id = row.get("ad_id") or row.get("campaign_id") or row.get("account_id") or account.get("meta_id")
            name = row.get("ad_name") or row.get("campaign_name") or row.get("account_name") or account.get("name")
            _store_result(job, "ads", group_type, meta_id, name, row)
        summary[summary_key] += len(rows)
    return summary


def _pull_facebook(default_token: str, job: dict[str, Any], assets: list[dict[str, Any]]) -> Counter:
    summary = Counter()
    pages = [asset for asset in assets if asset["platform"] == "facebook" and asset["asset_type"] == "page"]
    add_job_log(int(job["id"]), "info", "Facebook sync started", {"pages": len(pages)})
    for page in pages:
        page_token = _asset_access_token(page, assets, default_token)
        with MetaClient(page_token) as meta:
            summary.update(_pull_facebook_page(meta, job, page))
    add_job_log(int(job["id"]), "info", "Facebook sync finished", dict(summary))
    return summary


def _pull_facebook_page(meta: MetaClient, job: dict[str, Any], page: dict[str, Any]) -> Counter:
    summary = Counter()
    page_name = page.get("name") or page.get("meta_id")
    page_id = page["meta_id"]
    add_job_log(int(job["id"]), "info", "Pulling Facebook page", {"name": page_name, "meta_id": page_id})

    try:
        insight_params = {
            "metric": ",".join(FB_PAGE_METRICS),
            "period": "day",
            "since": job["date_from"],
            "until": job["date_to"],
        }
        responses = _paginate_insights_with_metric_fallback(
            meta,
            f"{page['meta_id']}/insights",
            insight_params,
            FB_PAGE_METRICS,
            source="facebook_page_insights",
        )
        for response in responses:
            _store_raw(job, "facebook_page_insights", page_id, response)
            if _store_api_error_result(job, "facebook", "metric_error", page_id, page_name, response.payload):
                summary["facebook_metric_errors"] += 1
                continue
            for metric in response.payload.get("data", []):
                _store_result(job, "facebook", "page_metric", metric.get("name"), page_name, metric)
                summary["facebook_page_metrics"] += 1
    except MetaAPIError as exc:
        _store_api_exception(job, "facebook", "page_error", page_id, page_name, exc, {"hint": "Page insights usually require a Page Access Token."})
        add_job_log(int(job["id"]), "warning", "Facebook page insights failed", {"name": page_name, "message": str(exc)})
        summary["facebook_page_errors"] += 1

    post_params = {
        "fields": "id,message,created_time,permalink_url,shares,comments.summary(true).limit(0),reactions.summary(true).limit(0)",
        "since": job["date_from"],
        "until": job["date_to"],
        "limit": 100,
    }
    for response in _safe_paginate(meta, f"{page_id}/posts", post_params, source="facebook_posts", raise_errors=False):
        _store_raw(job, "facebook_posts", page_id, response)
        if _store_api_error_result(job, "facebook", "page_error", page_id, page_name, response.payload):
            summary["facebook_page_errors"] += 1
            add_job_log(int(job["id"]), "warning", "Facebook posts request returned an API error", {"name": page_name})
            continue
        for post in response.payload.get("data", []):
            _store_result(job, "facebook", "post", post.get("id"), page_name, post)
            summary["facebook_posts"] += 1
            summary.update(_pull_facebook_post_insights(meta, job, post.get("id"), page_name))
            summary.update(_pull_facebook_post_comments(meta, job, post.get("id"), page_name))
    add_job_log(int(job["id"]), "info", "Facebook page finished", {"name": page_name, **dict(summary)})
    return summary


def _pull_facebook_post_comments(meta: MetaClient, job: dict[str, Any], post_id: str | None, page_name: str) -> Counter:
    summary = Counter()
    if not post_id:
        return summary
    params = {
        "fields": "id,from,message,created_time,like_count,comment_count,attachment,permalink_url,parent",
        "filter": "stream",
        "limit": 100,
    }
    for response in _safe_paginate(meta, f"{post_id}/comments", params, source="facebook_comments", raise_errors=False):
        _store_raw(job, "facebook_comments", post_id, response)
        if _store_api_error_result(job, "facebook", "comment_error", post_id, page_name, response.payload):
            summary["facebook_comment_errors"] += 1
            continue
        for comment in response.payload.get("data", []):
            if not _row_in_date_range(comment.get("created_time"), job["date_from"], job["date_to"]):
                continue
            _store_result(job, "facebook", "comment", comment.get("id"), page_name, comment)
            summary["facebook_comments"] += 1
            if _num(comment.get("comment_count")):
                summary.update(_pull_facebook_comment_replies(meta, job, comment.get("id"), page_name))
    return summary


def _pull_facebook_comment_replies(meta: MetaClient, job: dict[str, Any], comment_id: str | None, page_name: str) -> Counter:
    summary = Counter()
    if not comment_id:
        return summary
    params = {
        "fields": "id,from,message,created_time,like_count,comment_count,attachment,permalink_url,parent",
        "limit": 100,
    }
    for response in _safe_paginate(meta, f"{comment_id}/comments", params, source="facebook_comment_replies", raise_errors=False):
        _store_raw(job, "facebook_comment_replies", comment_id, response)
        if _store_api_error_result(job, "facebook", "comment_error", comment_id, page_name, response.payload):
            summary["facebook_comment_errors"] += 1
            continue
        for reply in response.payload.get("data", []):
            if not _row_in_date_range(reply.get("created_time"), job["date_from"], job["date_to"]):
                continue
            _store_result(job, "facebook", "comment_reply", reply.get("id"), page_name, reply)
            summary["facebook_comment_replies"] += 1
    return summary


def _pull_facebook_post_insights(meta: MetaClient, job: dict[str, Any], post_id: str | None, page_name: str) -> Counter:
    summary = Counter()
    if not post_id:
        return summary
    params = {"period": "lifetime"}
    responses = _paginate_insights_with_metric_fallback(
        meta,
        f"{post_id}/insights",
        params,
        FB_POST_METRICS,
        source="facebook_post_insights",
        raise_errors=False,
    )
    for response in responses:
        _store_raw(job, "facebook_post_insights", post_id, response)
        if _store_api_error_result(job, "facebook", "metric_error", post_id, page_name, response.payload):
            summary["facebook_metric_errors"] += 1
            continue
        for metric in response.payload.get("data", []):
            _store_result(job, "facebook", "post_metric", post_id, page_name, metric)
            summary["facebook_post_metrics"] += 1
    return summary


def _pull_instagram(default_token: str, job: dict[str, Any], assets: list[dict[str, Any]]) -> Counter:
    summary = Counter()
    ig_accounts = [asset for asset in assets if asset["platform"] == "instagram" and asset["asset_type"] == "ig_user"]
    add_job_log(int(job["id"]), "info", "Instagram sync started", {"accounts": len(ig_accounts)})
    for ig in ig_accounts:
        ig_token = _asset_access_token(ig, assets, default_token)
        with MetaClient(ig_token) as meta:
            summary.update(_pull_instagram_account(meta, job, ig))
    add_job_log(int(job["id"]), "info", "Instagram sync finished", dict(summary))
    return summary


def _pull_instagram_account(meta: MetaClient, job: dict[str, Any], ig: dict[str, Any]) -> Counter:
    summary = Counter()
    ig_name = ig.get("name") or ig.get("meta_id")
    ig_id = ig["meta_id"]
    add_job_log(int(job["id"]), "info", "Pulling Instagram account", {"name": ig_name, "meta_id": ig_id})

    try:
        profile = _safe_get(
            meta,
            ig_id,
            {"fields": "id,username,name,biography,followers_count,follows_count,media_count,profile_picture_url"},
        )
        if profile:
            _store_raw(job, "instagram_profile", ig_id, profile)
            if _store_api_error_result(job, "instagram", "account_error", ig_id, ig_name, profile.payload):
                summary["instagram_account_errors"] += 1
            else:
                _store_result(job, "instagram", "profile", ig_id, ig_name, profile.payload)
                summary["instagram_profiles"] += 1
    except MetaAPIError as exc:
        _store_api_exception(job, "instagram", "account_error", ig_id, ig_name, exc, {"hint": "Linked Instagram accounts often need the linked Page Access Token."})
        add_job_log(int(job["id"]), "warning", "Instagram profile request failed", {"name": ig_name, "message": str(exc)})
        summary["instagram_account_errors"] += 1

    summary.update(_pull_instagram_results_metrics(meta, job, ig_id, ig_name))

    params = {
        "metric": ",".join(IG_USER_METRICS),
        "period": "day",
        "since": job["date_from"],
        "until": job["date_to"],
    }
    responses = _paginate_insights_with_metric_fallback(
        meta,
        f"{ig_id}/insights",
        params,
        IG_USER_METRICS,
        source="instagram_account_insights",
        raise_errors=False,
    )
    for response in responses:
        _store_raw(job, "instagram_account_insights", ig_id, response)
        if _store_api_error_result(job, "instagram", "metric_error", ig_id, ig_name, response.payload):
            summary["instagram_metric_errors"] += 1
            continue
        for metric in response.payload.get("data", []):
            _store_result(job, "instagram", "account_metric", metric.get("name"), ig_name, metric)
            summary["instagram_account_metrics"] += 1

    media_params = {
        "fields": "id,caption,media_type,media_product_type,media_url,permalink,thumbnail_url,timestamp,like_count,comments_count",
        "limit": 100,
    }
    for response in _safe_paginate(meta, f"{ig_id}/media", media_params, source="instagram_media", raise_errors=False):
        _store_raw(job, "instagram_media", ig_id, response)
        if _store_api_error_result(job, "instagram", "account_error", ig_id, ig_name, response.payload):
            summary["instagram_account_errors"] += 1
            add_job_log(int(job["id"]), "warning", "Instagram media request returned an API error", {"name": ig_name})
            continue
        for media in response.payload.get("data", []):
            if not _media_in_range(media, job["date_from"], job["date_to"]):
                continue
            _store_result(job, "instagram", "media", media.get("id"), ig_name, media)
            summary["instagram_media"] += 1
            summary.update(_pull_instagram_media_insights(meta, job, media.get("id"), ig_name))
            summary.update(_pull_instagram_media_comments(meta, job, media.get("id"), ig_name))
    add_job_log(int(job["id"]), "info", "Instagram account finished", {"name": ig_name, **dict(summary)})
    return summary


def _pull_instagram_media_comments(meta: MetaClient, job: dict[str, Any], media_id: str | None, ig_name: str) -> Counter:
    summary = Counter()
    if not media_id:
        return summary
    params = {
        "fields": "id,text,timestamp,username,like_count,replies{id,text,timestamp,username,like_count}",
        "limit": 100,
    }
    for response in _safe_paginate(meta, f"{media_id}/comments", params, source="instagram_comments", raise_errors=False):
        _store_raw(job, "instagram_comments", media_id, response)
        if _store_api_error_result(job, "instagram", "comment_error", media_id, ig_name, response.payload):
            summary["instagram_comment_errors"] += 1
            continue
        for comment in response.payload.get("data", []):
            if not _row_in_date_range(comment.get("timestamp"), job["date_from"], job["date_to"]):
                continue
            replies = comment.pop("replies", None)
            _store_result(job, "instagram", "comment", comment.get("id"), ig_name, comment)
            summary["instagram_comments"] += 1
            if isinstance(replies, dict):
                for reply in replies.get("data", []):
                    if not _row_in_date_range(reply.get("timestamp"), job["date_from"], job["date_to"]):
                        continue
                    _store_result(job, "instagram", "comment_reply", reply.get("id"), ig_name, {**reply, "parent_id": comment.get("id")})
                    summary["instagram_comment_replies"] += 1
    return summary


def _pull_instagram_results_metrics(meta: MetaClient, job: dict[str, Any], ig_id: str, ig_name: str) -> Counter:
    summary = Counter()
    exclusive_until = _next_day(job["date_to"])
    total_params = {
        "metric": ",".join(IG_RESULTS_TOTAL_VALUE_METRICS),
        "period": "day",
        "since": job["date_from"],
        "until": exclusive_until,
        "metric_type": "total_value",
    }
    total_response = _safe_get(meta, f"{ig_id}/insights", total_params)
    if total_response:
        _store_raw(job, "instagram_business_results", ig_id, total_response)
        if _store_api_error_result(job, "instagram", "business_results_error", ig_id, ig_name, total_response.payload):
            summary["instagram_business_results_errors"] += 1
        else:
            for metric in total_response.payload.get("data", []):
                _store_result(job, "instagram", "business_results_metric", metric.get("name"), ig_name, metric)
                summary["instagram_business_results_metrics"] += 1

    for metric in IG_RESULTS_TIME_SERIES_METRICS:
        params = {
            "metric": metric,
            "period": "day",
            "since": job["date_from"],
            "until": exclusive_until,
        }
        response = _safe_get(meta, f"{ig_id}/insights", params)
        if response:
            _store_raw(job, "instagram_business_results", ig_id, response)
            if _store_api_error_result(job, "instagram", "business_results_error", ig_id, ig_name, response.payload):
                summary["instagram_business_results_errors"] += 1
            else:
                for metric_row in response.payload.get("data", []):
                    _store_result(job, "instagram", "business_results_metric", metric_row.get("name"), ig_name, metric_row)
                    summary["instagram_business_results_metrics"] += 1

    return summary


def _pull_instagram_media_insights(meta: MetaClient, job: dict[str, Any], media_id: str | None, ig_name: str) -> Counter:
    summary = Counter()
    if not media_id:
        return summary
    params = {}
    responses = _paginate_insights_with_metric_fallback(
        meta,
        f"{media_id}/insights",
        params,
        IG_MEDIA_METRICS,
        source="instagram_media_insights",
        raise_errors=False,
    )
    for response in responses:
        _store_raw(job, "instagram_media_insights", media_id, response)
        if _store_api_error_result(job, "instagram", "metric_error", media_id, ig_name, response.payload):
            summary["instagram_metric_errors"] += 1
            continue
        for metric in response.payload.get("data", []):
            _store_result(job, "instagram", "media_metric", media_id, ig_name, metric)
            summary["instagram_media_metrics"] += 1
    return summary


def _pull_whatsapp(meta: MetaClient, job: dict[str, Any], assets: list[dict[str, Any]]) -> Counter:
    summary = Counter()
    wabas = [asset for asset in assets if asset["platform"] == "whatsapp" and asset["asset_type"] == "waba"]
    add_job_log(int(job["id"]), "info", "WhatsApp sync started", {"wabas": len(wabas)})
    start_ts = _to_unix(job["date_from"], end=False)
    end_ts = _to_unix(job["date_to"], end=True)
    for waba in wabas:
        add_job_log(int(job["id"]), "info", "Pulling WhatsApp WABA", {"name": waba.get("name"), "meta_id": waba.get("meta_id")})
        fields = f"analytics.start({start_ts}).end({end_ts}).granularity(DAY)"
        response = _safe_get(meta, waba["meta_id"], {"fields": fields})
        if response:
            _store_raw(job, "whatsapp_analytics", waba["meta_id"], response)
            _store_result(job, "whatsapp", "waba_analytics", waba["meta_id"], waba["name"], response.payload)
            summary["whatsapp_analytics"] += 1

        templates = _safe_paginate(
            meta,
            f"{waba['meta_id']}/message_templates",
            {"fields": "id,name,status,category,language,components", "limit": 100},
            source="whatsapp_templates",
            raise_errors=False,
        )
        for template_response in templates:
            _store_raw(job, "whatsapp_templates", waba["meta_id"], template_response)
            for template in template_response.payload.get("data", []):
                _store_result(job, "whatsapp", "template", template.get("id"), template.get("name"), template)
                summary["whatsapp_templates"] += 1
        add_job_log(int(job["id"]), "info", "WhatsApp WABA finished", {"name": waba.get("name"), **dict(summary)})
    add_job_log(int(job["id"]), "info", "WhatsApp sync finished", dict(summary))
    return summary


def _pull_inbox(default_token: str, job: dict[str, Any], assets: list[dict[str, Any]]) -> Counter:
    summary = Counter()
    pages = [asset for asset in assets if asset["platform"] == "facebook" and asset["asset_type"] == "page"]
    add_job_log(int(job["id"]), "info", "Inbox sync started", {"pages": len(pages)})
    for page in pages:
        page_token = _asset_access_token(page, assets, default_token)
        with MetaClient(page_token) as meta:
            for platform in ("messenger", "instagram"):
                summary.update(_pull_page_conversations(meta, job, page, platform))
    add_job_log(int(job["id"]), "info", "Inbox sync finished", dict(summary))
    return summary


def _pull_page_conversations(meta: MetaClient, job: dict[str, Any], page: dict[str, Any], platform: str) -> Counter:
    summary = Counter()
    page_name = page.get("name") or page.get("meta_id")
    page_id = page["meta_id"]
    source = f"{platform}_conversations"
    add_job_log(int(job["id"]), "info", "Pulling conversations", {"page": page_name, "platform": platform})
    params = {
        "platform": platform,
        "fields": "id,updated_time,link,message_count,snippet,participants,senders,unread_count,can_reply",
        "limit": 100,
    }
    for response in _safe_paginate(meta, f"{page_id}/conversations", params, source=source, raise_errors=False):
        _store_raw(job, source, page_id, response)
        if _store_api_error_result(job, "inbox", "conversation_error", page_id, page_name, response.payload):
            summary[f"{platform}_conversation_errors"] += 1
            continue
        for conversation in response.payload.get("data", []):
            conversation_id = conversation.get("id")
            summary.update(_pull_conversation_messages(meta, job, conversation_id, page_name, platform, conversation))
    return summary


def _pull_conversation_messages(
    meta: MetaClient,
    job: dict[str, Any],
    conversation_id: str | None,
    page_name: str,
    platform: str,
    conversation: dict[str, Any],
) -> Counter:
    summary = Counter()
    if not conversation_id:
        return summary

    messages_in_range = 0
    params = {
        "fields": "id,created_time,from,to,message,attachments,shares,sticker,tags",
        "limit": 100,
    }
    for response in _safe_paginate(meta, f"{conversation_id}/messages", params, source=f"{platform}_messages", raise_errors=False):
        _store_raw(job, f"{platform}_messages", conversation_id, response)
        if _store_api_error_result(job, "inbox", "message_error", conversation_id, page_name, response.payload):
            summary[f"{platform}_message_errors"] += 1
            continue
        for message in response.payload.get("data", []):
            if not _row_in_date_range(message.get("created_time"), job["date_from"], job["date_to"]):
                continue
            _store_result(job, "inbox", "message", message.get("id"), page_name, {**message, "platform": platform, "conversation_id": conversation_id})
            summary[f"{platform}_messages"] += 1
            messages_in_range += 1

    if messages_in_range or _row_in_date_range(conversation.get("updated_time"), job["date_from"], job["date_to"]):
        _store_result(job, "inbox", "conversation", conversation_id, page_name, {**conversation, "platform": platform, "messages_in_range": messages_in_range})
        summary[f"{platform}_conversations"] += 1

    return summary


def _pull_stored_webhook_events(job: dict[str, Any]) -> Counter:
    summary = Counter()
    with db() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM webhook_events
            WHERE substr(COALESCE(event_time, created_at), 1, 10) BETWEEN ? AND ?
            ORDER BY COALESCE(event_time, created_at), id
            """,
            (job["date_from"], job["date_to"]),
        ).fetchall()

    for row in rows:
        item = dict(row)
        payload = json_loads(item.pop("payload_json"), {})
        event = {**item, "payload": payload}
        source = item.get("platform") or "webhook"
        group_type = "webhook_message" if item.get("message_id") else "webhook_event"
        _store_result(job, source, group_type, item.get("message_id") or item.get("meta_id"), item.get("sender_id"), event)
        summary[f"{source}_{group_type}s"] += 1
    add_job_log(int(job["id"]), "info", "Stored webhook events loaded", dict(summary))
    return summary


def store_webhook_event(payload: dict[str, Any]) -> int:
    event = _parse_webhook_event(payload)
    with db() as conn:
        cur = conn.execute(
            """
            INSERT INTO webhook_events(
                platform, object_type, event_type, meta_id, sender_id, recipient_id,
                message_id, message_text, event_time, payload_json, created_at
            )
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                event["platform"],
                event["object_type"],
                event["event_type"],
                event.get("meta_id"),
                event.get("sender_id"),
                event.get("recipient_id"),
                event.get("message_id"),
                event.get("message_text"),
                event.get("event_time"),
                json_dumps(payload),
                utc_now(),
            ),
        )
        return int(cur.lastrowid)


def _parse_webhook_event(payload: dict[str, Any]) -> dict[str, Any]:
    object_type = str(payload.get("object", "unknown"))
    entry = (payload.get("entry") or [{}])[0]
    changes = entry.get("changes") or []
    messaging = entry.get("messaging") or []

    if object_type == "whatsapp_business_account" and changes:
        value = changes[0].get("value", {})
        message = (value.get("messages") or [{}])[0]
        status = (value.get("statuses") or [{}])[0]
        contact = (value.get("contacts") or [{}])[0]
        message_id = message.get("id") or status.get("id")
        timestamp = message.get("timestamp") or status.get("timestamp")
        return {
            "platform": "whatsapp",
            "object_type": object_type,
            "event_type": "message" if message.get("id") else "status",
            "meta_id": value.get("metadata", {}).get("phone_number_id"),
            "sender_id": message.get("from") or contact.get("wa_id"),
            "recipient_id": value.get("metadata", {}).get("display_phone_number"),
            "message_id": message_id,
            "message_text": (message.get("text") or {}).get("body"),
            "event_time": _timestamp_to_iso(timestamp),
        }

    if messaging:
        message_event = messaging[0]
        message = message_event.get("message") or {}
        sender = message_event.get("sender") or {}
        recipient = message_event.get("recipient") or {}
        timestamp = message_event.get("timestamp")
        platform = "instagram" if object_type == "instagram" else "messenger"
        return {
            "platform": platform,
            "object_type": object_type,
            "event_type": "message" if message else "messaging_event",
            "meta_id": entry.get("id"),
            "sender_id": sender.get("id"),
            "recipient_id": recipient.get("id"),
            "message_id": message.get("mid"),
            "message_text": message.get("text"),
            "event_time": _timestamp_to_iso(timestamp, milliseconds=True),
        }

    return {
        "platform": object_type,
        "object_type": object_type,
        "event_type": "event",
        "meta_id": entry.get("id"),
        "event_time": None,
    }


def _safe_get(meta: MetaClient, endpoint: str, params: dict[str, Any], raise_errors: bool = False) -> MetaResponse | None:
    try:
        return meta.get(endpoint, params)
    except MetaAPIError as exc:
        if raise_errors:
            raise
        return MetaResponse(endpoint=endpoint, params=params, payload={"error": exc.payload or {"message": str(exc)}})


def _safe_paginate(
    meta: MetaClient,
    endpoint: str,
    params: dict[str, Any],
    source: str = "",
    raise_errors: bool = True,
) -> list[MetaResponse]:
    try:
        return meta.paginate(endpoint, params)
    except MetaAPIError as exc:
        if raise_errors:
            raise
        return [MetaResponse(endpoint=endpoint, params=params, payload={"data": [], "error": exc.payload or {"message": str(exc)}, "source": source})]


def _paginate_insights_with_metric_fallback(
    meta: MetaClient,
    endpoint: str,
    params: dict[str, Any],
    metrics: list[str],
    source: str,
    raise_errors: bool = True,
) -> list[MetaResponse]:
    grouped_params = {**params, "metric": ",".join(metrics)}
    try:
        return meta.paginate(endpoint, grouped_params)
    except MetaAPIError as exc:
        if not _is_metric_error(exc):
            if raise_errors:
                raise
            return [
                MetaResponse(
                    endpoint=endpoint,
                    params=grouped_params,
                    payload={"data": [], "error": exc.payload or {"message": str(exc)}, "source": source},
                )
            ]

    responses: list[MetaResponse] = []
    for metric in metrics:
        metric_params = {**params, "metric": metric}
        try:
            responses.extend(meta.paginate(endpoint, metric_params))
        except MetaAPIError as metric_exc:
            responses.append(
                MetaResponse(
                    endpoint=endpoint,
                    params=metric_params,
                    payload={
                        "data": [],
                        "skipped_metric": metric,
                        "error": metric_exc.payload or {"message": str(metric_exc)},
                        "source": source,
                    },
                )
            )
    return responses


def _is_metric_error(exc: MetaAPIError) -> bool:
    payload = exc.payload or {}
    error = payload.get("error", payload)
    message = str(error.get("message", exc)).lower()
    return "metric" in message and ("valid" in message or "support" in message or "deprecated" in message)


def _store_api_error_result(
    job: dict[str, Any],
    source: str,
    group_type: str,
    meta_id: str | None,
    name: str | None,
    payload: dict[str, Any],
) -> bool:
    if "error" not in payload:
        return False
    error = payload.get("error", {})
    if isinstance(error, dict):
        error_message = error.get("error", {}).get("message") if isinstance(error.get("error"), dict) else error.get("message")
    else:
        error_message = str(error)
    row = {
        "skipped_metric": payload.get("skipped_metric"),
        "error": error,
        "message": error_message,
        "params_source": payload.get("source"),
    }
    _store_result(job, source, group_type, meta_id, name, row)
    return True


def _store_api_exception(
    job: dict[str, Any],
    source: str,
    group_type: str,
    meta_id: str | None,
    name: str | None,
    exc: MetaAPIError,
    extra: dict[str, Any] | None = None,
) -> None:
    error = exc.payload or {"message": str(exc)}
    row = {
        "error": error,
        "message": error.get("error", {}).get("message") if isinstance(error.get("error"), dict) else str(exc),
        **(extra or {}),
    }
    _store_result(job, source, group_type, meta_id, name, row)


def _store_raw(job: dict[str, Any], source: str, meta_id: str | None, response: MetaResponse) -> None:
    client_id = int(job["client_id"])
    job_id = int(job["id"])
    raw_dir = STORAGE_DIR / "clients" / str(client_id) / "raw" / str(job_id)
    raw_dir.mkdir(parents=True, exist_ok=True)
    file_path = raw_dir / f"{source}.jsonl"
    record = {
        "captured_at": utc_now(),
        "source": source,
        "meta_id": meta_id,
        "endpoint": response.endpoint,
        "params": response.params,
        "payload": response.payload,
    }
    with file_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    with db() as conn:
        conn.execute(
            """
            INSERT INTO raw_responses(job_id, client_id, source, meta_id, endpoint, file_path, created_at)
            VALUES(?,?,?,?,?,?,?)
            """,
            (job_id, client_id, source, meta_id, response.endpoint, str(file_path), utc_now()),
        )


def _store_result(
    job: dict[str, Any],
    source: str,
    group_type: str,
    meta_id: str | None,
    name: str | None,
    row: dict[str, Any],
) -> None:
    with db() as conn:
        conn.execute(
            """
            INSERT INTO result_rows(job_id, client_id, source, group_type, meta_id, name, date_start, date_stop, row_json, created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)
            """,
            (
                int(job["id"]),
                int(job["client_id"]),
                source,
                group_type,
                meta_id,
                name,
                row.get("date_start"),
                row.get("date_stop"),
                json_dumps(row),
                utc_now(),
            ),
        )


def get_job_results(job_id: int) -> dict[str, Any] | None:
    job = get_job(job_id)
    if not job:
        return None

    with db() as conn:
        result_rows = conn.execute(
            "SELECT * FROM result_rows WHERE job_id = ? ORDER BY source, group_type, id",
            (job_id,),
        ).fetchall()
        raw_rows = conn.execute(
            """
            SELECT source, COUNT(*) AS call_count, MIN(file_path) AS file_path
            FROM raw_responses
            WHERE job_id = ?
            GROUP BY source
            ORDER BY source
            """,
            (job_id,),
        ).fetchall()

    groups: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for row in result_rows:
        item = dict(row)
        item["row"] = json_loads(item.pop("row_json"), {})
        groups[item["source"]][item["group_type"]].append(item)

    totals = Counter()
    for source, group_map in groups.items():
        for group_type, rows in group_map.items():
            totals[f"{source}_{group_type}"] = len(rows)

    return {
        "job": job,
        "groups": {source: dict(group_map) for source, group_map in groups.items()},
        "raw": [dict(row) for row in raw_rows],
        "totals": dict(totals),
        "visuals": _build_visuals(groups, raw_rows),
        "csv_path": _results_csv_path(job_id),
    }


def _build_visuals(
    groups: dict[str, dict[str, list[dict[str, Any]]]],
    raw_rows: list[Any],
) -> dict[str, Any]:
    ads = _build_ads_visuals(groups.get("ads", {}))
    platform_results = _build_platform_results_visuals(groups)
    instagram_results = platform_results["instagram"]
    content = _build_content_visuals(
        groups.get("facebook", {}).get("post", []),
        groups.get("instagram", {}).get("media", []),
    )
    engagement = _build_engagement_visuals(groups)
    whatsapp = _build_whatsapp_visuals(groups)
    organic = _build_organic_visuals(groups)
    error_count = sum(
        len(rows)
        for group_map in groups.values()
        for group_type, rows in group_map.items()
        if "error" in group_type
    )

    overview_cards = [
        {"label": "Spend", "value": _fmt_money(ads["totals"]["spend"]), "note": "Meta Ads API"},
        {"label": "Reach", "value": _fmt_int(ads["totals"]["reach"]), "note": "Meta Ads API"},
        {"label": "Impressions", "value": _fmt_int(ads["totals"]["impressions"]), "note": "Meta Ads API"},
        {"label": "Clicks", "value": _fmt_int(ads["totals"]["clicks"]), "note": "Meta Ads API"},
        {"label": "CTR", "value": _fmt_pct(ads["totals"]["ctr"]), "note": "Calculated from API rows"},
        {"label": "CPC", "value": _fmt_money(ads["totals"]["cpc"]), "note": "Calculated from API rows"},
        {"label": "Content", "value": _fmt_int(content["totals"]["items"]), "note": "FB posts + IG media"},
        {"label": "API Warnings", "value": _fmt_int(error_count), "note": "Metric/permission errors"},
    ]

    return {
        "overview_cards": overview_cards,
        "ads": ads,
        "platform_results": platform_results,
        "instagram_results": instagram_results,
        "content": content,
        "engagement": engagement,
        "whatsapp": whatsapp,
        "organic": organic,
        "audit": _build_audit_visuals(ads, error_count),
        "raw_call_count": sum(int(row["call_count"]) for row in raw_rows),
        "error_count": error_count,
    }


def _build_engagement_visuals(groups: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    fb_comments = groups.get("facebook", {}).get("comment", [])
    fb_replies = groups.get("facebook", {}).get("comment_reply", [])
    ig_comments = groups.get("instagram", {}).get("comment", [])
    ig_replies = groups.get("instagram", {}).get("comment_reply", [])
    conversations = groups.get("inbox", {}).get("conversation", [])
    messages = groups.get("inbox", {}).get("message", [])
    webhook_messages = []
    for source in ("whatsapp", "messenger", "instagram"):
        webhook_messages.extend(groups.get(source, {}).get("webhook_message", []))

    return {
        "cards": [
            {"label": "Facebook comments", "value": _fmt_int(len(fb_comments)), "note": "Post comments"},
            {"label": "Facebook replies", "value": _fmt_int(len(fb_replies)), "note": "Comment replies"},
            {"label": "Instagram comments", "value": _fmt_int(len(ig_comments)), "note": "Media comments"},
            {"label": "Instagram replies", "value": _fmt_int(len(ig_replies)), "note": "Comment replies"},
            {"label": "Conversations", "value": _fmt_int(len(conversations)), "note": "Messenger/Instagram inbox"},
            {"label": "Messages", "value": _fmt_int(len(messages) + len(webhook_messages)), "note": "Inbox + stored webhooks"},
        ],
        "facebook_comments": [_comment_preview(item, "facebook") for item in (fb_comments + fb_replies)[:80]],
        "instagram_comments": [_comment_preview(item, "instagram") for item in (ig_comments + ig_replies)[:80]],
        "conversations": [_conversation_preview(item) for item in conversations[:80]],
        "messages": [_message_preview(item) for item in (messages + webhook_messages)[:120]],
    }


def _build_whatsapp_visuals(groups: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    analytics = groups.get("whatsapp", {}).get("waba_analytics", [])
    templates = groups.get("whatsapp", {}).get("template", [])
    webhook_messages = groups.get("whatsapp", {}).get("webhook_message", [])
    webhook_events = groups.get("whatsapp", {}).get("webhook_event", [])
    return {
        "cards": [
            {"label": "Analytics blocks", "value": _fmt_int(len(analytics)), "note": "WABA analytics responses"},
            {"label": "Templates", "value": _fmt_int(len(templates)), "note": "Message templates"},
            {"label": "Webhook messages", "value": _fmt_int(len(webhook_messages)), "note": "Captured after webhook setup"},
            {"label": "Webhook events", "value": _fmt_int(len(webhook_events)), "note": "Statuses/other events"},
        ],
        "templates": [_template_preview(item) for item in templates[:80]],
        "messages": [_message_preview(item) for item in webhook_messages[:120]],
        "analytics": [_raw_preview(item) for item in analytics[:20]],
    }


def _comment_preview(item: dict[str, Any], platform: str) -> dict[str, Any]:
    row = item.get("row", {})
    return {
        "platform": platform,
        "id": row.get("id") or item.get("meta_id"),
        "author": (row.get("from") or {}).get("name") or row.get("username") or "-",
        "text": row.get("message") or row.get("text") or "",
        "time": row.get("created_time") or row.get("timestamp") or "",
        "likes": _fmt_int(row.get("like_count")),
    }


def _conversation_preview(item: dict[str, Any]) -> dict[str, Any]:
    row = item.get("row", {})
    return {
        "platform": row.get("platform") or "-",
        "id": row.get("id") or item.get("meta_id"),
        "updated_time": row.get("updated_time") or "",
        "snippet": row.get("snippet") or "",
        "message_count": row.get("message_count") or row.get("messages_in_range") or 0,
    }


def _message_preview(item: dict[str, Any]) -> dict[str, Any]:
    row = item.get("row", {})
    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    return {
        "platform": row.get("platform") or row.get("platform".lower()) or item.get("source") or "-",
        "id": row.get("id") or row.get("message_id") or item.get("meta_id"),
        "sender": (row.get("from") or {}).get("name") if isinstance(row.get("from"), dict) else row.get("sender_id") or "-",
        "text": row.get("message") or row.get("message_text") or payload.get("message_text") or "",
        "time": row.get("created_time") or row.get("event_time") or row.get("created_at") or "",
    }


def _template_preview(item: dict[str, Any]) -> dict[str, Any]:
    row = item.get("row", {})
    return {
        "id": row.get("id") or item.get("meta_id"),
        "name": row.get("name") or item.get("name") or "-",
        "status": row.get("status") or "-",
        "category": row.get("category") or "-",
        "language": row.get("language") or "-",
    }


def _raw_preview(item: dict[str, Any]) -> dict[str, Any]:
    row = item.get("row", {})
    return {
        "id": item.get("meta_id"),
        "name": item.get("name") or "-",
        "keys": ", ".join(row.keys()) if isinstance(row, dict) else "",
    }


def _build_ads_visuals(group_map: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    rows = group_map.get("ad_insight", [])
    account_rows = group_map.get("account_insight", [])
    account_daily_rows = group_map.get("account_daily_insight", [])
    campaign_direct_rows = group_map.get("campaign_insight", [])

    totals = {"spend": 0.0, "impressions": 0.0, "reach": 0.0, "clicks": 0.0, "link_clicks": 0.0}
    daily: dict[str, dict[str, float]] = defaultdict(lambda: {"spend": 0.0, "impressions": 0.0, "reach": 0.0, "clicks": 0.0})
    campaigns: dict[str, dict[str, Any]] = {}

    total_source_rows = account_rows or rows
    for item in total_source_rows:
        row = item.get("row", {})
        totals["spend"] += _num(row.get("spend"))
        totals["impressions"] += _num(row.get("impressions"))
        totals["reach"] += _num(row.get("reach"))
        totals["clicks"] += _num(row.get("clicks"))
        totals["link_clicks"] += _num(row.get("inline_link_clicks"))

    daily_source_rows = account_daily_rows or rows
    for item in daily_source_rows:
        row = item.get("row", {})
        spend = _num(row.get("spend"))
        impressions = _num(row.get("impressions"))
        reach = _num(row.get("reach"))
        clicks = _num(row.get("clicks"))

        day = row.get("date_start") or item.get("date_start") or "unknown"
        daily[day]["spend"] += spend
        daily[day]["impressions"] += impressions
        daily[day]["reach"] += reach
        daily[day]["clicks"] += clicks

    campaign_source_rows = campaign_direct_rows or rows
    for item in campaign_source_rows:
        row = item.get("row", {})
        spend = _num(row.get("spend"))
        impressions = _num(row.get("impressions"))
        reach = _num(row.get("reach"))
        clicks = _num(row.get("clicks"))
        campaign_id = row.get("campaign_id") or "unknown"
        campaign = campaigns.setdefault(
            campaign_id,
            {
                "id": campaign_id,
                "name": row.get("campaign_name") or "Unknown campaign",
                "spend": 0.0,
                "impressions": 0.0,
                "reach": 0.0,
                "clicks": 0.0,
            },
        )
        campaign["spend"] += spend
        campaign["impressions"] += impressions
        campaign["reach"] += reach
        campaign["clicks"] += clicks

    totals["ctr"] = _rate(totals["clicks"], totals["impressions"]) * 100
    totals["cpc"] = _divide(totals["spend"], totals["clicks"])
    totals["cpm"] = _divide(totals["spend"] * 1000, totals["impressions"])

    trend = []
    for day in sorted(daily):
        item = daily[day]
        trend.append(
            {
                "date": day,
                "spend": round(item["spend"], 2),
                "impressions": round(item["impressions"]),
                "reach": round(item["reach"]),
                "clicks": round(item["clicks"]),
            }
        )

    campaign_rows = []
    max_spend = max((item["spend"] for item in campaigns.values()), default=0.0)
    for item in sorted(campaigns.values(), key=lambda value: value["spend"], reverse=True)[:12]:
        ctr = _rate(item["clicks"], item["impressions"]) * 100
        campaign_rows.append(
            {
                **item,
                "spend_text": _fmt_money(item["spend"]),
                "impressions_text": _fmt_int(item["impressions"]),
                "reach_text": _fmt_int(item["reach"]),
                "clicks_text": _fmt_int(item["clicks"]),
                "ctr_text": _fmt_pct(ctr),
                "bar": round(_rate(item["spend"], max_spend) * 100, 1) if max_spend else 0,
            }
        )

    return {
        "totals": totals,
        "sources": {
            "totals": "account_insight" if account_rows else "ad_insight aggregated",
            "daily": "account_daily_insight" if account_daily_rows else "ad_insight aggregated",
            "campaigns": "campaign_insight" if campaign_direct_rows else "ad_insight aggregated",
        },
        "cards": [
            {"label": "Amount spent", "value": _fmt_money(totals["spend"]), "note": "Account-level API" if account_rows else "Aggregated rows"},
            {"label": "Impressions", "value": _fmt_int(totals["impressions"]), "note": "Account-level API" if account_rows else "Aggregated rows"},
            {"label": "Reach", "value": _fmt_int(totals["reach"]), "note": "Account-level API" if account_rows else "Estimated by row sum"},
            {"label": "Clicks", "value": _fmt_int(totals["clicks"]), "note": "Account-level API" if account_rows else "Aggregated rows"},
            {"label": "CTR", "value": _fmt_pct(totals["ctr"]), "note": "Calculated"},
            {"label": "CPM", "value": _fmt_money(totals["cpm"]), "note": "Calculated"},
        ],
        "trend": trend,
        "campaigns": campaign_rows,
    }


def _build_platform_results_visuals(groups: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    facebook_organic = _facebook_results_metrics(groups)
    instagram = _build_instagram_results_visuals(groups)
    facebook_ads = _ads_platform_values(groups, "facebook")
    instagram_ads = _ads_platform_values(groups, "instagram")
    all_ads = _ads_platform_values(groups, None)

    facebook_cards = [
        _platform_card("reach", "Reach", "الوصول", facebook_ads["reach"], "Ads insights filtered to Facebook platform"),
        _platform_card("views", "Views", "المشاهدات", facebook_organic.get("page_media_view") or facebook_ads["impressions"], "Facebook Page insights" if facebook_organic.get("page_media_view") else "Ads impressions filtered to Facebook platform"),
        _platform_card("link_clicks", "Link clicks", "النقرات على الروابط", facebook_ads["link_clicks"], "Ads insights filtered to Facebook platform"),
        _platform_card("content_interactions", "Content interactions", "التفاعلات مع المحتوى", facebook_organic.get("page_post_engagements", 0), "Facebook Page insights"),
        _platform_card("follows", "Follows", "المتابعات", facebook_organic.get("page_follows", 0), "Facebook Page insights"),
        _platform_card("post_clicks", "Post clicks", "النقرات على المنشورات", facebook_organic.get("post_clicks", 0), "Facebook Post insights"),
    ]

    all_cards = [
        _platform_card("reach", "Reach", "الوصول", all_ads["reach"], "Ads insights across publisher platforms"),
        _platform_card("views", "Views", "المشاهدات", facebook_organic.get("page_media_view", 0) + instagram["metric_values"].get("views", 0), "Facebook Page + Instagram account insights"),
        _platform_card("link_clicks", "Link clicks", "النقرات على الروابط", all_ads["link_clicks"], "Ads insights across publisher platforms"),
        _platform_card("content_interactions", "Content interactions", "التفاعلات مع المحتوى", facebook_organic.get("page_post_engagements", 0) + instagram["metric_values"].get("total_interactions", 0), "Facebook Page + Instagram account insights"),
        _platform_card("follows", "Follows", "المتابعات", facebook_organic.get("page_follows", 0) + instagram["metric_values"].get("follower_count", 0), "Facebook Page + Instagram account insights"),
        _platform_card("profile_visits", "Profile visits", "الزيارات", instagram["metric_values"].get("profile_views", 0), "Instagram account insights"),
    ]

    facebook = {
        "cards": facebook_cards,
        "has_data": any(card["value"] for card in facebook_cards),
        "organic_values": facebook_organic,
        "ads_values": facebook_ads,
    }
    all_platforms = {
        "cards": all_cards,
        "has_data": any(card["value"] for card in all_cards),
        "ads_values": all_ads,
    }
    return {"all": all_platforms, "facebook": facebook, "instagram": instagram}


def _build_instagram_results_visuals(groups: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    metric_rows = groups.get("instagram", {}).get("business_results_metric", [])
    metric_values: dict[str, float] = {}
    for item in metric_rows:
        row = item.get("row", {})
        metric_values[row.get("name") or item.get("meta_id") or "metric"] = _metric_total(row)

    instagram_ads = _ads_platform_values(groups, "instagram")

    cards = [
        _platform_card("reach", "Reach", "الوصول", metric_values.get("reach", 0), "Instagram account insights"),
        _platform_card("views", "Views", "المشاهدات", metric_values.get("views", 0), "Instagram account insights"),
        _platform_card("link_clicks", "Link clicks", "النقرات على الروابط", instagram_ads["link_clicks"], "Ads insights filtered to Instagram platform"),
        _platform_card("content_interactions", "Content interactions", "التفاعلات مع المحتوى", metric_values.get("total_interactions", 0), "Instagram account insights"),
        _platform_card("follows", "Follows", "المتابعات", metric_values.get("follower_count", 0), "Instagram follower_count time series"),
        _platform_card("profile_visits", "Profile visits", "الزيارات", metric_values.get("profile_views", 0), "Instagram account insights"),
    ]
    return {
        "cards": cards,
        "has_data": any(card["value"] for card in cards),
        "metric_values": metric_values,
        "ads_values": instagram_ads,
    }


def _platform_card(key: str, label: str, arabic_label: str, value: Any, source: str) -> dict[str, Any]:
    numeric = _num(value)
    return {
        "key": key,
        "label": label,
        "arabic_label": arabic_label,
        "value": numeric,
        "value_text": _fmt_compact(numeric) if key in {"reach", "views"} else _fmt_int(numeric),
        "source": source,
    }


def _ads_platform_values(groups: dict[str, dict[str, list[dict[str, Any]]]], platform: str | None) -> dict[str, float]:
    totals = {"impressions": 0.0, "reach": 0.0, "clicks": 0.0, "link_clicks": 0.0, "spend": 0.0}
    for item in groups.get("ads", {}).get("platform_insight", []):
        row = item.get("row", {})
        if platform and row.get("publisher_platform") != platform:
            continue
        totals["impressions"] += _num(row.get("impressions"))
        totals["reach"] += _num(row.get("reach"))
        totals["clicks"] += _num(row.get("clicks"))
        totals["link_clicks"] += _num(row.get("inline_link_clicks"))
        totals["spend"] += _num(row.get("spend"))
    return totals


def _facebook_results_metrics(groups: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, float]:
    values: dict[str, float] = defaultdict(float)
    for group_type in ("page_metric", "post_metric"):
        for item in groups.get("facebook", {}).get(group_type, []):
            row = item.get("row", {})
            name = row.get("name") or item.get("meta_id")
            values[name] += _metric_total(row)
    return dict(values)


def _build_audit_visuals(ads: dict[str, Any], error_count: int) -> list[dict[str, Any]]:
    return [
        {
            "label": "Totals source",
            "value": ads["sources"]["totals"],
            "state": "ok" if ads["sources"]["totals"] == "account_insight" else "warning",
            "detail": "Use account-level totals to compare with Ads Manager account summary.",
        },
        {
            "label": "Campaign source",
            "value": ads["sources"]["campaigns"],
            "state": "ok" if ads["sources"]["campaigns"] == "campaign_insight" else "warning",
            "detail": "Use campaign-level rows to compare with Ads Manager campaign table.",
        },
        {
            "label": "Reach handling",
            "value": "non-additive",
            "state": "ok" if ads["sources"]["totals"] == "account_insight" else "warning",
            "detail": "Reach is unique. It should come direct from the same Meta level, not summed from ads/days.",
        },
        {
            "label": "API warnings",
            "value": _fmt_int(error_count),
            "state": "ok" if error_count == 0 else "warning",
            "detail": "Warnings usually mean a metric or permission was rejected by Meta.",
        },
    ]


def _build_content_visuals(fb_posts: list[dict[str, Any]], ig_media: list[dict[str, Any]]) -> dict[str, Any]:
    fb_items = [_content_item(item, "facebook") for item in fb_posts]
    ig_items = [_content_item(item, "instagram") for item in ig_media]
    top_items = sorted(fb_items + ig_items, key=lambda item: item["interactions"], reverse=True)[:12]
    return {
        "totals": {
            "facebook_posts": len(fb_posts),
            "instagram_media": len(ig_media),
            "items": len(fb_posts) + len(ig_media),
            "interactions": sum(item["interactions"] for item in top_items),
        },
        "cards": [
            {"label": "Facebook posts", "value": _fmt_int(len(fb_posts)), "note": "Content pulled"},
            {"label": "Instagram media", "value": _fmt_int(len(ig_media)), "note": "Content pulled"},
            {"label": "Top interactions", "value": _fmt_int(sum(item["interactions"] for item in top_items)), "note": "Visible top content"},
        ],
        "top_items": top_items,
    }


def _content_item(item: dict[str, Any], platform: str) -> dict[str, Any]:
    row = item.get("row", {})
    reactions = _summary_count(row.get("reactions"))
    comments = _summary_count(row.get("comments")) or _num(row.get("comments_count"))
    shares = _num((row.get("shares") or {}).get("count")) if isinstance(row.get("shares"), dict) else 0
    likes = _num(row.get("like_count"))
    interactions = int(reactions + comments + shares + likes)
    text = row.get("message") or row.get("caption") or row.get("permalink") or "Untitled content"
    return {
        "platform": platform,
        "id": row.get("id") or item.get("meta_id"),
        "date": (row.get("created_time") or row.get("timestamp") or "")[:10],
        "text": text[:160],
        "url": row.get("permalink_url") or row.get("permalink"),
        "media_url": row.get("thumbnail_url") or row.get("media_url"),
        "interactions": interactions,
        "interactions_text": _fmt_int(interactions),
        "comments_text": _fmt_int(comments),
        "likes_text": _fmt_int(likes or reactions),
    }


def _build_organic_visuals(groups: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    metric_rows = []
    for source in ("facebook", "instagram"):
        for group_type, rows in groups.get(source, {}).items():
            if "metric" not in group_type:
                continue
            for item in rows:
                row = item.get("row", {})
                metric_rows.append(
                    {
                        "source": source,
                        "group_type": group_type,
                        "name": row.get("name") or item.get("meta_id") or "metric",
                        "title": row.get("title") or row.get("name") or item.get("name") or "Metric",
                        "value": _metric_total(row),
                    }
                )

    by_metric: dict[str, dict[str, Any]] = {}
    for row in metric_rows:
        key = f"{row['source']}:{row['name']}"
        item = by_metric.setdefault(key, {"source": row["source"], "name": row["name"], "title": row["title"], "value": 0.0})
        item["value"] += row["value"]

    top_metrics = []
    for item in sorted(by_metric.values(), key=lambda value: value["value"], reverse=True)[:10]:
        top_metrics.append({**item, "value_text": _fmt_int(item["value"])})

    return {
        "metric_count": len(metric_rows),
        "top_metrics": top_metrics,
    }


def _metric_total(row: dict[str, Any]) -> float:
    total_value = row.get("total_value")
    if isinstance(total_value, dict):
        return _num(total_value.get("value"))
    if total_value is not None:
        return _num(total_value)

    total = 0.0
    for value_row in row.get("values", []):
        value = value_row.get("value")
        if isinstance(value, dict):
            total += sum(_num(item) for item in value.values())
        else:
            total += _num(value)
    return total


def _summary_count(value: Any) -> float:
    if isinstance(value, dict):
        summary = value.get("summary")
        if isinstance(summary, dict):
            return _num(summary.get("total_count"))
    return 0.0


def _num(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _rate(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _divide(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _fmt_int(value: Any) -> str:
    return f"{round(_num(value)):,}"


def _fmt_money(value: Any) -> str:
    return f"{_num(value):,.2f}"


def _fmt_pct(value: Any) -> str:
    return f"{_num(value):.2f}%"


def _fmt_compact(value: Any) -> str:
    number = _num(value)
    if abs(number) >= 1000:
        return f"{number / 1000:.1f}K"
    return _fmt_int(number)


def _write_results_csv(job_id: int) -> None:
    results = get_job_results(job_id)
    if not results:
        return
    csv_path = _results_csv_path(job_id)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    with db() as conn:
        rows = conn.execute(
            "SELECT source, group_type, meta_id, name, date_start, date_stop, row_json FROM result_rows WHERE job_id = ? ORDER BY id",
            (job_id,),
        ).fetchall()

    fieldnames = ["source", "group_type", "meta_id", "name", "date_start", "date_stop", "row_json"]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row))


def _results_csv_path(job_id: int) -> Path:
    return STORAGE_DIR / "exports" / f"job_{job_id}_results.csv"


def _media_in_range(media: dict[str, Any], date_from: str, date_to: str) -> bool:
    timestamp = media.get("timestamp")
    if not timestamp:
        return True
    day = timestamp[:10]
    return date_from <= day <= date_to


def _row_in_date_range(timestamp: str | None, date_from: str, date_to: str) -> bool:
    if not timestamp:
        return True
    return date_from <= str(timestamp)[:10] <= date_to


def _to_unix(date_value: str, end: bool) -> int:
    suffix = "T23:59:59+00:00" if end else "T00:00:00+00:00"
    return int(datetime.fromisoformat(f"{date_value}{suffix}").timestamp())


def _next_day(date_value: str) -> str:
    return (datetime.fromisoformat(f"{date_value}T00:00:00+00:00").date() + timedelta(days=1)).isoformat()


def _timestamp_to_iso(value: Any, milliseconds: bool = False) -> str | None:
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if milliseconds:
        number = number / 1000
    return datetime.fromtimestamp(number, timezone.utc).isoformat()
