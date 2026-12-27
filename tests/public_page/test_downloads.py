"""The downloads of the site: what the page links, what is copied, and what stops the command."""

from contextlib import nullcontext
from urllib.parse import unquote

import pytest

from public_page import __main__ as command_line
from public_page.downloads import find_downloads
from public_page.render import render
from tests.public_page.command import AS_OF, stops, write_truth
from tests.public_page.sample import download_files, sample_data
from tests.public_page.test_render import PAGES, Page

HEADINGS = {"pt": "Para baixar", "en": "Downloads"}
# What each option adds to the site.
ADDED = {
    "report": ["downloads/commercial-kpi-report_2026-04-27.xlsx"],
    "power_bi": [f"downloads/{name}" for name in ("commercial-kpi.pbix", "page-1.png", "page-2.png", "page-3.png")],
    "catalogue": ["docs/index.html"],
}
ALWAYS = ["bootstrap.LICENSE.txt", "bootstrap.min.css", "en/index.html", "index.html", "style.css"]
POWER_BI_FILES = ("commercial-kpi.pbix", "as_of.txt", "page-1.png", "page-2.png", "page-3.png")


def built(tmp_path, *options):
    """The site with these options, and its two pages."""
    sources = dict(zip(ADDED, download_files(tmp_path), strict=True))
    site = tmp_path / "site"
    chosen = {name: path if name in options else None for name, path in sources.items()}
    render(sample_data(), site, find_downloads(**chosen))
    return site, {lang: Page((site / path).read_text(encoding="utf-8")) for lang, path in PAGES.items()}


def addresses(page):
    return [value for _, attrs in page.elements for key, value in attrs.items() if key in ("href", "src")]


@pytest.mark.parametrize(
    "options", [tuple(ADDED), ("report",), ("power_bi",), ("catalogue",), ()], ids=["all", *ADDED, "none"]
)
def test_the_site_has_what_was_given_and_no_dead_link(tmp_path, options):
    site, pages = built(tmp_path, *options)

    written = sorted(path.relative_to(site).as_posix() for path in site.rglob("*") if path.is_file())
    assert written == sorted(ALWAYS + [place for option in options for place in ADDED[option]])
    for lang, page in pages.items():
        folder = (site / PAGES[lang]).parent
        linked = set()
        for address in addresses(page):
            if not address.startswith("https:"):
                target = (folder / unquote(address)).resolve()
                assert target.is_file(), address
                linked.add(target.relative_to(site.resolve()).as_posix())
        assert {place for option in options for place in ADDED[option]} <= linked
        assert (HEADINGS[lang] in page.text) == bool(options)
        assert len([attrs for attrs in page.all("ul") if attrs.get("class", "").startswith("list-group")]) == bool(
            options
        )
        assert len(page.all("img")) == (3 if "power_bi" in options else 0)


@pytest.mark.parametrize(("lang", "words"), [
    ("pt", [
        "Para baixar",
        "Relatório em Excel (.xlsx) 2 KB · dados de 27/04/2026",
        "Relatório do Power BI (.pbix) 1,5 MB · dados de 30/03/2026",
        "Abre no Power BI Desktop, sem precisar de banco de dados.",
        "Catálogo de dados",
        "1. Resultado contra a meta",
        "2. CRM contra ERP",
        "3. Posso confiar neste mês?",
    ]),
    ("en", [
        "Downloads",
        "Excel report (.xlsx) 2 KB · data of 27 April 2026",
        "Power BI report (.pbix) 1.5 MB · data of 30 March 2026",
        "It opens in Power BI Desktop, without a database.",
        "Data catalogue",
        "1. Result against target",
        "2. CRM against ERP",
        "3. Can I trust this month?",
    ]),
])  # fmt: skip
def test_the_section_follows_the_fault_table_with_sizes_and_dates(tmp_path, lang, words):
    _, pages = built(tmp_path, *ADDED)
    page = pages[lang]
    after_faults = page.text.index("Cliente mudou de território" if lang == "pt" else "Customer moved")
    places = [page.text.index(item, after_faults) for item in words]

    assert places == sorted(places)
    root = "" if lang == "pt" else "../"
    assert root + "docs/index.html" in addresses(page)
    assert all(image["alt"] and "img-fluid" in image["class"] for image in page.all("img"))


def options_for(report, power_bi, catalogue):
    return ["--report", str(report), "--power-bi", str(power_bi), "--catalogue", str(catalogue)]


@pytest.mark.parametrize("name", [*POWER_BI_FILES, "commercial-kpi-report_2026-04-27.xlsx", "static_index.html"])
def test_a_missing_file_is_named_and_nothing_is_written(tmp_path, name):
    report, power_bi, catalogue = download_files(tmp_path)
    ((power_bi if name in POWER_BI_FILES else tmp_path) / name).unlink()

    # The files are checked first: neither the truth file nor a database is needed to say this.
    stops(tmp_path / "truth.json", tmp_path / "site", name, options=options_for(report, power_bi, catalogue))


@pytest.mark.parametrize("content", ["", "27/04/2026", "2026-03-30\n2026-04-06"], ids=["empty", "other", "two"])
def test_a_bad_date_names_its_file_and_nothing_is_written(tmp_path, content):
    report, power_bi, catalogue = download_files(tmp_path)
    (power_bi / "as_of.txt").write_text(content, encoding="utf-8")

    stops(tmp_path / "truth.json", tmp_path / "site", "as_of.txt", options=options_for(report, power_bi, catalogue))


def test_the_command_puts_the_three_options_in_the_site(tmp_path, monkeypatch):
    report, power_bi, catalogue = download_files(tmp_path)
    truth = write_truth(tmp_path, {"as_of": AS_OF.isoformat(), "totals": [], "planted": []})
    monkeypatch.setattr(command_line.db, "connect", lambda **_: nullcontext())
    monkeypatch.setattr(command_line, "page_data", lambda *_: sample_data())
    site = tmp_path / "site"
    arguments = ["--truth", str(truth), "--output", str(site), *options_for(report, power_bi, catalogue)]

    assert command_line.main(arguments) == 0
    assert all((site / place).is_file() for places in ADDED.values() for place in places)
