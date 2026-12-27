"""The page of the report and the theme that gives it its look."""

import json

from tests.powerbi import project as p

REPORT = p.REPOSITORY / "powerbi" / "commercial-kpi.Report"
PAGES = REPORT / "definition" / "pages"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def visuals():
    return {path.parent.name: load(path) for path in sorted(PAGES.glob("*/visuals/*/visual.json"))}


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


def test_the_only_page_is_the_result_against_target_in_full_hd():
    (path,) = PAGES.glob("*/page.json")
    page = load(path)
    assert (page["displayName"], page["width"], page["height"]) == ("Resultado contra a meta", 1920, 1080)
    assert load(PAGES / "pages.json")["pageOrder"] == [page["name"]]


def test_visuals_stay_inside_the_page_on_the_grid_without_overlap():
    boxes = [visual["position"] for visual in visuals().values()]
    for box in boxes:
        assert all(box[key] % 8 == 0 for key in ("x", "y", "width", "height")), box
        assert box["x"] >= 32 and box["x"] + box["width"] <= 1888 and box["y"] + box["height"] <= 1080, box
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            apart_x = a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
            apart_y = a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"]
            assert apart_x or apart_y, (a, b)


def test_the_custom_theme_holds_the_five_colours_and_their_meaning():
    theme = custom_theme()
    # The series of the charts take the first four by position: with target, without target, product, target.
    assert theme["dataColors"] == ["#2563EB", "#B45309", "#60A5FA", "#64748B", "#0F766E", "#B91C1C"]
    assert (theme["good"], theme["neutral"], theme["bad"]) == ("#0F766E", "#B45309", "#B91C1C")


def test_no_visual_sets_a_literal_colour_or_a_font_size():
    for name, visual in visuals().items():
        for key, value in keys_and_values(visual):
            assert not key.casefold().endswith(("fontsize", "textsize")), (name, key)
            assert key not in ("ThemeDataColor", "textStyle"), (name, key)
            if key == "solid":
                # A colour by rule: the only form allowed is one that a measure gives.
                assert set(value["color"]["expr"]) == {"Measure"}, (name, value)


def test_every_visual_has_alternative_text_and_its_own_tab_order():
    order = []
    for name, visual in visuals().items():
        (general,) = visual["visual"]["visualContainerObjects"]["general"]
        assert general["properties"]["altText"]["expr"]["Literal"]["Value"].strip("' "), name
        order.append((visual["position"]["tabOrder"], visual["position"]["y"], visual["position"]["x"]))
    assert len({tab for tab, _, _ in order}) == len(order)
    # The visuals are read by rows from the top; the table beside the charts comes after all of them.
    by_tab = [(y, x) for _, y, x in sorted(order)]
    assert by_tab[:5] == sorted(by_tab[:5])
    assert by_tab[-1] == max(by_tab)


def test_the_month_slicer_opens_on_the_last_closed_month_one_at_a_time():
    slicers = [v["visual"] for v in visuals().values() if v["visual"]["visualType"] == "slicer"]
    fields = {s["query"]["queryState"]["Values"]["projections"][0]["queryRef"]: s for s in slicers}
    assert set(fields) == {"dim_date.month_label", "dim_product.name"}
    month = fields["dim_date.month_label"]["objects"]
    assert month["selection"][0]["properties"]["singleSelect"]["expr"]["Literal"]["Value"] == "true"
    condition = month["general"][0]["properties"]["filter"]["filter"]["Where"][0]["Condition"]
    assert condition["In"]["Values"] == [[{"Literal": {"Value": "'Último mês fechado'"}}]]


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
        if visual["visual"]["visualType"] != "lineStackedColumnComboChart":
            continue
        subtitle = visual["visual"]["visualContainerObjects"].get("subTitle", [{}])
        shown[name] = subtitle[0].get("properties", {}).get("show", {}).get("expr", {}).get("Literal", {}).get("Value")
    assert list(shown.values()) == ["false"] * 3, shown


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
        assert (colours[product], colours[len(series) - 1]) == ("#60A5FA", "#64748B"), name
    # The colour by rule of a chart without the series for sales without target is the same one.
    assert f"measure 'Product Sales Color' = \"{colours[2]}\" " in text


def test_a_click_on_a_region_a_channel_or_a_rep_filters_the_other_data_visuals():
    kinds, fields = {}, {}
    for name, visual in visuals().items():
        kinds[name] = visual["visual"]["visualType"]
        for role in visual["visual"].get("query", {}).get("queryState", {}).values():
            fields.setdefault(name, []).append(role["projections"][0]["queryRef"])
    data_visuals = {name for name in fields if kinds[name] != "slicer"}
    by_first_field = {refs[0]: name for name, refs in fields.items()}
    sources = [by_first_field[f"dim_sales_rep.{column}"] for column in ("region_pt", "channel_pt", "name")]
    (path,) = PAGES.glob("*/page.json")
    found = [(i["source"], i["target"], i["type"]) for i in load(path).get("visualInteractions", [])]
    expected = {(source, target, "DataFilter") for source in sources for target in data_visuals - {source}}
    assert len(data_visuals) == 5
    assert len(found) == len(expected) and set(found) == expected


def test_the_rep_table_shows_both_parts_of_the_sales_so_the_gap_can_be_recomputed():
    (table,) = [v["visual"] for v in visuals().values() if v["visual"]["visualType"] == "tableEx"]
    columns = table["query"]["queryState"]["Values"]["projections"]
    assert [(column["nativeQueryRef"], column["displayName"]) for column in columns] == [
        ("name", "Vendedor"),
        ("Net Sales With Target", "Com meta"),
        ("Net Sales Without Target", "Sem meta"),
        ("Product Net Sales", "Do produto"),
        ("Target", "Meta"),
        ("Achievement", "Atingimento"),
        ("Gap Signed", "Diferença"),
        ("Rep Status", "Situação"),
    ]
    (sort,) = table["query"]["sortDefinition"]["sort"]
    assert (sort["field"]["Measure"]["Property"], sort["direction"]) == ("Gap Signed", "Ascending")
    (general,) = table["visualContainerObjects"]["general"]
    assert general["properties"]["altText"]["expr"]["Literal"]["Value"] == (
        "'Tabela por vendedor com vendas com meta, vendas sem meta, vendas do produto selecionado, meta, "
        "atingimento, diferença e situação, da maior falta para a menor'"
    )
    assert "columnWidth" not in table["objects"]
