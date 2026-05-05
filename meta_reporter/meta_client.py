from __future__ import annotations

import time
from dataclasses import dataclass
from os import getenv
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential


GRAPH_VERSION = getenv("META_GRAPH_VERSION", "v24.0")
GRAPH_BASE_URL = f"https://graph.facebook.com/{GRAPH_VERSION}"


class MetaAPIError(RuntimeError):
    def __init__(self, message: str, payload: dict[str, Any] | None = None):
        super().__init__(message)
        self.payload = payload or {}


@dataclass
class MetaResponse:
    endpoint: str
    params: dict[str, Any]
    payload: dict[str, Any]


class MetaClient:
    def __init__(self, access_token: str, timeout: float = 60.0):
        self.access_token = access_token.strip()
        self.http = httpx.Client(timeout=timeout)

    def close(self) -> None:
        self.http.close()

    def __enter__(self) -> "MetaClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
        wait=wait_exponential(multiplier=1, min=1, max=20),
        stop=stop_after_attempt(4),
        reraise=True,
    )
    def get(self, endpoint: str, params: dict[str, Any] | None = None) -> MetaResponse:
        request_params = dict(params or {})
        request_params["access_token"] = self.access_token
        url = f"{GRAPH_BASE_URL}/{endpoint.lstrip('/')}"
        response = self.http.get(url, params=request_params)
        payload = response.json()
        if response.status_code >= 400 or "error" in payload:
            message = payload.get("error", {}).get("message", response.text)
            raise MetaAPIError(message, payload)
        return MetaResponse(endpoint=endpoint, params=params or {}, payload=payload)

    def paginate(self, endpoint: str, params: dict[str, Any] | None = None, limit_pages: int = 100) -> list[MetaResponse]:
        responses: list[MetaResponse] = []
        first = self.get(endpoint, params)
        responses.append(first)
        next_url = first.payload.get("paging", {}).get("next")
        page_count = 1

        while next_url and page_count < limit_pages:
            response = self.http.get(next_url, timeout=60)
            payload = response.json()
            if response.status_code >= 400 or "error" in payload:
                message = payload.get("error", {}).get("message", response.text)
                raise MetaAPIError(message, payload)
            responses.append(MetaResponse(endpoint=endpoint, params=params or {}, payload=payload))
            next_url = payload.get("paging", {}).get("next")
            page_count += 1
            time.sleep(0.15)

        return responses

    def validate_token(self) -> dict[str, Any]:
        result: dict[str, Any] = {"ok": False, "owner": {}, "permissions": [], "errors": []}
        try:
            owner = self.get("me", {"fields": "id,name"}).payload
            result["owner"] = owner
            result["ok"] = True
        except MetaAPIError as exc:
            result["errors"].append({"step": "me", "error": str(exc), "payload": exc.payload})
            return result

        try:
            permissions = self.paginate("me/permissions", {"limit": 100})
            result["permissions"] = [
                item for page in permissions for item in page.payload.get("data", [])
            ]
        except MetaAPIError as exc:
            result["errors"].append({"step": "permissions", "error": str(exc), "payload": exc.payload})

        return result

    def discover_assets(self) -> dict[str, list[dict[str, Any]]]:
        assets: dict[str, list[dict[str, Any]]] = {
            "facebook_pages": [],
            "instagram_accounts": [],
            "ad_accounts": [],
            "businesses": [],
            "whatsapp_business_accounts": [],
            "whatsapp_phone_numbers": [],
            "errors": [],
        }

        self._discover_pages_and_instagram(assets)
        self._discover_ad_accounts(assets)
        self._discover_business_and_whatsapp(assets)
        return assets

    def _discover_pages_and_instagram(self, assets: dict[str, list[dict[str, Any]]]) -> None:
        fields = (
            "id,name,category,tasks,access_token,"
            "instagram_business_account{id,username,name,profile_picture_url}"
        )
        try:
            responses = self.paginate("me/accounts", {"fields": fields, "limit": 100})
        except MetaAPIError as exc:
            assets["errors"].append({"step": "pages", "error": str(exc), "payload": exc.payload})
            page = self._discover_current_page(fields, assets)
            if not page:
                return
            responses = [MetaResponse("me", {"fields": fields}, {"data": [page]})]

        has_pages = any(response.payload.get("data") for response in responses)
        if not has_pages:
            page = self._discover_current_page(fields, assets)
            if page:
                responses = [MetaResponse("me", {"fields": fields}, {"data": [page]})]

        for response in responses:
            for page in response.payload.get("data", []):
                page_meta = dict(page)
                ig = page_meta.pop("instagram_business_account", None)
                page_meta.setdefault("access_token", self.access_token)
                assets["facebook_pages"].append(
                    {
                        "platform": "facebook",
                        "asset_type": "page",
                        "meta_id": page.get("id"),
                        "name": page.get("name") or page.get("id"),
                        "metadata": page_meta,
                    }
                )
                if ig:
                    assets["instagram_accounts"].append(
                        {
                            "platform": "instagram",
                            "asset_type": "ig_user",
                            "meta_id": ig.get("id"),
                            "name": ig.get("username") or ig.get("name") or ig.get("id"),
                            "metadata": {**ig, "facebook_page_id": page.get("id")},
                        }
                    )

    def _discover_current_page(self, fields: str, assets: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
        try:
            return self.get("me", {"fields": fields}).payload
        except MetaAPIError as exc:
            assets["errors"].append({"step": "current_page_full", "error": str(exc), "payload": exc.payload})

        safe_fields = "id,name,category,instagram_business_account{id,username,name,profile_picture_url}"
        try:
            return self.get("me", {"fields": safe_fields}).payload
        except MetaAPIError as exc:
            assets["errors"].append({"step": "current_page_safe", "error": str(exc), "payload": exc.payload})
            return None

    def _discover_ad_accounts(self, assets: dict[str, list[dict[str, Any]]]) -> None:
        fields = "id,name,account_id,account_status,currency,timezone_name,business{name,id}"
        try:
            responses = self.paginate("me/adaccounts", {"fields": fields, "limit": 100})
        except MetaAPIError as exc:
            assets["errors"].append({"step": "ad_accounts", "error": str(exc), "payload": exc.payload})
            return

        for response in responses:
            for account in response.payload.get("data", []):
                assets["ad_accounts"].append(
                    {
                        "platform": "meta_ads",
                        "asset_type": "ad_account",
                        "meta_id": account.get("id"),
                        "name": account.get("name") or account.get("id"),
                        "metadata": account,
                    }
                )

    def _discover_business_and_whatsapp(self, assets: dict[str, list[dict[str, Any]]]) -> None:
        try:
            business_pages = self.paginate("me/businesses", {"fields": "id,name", "limit": 100})
        except MetaAPIError as exc:
            assets["errors"].append({"step": "businesses", "error": str(exc), "payload": exc.payload})
            return

        for response in business_pages:
            for business in response.payload.get("data", []):
                assets["businesses"].append(
                    {
                        "platform": "meta_business",
                        "asset_type": "business",
                        "meta_id": business.get("id"),
                        "name": business.get("name") or business.get("id"),
                        "metadata": business,
                    }
                )
                self._discover_wabas_for_business(assets, business.get("id"), "owned_whatsapp_business_accounts")
                self._discover_wabas_for_business(assets, business.get("id"), "client_whatsapp_business_accounts")

    def _discover_wabas_for_business(self, assets: dict[str, list[dict[str, Any]]], business_id: str | None, edge: str) -> None:
        if not business_id:
            return
        fields = "id,name,currency,timezone_id,message_template_namespace"
        try:
            responses = self.paginate(f"{business_id}/{edge}", {"fields": fields, "limit": 100}, limit_pages=20)
        except MetaAPIError as exc:
            assets["errors"].append({"step": edge, "business_id": business_id, "error": str(exc), "payload": exc.payload})
            return

        for response in responses:
            for waba in response.payload.get("data", []):
                waba_id = waba.get("id")
                assets["whatsapp_business_accounts"].append(
                    {
                        "platform": "whatsapp",
                        "asset_type": "waba",
                        "meta_id": waba_id,
                        "name": waba.get("name") or waba_id,
                        "metadata": {**waba, "business_id": business_id, "business_edge": edge},
                    }
                )
                self._discover_waba_phone_numbers(assets, waba_id)

    def _discover_waba_phone_numbers(self, assets: dict[str, list[dict[str, Any]]], waba_id: str | None) -> None:
        if not waba_id:
            return
        fields = "id,display_phone_number,verified_name,quality_rating,name_status"
        try:
            responses = self.paginate(f"{waba_id}/phone_numbers", {"fields": fields, "limit": 100}, limit_pages=20)
        except MetaAPIError as exc:
            assets["errors"].append({"step": "phone_numbers", "waba_id": waba_id, "error": str(exc), "payload": exc.payload})
            return

        for response in responses:
            for phone in response.payload.get("data", []):
                assets["whatsapp_phone_numbers"].append(
                    {
                        "platform": "whatsapp",
                        "asset_type": "phone_number",
                        "meta_id": phone.get("id"),
                        "name": phone.get("verified_name") or phone.get("display_phone_number") or phone.get("id"),
                        "metadata": {**phone, "waba_id": waba_id},
                    }
                )
