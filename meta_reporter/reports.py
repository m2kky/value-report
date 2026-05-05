from __future__ import annotations

import re
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from .db import BASE_DIR


REPORT_DIR = Path(os.getenv("META_REPORTER_REPORT_DIR", str(BASE_DIR / "storage" / "reports"))).expanduser()
BRAND_NAME = "ValueIMS"
LOGO_PATH = BASE_DIR / "value logo.png"

COLORS = {
    "dark": "232318",
    "lime": "E2F300",
    "olive": "7A7839",
    "cream": "FFFED9",
    "white": "FFFFFF",
    "muted": "6A6A58",
    "line": "D8D8BC",
    "soft": "F7F6D2",
    "red": "C84A31",
}

SLIDE_W = 13.333
SLIDE_H = 7.5


TEXT = {
    "en": {
        "report_title": "Social Performance Report",
        "prepared_by": "Prepared by",
        "summary": "Executive Summary",
        "kpi_snapshot": "Key Results Snapshot",
        "ads_trend": "Ads Delivery Trend",
        "campaigns": "Campaign Ranking",
        "funnel": "Performance Funnel",
        "daily_efficiency": "Daily Efficiency",
        "campaign_efficiency": "Campaign Efficiency",
        "platform_comparison": "Platform Comparison",
        "content_mix": "Content Mix",
        "engagement_breakdown": "Engagement Breakdown",
        "data_volume": "Data Volume by Source",
        "platform_results": "Platform Results",
        "facebook_results": "Facebook Results",
        "instagram_results": "Instagram Results",
        "content": "Content Performance",
        "organic": "Organic Insight Leaders",
        "engagement": "Comments & Inbox Signals",
        "whatsapp": "WhatsApp & Webhooks",
        "recommendations": "Recommended Next Moves",
        "coverage": "Data Coverage",
        "date_range": "Reporting period",
        "job": "Job",
        "status": "Status",
        "client": "Client",
        "no_data": "No data available for this section in the selected job.",
        "partial": "This report reflects the rows currently stored for the job.",
        "examples": "Selected examples",
        "source_note": "Source: stored API result rows for this job.",
        "slides_dynamic": "Sections are generated from the available job data.",
        "spend": "Spend",
        "reach": "Reach",
        "impressions": "Impressions",
        "clicks": "Clicks",
        "ctr": "CTR",
        "cpc": "CPC",
        "content_items": "Content",
        "api_warnings": "API Warnings",
        "amount_spent": "Amount spent",
        "campaign": "Campaign",
        "frequency": "Frequency",
        "metric": "Metric",
        "value": "Value",
        "winner": "Winner",
        "facebook": "Facebook",
        "instagram": "Instagram",
        "messages": "Messages",
        "conversations": "Conversations",
        "comments": "Comments",
        "raw_calls": "Raw API calls",
        "rows": "Rows",
        "recommendation_1": "Scale spend toward the highest-efficiency campaigns and keep weaker campaigns under daily watch.",
        "recommendation_2": "Use the strongest content themes as a brief for the next creative batch.",
        "recommendation_3": "Track comment and inbox themes weekly to turn repeated questions into content and offer improvements.",
        "recommendation_4": "Resolve API warnings before comparing final numbers against Meta Business Suite.",
    },
    "ar": {
        "report_title": "تقرير أداء السوشيال",
        "prepared_by": "إعداد",
        "summary": "الملخص التنفيذي",
        "kpi_snapshot": "ملخص أهم المؤشرات",
        "ads_trend": "اتجاه أداء الإعلانات",
        "campaigns": "ترتيب الحملات",
        "funnel": "مسار الأداء",
        "daily_efficiency": "كفاءة الأداء اليومية",
        "campaign_efficiency": "كفاءة الحملات",
        "platform_comparison": "مقارنة المنصات",
        "content_mix": "توزيع المحتوى",
        "engagement_breakdown": "تفصيل التفاعل",
        "data_volume": "حجم البيانات حسب المصدر",
        "platform_results": "نتائج المنصات",
        "facebook_results": "نتائج فيسبوك",
        "instagram_results": "نتائج إنستجرام",
        "content": "أداء المحتوى",
        "organic": "أبرز مؤشرات الأورجانيك",
        "engagement": "إشارات التعليقات والرسائل",
        "whatsapp": "واتساب والويبهوكس",
        "recommendations": "الخطوات المقترحة",
        "coverage": "تغطية البيانات",
        "date_range": "فترة التقرير",
        "job": "المهمة",
        "status": "الحالة",
        "client": "العميل",
        "no_data": "لا توجد بيانات لهذا القسم داخل المهمة المختارة.",
        "partial": "هذا التقرير يعكس الصفوف المخزنة حاليًا لهذه المهمة.",
        "examples": "أمثلة مختارة",
        "source_note": "المصدر: صفوف نتائج API المخزنة لهذه المهمة.",
        "slides_dynamic": "الصفحات تتكوّن تلقائيًا حسب الداتا المتاحة في المهمة.",
        "spend": "الإنفاق",
        "reach": "الوصول",
        "impressions": "الظهور",
        "clicks": "النقرات",
        "ctr": "CTR",
        "cpc": "CPC",
        "content_items": "المحتوى",
        "api_warnings": "تحذيرات API",
        "amount_spent": "إجمالي الإنفاق",
        "campaign": "الحملة",
        "frequency": "التكرار",
        "metric": "المؤشر",
        "value": "القيمة",
        "winner": "الأعلى",
        "facebook": "فيسبوك",
        "instagram": "إنستجرام",
        "messages": "الرسائل",
        "conversations": "المحادثات",
        "comments": "التعليقات",
        "raw_calls": "استدعاءات API",
        "rows": "صفوف",
        "recommendation_1": "زود الميزانية للحملات الأكثر كفاءة وخلي الحملات الأضعف تحت متابعة يومية.",
        "recommendation_2": "حوّل أفضل أفكار المحتوى إلى brief واضح للدفعة الإبداعية القادمة.",
        "recommendation_3": "راجع أسئلة التعليقات والرسائل أسبوعيًا وحوّل المتكرر منها إلى محتوى وعروض أوضح.",
        "recommendation_4": "عالج تحذيرات API قبل مقارنة الأرقام النهائية مع Meta Business Suite.",
    },
}

LABELS = {
    "en": {
        "Spend": "Spend",
        "Reach": "Reach",
        "Impressions": "Impressions",
        "Clicks": "Clicks",
        "CTR": "CTR",
        "CPC": "CPC",
        "Content": "Content",
        "API Warnings": "API Warnings",
        "Amount spent": "Amount spent",
        "CPM": "CPM",
        "Facebook comments": "Facebook comments",
        "Facebook replies": "Facebook replies",
        "Instagram comments": "Instagram comments",
        "Instagram replies": "Instagram replies",
        "Conversations": "Conversations",
        "Messages": "Messages",
        "Facebook posts": "Facebook posts",
        "Instagram media": "Instagram media",
        "Top interactions": "Top interactions",
    },
    "ar": {
        "Spend": "الإنفاق",
        "Reach": "الوصول",
        "Impressions": "الظهور",
        "Clicks": "النقرات",
        "CTR": "معدل النقر",
        "CPC": "تكلفة النقرة",
        "Content": "المحتوى",
        "API Warnings": "تحذيرات API",
        "Amount spent": "إجمالي الإنفاق",
        "CPM": "تكلفة ألف ظهور",
        "Facebook comments": "تعليقات فيسبوك",
        "Facebook replies": "ردود فيسبوك",
        "Instagram comments": "تعليقات إنستجرام",
        "Instagram replies": "ردود إنستجرام",
        "Conversations": "المحادثات",
        "Messages": "الرسائل",
        "Facebook posts": "منشورات فيسبوك",
        "Instagram media": "محتوى إنستجرام",
        "Top interactions": "تفاعلات أفضل محتوى",
    },
}


def build_job_report_pptx(data: dict[str, Any], language: str = "en") -> Path:
    lang = "ar" if language == "ar" else "en"
    is_ar = lang == "ar"
    t = TEXT[lang]
    job = data["job"]
    visuals = data["visuals"]
    groups = data["groups"]

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)

    _add_cover(prs, data, lang)
    _add_summary(prs, data, lang)
    _add_kpi_snapshot(prs, visuals.get("overview_cards", []), lang)

    ads = visuals.get("ads", {})
    if _has_ads_data(ads):
        _add_performance_funnel(prs, ads, lang)
        _add_ads_trend(prs, ads, lang)
        _add_daily_efficiency(prs, ads, lang)
        if ads.get("campaigns"):
            _add_campaigns(prs, ads, lang)
            _add_campaign_efficiency(prs, ads, lang)

    platform_results = visuals.get("platform_results", {})
    if _has_platform_comparison(platform_results):
        _add_platform_comparison(prs, platform_results, lang)
    for key, title_key in (("all", "platform_results"), ("facebook", "facebook_results"), ("instagram", "instagram_results")):
        platform = platform_results.get(key) or visuals.get("instagram_results") if key == "instagram" else platform_results.get(key)
        if platform and platform.get("has_data"):
            _add_platform_results(prs, platform, t[title_key], lang)

    content = visuals.get("content", {})
    if content.get("top_items"):
        _add_content_mix(prs, content, lang)
        _add_content(prs, content, lang)

    organic = visuals.get("organic", {})
    if organic.get("top_metrics"):
        _add_organic(prs, organic, lang)

    engagement = visuals.get("engagement", {})
    if _has_engagement_data(engagement):
        _add_engagement_breakdown(prs, engagement, lang)
        _add_engagement(prs, engagement, lang)

    whatsapp = visuals.get("whatsapp", {})
    if _has_whatsapp_data(whatsapp):
        _add_whatsapp(prs, whatsapp, lang)

    _add_recommendations(prs, data, lang)
    _add_data_volume(prs, data, lang)
    _add_coverage(prs, data, lang)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    safe_client = _safe_filename(str(job.get("client_name") or f"client_{job.get('client_id')}"))
    path = REPORT_DIR / f"job_{job['id']}_{safe_client}_{lang}.pptx"
    prs.save(path)
    return path


def _add_cover(prs: Presentation, data: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    job = data["job"]
    slide = _blank_slide(prs, COLORS["dark"])
    _add_logo(slide, 0.62, 0.46, 1.55, dark_bg=True)
    _add_text(slide, BRAND_NAME, 10.5, 0.58, 2.1, 0.35, 16, COLORS["cream"], bold=True, align=PP_ALIGN.RIGHT)

    title = t["report_title"]
    client_name = str(job.get("client_name") or "")
    align = PP_ALIGN.RIGHT if lang == "ar" else PP_ALIGN.LEFT
    x = 1.0 if lang != "ar" else 2.35
    _add_text(slide, title, x, 1.55, 9.95, 0.85, 40, COLORS["lime"], bold=True, align=align)
    _add_text(slide, _clean(client_name), x, 2.48, 9.95, 0.75, 30, COLORS["cream"], bold=True, align=align)

    period = f"{job.get('date_from')} - {job.get('date_to')}"
    meta = f"{t['date_range']}: {period}   |   {t['job']} #{job.get('id')}"
    _add_text(slide, meta, x, 3.38, 9.95, 0.35, 15, COLORS["cream"], align=align)

    _accent_ribbon(slide, 0.0, 5.65, 13.333, 1.2)
    _add_text(slide, f"{t['prepared_by']} {BRAND_NAME}", x, 6.05, 9.95, 0.35, 16, COLORS["dark"], bold=True, align=align)
    _add_text(slide, t["slides_dynamic"], x, 6.44, 9.95, 0.3, 12, COLORS["dark"], align=align)


def _add_summary(prs: Presentation, data: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    job = data["job"]
    visuals = data["visuals"]
    slide = _content_slide(prs, t["summary"], lang)

    status = str(job.get("status") or "-").title()
    summary_items = [
        (t["client"], _clean(str(job.get("client_name") or "-"))),
        (t["date_range"], f"{job.get('date_from')} - {job.get('date_to')}"),
        (t["status"], status),
        (t["raw_calls"], _fmt_int(visuals.get("raw_call_count", 0))),
    ]
    _metric_tiles(slide, summary_items, 0.68, 1.32, lang, cols=4)

    cards = visuals.get("overview_cards", [])[:6]
    headline = _summary_headline(data, lang)
    align = _align(lang)
    _add_text(slide, headline, 0.78, 3.05, 11.8, 0.75, 25, COLORS["dark"], bold=True, align=align)

    body = [
        _summary_bullet_from_card(card, lang) for card in cards[:4]
    ]
    if job.get("status") != "completed":
        body.append(t["partial"])
    _bullet_list(slide, body, 0.95, 4.25, 11.2, 1.65, lang, font_size=15)

    _footer(slide, t["source_note"], lang)


def _add_kpi_snapshot(prs: Presentation, cards: list[dict[str, Any]], lang: str) -> None:
    title = TEXT[lang]["kpi_snapshot"]
    slide = _content_slide(prs, title, lang)
    if not cards:
        _empty(slide, TEXT[lang]["no_data"], lang)
        return
    items = [(_label(card.get("label"), lang), str(card.get("value") or "-")) for card in cards[:8]]
    _metric_tiles(slide, items, 0.68, 1.35, lang, cols=4, tile_h=1.25)
    _footer(slide, TEXT[lang]["source_note"], lang)


def _add_ads_trend(prs: Presentation, ads: dict[str, Any], lang: str) -> None:
    slide = _content_slide(prs, TEXT[lang]["ads_trend"], lang)
    trend = ads.get("trend", [])
    cards = ads.get("cards", [])[:4]
    _metric_tiles(slide, [(_label(c.get("label"), lang), str(c.get("value") or "-")) for c in cards], 0.68, 1.18, lang, cols=4, tile_h=0.96)
    if trend:
        _add_line_chart(
            slide,
            trend,
            [("spend", TEXT[lang]["spend"]), ("clicks", TEXT[lang]["clicks"]), ("reach", TEXT[lang]["reach"])],
            0.78,
            2.45,
            11.95,
            3.95,
            lang,
        )
    else:
        _empty(slide, TEXT[lang]["no_data"], lang)
    _footer(slide, TEXT[lang]["source_note"], lang)


def _add_campaigns(prs: Presentation, ads: dict[str, Any], lang: str) -> None:
    slide = _content_slide(prs, TEXT[lang]["campaigns"], lang)
    campaigns = ads.get("campaigns", [])[:8]
    _add_bar_chart(
        slide,
        campaigns,
        value_key="spend",
        label_key="name",
        x=0.78,
        y=1.3,
        w=7.1,
        h=4.95,
        lang=lang,
    )
    rows = []
    for item in campaigns[:6]:
        rows.append(
            [
                _clean(item.get("name", ""))[:32],
                str(item.get("spend_text") or "-"),
                str(item.get("reach_text") or "-"),
                str(item.get("ctr_text") or "-"),
            ]
        )
    headers = [TEXT[lang]["campaign"], TEXT[lang]["spend"], TEXT[lang]["reach"], TEXT[lang]["ctr"]]
    _mini_table(slide, headers, rows, 8.15, 1.3, 4.45, 4.95, lang)
    _footer(slide, TEXT[lang]["source_note"], lang)


def _add_performance_funnel(prs: Presentation, ads: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    slide = _content_slide(prs, t["funnel"], lang)
    totals = ads.get("totals") or {}
    reach = _to_num(totals.get("reach"))
    impressions = _to_num(totals.get("impressions"))
    clicks = _to_num(totals.get("clicks"))
    spend = _to_num(totals.get("spend"))
    frequency = impressions / reach if reach else 0

    pairs = [
        {"label": t["reach"], "value": reach},
        {"label": t["impressions"], "value": impressions},
        {"label": t["clicks"], "value": clicks},
    ]
    _add_bar_chart_from_pairs(slide, pairs, 0.78, 1.34, 6.8, 4.85, lang, series_label=t["value"], color=COLORS["olive"])

    rows = [
        [t["spend"], _fmt_money(spend)],
        [t["frequency"], _fmt_ratio(frequency)],
        [t["ctr"], _fmt_percent(totals.get("ctr"))],
        [t["cpc"], _fmt_money(totals.get("cpc"))],
        ["CPM", _fmt_money(totals.get("cpm"))],
        ["Link clicks", _fmt_int(totals.get("link_clicks"))],
    ]
    _mini_table(slide, [t["metric"], t["value"]], rows, 8.05, 1.34, 4.45, 4.85, lang)
    _footer(slide, t["source_note"], lang)


def _add_daily_efficiency(prs: Presentation, ads: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    slide = _content_slide(prs, t["daily_efficiency"], lang)
    trend = ads.get("trend", [])
    rows = []
    for row in trend:
        impressions = _to_num(row.get("impressions"))
        clicks = _to_num(row.get("clicks"))
        spend = _to_num(row.get("spend"))
        rows.append(
            {
                "date": str(row.get("date") or "")[5:],
                "ctr": (clicks / impressions * 100) if impressions else 0,
                "cpc": (spend / clicks) if clicks else 0,
                "clicks": clicks,
                "spend": spend,
            }
        )

    if not rows:
        _empty(slide, t["no_data"], lang)
        _footer(slide, t["source_note"], lang)
        return

    best_ctr = max(rows, key=lambda item: item["ctr"])
    paid_click_days = [row for row in rows if row["clicks"]]
    best_cpc = min(paid_click_days, key=lambda item: item["cpc"]) if paid_click_days else rows[0]
    avg_ctr = sum(row["ctr"] for row in rows) / len(rows)
    avg_cpc = sum(row["spend"] for row in rows) / sum(row["clicks"] for row in rows) if sum(row["clicks"] for row in rows) else 0
    tiles = [
        (_term(lang, "Best CTR day", "أفضل يوم CTR"), f"{best_ctr['date']} | {_fmt_percent(best_ctr['ctr'])}"),
        (_term(lang, "Lowest CPC day", "أقل يوم CPC"), f"{best_cpc['date']} | {_fmt_money(best_cpc['cpc'])}"),
        (_term(lang, "Avg CTR", "متوسط CTR"), _fmt_percent(avg_ctr)),
        (_term(lang, "Avg CPC", "متوسط CPC"), _fmt_money(avg_cpc)),
    ]
    _metric_tiles(slide, tiles, 0.68, 1.18, lang, cols=4, tile_h=0.9)

    categories = [row["date"] for row in rows]
    _add_text(slide, "CTR by day" if lang == "en" else "CTR حسب اليوم", 0.82, 2.28, 5.5, 0.28, 12, COLORS["dark"], bold=True, align=_align(lang))
    _add_line_chart_values(slide, categories, [(t["ctr"], [row["ctr"] for row in rows], COLORS["lime"])], 0.78, 2.58, 5.8, 3.6, lang, number_format="0")
    _add_text(slide, "CPC by day" if lang == "en" else "CPC حسب اليوم", 6.98, 2.28, 5.5, 0.28, 12, COLORS["dark"], bold=True, align=_align(lang))
    _add_line_chart_values(slide, categories, [(t["cpc"], [row["cpc"] for row in rows], COLORS["olive"])], 6.86, 2.58, 5.82, 3.6, lang, number_format="0.00")
    _footer(slide, t["source_note"], lang)


def _add_campaign_efficiency(prs: Presentation, ads: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    slide = _content_slide(prs, t["campaign_efficiency"], lang)
    campaigns = sorted(ads.get("campaigns", []), key=lambda row: _to_num(row.get("clicks")), reverse=True)[:8]
    if not campaigns:
        _empty(slide, t["no_data"], lang)
        _footer(slide, t["source_note"], lang)
        return

    pairs = [{"label": _clean(str(row.get("name") or ""))[:30], "value": _to_num(row.get("clicks"))} for row in campaigns]
    _add_bar_chart_from_pairs(slide, pairs, 0.78, 1.32, 6.45, 4.95, lang, series_label=t["clicks"], color=COLORS["lime"])

    table_rows = []
    for row in campaigns[:7]:
        spend = _to_num(row.get("spend"))
        clicks = _to_num(row.get("clicks"))
        impressions = _to_num(row.get("impressions"))
        ctr = (clicks / impressions * 100) if impressions else _to_num(str(row.get("ctr_text") or "").replace("%", ""))
        cpc = spend / clicks if clicks else 0
        table_rows.append(
            [
                _clean(str(row.get("name") or ""))[:26],
                str(row.get("clicks_text") or _fmt_int(clicks)),
                _fmt_percent(ctr),
                _fmt_money(cpc),
            ]
        )
    _mini_table(slide, [t["campaign"], t["clicks"], t["ctr"], t["cpc"]], table_rows, 7.5, 1.32, 5.15, 4.95, lang)
    _footer(slide, t["source_note"], lang)


def _has_platform_comparison(platform_results: dict[str, Any]) -> bool:
    facebook = platform_results.get("facebook") or {}
    instagram = platform_results.get("instagram") or {}
    return bool(facebook.get("has_data") and instagram.get("has_data"))


def _add_platform_comparison(prs: Presentation, platform_results: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    slide = _content_slide(prs, t["platform_comparison"], lang)
    facebook = _platform_metric_map(platform_results.get("facebook") or {})
    instagram = _platform_metric_map(platform_results.get("instagram") or {})
    metrics = [
        ("reach", t["reach"]),
        ("views", _term(lang, "Views", "المشاهدات")),
        ("link_clicks", _term(lang, "Link clicks", "نقرات الروابط")),
        ("content_interactions", _term(lang, "Interactions", "التفاعلات")),
    ]

    categories: list[str] = []
    facebook_share: list[float] = []
    instagram_share: list[float] = []
    table_rows: list[list[str]] = []
    for key, label in metrics:
        fb_value = _to_num(facebook.get(key))
        ig_value = _to_num(instagram.get(key))
        total = fb_value + ig_value
        if not total:
            continue
        categories.append(label)
        facebook_share.append(fb_value / total * 100)
        instagram_share.append(ig_value / total * 100)
        winner = t["facebook"] if fb_value >= ig_value else t["instagram"]
        table_rows.append([label, _fmt_compact(fb_value), _fmt_compact(ig_value), winner])

    if not categories:
        _empty(slide, t["no_data"], lang)
        _footer(slide, t["source_note"], lang)
        return

    _add_column_chart(
        slide,
        categories,
        [
            (t["facebook"], facebook_share, COLORS["dark"]),
            (t["instagram"], instagram_share, COLORS["lime"]),
        ],
        0.78,
        1.34,
        6.15,
        4.85,
        lang,
        chart_type=XL_CHART_TYPE.COLUMN_CLUSTERED,
        percent_axis=True,
    )
    _mini_table(slide, [t["metric"], t["facebook"], t["instagram"], t["winner"]], table_rows, 7.22, 1.34, 5.35, 4.85, lang)
    _footer(slide, t["source_note"], lang)


def _add_platform_results(prs: Presentation, platform: dict[str, Any], title: str, lang: str) -> None:
    slide = _content_slide(prs, title, lang)
    cards = platform.get("cards", [])
    if not cards:
        _empty(slide, TEXT[lang]["no_data"], lang)
        return
    items = []
    for card in cards[:6]:
        label = card.get("arabic_label") if lang == "ar" else card.get("label")
        items.append((_clean(str(label or "")), str(card.get("value_text") or "-")))
    _metric_tiles(slide, items, 0.68, 1.24, lang, cols=3, tile_h=1.42)
    sources = [_clean(str(card.get("source") or "")) for card in cards[:4] if card.get("source")]
    if sources:
        _bullet_list(slide, sources[:4], 0.86, 5.85, 11.6, 0.72, lang, font_size=11, color=COLORS["muted"])


def _add_content_mix(prs: Presentation, content: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    slide = _content_slide(prs, t["content_mix"], lang)
    stats = _content_platform_stats(content)
    pairs = [
        {"label": t["facebook"], "value": stats["facebook"]["items"]},
        {"label": t["instagram"], "value": stats["instagram"]["items"]},
    ]
    _add_bar_chart_from_pairs(slide, pairs, 0.78, 1.38, 5.55, 4.7, lang, series_label=t["content_items"], color=COLORS["olive"])

    table_rows = []
    for key in ("facebook", "instagram"):
        item = stats[key]
        table_rows.append(
            [
                t[key],
                _fmt_int(item["items"]),
                _fmt_int(item["interactions"]),
                _fmt_int(item["comments"]),
                _fmt_int(item["likes"]),
            ]
        )
    headers = [
        _term(lang, "Platform", "المنصة"),
        t["content_items"],
        _term(lang, "Top interactions", "أعلى تفاعل"),
        t["comments"],
        _term(lang, "Likes", "الإعجابات"),
    ]
    _mini_table(slide, headers, table_rows, 6.72, 1.38, 5.85, 1.8, lang)

    top_items = sorted(content.get("top_items", []), key=lambda row: _to_num(row.get("interactions")), reverse=True)[:3]
    example_rows = [
        [
            _clean(str(row.get("platform") or "")).title(),
            _clean(str(row.get("text") or ""))[:54],
            str(row.get("interactions_text") or _fmt_int(row.get("interactions"))),
        ]
        for row in top_items
    ]
    _mini_table(slide, [_term(lang, "Platform", "المنصة"), TEXT[lang]["examples"], _term(lang, "Interactions", "التفاعلات")], example_rows, 6.72, 3.58, 5.85, 2.5, lang)
    _footer(slide, t["source_note"], lang)


def _add_content(prs: Presentation, content: dict[str, Any], lang: str) -> None:
    slide = _content_slide(prs, TEXT[lang]["content"], lang)
    cards = content.get("cards", [])
    _metric_tiles(slide, [(_label(c.get("label"), lang), str(c.get("value") or "-")) for c in cards], 0.68, 1.18, lang, cols=3, tile_h=1.0)
    items = content.get("top_items", [])[:6]
    rows = []
    for item in items:
        rows.append(
            [
                _clean(str(item.get("platform") or "")).title(),
                _clean(str(item.get("text") or ""))[:58],
                str(item.get("interactions_text") or "-"),
                str(item.get("comments_text") or "-"),
            ]
        )
    headers = ["Platform", "Content" if lang == "en" else "المحتوى", "Interactions" if lang == "en" else "التفاعل", TEXT[lang]["comments"]]
    _mini_table(slide, headers, rows, 0.78, 2.65, 11.9, 3.75, lang)
    _footer(slide, TEXT[lang]["source_note"], lang)


def _add_organic(prs: Presentation, organic: dict[str, Any], lang: str) -> None:
    slide = _content_slide(prs, TEXT[lang]["organic"], lang)
    rows = organic.get("top_metrics", [])[:8]
    _add_bar_chart(
        slide,
        rows,
        value_key="value",
        label_key="title",
        x=0.78,
        y=1.28,
        w=7.7,
        h=5.0,
        lang=lang,
    )
    table_rows = [[_clean(str(r.get("source", ""))).title(), _clean(str(r.get("title", "")))[:32], str(r.get("value_text", "-"))] for r in rows[:7]]
    _mini_table(slide, ["Source", "Metric", "Value"], table_rows, 8.72, 1.28, 3.95, 5.0, lang)
    _footer(slide, TEXT[lang]["source_note"], lang)


def _add_engagement(prs: Presentation, engagement: dict[str, Any], lang: str) -> None:
    slide = _content_slide(prs, TEXT[lang]["engagement"], lang)
    cards = engagement.get("cards", [])
    _metric_tiles(slide, [(_label(c.get("label"), lang), str(c.get("value") or "-")) for c in cards[:6]], 0.68, 1.18, lang, cols=3, tile_h=1.05)

    examples = []
    for item in (engagement.get("facebook_comments", []) + engagement.get("instagram_comments", []))[:3]:
        text = _clean(str(item.get("text") or ""))
        if text:
            examples.append(text[:105])
    for item in engagement.get("messages", [])[:3]:
        text = _clean(str(item.get("text") or ""))
        if text:
            examples.append(text[:105])

    _add_text(slide, TEXT[lang]["examples"], 0.82, 4.65, 11.7, 0.35, 17, COLORS["dark"], bold=True, align=_align(lang))
    if examples:
        _bullet_list(slide, examples[:5], 0.95, 5.05, 11.3, 1.08, lang, font_size=13)
    else:
        _add_text(slide, TEXT[lang]["no_data"], 0.95, 5.1, 11.0, 0.5, 15, COLORS["muted"], align=_align(lang))
    _footer(slide, TEXT[lang]["source_note"], lang)


def _add_engagement_breakdown(prs: Presentation, engagement: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    slide = _content_slide(prs, t["engagement_breakdown"], lang)
    cards = engagement.get("cards", [])
    pairs = []
    for card in cards:
        value = _to_num(card.get("value"))
        if value:
            pairs.append({"label": _label(card.get("label"), lang), "value": value})

    if not pairs:
        _empty(slide, t["no_data"], lang)
        _footer(slide, t["source_note"], lang)
        return

    _add_bar_chart_from_pairs(slide, pairs[:8], 0.78, 1.32, 7.05, 4.95, lang, series_label=t["value"], color=COLORS["dark"])
    total_conversations = len(engagement.get("conversations", []))
    total_messages = len(engagement.get("messages", []))
    msg_per_conversation = total_messages / total_conversations if total_conversations else 0
    rows = [
        [t["conversations"], _fmt_int(total_conversations)],
        [t["messages"], _fmt_int(total_messages)],
        [_term(lang, "Messages / conversation", "رسائل / محادثة"), _fmt_ratio(msg_per_conversation)],
        [_term(lang, "Comment samples", "عينات تعليقات"), _fmt_int(len(engagement.get("facebook_comments", [])) + len(engagement.get("instagram_comments", [])))],
    ]
    _mini_table(slide, [t["metric"], t["value"]], rows, 8.22, 1.32, 4.35, 3.0, lang)
    note = _term(
        lang,
        "Use repeated questions from comments and inbox threads as the next content brief.",
        "حوّل الأسئلة المتكررة في التعليقات والرسائل إلى أفكار محتوى وعروض أوضح.",
    )
    _add_text(slide, note, 8.28, 4.72, 4.2, 0.85, 14, COLORS["dark"], bold=True, align=_align(lang))
    _footer(slide, t["source_note"], lang)


def _add_whatsapp(prs: Presentation, whatsapp: dict[str, Any], lang: str) -> None:
    slide = _content_slide(prs, TEXT[lang]["whatsapp"], lang)
    cards = whatsapp.get("cards", [])
    _metric_tiles(slide, [(_label(c.get("label"), lang), str(c.get("value") or "-")) for c in cards], 0.68, 1.18, lang, cols=4, tile_h=1.15)
    templates = whatsapp.get("templates", [])[:6]
    rows = [[_clean(str(t.get("name", "")))[:34], str(t.get("status") or "-"), str(t.get("category") or "-"), str(t.get("language") or "-")] for t in templates]
    if rows:
        _mini_table(slide, ["Template", "Status", "Category", "Lang"], rows, 0.78, 3.0, 11.9, 3.05, lang)
    else:
        _empty(slide, TEXT[lang]["no_data"], lang, y=3.0)
    _footer(slide, TEXT[lang]["source_note"], lang)


def _add_recommendations(prs: Presentation, data: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    slide = _content_slide(prs, t["recommendations"], lang)
    bullets = [t["recommendation_1"], t["recommendation_2"], t["recommendation_3"]]
    if data["visuals"].get("error_count", 0):
        bullets.append(t["recommendation_4"])
    _numbered_blocks(slide, bullets, lang)


def _add_data_volume(prs: Presentation, data: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    slide = _content_slide(prs, t["data_volume"], lang)
    totals = data.get("totals", {})
    rows = sorted(totals.items(), key=lambda item: _to_num(item[1]), reverse=True)[:10]
    if not rows:
        _empty(slide, t["no_data"], lang)
        _footer(slide, t["source_note"], lang)
        return

    pairs = [{"label": str(key).replace("_", " ").title()[:30], "value": _to_num(value)} for key, value in rows]
    _add_bar_chart_from_pairs(slide, pairs, 0.78, 1.3, 7.05, 5.0, lang, series_label=t["rows"], color=COLORS["olive"])
    raw_rows = sorted(data.get("raw", []), key=lambda row: _to_num(row.get("call_count")), reverse=True)[:8]
    table_rows = [[_clean(str(row.get("source") or "")).replace("_", " ").title()[:32], _fmt_int(row.get("call_count"))] for row in raw_rows]
    _mini_table(slide, [_term(lang, "Raw source", "مصدر الخام"), t["raw_calls"]], table_rows, 8.18, 1.3, 4.4, 5.0, lang)
    _footer(slide, t["source_note"], lang)


def _add_coverage(prs: Presentation, data: dict[str, Any], lang: str) -> None:
    t = TEXT[lang]
    slide = _content_slide(prs, t["coverage"], lang)
    totals = data.get("totals", {})
    rows = []
    for key, value in sorted(totals.items(), key=lambda item: item[0])[:18]:
        rows.append([key.replace("_", " ").title(), _fmt_int(value)])
    _mini_table(slide, ["Dataset", t["rows"]], rows[:12], 0.78, 1.3, 5.8, 4.9, lang)
    raw_rows = data.get("raw", [])
    raw_table = [[_clean(str(row.get("source", "")))[:36], _fmt_int(row.get("call_count", 0))] for row in raw_rows[:12]]
    _mini_table(slide, ["Raw source", t["raw_calls"]], raw_table, 6.92, 1.3, 5.75, 4.9, lang)
    _footer(slide, t["source_note"], lang)


def _blank_slide(prs: Presentation, bg_hex: str = "FFFFFF"):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.background.fill
    bg.solid()
    bg.fore_color.rgb = _rgb(bg_hex)
    return slide


def _content_slide(prs: Presentation, title: str, lang: str):
    slide = _blank_slide(prs, COLORS["cream"])
    _add_logo(slide, 12.02, 0.28, 0.62)
    x = 0.78
    w = 10.9
    _add_text(slide, title, x, 0.42, w, 0.52, 25, COLORS["dark"], bold=True, align=_align(lang))
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.66), Inches(1.02), Inches(12.0), Inches(0.03))
    line.fill.solid()
    line.fill.fore_color.rgb = _rgb(COLORS["lime"])
    line.line.fill.background()
    return slide


def _add_logo(slide, x: float, y: float, w: float, dark_bg: bool = False) -> None:
    if LOGO_PATH.exists():
        slide.shapes.add_picture(str(LOGO_PATH), Inches(x), Inches(y), width=Inches(w))
    else:
        _add_text(slide, BRAND_NAME, x, y, w + 0.8, 0.35, 15, COLORS["cream"] if dark_bg else COLORS["dark"], bold=True)


def _add_text(
    slide,
    text: str,
    x: float,
    y: float,
    w: float,
    h: float,
    size: int,
    color: str,
    *,
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    font: str = "Arial",
):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = shape.text_frame
    tf.clear()
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = valign
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    if align == PP_ALIGN.RIGHT and _has_arabic(text):
        _set_rtl(p)
    run = p.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = _rgb(color)
    return shape


def _metric_tiles(slide, items: list[tuple[str, str]], x: float, y: float, lang: str, *, cols: int = 4, tile_h: float = 1.18) -> None:
    gap = 0.18
    total_w = 12.0
    tile_w = (total_w - gap * (cols - 1)) / cols
    for idx, (label, value) in enumerate(items):
        row = idx // cols
        col = idx % cols
        left = x + col * (tile_w + gap)
        top = y + row * (tile_h + gap)
        fill = COLORS["dark"] if idx == 0 else COLORS["soft"]
        ink = COLORS["lime"] if idx == 0 else COLORS["dark"]
        label_color = COLORS["cream"] if idx == 0 else COLORS["muted"]
        box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(tile_w), Inches(tile_h))
        box.fill.solid()
        box.fill.fore_color.rgb = _rgb(fill)
        box.line.color.rgb = _rgb(COLORS["line"])
        align = _align(lang)
        _add_text(slide, label, left + 0.16, top + 0.14, tile_w - 0.32, 0.24, 9 if len(label) > 22 else 11, label_color, bold=True, align=align)
        _add_text(slide, value, left + 0.16, top + 0.47, tile_w - 0.32, 0.4, 20 if len(value) < 9 else 16, ink, bold=True, align=align)


def _bullet_list(slide, items: list[str], x: float, y: float, w: float, h: float, lang: str, *, font_size: int = 15, color: str = COLORS["dark"]) -> None:
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = _align(lang)
        if lang == "ar":
            _set_rtl(p)
        p.level = 0
        run = p.add_run()
        run.text = f"{'• ' if lang == 'en' else ''}{_clean(item)}"
        run.font.name = "Arial"
        run.font.size = Pt(font_size)
        run.font.color.rgb = _rgb(color)


def _numbered_blocks(slide, items: list[str], lang: str) -> None:
    for idx, item in enumerate(items[:4]):
        y = 1.42 + idx * 1.22
        num_x = 0.85 if lang == "en" else 11.62
        text_x = 1.55 if lang == "en" else 0.9
        bubble = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(num_x), Inches(y), Inches(0.48), Inches(0.48))
        bubble.fill.solid()
        bubble.fill.fore_color.rgb = _rgb(COLORS["lime"])
        bubble.line.fill.background()
        _add_text(slide, str(idx + 1), num_x, y + 0.08, 0.48, 0.28, 13, COLORS["dark"], bold=True, align=PP_ALIGN.CENTER)
        _add_text(slide, item, text_x, y - 0.02, 10.45, 0.9, 15, COLORS["dark"], bold=True, align=_align(lang))


def _mini_table(slide, headers: list[str], rows: list[list[str]], x: float, y: float, w: float, h: float, lang: str) -> None:
    rows = rows or []
    table_rows = max(2, len(rows) + 1)
    table = slide.shapes.add_table(table_rows, len(headers), Inches(x), Inches(y), Inches(w), Inches(h)).table
    for col in range(len(headers)):
        table.columns[col].width = Inches(w / len(headers))
    for col, header in enumerate(headers):
        cell = table.cell(0, col)
        cell.fill.solid()
        cell.fill.fore_color.rgb = _rgb(COLORS["dark"])
        _cell_text(cell, _clean(header), 10, COLORS["lime"], bold=True, lang=lang)
    for row_idx in range(1, table_rows):
        source = rows[row_idx - 1] if row_idx - 1 < len(rows) else [""] * len(headers)
        for col, value in enumerate(source[: len(headers)]):
            cell = table.cell(row_idx, col)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(COLORS["white"] if row_idx % 2 else COLORS["soft"])
            _cell_text(cell, _clean(str(value)), 8 if len(str(value)) > 34 else 9, COLORS["dark"], lang=lang)


def _cell_text(cell, text: str, size: int, color: str, *, bold: bool = False, lang: str = "en") -> None:
    tf = cell.text_frame
    tf.clear()
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.04)
    tf.margin_bottom = Inches(0.04)
    p = tf.paragraphs[0]
    p.alignment = _align(lang)
    if lang == "ar":
        _set_rtl(p)
    run = p.add_run()
    run.text = text
    run.font.name = "Arial"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = _rgb(color)


def _add_line_chart(slide, rows: list[dict[str, Any]], series: list[tuple[str, str]], x: float, y: float, w: float, h: float, lang: str) -> None:
    chart_data = CategoryChartData()
    chart_data.categories = [str(row.get("date", ""))[5:] for row in rows]
    for key, label in series:
        values = [float(row.get(key) or 0) for row in rows]
        if any(values):
            chart_data.add_series(label, values)
    if not chart_data._series:
        _empty(slide, TEXT[lang]["no_data"], lang, y=y)
        return
    chart = slide.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(x), Inches(y), Inches(w), Inches(h), chart_data).chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    for idx, ser in enumerate(chart.series):
        ser.format.line.color.rgb = _rgb([COLORS["lime"], COLORS["olive"], COLORS["dark"]][idx % 3])
        ser.format.line.width = Pt(2.25)
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = _rgb([COLORS["lime"], COLORS["olive"], COLORS["dark"]][idx % 3])
    _style_chart(chart)


def _add_bar_chart(slide, rows: list[dict[str, Any]], value_key: str, label_key: str, x: float, y: float, w: float, h: float, lang: str) -> None:
    if not rows:
        _empty(slide, TEXT[lang]["no_data"], lang, y=y)
        return
    chart_data = CategoryChartData()
    chart_data.categories = [_clean(str(row.get(label_key) or ""))[:28] for row in rows]
    chart_data.add_series(TEXT[lang]["spend"] if value_key == "spend" else "Value", [float(row.get(value_key) or 0) for row in rows])
    chart = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), chart_data).chart
    chart.has_legend = False
    chart.series[0].format.fill.solid()
    chart.series[0].format.fill.fore_color.rgb = _rgb(COLORS["olive"])
    _style_chart(chart)


def _add_bar_chart_from_pairs(
    slide,
    rows: list[dict[str, Any]],
    x: float,
    y: float,
    w: float,
    h: float,
    lang: str,
    *,
    series_label: str,
    color: str,
) -> None:
    rows = [row for row in rows if _to_num(row.get("value"))]
    if not rows:
        _empty(slide, TEXT[lang]["no_data"], lang, y=y)
        return
    chart_data = CategoryChartData()
    chart_data.categories = [_clean(str(row.get("label") or ""))[:28] for row in rows]
    chart_data.add_series(series_label, [_to_num(row.get("value")) for row in rows])
    chart = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), chart_data).chart
    chart.has_legend = False
    chart.series[0].format.fill.solid()
    chart.series[0].format.fill.fore_color.rgb = _rgb(color)
    _style_chart(chart)


def _add_line_chart_values(
    slide,
    categories: list[str],
    series: list[tuple[str, list[float], str]],
    x: float,
    y: float,
    w: float,
    h: float,
    lang: str,
    *,
    number_format: str | None = None,
) -> None:
    chart_data = CategoryChartData()
    chart_data.categories = categories
    active_series = [(label, values, color) for label, values, color in series if any(_to_num(value) for value in values)]
    for label, values, _color in active_series:
        chart_data.add_series(label, [_to_num(value) for value in values])
    if not active_series:
        _empty(slide, TEXT[lang]["no_data"], lang, y=y)
        return
    chart = slide.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(x), Inches(y), Inches(w), Inches(h), chart_data).chart
    chart.has_legend = False
    for idx, ser in enumerate(chart.series):
        color = active_series[idx][2]
        ser.format.line.color.rgb = _rgb(color)
        ser.format.line.width = Pt(2)
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = _rgb(color)
    _style_chart(chart)
    if number_format:
        try:
            chart.value_axis.tick_labels.number_format = number_format
        except Exception:
            pass


def _add_column_chart(
    slide,
    categories: list[str],
    series: list[tuple[str, list[float], str]],
    x: float,
    y: float,
    w: float,
    h: float,
    lang: str,
    *,
    chart_type=XL_CHART_TYPE.COLUMN_CLUSTERED,
    percent_axis: bool = False,
) -> None:
    active_series = [(label, values, color) for label, values, color in series if any(_to_num(value) for value in values)]
    if not categories or not active_series:
        _empty(slide, TEXT[lang]["no_data"], lang, y=y)
        return
    chart_data = CategoryChartData()
    chart_data.categories = categories
    for label, values, _color in active_series:
        chart_data.add_series(label, [_to_num(value) for value in values])
    chart = slide.shapes.add_chart(chart_type, Inches(x), Inches(y), Inches(w), Inches(h), chart_data).chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    for idx, ser in enumerate(chart.series):
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = _rgb(active_series[idx][2])
    _style_chart(chart)
    if percent_axis:
        try:
            chart.value_axis.maximum_scale = 100
            chart.value_axis.minimum_scale = 0
        except Exception:
            pass


def _style_chart(chart) -> None:
    try:
        chart.category_axis.tick_labels.font.size = Pt(8)
        chart.value_axis.tick_labels.font.size = Pt(8)
        chart.value_axis.major_gridlines.format.line.color.rgb = _rgb(COLORS["line"])
    except Exception:
        return


def _accent_ribbon(slide, x: float, y: float, w: float, h: float) -> None:
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(COLORS["lime"])
    shape.line.fill.background()
    slash = slide.shapes.add_shape(MSO_SHAPE.PARALLELOGRAM, Inches(9.6), Inches(y - 0.28), Inches(2.1), Inches(h + 0.58))
    slash.fill.solid()
    slash.fill.fore_color.rgb = _rgb(COLORS["olive"])
    slash.line.fill.background()


def _empty(slide, text: str, lang: str, y: float = 2.5) -> None:
    _add_text(slide, text, 1.0, y, 11.3, 0.6, 17, COLORS["muted"], align=_align(lang))


def _footer(slide, text: str, lang: str) -> None:
    _add_text(slide, text, 0.75, 6.95, 11.85, 0.25, 8, COLORS["muted"], align=_align(lang))


def _summary_headline(data: dict[str, Any], lang: str) -> str:
    ads = data["visuals"].get("ads", {})
    totals = ads.get("totals", {})
    spend = totals.get("spend", 0)
    clicks = totals.get("clicks", 0)
    content_count = data["visuals"].get("content", {}).get("totals", {}).get("items", 0)
    if lang == "ar":
        return f"{_fmt_int(clicks)} نقرة، {content_count} قطعة محتوى، وإنفاق {_fmt_money(spend)}."
    return f"{_fmt_int(clicks)} clicks, {content_count} content items, {_fmt_money(spend)} tracked spend."


def _summary_bullet_from_card(card: dict[str, Any], lang: str) -> str:
    return f"{_label(card.get('label'), lang)}: {card.get('value')}"


def _has_ads_data(ads: dict[str, Any]) -> bool:
    totals = ads.get("totals") or {}
    return bool(ads.get("trend") or ads.get("campaigns") or any(float(totals.get(k) or 0) for k in ("spend", "impressions", "reach", "clicks")))


def _has_engagement_data(engagement: dict[str, Any]) -> bool:
    return any(engagement.get(key) for key in ("facebook_comments", "instagram_comments", "messages", "conversations"))


def _has_whatsapp_data(whatsapp: dict[str, Any]) -> bool:
    return any(whatsapp.get(key) for key in ("templates", "messages", "analytics")) or any(_to_num(card.get("value")) for card in whatsapp.get("cards", []))


def _platform_metric_map(platform: dict[str, Any]) -> dict[str, float]:
    values: dict[str, float] = {}
    for card in platform.get("cards", []):
        key = str(card.get("key") or "")
        if key:
            values[key] = _to_num(card.get("value"))
    for key, value in (platform.get("ads_values") or {}).items():
        values.setdefault(str(key), _to_num(value))
    metric_values = platform.get("metric_values") or platform.get("organic_values") or {}
    for key, value in metric_values.items():
        values.setdefault(str(key), _to_num(value))
    if "content_interactions" not in values:
        values["content_interactions"] = values.get("total_interactions", values.get("page_post_engagements", 0))
    if "views" not in values:
        values["views"] = values.get("page_media_view", 0)
    return values


def _content_platform_stats(content: dict[str, Any]) -> dict[str, dict[str, float]]:
    totals = content.get("totals") or {}
    stats = {
        "facebook": {"items": _to_num(totals.get("facebook_posts")), "interactions": 0.0, "comments": 0.0, "likes": 0.0},
        "instagram": {"items": _to_num(totals.get("instagram_media")), "interactions": 0.0, "comments": 0.0, "likes": 0.0},
    }
    for item in content.get("top_items", []):
        platform = str(item.get("platform") or "").lower()
        if platform not in stats:
            stats[platform] = {"items": 0.0, "interactions": 0.0, "comments": 0.0, "likes": 0.0}
        stats[platform]["interactions"] += _to_num(item.get("interactions"))
        stats[platform]["comments"] += _to_num(item.get("comments_text"))
        stats[platform]["likes"] += _to_num(item.get("likes_text"))
    return stats


def _term(lang: str, en: str, ar: str) -> str:
    return ar if lang == "ar" else en


def _label(label: Any, lang: str) -> str:
    label_text = str(label or "")
    return LABELS.get(lang, {}).get(label_text, label_text)


def _align(lang: str):
    return PP_ALIGN.RIGHT if lang == "ar" else PP_ALIGN.LEFT


def _has_arabic(value: str) -> bool:
    return any("\u0600" <= char <= "\u06ff" for char in value)


def _set_rtl(paragraph) -> None:
    paragraph._p.get_or_add_pPr().set("rtl", "1")


def _rgb(hex_value: str) -> RGBColor:
    clean = hex_value.strip().lstrip("#")
    return RGBColor(int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))


def _fmt_int(value: Any) -> str:
    return f"{round(_to_num(value)):,}"


def _fmt_money(value: Any) -> str:
    return f"{_to_num(value):,.2f}"


def _fmt_ratio(value: Any) -> str:
    return f"{_to_num(value):,.2f}"


def _fmt_percent(value: Any) -> str:
    return f"{_to_num(value):,.2f}%"


def _fmt_compact(value: Any) -> str:
    num = _to_num(value)
    abs_num = abs(num)
    if abs_num >= 1_000_000:
        return f"{num / 1_000_000:.1f}M"
    if abs_num >= 1_000:
        return f"{num / 1_000:.1f}K"
    if num.is_integer():
        return _fmt_int(num)
    return f"{num:,.2f}"


def _to_num(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    if isinstance(value, str):
        value = value.replace(",", "").replace("%", "")
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _safe_filename(value: str) -> str:
    value = _clean(value)
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_")
    return value or "report"


def _clean(value: str) -> str:
    value = (value or "").replace("\r", " ").replace("\n", " ")
    value = re.sub(r"\s+", " ", value).strip()
    if any(token in value for token in ("Ø", "Ù", "â€", "ï¿½")):
        try:
            fixed = value.encode("latin1", errors="ignore").decode("utf-8", errors="ignore")
            if fixed.strip():
                value = fixed
        except UnicodeError:
            pass
    return value
