"""Writes the page of a ``PageData``: no database, no script, nothing fetched from another server."""

import shutil
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from pipeline.labels import label
from public_page.data import FaultRow, PageData
from public_page.downloads import Downloads, links
from public_page.texts import TEXTS
from src.i18n import format_money, format_number, format_percent

PACKAGE = Path(__file__).resolve().parent
REPOSITORY = "https://github.com/Daniel-Macedo-dev/commercial-kpi-platform"
STATIC_FILES = ("bootstrap.min.css", "bootstrap.LICENSE.txt", "style.css")
PAGES = {"pt": "index.html", "en": "en/index.html"}
# Result of a fault -> the class that colours it.
RESULT_STYLES = {
    "found": "c-pass",
    "not_found": "c-fail",
    "not_planted": "text-secondary",
    "same_numbers": "c-pass",
    "different_numbers": "c-fail",
}


def _month(month: date, texts: dict[str, str]) -> str:
    return texts["month"].format(month=texts["months"].split()[month.month - 1], year=month.year)


def _day(day: date, texts: dict[str, str]) -> str:
    month_name = texts["months"].split()[day.month - 1]
    return texts["date"].format(day=day.day, month=day.month, month_name=month_name, year=day.year)


def _figures(data: PageData, lang: str) -> dict[str, dict]:
    texts = TEXTS[lang]
    figures = {}
    for code, value in data.figures.items():
        if value is None:
            shown = texts["no_target" if code in ("target", "achievement") else "no_data"]
        elif code == "achievement":
            shown = format_percent(value, lang)
        else:
            shown = format_money(value, lang)
        figures[code] = {"label": label("term", code, lang), "value": shown}
    return figures


def _fault(row: FaultRow, lang: str) -> dict[str, str]:
    texts = TEXTS[lang]
    result = f"result_{row.result}"
    if row.result == "not_planted":
        found = texts["nothing_to_find"]
        result = "result_tested_apart" if row.fault == "F4" else "result_absent"
    elif row.result in ("same_numbers", "different_numbers"):
        found = texts["nothing_to_report"]
    else:
        found = texts["found_of"].format(
            found=format_number(row.reports_found, lang), expected=format_number(row.reports_expected, lang)
        )
    return {
        "label": texts[row.fault],
        "planted": format_number(row.planted, lang),
        "found": found,
        "result": texts[result],
        "style": RESULT_STYLES[row.result],
    }


def _downloads(data: PageData, downloads: Downloads, lang: str, root: str) -> dict | None:
    """The section of downloads, or ``None`` when there is nothing to offer."""
    if not downloads.files():
        return None
    texts = TEXTS[lang]
    section = links(downloads, lang, root)
    if section["report"]:
        section["report"]["date"] = texts["data_of"].format(date=_day(data.as_of, texts))
    if section["power_bi"]:
        section["power_bi"]["date"] = texts["data_of"].format(date=_day(downloads.power_bi_as_of, texts))
    section["images"] = [
        {"src": src, "alt": texts[f"page_{number}_alt"], "caption": texts[f"page_{number}"]}
        for number, src in enumerate(section["images"], start=1)
    ]
    return section


def _context(data: PageData, lang: str, downloads: Downloads) -> dict:
    texts = TEXTS[lang]
    other = "en" if lang == "pt" else "pt"
    root = "" if lang == "pt" else "../"
    context = {
        "text": texts,
        "root": root,
        "repository": REPOSITORY,
        "other": TEXTS[other] | {"href": root + PAGES[other]},
        "alternates": [{"lang": TEXTS[code]["html_lang"], "href": root + path} for code, path in PAGES.items()],
        "as_of": texts["as_of"].format(date=_day(data.as_of, texts)),
        "faults": [_fault(row, lang) for row in data.faults],
        "month": None,
        "downloads": _downloads(data, downloads, lang, root),
    }
    if data.month is None:
        return context

    reasons = [
        {
            "label": label("reason", row.code, lang),
            "amount": format_money(row.amount, lang),
            "explained": row.code != "AMOUNT_DIFFERS",
        }
        for row in data.reasons
    ]
    totals = []
    for code, explained in (("explained_difference", True), ("unexplained_difference", False)):
        has_rows = any(row["explained"] is explained for row in reasons)
        value = _figures(data, lang)[code]["value"] if has_rows else texts["none"]
        # An unexplained amount is a warning; none, or zero, is not.
        style = "c-pass" if explained else "c-warn" if has_rows and data.figures[code] else "text-secondary"
        totals.append({"label": label("term", code, lang), "value": value, "style": style})

    achievement = data.figures["achievement"]
    month = _month(data.month, texts)
    context |= {
        "month": month,
        "crm_heading": texts["crm_heading"].format(month=month if lang == "en" else month.lower()),
        "figures": _figures(data, lang),
        "below_target": None if achievement is None else achievement < 1,
        "reasons": reasons,
        "totals": totals,
    }
    return context


def render(data: PageData, output: Path, downloads: Downloads | None = None) -> None:
    """Writes ``index.html`` (Portuguese), ``en/index.html``, the styles, their licence and *downloads* to *output*."""
    downloads = downloads or Downloads()
    environment = Environment(
        loader=FileSystemLoader(PACKAGE / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    template = environment.get_template("page.html")
    # Both pages are made before the first one is written: bad data leaves no half site.
    pages = {path: template.render(_context(data, lang, downloads)) for lang, path in PAGES.items()}

    output = Path(output)
    downloads.copy(output)
    for path, html in pages.items():
        (output / path).parent.mkdir(parents=True, exist_ok=True)
        (output / path).write_text(html, encoding="utf-8", newline="\n")
    for name in STATIC_FILES:
        shutil.copyfile(PACKAGE / "static" / name, output / name)
