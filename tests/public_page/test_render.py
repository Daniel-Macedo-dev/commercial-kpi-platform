"""What the written page says, in both languages."""

import re
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path

import pytest

from public_page.data import FaultRow, ReasonRow
from public_page.render import render
from public_page.texts import TEXTS
from tests.public_page.sample import sample_data

REPOSITORY = "https://github.com/Daniel-Macedo-dev/commercial-kpi-platform"
PAGES = {"pt": "index.html", "en": "en/index.html"}


class Page(HTMLParser):
    """The elements and the visible words of a page."""

    def __init__(self, html):
        super().__init__()
        self.elements, self.words, self.rows = [], [], []
        self.in_row = False
        self.feed(html)
        self.text = " ".join(" ".join(self.words).split())

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))
        if tag == "tr":
            self.rows.append("")
            self.in_row = True

    def handle_endtag(self, tag):
        if tag == "tr":
            self.in_row = False

    def handle_data(self, data):
        self.words.append(data)
        if self.in_row and data.strip():
            self.rows[-1] = f"{self.rows[-1]} {' '.join(data.split())}".strip()

    def all(self, tag):
        return [attrs for name, attrs in self.elements if name == tag]

    def row(self, start):
        return next(row for row in self.rows if row.startswith(start))


def pages(data, folder: Path):
    render(data, folder)
    return {lang: Page((folder / path).read_text(encoding="utf-8")) for lang, path in PAGES.items()}


@pytest.fixture
def sample(tmp_path):
    return pages(sample_data(), tmp_path)


FIRST_SCREEN = {
    "pt": [
        "Quanto vendemos de verdade em relação à meta, e por que o CRM e o ERP mostram números diferentes?",
        "Março de 2026 · fechado",
        "Venda líquida R$ 2.656,80",
        "Meta R$ 2.100,00",
        "Atingimento 91,4% abaixo da meta",
        "Venda líquida sem meta R$ 738,00",
        "O atingimento conta só as vendas que têm meta.",
        "Dados até 27/04/2026.",
        "Os dados são fictícios",
    ],
    "en": [
        "How much did we really sell against target, and why do the CRM and the ERP show different numbers?",
        "March 2026 · closed",
        "Net sales R$ 2,656.80",
        "Target R$ 2,100.00",
        "Achievement 91.4% below target",
        "Net sales without target R$ 738.00",
        "Achievement counts only sales that have a target.",
        "Data as of 27 April 2026.",
        "The data is fictitious",
    ],
}
DIFFERENCE = {
    "pt": [
        "Valor ganho no CRM R$ 4.575,00",
        "Valor faturado R$ 3.530,00",
        "CRM menos ERP R$ 1.045,00",
        "Faturado em outro mês R$ 600,00",
        "Nota cancelada R$ 300,00",
        "Só uma parte foi faturada R$ 225,00",
        "Negócio ganho sem nota R$ 400,00",
        "Nota sem negócio ganho -R$ 500,00",
        "Valor diferente, motivo desconhecido R$ 20,00",
        "Diferença explicada R$ 1.025,00",
        "Diferença sem explicação R$ 20,00",
    ],
    "en": [
        "CRM won amount R$ 4,575.00",
        "Invoiced amount R$ 3,530.00",
        "CRM minus ERP R$ 1,045.00",
        "Invoiced in another month R$ 600.00",
        "Invoice was cancelled R$ 300.00",
        "Only part was invoiced R$ 225.00",
        "Won deal without an invoice R$ 400.00",
        "Invoice without a won deal -R$ 500.00",
        "Different amount, reason unknown R$ 20.00",
        "Explained difference R$ 1,025.00",
        "Unexplained difference R$ 20.00",
    ],
}
FAULTS = {
    "pt": [
        "Arquivo uma semana atrasado 1 1 de 1 encontrada",
        "Semana reenviada com correções 1 2 de 2 encontrada",
        "Linha enviada duas vezes 1 1 de 1 encontrada",
        "Coluna trocada ou ausente 0 não havia o que encontrar testada à parte",
        "Valores em outros formatos, um ilegível 4 3 de 3 encontrada",
        "Devolução parcial e devolução sem nota 2 1 de 1 encontrada",
        "Nota cancelada depois 1 1 de 1 encontrada",
        "Cliente cadastrado duas vezes 3 2 de 2 encontrada",
        "CRM falha e repete dados 3 nada precisava ser apontado números iguais aos verdadeiros",
        "Negócio fechado na última noite do mês 1 nada precisava ser apontado números iguais aos verdadeiros",
        "Negócios e notas que não batem 5 5 de 6 não encontrada",
        "Metas revisadas, uma ausente 2 1 de 1 encontrada",
        "Cliente mudou de território 1 nada precisava ser apontado números diferentes dos verdadeiros",
    ],
    "en": [
        "File one week late 1 1 of 1 found",
        "Week sent again with corrections 1 2 of 2 found",
        "Same line sent twice 1 1 of 1 found",
        "Column renamed or missing 0 there was nothing to find tested separately",
        "Amounts in other formats, one unreadable 4 3 of 3 found",
        "Partial return and return without invoice 2 1 of 1 found",
        "Invoice cancelled later 1 1 of 1 found",
        "One customer registered twice 3 2 of 2 found",
        "CRM fails and repeats data 3 nothing had to be reported numbers equal the truth",
        "Deal closed late on the last day 1 nothing had to be reported numbers equal the truth",
        "Deals and invoices that do not match 5 5 of 6 not found",
        "Revised targets, one missing 2 1 of 1 found",
        "Customer moved to another territory 1 nothing had to be reported numbers differ from the truth",
    ],
}


@pytest.mark.parametrize("lang", PAGES)
def test_the_page_has_every_item_in_order(sample, lang):
    text = sample[lang].text
    places = [text.index(item) for item in FIRST_SCREEN[lang] + DIFFERENCE[lang]]

    assert places == sorted(places)
    assert [row for row in sample[lang].rows if row in FAULTS[lang]] == FAULTS[lang]


@pytest.mark.parametrize(("lang", "html_lang", "other"), [("pt", "pt-BR", "en"), ("en", "en", "pt-BR")])
def test_the_page_is_marked_up_for_its_language(sample, lang, html_lang, other):
    page = sample[lang]

    assert page.all("html") == [{"lang": html_lang}]
    assert len(page.all("h1")) == 1
    assert [link["hreflang"] for link in page.all("link") if link["rel"] == "alternate"] == ["pt-BR", "en"]
    assert [(a["hreflang"], a["lang"]) for a in page.all("a") if "hreflang" in a] == [(other, other)]
    assert {meta.get("name") for meta in page.all("meta")} >= {"viewport", "description"}
    assert TEXTS[lang]["description"] in [meta.get("content") for meta in page.all("meta")]
    assert len(page.all("caption")) == len(page.all("table")) == 2
    assert all(cell.get("scope") in ("col", "row") for cell in page.all("th"))
    regions = [div for div in page.all("div") if div.get("role") == "region"]
    assert len(regions) == 2 and all(div["tabindex"] == "0" and div["aria-label"] for div in regions)


@pytest.mark.parametrize(("lang", "line"), [
    ("pt", "Ainda não há nenhum mês fechado."),
    ("en", "No month is closed yet."),
])  # fmt: skip
def test_without_a_closed_month_one_line_replaces_figures_and_difference(tmp_path, lang, line):
    page = pages(replace(sample_data(), month=None, figures={}, reasons=[]), tmp_path)[lang]

    assert page.text.count(line) == 1
    assert "R$" not in page.text
    assert "CRM e ERP em" not in page.text and "CRM and ERP in" not in page.text
    assert len(page.all("table")) == 1
    assert FAULTS[lang][0] in page.rows


@pytest.mark.parametrize(("lang", "none", "explained", "unexplained"), [
    ("pt", "nenhuma", "Diferença explicada", "Diferença sem explicação"),
    ("en", "none", "Explained difference", "Unexplained difference"),
])  # fmt: skip
def test_a_total_without_a_row_of_its_kind_says_none(tmp_path, lang, none, explained, unexplained):
    data = sample_data()
    nothing = pages(replace(data, reasons=[]), tmp_path / "nothing")[lang]
    only_explained = pages(replace(data, reasons=data.reasons[:1]), tmp_path / "explained")[lang]

    assert nothing.row(explained) == f"{explained} {none}"
    assert nothing.row(unexplained) == f"{unexplained} {none}"
    assert only_explained.row(explained) != f"{explained} {none}"
    assert only_explained.row(unexplained) == f"{unexplained} {none}"


@pytest.mark.parametrize("lang", PAGES)
def test_each_result_is_coloured_by_what_it_means(tmp_path, lang):
    render(sample_data(), tmp_path)
    html = (tmp_path / PAGES[lang]).read_text(encoding="utf-8")
    spans = re.findall(r'<span class="fw-semibold ([-\w]+)">([^<]+)</span>', html)
    expected = {
        "result_found": "c-pass",
        "result_same_numbers": "c-pass",
        "result_not_found": "c-fail",
        "result_different_numbers": "c-fail",
        "result_tested_apart": "text-secondary",
    }

    assert {(words, style) for style, words in spans} == {(TEXTS[lang][key], style) for key, style in expected.items()}


@pytest.mark.parametrize(("lang", "label"), [("pt", "Diferença sem explicação"), ("en", "Unexplained difference")])
def test_only_an_unexplained_amount_has_the_warning_colour(tmp_path, lang, label):
    def colours(data, folder):
        render(data, folder)
        html = (folder / PAGES[lang]).read_text(encoding="utf-8")
        return re.findall(rf'<span class="([-\w]+)">(?:{label}|{TEXTS[lang]["none"]})</span>', html)

    data = sample_data()
    zero = replace(data, figures=data.figures | {"unexplained_difference": data.figures["net_sales"] * 0})

    assert colours(data, tmp_path / "amount") == ["c-warn"]
    assert colours(zero, tmp_path / "zero") == ["text-secondary"]
    # The label and the word "none".
    assert colours(replace(data, reasons=data.reasons[:1]), tmp_path / "none") == ["text-secondary"] * 2


@pytest.mark.parametrize(("lang", "shown", "words"), [
    ("pt", "Meta sem meta Atingimento sem meta Venda líquida sem meta sem dado", ("abaixo da meta", "meta atingida")),
    ("en", "Target no target Achievement no target Net sales without target no data",
     ("below target", "target reached")),
])  # fmt: skip
def test_an_empty_value_says_why(tmp_path, lang, shown, words):
    data = sample_data()
    figures = data.figures | {"target": None, "achievement": None, "net_sales_without_target": None}
    page = pages(replace(data, figures=figures), tmp_path)[lang]

    assert shown in page.text
    assert "0%" not in page.text and "R$ 0" not in page.text
    assert not any(word in page.text for word in words)


@pytest.mark.parametrize(("lang", "reached"), [("pt", "meta atingida"), ("en", "target reached")])
def test_a_reached_target_says_so(tmp_path, lang, reached):
    data = sample_data()
    page = pages(replace(data, figures=data.figures | {"achievement": data.figures["target"] / 2100}), tmp_path)[lang]

    assert reached in page.text


@pytest.mark.parametrize(("lang", "words"), [("pt", "fora destes dados"), ("en", "not in these data")])
def test_another_fault_that_was_not_planted_is_not_in_these_data(tmp_path, lang, words):
    data = sample_data()
    faults = [FaultRow("F1", 0, 0, 0, "not_planted"), *data.faults[1:]]
    page = pages(replace(data, faults=faults), tmp_path)[lang]

    assert page.row(TEXTS[lang]["F1"]).endswith(words)


@pytest.mark.parametrize("lang", PAGES)
def test_a_text_with_markup_is_escaped(tmp_path, monkeypatch, lang):
    hostile = '<script>alert("x")</script>'
    monkeypatch.setitem(TEXTS[lang], "F1", hostile)
    monkeypatch.setitem(TEXTS[lang], "description", f'">{hostile}')

    page = pages(sample_data(), tmp_path)[lang]

    assert page.all("script") == []
    assert hostile in page.text


def test_an_unknown_reason_code_writes_nothing(tmp_path):
    data = replace(sample_data(), reasons=[ReasonRow("<script>", sample_data().figures["target"])])

    with pytest.raises(KeyError):
        render(data, tmp_path / "site")
    assert not (tmp_path / "site").exists()


def test_both_languages_have_the_same_texts():
    assert set(TEXTS["pt"]) == set(TEXTS["en"])


def test_nothing_comes_from_another_server(tmp_path):
    for page in pages(sample_data(), tmp_path).values():
        addresses = [value for _, attrs in page.elements for key, value in attrs.items() if key in ("href", "src")]
        assert [a for a in addresses if a.startswith(("http:", "https:", "//", "/"))] == [REPOSITORY]
        assert page.all("script") == []
        assert "http" not in page.text

    written = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*") if path.is_file())
    assert written == ["bootstrap.LICENSE.txt", "bootstrap.min.css", "en/index.html", "index.html", "style.css"]


def test_the_own_style_sheet_only_sets_colours():
    css = (Path(__file__).parents[2] / "public_page" / "static" / "style.css").read_text(encoding="utf-8")
    properties = re.findall(r"([-\w]+)\s*:\s*[^;{}]+;", re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL))

    assert len(css.splitlines()) <= 40
    assert "url(" not in css and "@import" not in css
    assert properties and all(name == "color" or re.search(r"-(color|bg|rgb)", name) for name in properties)
