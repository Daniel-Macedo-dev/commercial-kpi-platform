"""The three pages of the report and the theme that gives them their look."""

import json

import pytest

from tests.powerbi import project as p

REPORT = p.REPOSITORY / "powerbi" / "commercial-kpi.Report"
PAGES = REPORT / "definition" / "pages"

RESULT, CRM, TRUST = "a1f4c8e2b7d94c0e9f31", "b2e5d9f3a8c1470d8a42", "c3f6eaa4b9d2581e9b53"
TITLES = {RESULT: "Resultado contra a meta", CRM: "CRM contra ERP", TRUST: "Posso confiar neste mês?"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def page_visuals(page):
    return {path.parent.name: load(path) for path in sorted((PAGES / page / "visuals").glob("*/visual.json"))}


def visuals():
    every = [item for page in TITLES for item in page_visuals(page).items()]
    assert len(every) == len(dict(every)) == len(list(PAGES.glob("*/visuals/*/visual.json")))
    return dict(every)


def one_of_type(page, visual_type):
    (found,) = [v["visual"] for v in page_visuals(page).values() if v["visual"]["visualType"] == visual_type]
    return found


def custom_theme():
    report = load(REPORT / "definition" / "report.json")
    name = report["themeCollection"]["customTheme"]["name"]
    (package,) = [item for item in report["resourcePackages"] if item["type"] == "RegisteredResources"]
    assert [(item["name"], item["path"], item["type"]) for item in package["items"]] == [(name, name, "CustomTheme")]
    theme = load(REPORT / "StaticResources" / "RegisteredResources" / name)
    assert theme["name"] == name
    return theme


def keys_and_values(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key, value
            yield from keys_and_values(value)
    elif isinstance(node, list):
        for value in node:
            yield from keys_and_values(value)


def position(visual):
    return tuple(visual["position"][key] for key in ("x", "y", "width", "height"))


def title_of(visual, key="title"):
    """The title or subtitle of a visual: its typed text, or the name of the measure that gives it."""
    (entry,) = visual["visualContainerObjects"][key]
    expr = entry["properties"]["text"]["expr"]
    return expr["Literal"]["Value"].strip("'") if "Literal" in expr else expr["Measure"]["Property"]


def projections(visual, role="Values"):
    items = visual["query"]["queryState"][role]["projections"]
    return [(item["queryRef"], item["displayName"]) for item in items]


def sorted_by(visual):
    return [
        (next(iter(item["field"].values()))["Property"], item["direction"])
        for item in visual["query"]["sortDefinition"]["sort"]
    ]


def alt_text(visual):
    (general,) = visual["visualContainerObjects"]["general"]
    return general["properties"]["altText"]["expr"]["Literal"]["Value"].strip("' ")


def interactions(page):
    found = load(PAGES / page / "page.json").get("visualInteractions", [])
    return [(item["source"], item["target"], item["type"]) for item in found]


def test_the_three_pages_are_in_full_hd_in_order_and_the_report_opens_on_the_first():
    assert sorted(path.parent.name for path in PAGES.glob("*/page.json")) == sorted(TITLES)
    for name, title in TITLES.items():
        page = load(PAGES / name / "page.json")
        assert (page["name"], page["displayName"], page["width"], page["height"]) == (name, title, 1920, 1080)
    order = load(PAGES / "pages.json")
    assert (order["pageOrder"], order["activePageName"]) == (list(TITLES), RESULT)


@pytest.mark.parametrize("page", TITLES)
def test_visuals_stay_inside_the_page_on_the_grid_without_overlap(page):
    boxes = [visual["position"] for visual in page_visuals(page).values()]
    assert boxes
    for box in boxes:
        assert all(box[key] % 8 == 0 for key in ("x", "y", "width", "height")), box
        assert box["x"] >= 32 and box["x"] + box["width"] <= 1888 and box["y"] + box["height"] <= 1080, box
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            apart_x = a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
            apart_y = a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"]
            assert apart_x or apart_y, (a, b)


def test_the_table_of_the_first_page_is_wider_and_the_charts_beside_it_narrower():
    boxes = {name[:2]: position(visual) for name, visual in page_visuals(RESULT).items()}
    assert boxes["06"] == (32, 400, 1040, 296)  # sales by month
    assert boxes["07"] == (32, 720, 512, 296)  # by region
    assert boxes["08"] == (568, 720, 504, 296)  # by channel, 24 px after the region
    assert boxes["09"] == (1096, 400, 792, 616)  # the table, 24 px after the charts, up to the margin


def test_the_frame_is_the_same_on_the_three_pages():
    sentences = {RESULT: "Result Message", CRM: "CRM Message", TRUST: "Trust Message"}
    frames = []
    for page, title in TITLES.items():
        by_position = {position(v): v["visual"] for v in page_visuals(page).values()}
        heading = by_position[(32, 16, 1344 if page == RESULT else 1600, 80)]  # page 1 has a second slicer
        assert (title_of(heading), title_of(heading, "subTitle")) == (title, "Page Subtitle")
        assert title_of(by_position[(32, 112, 1856, 48)]) == sentences[page]
        assert by_position[(32, 176, 1856, 200)]["visualType"] == "cardVisual"
        footer = by_position[(32, 1032, 1856, 32)]
        frames.append((footer["objects"], alt_text(footer)))
    assert frames[0] == frames[1] == frames[2]
    assert "Dados fictícios" in json.dumps(frames[0][0], ensure_ascii=False)


def test_the_custom_theme_holds_the_five_colours_and_their_meaning():
    theme = custom_theme()
    # The series of the charts take the first four by position: with target, without target, product, target.
    assert theme["dataColors"] == ["#2563EB", "#B45309", "#0284C7", "#64748B", "#0F766E", "#B91C1C"]
    assert (theme["good"], theme["neutral"], theme["bad"]) == ("#0F766E", "#B45309", "#B91C1C")
    # The colour of the product series has no other meaning.
    assert theme["dataColors"][2] not in (theme["good"], theme["neutral"], theme["bad"])


def test_no_visual_sets_a_literal_colour_or_a_font_size():
    for name, visual in visuals().items():
        for key, value in keys_and_values(visual):
            assert not key.casefold().endswith(("fontsize", "textsize")), (name, key)
            assert key not in ("ThemeDataColor", "textStyle"), (name, key)
            if key == "solid":
                # A colour by rule: the only form allowed is one that a measure gives.
                assert set(value["color"]["expr"]) == {"Measure"}, (name, value)


@pytest.mark.parametrize("page", TITLES)
def test_every_visual_has_alternative_text_and_its_own_tab_order(page):
    order = []
    for name, visual in page_visuals(page).items():
        assert alt_text(visual["visual"]), name
        order.append((visual["position"]["tabOrder"], visual["position"]["y"], visual["position"]["x"]))
    assert len({tab for tab, _, _ in order}) == len(order)
    by_tab = [(y, x) for _, y, x in sorted(order)]
    if page == RESULT:
        # The visuals are read by rows from the top; the table beside the charts comes after all of them.
        assert by_tab[:5] == sorted(by_tab[:5])
        assert by_tab[-1] == max(by_tab)
    else:
        assert by_tab == sorted(by_tab)


def test_the_month_slicer_is_one_synchronised_slicer_that_opens_on_the_last_closed_month():
    for page in TITLES:
        slicers = [v for v in page_visuals(page).values() if v["visual"]["visualType"] == "slicer"]
        fields = {s["visual"]["query"]["queryState"]["Values"]["projections"][0]["queryRef"]: s for s in slicers}
        assert set(fields) == {"dim_date.month_label"} | ({"dim_product.name"} if page == RESULT else set())
        slicer = fields["dim_date.month_label"]
        assert position(slicer) == (1656, 16, 232, 80)
        synchronised = {"groupName": "month_label", "fieldChanges": True, "filterChanges": True}
        assert slicer["visual"]["syncGroup"] == synchronised
        month = slicer["visual"]["objects"]
        assert month["selection"][0]["properties"]["singleSelect"]["expr"]["Literal"]["Value"] == "true"
        condition = month["general"][0]["properties"]["filter"]["filter"]["Where"][0]["Condition"]
        assert condition["In"]["Values"] == [[{"Literal": {"Value": "'Último mês fechado'"}}]]
        if page == RESULT:
            assert "syncGroup" not in fields["dim_product.name"]["visual"]


def test_the_report_holds_no_formula_and_charts_keep_sales_without_target_apart():
    charts = 0
    for visual in visuals().values():
        keys = {key for key, _ in keys_and_values(visual)}
        assert not keys & {"Aggregation", "Arithmetic", "NativeVisualCalculation"}
        if visual["visual"]["visualType"] == "lineStackedColumnComboChart":
            state = visual["visual"]["query"]["queryState"]
            columns = [item["nativeQueryRef"].removeprefix("Chart ") for item in state["Y"]["projections"]]
            assert columns == ["Net Sales With Target", "Net Sales Without Target", "Product Net Sales"]
            assert [item["nativeQueryRef"].removeprefix("Chart ") for item in state["Y2"]["projections"]] == ["Target"]
            charts += 1
    assert charts == 3


def test_the_charts_show_no_automatic_subtitle():
    # Left on, Desktop writes its own from the field names, partly in English, and cuts it.
    shown = {}
    for name, visual in visuals().items():
        if visual["visual"]["visualType"] not in ("lineStackedColumnComboChart", "clusteredBarChart"):
            continue
        subtitle = visual["visual"]["visualContainerObjects"].get("subTitle", [{}])
        shown[name] = subtitle[0].get("properties", {}).get("show", {}).get("expr", {}).get("Literal", {}).get("Value")
    assert list(shown.values()) == ["false"] * 4, shown


def test_every_chart_keeps_the_sales_of_a_filtered_product():
    model = p.REPOSITORY / "powerbi" / "commercial-kpi.SemanticModel" / "definition" / "tables" / "Key Measures.tmdl"
    text = " ".join(model.read_text(encoding="utf-8-sig").split())
    # The split by target is blank under a product filter; this measure has a value only there.
    assert "measure 'Product Net Sales' = IF(ISCROSSFILTERED(dim_product), [Net Sales]) " in text
    assert "CALCULATE([Product Net Sales], REMOVEFILTERS(dim_date), dim_date[month_start] = AxisMonth)" in text
    colours = custom_theme()["dataColors"]
    for name, visual in visuals().items():
        if visual["visual"]["visualType"] != "lineStackedColumnComboChart":
            continue
        state = visual["visual"]["query"]["queryState"]
        series = [item["nativeQueryRef"] for role in ("Y", "Y2") for item in state[role]["projections"]]
        (product,) = [i for i, measure in enumerate(series) if measure.endswith("Product Net Sales")]
        assert (colours[product], colours[len(series) - 1]) == ("#0284C7", "#64748B"), name


def test_a_click_on_a_region_a_channel_or_a_rep_filters_the_other_data_visuals():
    kinds, fields = {}, {}
    for name, visual in page_visuals(RESULT).items():
        kinds[name] = visual["visual"]["visualType"]
        for role in visual["visual"].get("query", {}).get("queryState", {}).values():
            fields.setdefault(name, []).append(role["projections"][0]["queryRef"])
    data_visuals = {name for name in fields if kinds[name] != "slicer"}
    by_first_field = {refs[0]: name for name, refs in fields.items()}
    sources = [by_first_field[f"dim_sales_rep.{column}"] for column in ("region_pt", "channel_pt", "name")]
    found = interactions(RESULT)
    expected = {(source, target, "DataFilter") for source in sources for target in data_visuals - {source}}
    assert len(data_visuals) == 5
    assert len(found) == len(expected) and set(found) == expected


@pytest.mark.parametrize(
    ("page", "sources", "filtering"),
    [
        (CRM, ["clusteredBarChart", "tableEx"], {("clusteredBarChart", "tableEx")}),
        (TRUST, ["tableEx"], set()),
    ],
    ids=["a reason filters only the list", "the checks filter nothing"],
)
def test_a_click_on_pages_2_and_3_never_changes_the_cards_or_the_sentence(page, sources, filtering):
    # Every visual that shows a value of the model, except the slicer, is named for every visual that can be clicked.
    shown = {
        name: visual["visual"]["visualType"]
        for name, visual in page_visuals(page).items()
        if visual["visual"]["visualType"] != "slicer"
        and any(key in ("Measure", "Column") for key, _ in keys_and_values(visual))
    }
    by_type = {kind: name for name, kind in shown.items()}
    expected = {
        (by_type[source], target, "DataFilter" if (source, kind) in filtering else "NoFilter")
        for source in sources
        for target, kind in shown.items()
        if kind != source
    }
    found = interactions(page)
    assert {"cardVisual", "textbox"} <= set(shown.values())
    assert len(found) == len(expected) and set(found) == expected


def test_the_rep_table_shows_all_sales_and_the_part_that_counts_for_the_gap():
    table = one_of_type(RESULT, "tableEx")
    columns = table["query"]["queryState"]["Values"]["projections"]
    assert [(column["nativeQueryRef"], column["displayName"]) for column in columns] == [
        ("name", "Vendedor"),
        ("Net Sales", "Vendas"),
        ("Net Sales With Target", "Com meta"),
        ("Target", "Meta"),
        ("Achievement", "Atingimento"),
        ("Gap Signed", "Diferença"),
        ("Rep Status", "Situação"),
    ]
    # With a product selected every gap is empty, so the second key orders the reps by their sales.
    assert sorted_by(table) == [("Gap Signed", "Ascending"), ("Net Sales", "Descending")]
    assert title_of(table) == "Rep Table Title"
    assert alt_text(table) == (
        "Tabela por vendedor com vendas, vendas com meta, meta, atingimento, diferença e situação, "
        "da maior falta para a menor; com um produto selecionado, mostra as vendas do produto, da maior para a menor"
    )
    assert "columnWidth" not in table["objects"]


def cards(page):
    """Each number of the card visual, as (measure, label, [(reference measure, its label)])."""
    card = one_of_type(page, "cardVisual")
    labels = {
        (item["selector"]["metadata"], item["selector"]["id"]): item["properties"]["titleText"]["expr"]["Literal"]
        for item in card["objects"]["referenceLabelTitle"]
    }
    found = []
    for item in card["query"]["queryState"]["Data"]["projections"]:
        references = [
            (
                entry["properties"]["value"]["expr"]["Measure"]["Property"],
                labels[(item["queryRef"], entry["selector"]["id"])]["Value"].strip("'"),
            )
            for entry in card["objects"]["referenceLabel"]
            if entry["selector"]["metadata"] == item["queryRef"]
        ]
        found.append((item["nativeQueryRef"], item["displayName"], references))
    return found


def test_the_cards_of_crm_against_erp():
    assert cards(CRM) == [
        ("CRM Won Amount", "Ganho no CRM", []),
        ("Invoiced Amount", "Faturado no ERP", []),
        (
            "CRM Minus ERP",
            "Diferença, CRM menos ERP",
            [("Explained Difference", "Explicada"), ("Unexplained Difference", "Sem explicação")],
        ),
        (
            "Win Rate",
            "Ganhos sobre negócios fechados",
            [("Deals Won", "Negócios ganhos"), ("Deals Closed", "Negócios fechados")],
        ),
    ]


def test_the_cards_of_trust_say_which_counts_are_of_the_last_run():
    assert cards(TRUST) == [
        ("Month State", "Situação do mês", [("Closes On", "Data de fechamento")]),
        (
            "Net Sales",
            "Vendas líquidas agora",
            [("Closing Text", "No fechamento"), ("Change Text", "Mudança depois do fechamento")],
        ),
        (
            "Warning Checks",
            "Avisos na última execução",
            [("All Checks", "De quantos resultados"), ("Blocking Failures", "Falhas bloqueantes")],
        ),
        ("Quarantined Rows", "Linhas em quarentena na última execução", []),
        (
            "Files With Warning",
            "Arquivos faltando ou substituídos na última execução",
            [("Missing Files", "Faltando"), ("Replaced Files", "Substituídos")],
        ),
    ]
    assert alt_text(one_of_type(TRUST, "cardVisual")).endswith("arquivos faltando ou substituídos")


def test_the_chart_of_the_reasons_has_portuguese_names_values_and_a_colour_by_rule():
    chart = one_of_type(CRM, "clusteredBarChart")
    assert projections(chart, "Category") == [("dim_reason.reason_pt", "Motivo")]
    assert projections(chart, "Y") == [("Key Measures.Reason Difference", "Diferença")]
    # The column is sorted by the order of the list of reasons, where the unexplained one is last.
    assert sorted_by(chart) == [("reason_pt", "Ascending")]
    (point,) = chart["objects"]["dataPoint"]
    assert point["properties"]["fill"]["solid"]["color"]["expr"]["Measure"]["Property"] == "Reason Color"
    assert point["selector"] == {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
    (labels,) = chart["objects"]["labels"]
    assert labels["properties"]["show"]["expr"]["Literal"]["Value"] == "true"


def test_the_bar_labels_of_the_reasons_are_full_reais_with_cents():
    # Left to choose, Desktop writes a small difference in thousands: R$ 82,00 reads "R$ 0 Mil".
    (labels,) = one_of_type(CRM, "clusteredBarChart")["objects"]["labels"]
    written = {key: value["expr"]["Literal"]["Value"] for key, value in labels["properties"].items()}
    assert written == {"show": "true", "labelDisplayUnits": "1D", "labelPrecision": "2L"}  # 1: no unit


@pytest.mark.parametrize(
    ("page", "measures"),
    [
        (RESULT, ["Net Sales", "Net Sales With Target", "Target", "Achievement", "Gap Signed"]),
        (CRM, ["Reason Difference"]),
        (TRUST, ["Check Expected", "Check Found"]),
    ],
    ids=["reps", "reasons", "checks"],
)
def test_the_headers_of_number_columns_are_aligned_right_like_their_values(page, measures):
    found = {}
    for item in one_of_type(page, "tableEx")["objects"]["columnFormatting"]:
        written = {key: value["expr"]["Literal"]["Value"] for key, value in item["properties"].items()}
        found[item["selector"]["metadata"]] = written
    right = {"alignment": "'Right'", "styleHeader": "true", "styleValues": "true", "styleTotal": "true"}
    assert found == {f"Key Measures.{measure}": right for measure in measures}


def test_only_the_table_of_checks_has_no_total_row():
    totals = {page: one_of_type(page, "tableEx").get("objects", {}).get("total") for page in TITLES}
    off = [{"properties": {"totals": {"expr": {"Literal": {"Value": "false"}}}}}]
    assert totals == {RESULT: None, CRM: None, TRUST: off}


def test_the_list_behind_the_difference_has_the_largest_amount_first():
    table = one_of_type(CRM, "tableEx")
    assert projections(table) == [
        ("dim_reason.reason_pt", "Motivo"),
        ("fct_crm_erp_match.opportunity_id", "Negócio"),
        ("fct_crm_erp_match.invoice_number", "Nota"),
        ("dim_sales_rep.name", "Vendedor"),
        ("Key Measures.Reason Difference", "Valor"),
    ]
    assert sorted_by(table) == [("Reason Difference", "Descending")]


def test_the_table_of_checks_puts_failures_first_with_icon_word_and_colour():
    table = one_of_type(TRUST, "tableEx")
    assert projections(table) == [
        ("fct_quality_check.result_pt", "Situação"),
        ("dim_check.check_pt", "Verificação"),
        ("fct_quality_check.severity_pt", "Gravidade"),
        ("fct_quality_check.subject", "Arquivo ou chave"),
        ("Key Measures.Check Expected", "Esperado"),
        ("Key Measures.Check Found", "Encontrado"),
        ("fct_quality_check.detail", "Detalhe"),
    ]
    assert sorted_by(table) == [("result_pt", "Ascending"), ("severity_pt", "Ascending")]
    (value,) = table["objects"]["values"]
    assert value["selector"]["metadata"] == "fct_quality_check.result_pt"
    assert value["properties"]["fontColor"]["solid"]["color"]["expr"]["Measure"]["Property"] == "Check Status Color"
