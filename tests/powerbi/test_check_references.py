"""check_references.py on copies of the project, each with one planted error or one right form."""

import importlib.util
import shutil
import subprocess

import pytest

from tests.powerbi import project as p

spec = importlib.util.spec_from_file_location("check_references", p.REPOSITORY / "powerbi" / "check_references.py")
check_references = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_references)


@pytest.fixture
def root(tmp_path):
    return p.copy_project(tmp_path)


def run(root, capsys):
    code = check_references.main(["--root", str(root)])
    return code, capsys.readouterr().out


def assert_fails(root, capsys, *words):
    code, out = run(root, capsys)
    assert code == 1, out
    assert any(all(word in line for word in words) for line in out.splitlines()), out


def assert_passes(root, capsys):
    code, out = run(root, capsys)
    assert code == 0, out


def test_the_present_project_passes(capsys):
    assert_passes(p.REPOSITORY, capsys)


def column_field(entity, name):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": name}}


def alias_filter(entity, name):
    field = {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": name}}
    return {
        "filters": [
            {
                "name": "f",
                "field": column_field("dim_product", "name"),
                "filter": {
                    "Version": 2,
                    "From": [{"Name": "d", "Entity": entity, "Type": 0}],
                    "Where": [{"Condition": {"In": {"Expressions": [field], "Values": []}}}],
                },
            }
        ]
    }


def projections(data):
    return data["visual"]["query"]["queryState"]["Values"]["projections"]


def set_field(field):
    return lambda data: projections(data)[0].update(field=field)


def set_sort(field):
    return lambda data: data["visual"]["query"].update(sortDefinition={"sort": [{"field": field}]})


def set_format(expr):
    fill = {"solid": {"color": {"expr": expr}}}
    return lambda data: data["visual"].update(objects={"values": [{"properties": {"fontColor": fill}}]})


def measure_field(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "dim_product"}}, "Property": name}}


HIERARCHY = {"Hierarchy": {"Expression": {"SourceRef": {"Entity": "dim_product"}}, "Hierarchy": "Ghost"}}


@pytest.mark.parametrize(
    ("file", "change", "word"),
    [
        (p.TABLE_VISUAL, set_field(column_field("ghost_table", "name")), "ghost_table"),
        (p.TABLE_VISUAL, set_field(column_field("dim_product", "ghost")), "ghost"),
        (p.TABLE_VISUAL, set_field(measure_field("Ghost")), "Ghost"),
        (p.TABLE_VISUAL, set_field(measure_field("name")), "name"),
        (p.TABLE_VISUAL, set_field(HIERARCHY), "Ghost"),
        (p.TABLE_VISUAL, set_field({"Aggregation": {"Expression": column_field("dim_product", "ghost")}}), "ghost"),
        (p.TABLE_VISUAL, set_field({"Mystery": {"Name": "x"}}), "Mystery"),
        (p.TABLE_VISUAL, set_sort(column_field("dim_product", "ghost")), "ghost"),
        (p.TABLE_VISUAL, set_format(measure_field("Ghost")), "Ghost"),
        (p.TABLE_VISUAL, lambda data: data.update(filterConfig=alias_filter("dim_product", "ghost")), "ghost"),
        (p.TABLE_VISUAL, lambda data: data.update(filterConfig=alias_filter("ghost_table", "name")), "ghost_table"),
        (f"{p.PAGE}/page.json", lambda data: data.update(filterConfig=alias_filter("dim_product", "ghost")), "ghost"),
        (
            "powerbi/commercial-kpi.Report/definition/report.json",
            lambda data: data.update(filterConfig=alias_filter("dim_product", "ghost")),
            "ghost",
        ),
    ],
)
def test_report_reference_that_does_not_exist(root, capsys, file, change, word):
    p.change_json(root, file, change)
    assert_fails(root, capsys, file.rsplit("/", 1)[1], word)


def test_report_alias_that_resolves_passes(root, capsys):
    p.change_json(root, p.TABLE_VISUAL, lambda data: data.update(filterConfig=alias_filter("dim_product", "name")))
    assert_passes(root, capsys)


@pytest.mark.parametrize(
    ("block", "word"),
    [
        ("\tmeasure Bad = [Ghost]", "Ghost"),
        ("\tmeasure Bad = SUM(dim_product[ghost])", "ghost"),
        ("\tmeasure Bad = COUNTROWS(ghost_table)", "ghost_table"),
        ("\tmeasure Bad = COUNTROWS('Ghost Table')", "Ghost Table"),
        ("\tmeasure Bad = VAR x = 1 RETURN x + [Ghost]", "Ghost"),
        ("\tcolumn Bad = dim_product[ghost] & \"x\"", "ghost"),
        ("\tmeasure Bad =\n\t\t\tCALCULATE(\n\t\t\t\t[Ghost]\n\t\t\t)\n\t\tformatString: 0", "Ghost"),
        ("\tmeasure Bad = ```\n\t\t\t[Ghost]\n\t\t\t```\n\t\tformatString: 0", "Ghost"),
        ("\tmeasure Bad = 1\n\t\tformatStringDefinition = [Ghost]", "Ghost"),
        ("\tmeasure Bad = 1 @ 2", "@"),
        ("\tmeasure Bad = \"open", "Bad"),
        ("\tmystery Bad = [Products]", "mystery"),
    ],
)
def test_model_dax_that_uses_a_missing_name(root, capsys, block, word):
    p.add_to_table(root, block)
    assert_fails(root, capsys, "dim_product.tmdl", word)


@pytest.mark.parametrize(
    "block",
    [
        "\tmeasure Ok = [Products] // [Ghost]\n\tmeasure Ok2 = [Products] -- [Ghost]\n\tmeasure Ok3 = /* [Ghost] */ 1",
        "\tmeasure Ok = \"[Ghost] 'Ghost' \"\"[Ghost]\"\"\"",
        "\tmeasure Ok = COUNTROWS('dim_product') + COUNT(dim_product[name]) + [product_code]",
        "\tmeasure Ok = SUMX(ADDCOLUMNS(dim_product, \"@a\", 1), [@a])",
        "\tmeasure Ok = SUMX(SELECTCOLUMNS(dim_product, \"b\", dim_product[name]), [b])",
        "\tmeasure Ok = SUMX(SUMMARIZECOLUMNS(dim_product[name], \"c\", [Products]), [c])",
        "\tmeasure Ok = VAR Total = [Products] VAR t = dim_product RETURN Total + COUNTROWS(t)",
        "\tmeasure Ok = SUMX({1, 2}, [Value]) + DATEDIFF(TODAY(), TODAY(), DAY) + IF(TRUE, BLANK())",
        "\tmeasure Ok =\n\t\t\tVAR x = 1\n\t\t\tRETURN\n\t\t\t\tx\n\t\tformatString: 0",
        "\tmeasure Ok = ```\n\t\t\t[Products]\n\n\t\t\t```\n\t\tformatString: 0",
        "\t/// A description with [Ghost]\n\tmeasure 'A ]b= c' = 1\n\tmeasure Ok = [A ]]b= c]",
    ],
)
def test_right_dax_gives_no_alarm(root, capsys, block):
    p.add_to_table(root, block)
    assert_passes(root, capsys)


def test_quoted_table_names(root, capsys):
    text = "table 'My ''Table'\n\n\tcolumn 'a b'\n\t\tdataType: string\n\t\tsourceColumn: a\n"
    p.write(root, f"{p.MODEL}/tables/my.tmdl", text)
    p.add_to_table(root, "\tmeasure Ok = COUNT('My ''Table'[a b])")
    p.add_relationship(root, "'My ''Table'.'a b'", "dim_product.name")
    assert_passes(root, capsys)


@pytest.mark.parametrize(
    ("from_column", "word"), [("dim_product.ghost", "ghost"), ("ghost_table.name", "ghost_table")]
)
def test_relationship_that_uses_a_missing_name(root, capsys, from_column, word):
    p.add_relationship(root, from_column, "dim_product.name")
    assert_fails(root, capsys, "relationships.tmdl", word)


def test_sort_by_a_missing_column(root, capsys):
    p.replace(root, p.TABLE, "sourceColumn: name", "sourceColumn: name\n\t\tsortByColumn: ghost")
    assert_fails(root, capsys, "dim_product.tmdl", "ghost")


def test_missing_page(root, capsys):
    shutil.rmtree(root / p.PAGE)
    assert_fails(root, capsys, "missing page", "Connection check")


def test_extra_page(root, capsys):
    p.add_page(root, "extra", "Extra page")
    assert_fails(root, capsys, "extra", "Extra page")


def test_extra_page_folder_without_a_page_file(root, capsys):
    (root / p.PAGES / "stray").mkdir()
    assert_fails(root, capsys, "stray")


@pytest.mark.parametrize("path", [r"C:\data\a.csv", r"\\fileserver\share\a.csv", "/home/me/a.csv", "/Users/me/a.csv"])
def test_local_path(root, capsys, path):
    p.write(root, p.EXPRESSIONS, p.read(root, p.EXPRESSIONS) + f'\nexpression File = "{path}"\n')
    assert_fails(root, capsys, "expressions.tmdl", "local path")


def test_local_path_in_json(root, capsys):
    p.change_json(root, p.CARD, lambda data: data.update(note="D:\\reports\\a.png"))
    assert_fails(root, capsys, "visual.json", "local path")


def test_urls_are_not_local_paths(root, capsys):
    p.change_json(root, p.CARD, lambda data: data.update(note="https://example.com/home/Users/a"))
    assert_passes(root, capsys)


@pytest.mark.parametrize(
    ("file", "old", "new", "word"),
    [
        (p.EXPRESSIONS, "127.0.0.1:36432", "db.example.com:5432", "db.example.com"),
        (p.EXPRESSIONS, "127.0.0.1:36432", "localhost", "localhost"),
        (p.TABLE, "PostgreSQL.Database(Server,", 'PostgreSQL.Database("10.0.0.5",', "10.0.0.5"),
        (p.TABLE, "PostgreSQL.Database(Server,", 'Sql.Database("sql01",', "sql01"),
        (p.TABLE, "PostgreSQL.Database(Server,", 'Web.Contents("https://example.com/api",', "example.com"),
        (p.TABLE, "PostgreSQL.Database(Server,", 'Odbc.DataSource("Driver=x;Server=db01;",', "db01"),
        (p.TABLE, "PostgreSQL.Database(Server,", 'PostgreSQL.Database("a" & "b",', "server"),
        (p.TABLE, "PostgreSQL.Database(Server,", "PostgreSQL.Database(Ghost,", "Ghost"),
    ],
)
def test_another_server(root, capsys, file, old, new, word):
    p.replace(root, file, old, new)
    assert_fails(root, capsys, file.rsplit("/", 1)[1], word)


@pytest.mark.parametrize(
    "function",
    ["Salesforce.Data", "Odbc.Query", "OleDb.Query", "ActiveDirectory.Domains", "Value.NativeQuery", "Mystery.Thing"],
)
def test_m_function_that_cannot_be_vouched_for(root, capsys, function):
    p.replace(root, p.TABLE, "PostgreSQL.Database(Server,", f'{function}("127.0.0.1",')
    if function in ("Odbc.Query", "OleDb.Query"):  # recognised: their server is read
        p.replace(root, p.TABLE, f'{function}("127.0.0.1",', f'{function}("Server=other.example.test",')
        assert_fails(root, capsys, "dim_product.tmdl", "dim_product", "other.example.test")
    else:
        assert_fails(root, capsys, "dim_product.tmdl", "table 'dim_product'", function)


def test_m_shared_environment_is_reported(root, capsys):
    p.replace(root, p.TABLE, "PostgreSQL.Database(Server,", 'Record.Field(#shared, "Salesforce.Data")(')
    assert_fails(root, capsys, "dim_product.tmdl", "table 'dim_product'", "#shared")


def test_m_function_passed_without_a_call_is_reported_in_an_expression(root, capsys):
    text = p.read(root, p.EXPRESSIONS) + '\nexpression Other = List.Transform({"a"}, Salesforce.Data)\n'
    p.write(root, p.EXPRESSIONS, text)
    assert_fails(root, capsys, "expressions.tmdl", "Other", "Salesforce.Data")


def test_ordinary_m_query_gives_no_alarm(root, capsys):
    steps = [
        'Typed = Table.TransformColumnTypes(DimProduct, {{"name", type text}, {"n", Int64.Type}})',
        'Rows = Table.SelectRows(Typed, each Date.FromText("2026-01-01") > #date(2025, 1, 1))',
        'Upper = Table.TransformColumns(Rows, {{"name", Text.Upper, Currency.Type}})',
        'Added = Table.AddColumn(Upper, "x", each Number.Round(List.Sum({1}), 0), type number)',
        'Note = Record.Field([a = Value.Is(1, Number.Type)], "a") // Salesforce.Data("x")',
        'Label = "Mystery.Thing(1)"',
    ]
    p.replace(root, p.TABLE, "[Data]\n", "[Data],\n\t\t\t\t\t" + ",\n\t\t\t\t\t".join(steps) + "\n")
    assert_passes(root, capsys)


def test_connection_string_in_the_report(root, capsys):
    reference = {"byConnection": {"connectionString": "Data Source=powerbi://api.example.com/x;"}}
    p.change_json(
        root, "powerbi/commercial-kpi.Report/definition.pbir", lambda data: data.update(datasetReference=reference)
    )
    assert_fails(root, capsys, "definition.pbir", "api.example.com")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Server, Database)", 'Server, Database, [Password="abc"])'),
        ("Server, Database)", 'Server, Database, [ConnectionString="Uid=a;Pwd=abc"])'),
    ],
)
def test_password(root, capsys, old, new):
    p.replace(root, p.TABLE, old, new)
    assert_fails(root, capsys, "dim_product.tmdl", "password")


def test_password_in_json(root, capsys):
    p.change_json(root, p.CARD, lambda data: data.update(password="abc"))
    assert_fails(root, capsys, "visual.json", "password")


FORBIDDEN = ["powerbi/a.pbix", "powerbi/x.SemanticModel/.pbi/cache.abf", "powerbi/x.Report/.pbi/localSettings.json"]


@pytest.mark.parametrize("name", FORBIDDEN)
def test_forbidden_file_without_git(root, capsys, name):
    p.write(root, name, "{}")
    assert_fails(root, capsys, name.rsplit("/", 1)[1])


def git(root, *arguments):
    subprocess.run(["git", "-C", str(root), *arguments], check=True, capture_output=True)


def test_forbidden_file_in_git(root, capsys):
    git(root, "init", "-q")
    p.write(root, ".gitignore", "*.abf\n")
    p.write(root, FORBIDDEN[1], "x")
    assert_passes(root, capsys)  # ignored by Git
    git(root, "add", "-f", FORBIDDEN[1])
    assert_fails(root, capsys, "cache.abf")
    p.write(root, FORBIDDEN[0], "x")
    assert_fails(root, capsys, "a.pbix")  # untracked and not ignored


def test_an_empty_folder_does_not_pass(tmp_path, capsys):
    assert run(tmp_path, capsys)[0] == 1
