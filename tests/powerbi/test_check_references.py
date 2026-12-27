"""check_references.py on copies of the project, each with one planted error or one right form."""

import importlib.util
import shutil
import subprocess
import zipfile

import pytest
from openpyxl import Workbook

from tests.powerbi import ordinary_model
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
        ("\tmystery Bad = [Net Sales]", "mystery"),
    ],
)
def test_model_dax_that_uses_a_missing_name(root, capsys, block, word):
    p.add_to_table(root, block)
    assert_fails(root, capsys, "dim_product.tmdl", word)


@pytest.mark.parametrize(
    "block",
    [
        "\tmeasure Ok = [Net Sales] // [Ghost]\n\tmeasure Ok2 = [Net Sales] -- [Ghost]\n\tmeasure Ok3 = /*[Ghost]*/ 1",
        "\tmeasure Ok = \"[Ghost] 'Ghost' \"\"[Ghost]\"\"\"",
        "\tmeasure Ok = COUNTROWS('dim_product') + COUNT(dim_product[name]) + [product_code]",
        "\tmeasure Ok = SUMX(ADDCOLUMNS(dim_product, \"@a\", 1), [@a])",
        "\tmeasure Ok = SUMX(SELECTCOLUMNS(dim_product, \"b\", dim_product[name]), [b])",
        "\tmeasure Ok = SUMX(SUMMARIZECOLUMNS(dim_product[name], \"c\", [Net Sales]), [c])",
        "\tmeasure Ok = VAR Total = [Net Sales] VAR t = dim_product RETURN Total + COUNTROWS(t)",
        "\tmeasure Ok = SUMX({1, 2}, [Value]) + DATEDIFF(TODAY(), TODAY(), DAY) + IF(TRUE, BLANK())",
        "\tmeasure Ok =\n\t\t\tVAR x = 1\n\t\t\tRETURN\n\t\t\t\tx\n\t\tformatString: 0",
        "\tmeasure Ok = ```\n\t\t\t[Net Sales]\n\n\t\t\t```\n\t\tformatString: 0",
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
    assert_fails(root, capsys, "missing page", "Resultado contra a meta")


def test_extra_page(root, capsys):
    p.add_page(root, "extra", "Extra page")
    assert_fails(root, capsys, "extra", "Extra page")


def test_extra_page_folder_without_a_page_file(root, capsys):
    (root / p.PAGES / "stray").mkdir()
    assert_fails(root, capsys, "stray")


@pytest.mark.parametrize(
    ("folder", "title"),
    [("b2e5d9f3a8c1470d8a42", "CRM contra ERP"), ("c3f6eaa4b9d2581e9b53", "Posso confiar neste mês?")],
)
def test_each_of_the_other_pages_is_asked_for(root, capsys, folder, title):
    shutil.rmtree(root / p.PAGES / folder)
    assert_fails(root, capsys, "missing page", title)


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (lambda data: data["pageOrder"].reverse(), "not in the expected order"),
        (lambda data: data["pageOrder"].insert(0, data["pageOrder"].pop(1)), "not in the expected order"),
        (lambda data: data.update(activePageName=data["pageOrder"][1]), "does not open on page 1"),
        (lambda data: data.pop("activePageName"), "cannot be read"),
        (lambda data: data["pageOrder"].append("ghost"), "cannot be read"),
    ],
    ids=["reversed", "page 2 first", "opens on page 2", "no opening page", "unknown page listed"],
)
def test_page_order_and_opening_page(root, capsys, change, words):
    p.change_json(root, f"{p.PAGES}/pages.json", change)
    assert_fails(root, capsys, "pages.json", words)


DOWNLOAD = "powerbi/download/commercial-kpi.pbix"


def binary(root, name):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"PK\x03\x04\x00\x00\xff\xfe")


@pytest.mark.parametrize("in_git", [False, True], ids=["without git", "in git"])
def test_the_report_to_download_is_accepted(root, capsys, in_git):
    binary(root, DOWNLOAD)
    if in_git:
        git(root, "init", "-q")
        git(root, "add", "-f", DOWNLOAD)
    assert_passes(root, capsys)


@pytest.mark.parametrize(
    "name",
    [
        "powerbi/commercial-kpi.pbix",
        "powerbi/download/other.pbix",
        "powerbi/download/Commercial-KPI.pbix",
        "powerbi/download/commercial-kpi.PBIX",
        "powerbi/download/old/commercial-kpi.pbix",
    ],
)
def test_any_other_pbix_is_refused(root, capsys, name):
    binary(root, name)
    assert_fails(root, capsys, name)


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


def add_expression(root, text):
    p.write(root, p.EXPRESSIONS, p.read(root, p.EXPRESSIONS) + f"\n{text}\n")


META = ' meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]'
PASSWORD_NAMES = [
    "Password",
    "DatabasePassword",
    "DbPassword",
    "db_password",
    "'Database Password'",
    "PasswordProd",
    "'Password of the database'",
    "dbPasswd",
    "UserPwd",
]


@pytest.mark.parametrize("name", PASSWORD_NAMES)
@pytest.mark.parametrize(
    "value",
    [
        ' "abc123"',
        f' "abc123"{META}',
        '\n\t\t\t"abc123"',
        f'\n\n\t\t\t"abc123"{META}',
        ' ```\n\t\t\t"abc123"\n\t\t\t```',
    ],
    ids=["same line", "meta", "next line", "next line meta", "fenced"],
)
def test_password_parameter(root, capsys, name, value):
    add_expression(root, f"expression {name} ={value}")
    assert_fails(root, capsys, "expressions.tmdl", "password")


@pytest.mark.parametrize(
    "extra",
    [
        {"userPassword": "abc123"},
        {"Database Password": "abc123"},
        {"Password of the database": "abc123"},
        {"pwdProd": "abc123"},
        {"password": {"value": "abc123"}},
    ],
)
def test_password_key_in_json(root, capsys, extra):
    p.change_json(root, p.CARD, lambda data: data.update(extra))
    assert_fails(root, capsys, "visual.json", "password")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Server, Database)", 'Server, Database, [Db_Password="abc"])'),
        ("Server, Database)", 'Server, Database, [#"Database Password" = "abc"])'),
        ("\tcolumn product_code\n", '\tmeasure DbPassword = "abc123"\n\n\tcolumn product_code\n'),
    ],
)
def test_password_in_the_model(root, capsys, old, new):
    p.replace(root, p.TABLE, old, new)
    assert_fails(root, capsys, "dim_product.tmdl", "password")


@pytest.mark.parametrize(
    "block",
    [
        "\t/// Says whether the password was reset\n\tmeasure Resets = 1",
        "\tmeasure 'Users Without Password' = COUNTROWS(dim_product)",
        "\tmeasure PasswordAge = 1\n\t\tformatString: 0",
        "\tcolumn password_changed_at\n\t\tdataType: dateTime\n\t\tsourceColumn: password_changed_at",
        '\tmeasure Hint = "Forgot your password? Ask"',
    ],
)
def test_a_mention_of_a_password_is_not_a_password(root, capsys, block):
    p.add_to_table(root, block)
    assert_passes(root, capsys)


@pytest.mark.parametrize(
    "block",
    [
        '\tmeasure Conn = "Server=127.0.0.1;Uid=app;Pwd=s3cret"',
        '\tcolumn Conn = "Uid=app;Pwd=s3cret"',
        '\tmeasure Note = "Password: s3cret"',
        '\tmeasure Conn = "Uid=app;Pwd=" & "s3cret"',
    ],
    ids=["measure", "calculated column", "colon", "joined literals"],
)
def test_password_inside_a_one_line_measure_or_column(root, capsys, block):
    p.add_to_table(root, block)
    assert_fails(root, capsys, "dim_product.tmdl", "password")


@pytest.mark.parametrize(
    "block",
    [
        '\tmeasure Conn = "Server=127.0.0.1;Uid=app;Pwd=" & [Net Sales]',
        "\tcolumn password_reset\n\t\tdataType: string\n\t\tsourceColumn: password_reset\n\n"
        '\tmeasure Reset = CALCULATE(COUNTROWS(dim_product), dim_product[password_reset] = "yes")',
    ],
    ids=["no fixed password", "comparison with a column"],
)
def test_dax_that_holds_no_password_passes(root, capsys, block):
    p.add_to_table(root, block)
    assert_passes(root, capsys)


OTHER_NAMES = [
    "'Password (prod)'",
    "'Password/prod'",
    "'Password & user'",
    "'Password, prod'",
    "'Password #1'",
    "'Senha password'",
    "'Password do banco é'",
]


@pytest.mark.parametrize("name", OTHER_NAMES)
def test_password_in_a_parameter_with_any_quoted_name(root, capsys, name):
    add_expression(root, f'expression {name} = "abc123"{META}')
    assert_fails(root, capsys, "expressions.tmdl", "password")


@pytest.mark.parametrize("name", OTHER_NAMES)
def test_empty_parameter_with_any_quoted_name_passes(root, capsys, name):
    add_expression(root, f'expression {name} = ""{META}')
    assert_passes(root, capsys)


def test_password_in_a_step_with_a_quoted_name(root, capsys):
    add_expression(root, 'expression O =\n\t\tlet\n\t\t\t#"Password (prod)" = "abc"\n\t\tin\n\t\t\t1')
    assert_fails(root, capsys, "expressions.tmdl", "password")


def calculated_table(root, body):
    head = "table calc\n\n\tcolumn A\n\t\tdataType: string\n\t\tsourceColumn: [A]\n\n"
    text = f"{head}\tpartition calc = calculated\n\t\tmode: import\n\t\tsource =\n{body}\n"
    p.write(root, f"{p.MODEL}/tables/calc.tmdl", text)


def product_source(root, body):
    text = p.read(root, p.TABLE)
    start = text.index("\t\tsource =\n") + len("\t\tsource =\n")
    end = text.index("\n\tannotation PBI_ResultType")
    p.write(root, p.TABLE, text[:start] + body + text[end:])


@pytest.mark.parametrize("tabs", [3, 4])
def test_calculated_table_that_uses_a_missing_name(root, capsys, tabs):
    calculated_table(root, "\t" * tabs + "SUMMARIZE(ghost, ghost[x])")
    assert_fails(root, capsys, "calc.tmdl", "ghost")


@pytest.mark.parametrize("tabs", [3, 4])
def test_another_server_in_a_source_body(root, capsys, tabs):
    product_source(root, "\t" * tabs + 'PostgreSQL.Database("db.example.com", "kpi")\n')
    assert_fails(root, capsys, "dim_product.tmdl", "db.example.com")


def test_right_query_with_three_tabs_passes(root, capsys):
    lines = [
        "\t\t\tlet",
        "\t\t\t\tSource = PostgreSQL.Database(Server, Database),",
        '\t\t\t\tD = Source{[Schema = "marts", Item = "dim_product"]}[Data]',
        "\t\t\tin",
        "\t\t\t\tD",
    ]
    product_source(root, "\n".join(lines) + "\n")
    assert_passes(root, capsys)


@pytest.mark.parametrize(
    "text",
    [
        f'expression DbPassword = ""{META}',
        'expression DbPassword = ""',
        "expression DbPassword =\n\tlineageTag: 11111111-0000-0000-0000-000000000001",
        "expression DbPassword = null",
        'expression O = "Server=127.0.0.1;Uid=app;Pwd=;"',
        'expression O = "Server=127.0.0.1;Uid=app;Pwd="',
        'expression O = [Password = ""]',
    ],
    ids=["meta", "no meta", "nothing", "null", "empty pair", "empty last pair", "empty record field"],
)
def test_an_empty_password_passes(root, capsys, text):
    add_expression(root, text)
    assert_passes(root, capsys)


@pytest.mark.parametrize("value", ["", None, False, [], {"value": ""}])
def test_an_empty_password_key_in_json_passes(root, capsys, value):
    p.change_json(root, p.CARD, lambda data: data.update(userPassword=value))
    assert_passes(root, capsys)


@pytest.mark.parametrize("value", [123456, True, ["abc"]])
def test_a_password_key_in_json_that_is_not_a_text(root, capsys, value):
    p.change_json(root, p.CARD, lambda data: data.update(password=value))
    assert_fails(root, capsys, "visual.json", "password")


def test_prose_with_a_colon_in_a_description_passes(root, capsys):
    p.add_to_table(root, "\t/// Users without a password: see the wiki\n\tmeasure Ok = 1")
    assert_passes(root, capsys)


def test_prose_with_a_colon_in_a_markdown_file_passes(root, capsys):
    p.write(root, "powerbi/checks.md", "# Checks\n\nDatabase password: Desktop asks for it once.\n")
    assert_passes(root, capsys)


def test_password_pair_in_a_description_or_a_markdown_file(root, capsys):
    p.add_to_table(root, "\t/// Connect with Pwd=abc123\n\tmeasure Ok = 1")
    assert_fails(root, capsys, "dim_product.tmdl", "password")
    p.write(root, "powerbi/checks.md", "Connect with Pwd=abc123\n")
    assert_fails(root, capsys, "checks.md", "password")


def test_password_with_a_colon_in_a_text_box(root, capsys):
    p.change_json(root, p.CARD, lambda data: data.update(altText="Password: abc123"))
    assert_fails(root, capsys, "visual.json", "password")


@pytest.mark.parametrize(
    "value",
    ['{"password": "abc"}', '[{"a": {"userPwd": "abc"}}]', '{"a": "{\\"password\\": \\"abc\\"}"}'],
    ids=["object", "list", "twice"],
)
def test_password_in_json_inside_a_string(root, capsys, value):
    p.change_json(root, p.CARD, lambda data: data.update(config=value))
    assert_fails(root, capsys, "visual.json", "password")


def test_empty_password_in_json_inside_a_string_passes(root, capsys):
    p.change_json(root, p.CARD, lambda data: data.update(config='{"password": ""}'))
    assert_passes(root, capsys)


@pytest.mark.parametrize(
    "text",
    [
        "expression DbPassword = 12345",
        "expression O = [Password = 12345]",
        'expression Passwords = {"abc", "def"}',
        'expression O = [Passwords = {"abc"}]',
        'expression DbPassword = "abc" & Server',
        'expression O = let a = 1 // Password: abc\n\t\tin a',
        'expression O = "Server=127.0.0.1;Password of the database=abc"',
        'expression O = "https://app:abc@127.0.0.1/"',
        "annotation DbPassword = abc123",
    ],
)
def test_other_forms_of_password_are_still_caught(root, capsys, text):
    add_expression(root, text)
    assert_fails(root, capsys, "expressions.tmdl", "password")


def test_a_model_with_the_ordinary_features_of_desktop_passes(root, capsys):
    ordinary_model.plant(root)
    assert_passes(root, capsys)


def test_changed_properties_written_by_desktop(root, capsys):
    names = ("IsHidden", "FormatString", "SortByColumn", "SummarizeBy", "Name")
    changed = "".join(f"\t\tchangedProperty = {name}\n" for name in names)
    p.add_to_table(root, f"\tmeasure Changed = 1\n\t\tformatString: 0\n\n{changed}")
    p.replace(root, p.TABLE, "sourceColumn: name\n", f"sourceColumn: name\n\n{changed}")
    p.replace(root, p.TABLE, "table dim_product\n", "table dim_product\n\tchangedProperty = IsHidden\n")
    assert_passes(root, capsys)


WORKBOOK = "powerbi/what_if_targets.xlsx"


def workbook(root, *values):
    book = Workbook()
    book.active.append(["sales_rep_code", "2026-01", *values])
    book.save(root / WORKBOOK)


def test_a_clean_workbook_passes(root, capsys):
    workbook(root, 1000.5, "R16", "https://example.com/home/a")
    assert_passes(root, capsys)


@pytest.mark.parametrize(
    ("value", "word"),
    [
        (r"C:\data\a.csv", "local path"),
        (r"\\fileserver\share", "local path"),
        ("/home/me/a.csv", "local path"),
        ("Password=abc123", "password"),
        ('DbPassword = "abc123"', "password"),
        ("Data Source=db01;Initial Catalog=kpi", "db01"),
    ],
)
def test_workbook_content(root, capsys, value, word):
    workbook(root, value)
    assert_fails(root, capsys, "what_if_targets.xlsx", word)


@pytest.mark.parametrize("content", [b"not a zip", b"PK\x03\x04broken"])
def test_broken_workbook(root, capsys, content):
    (root / WORKBOOK).write_bytes(content)
    assert_fails(root, capsys, "what_if_targets.xlsx", "cannot be")


def test_binary_part_of_a_workbook_is_reported(root, capsys):
    workbook(root)
    with zipfile.ZipFile(root / WORKBOOK, "a") as parts:
        parts.writestr("xl/printerSettings/printerSettings1.bin", b"\x00\x01")
    assert_fails(root, capsys, "what_if_targets.xlsx", "printerSettings1.bin")


@pytest.mark.parametrize("content", [b"\xff\xfe\x00\x81", b"PK\x03\x04\x00\x00"])
def test_another_binary_file_is_reported(root, capsys, content):
    (root / "powerbi" / "data.bin").write_bytes(content)
    assert_fails(root, capsys, "data.bin", "cannot be checked")


def test_entered_data(root, capsys):
    source = (
        'Table.FromRows(Json.Document(Binary.Decompress(Binary.FromText("i44FAA==", BinaryEncoding.Base64), '
        "Compression.Deflate)), let _t = ((type nullable text) meta [Serialized.Text = true]) in type table [c = _t])"
    )
    p.replace(root, p.TABLE, "PostgreSQL.Database(Server, Database)", source)
    assert_passes(root, capsys)


SUBQUERY = {"Name": "sub", "Type": 2, "Expression": {"Subquery": {"Query": {"Version": 2, "From": []}}}}
FROM_SUBQUERY = {"SourceRef": {"Source": "sub"}}


def subquery_filter(field):
    condition = {"In": {"Expressions": [field], "Table": FROM_SUBQUERY}}
    query = {"Version": 2, "From": [SUBQUERY, {"Name": "d", "Entity": "dim_product", "Type": 0}]}
    query["Where"] = [{"Condition": condition}]
    return {"filters": [{"name": "f", "field": column_field("dim_product", "name"), "type": "TopN", "filter": query}]}


@pytest.mark.parametrize(
    "field",
    [
        {"Column": {"Expression": FROM_SUBQUERY, "Property": "ghost"}},
        {"Measure": {"Expression": FROM_SUBQUERY, "Property": "ghost"}},
        {"Hierarchy": {"Expression": FROM_SUBQUERY, "Hierarchy": "ghost"}},
        {
            "HierarchyLevel": {
                "Expression": {"Hierarchy": {"Expression": FROM_SUBQUERY, "Hierarchy": "h"}},
                "Level": "ghost",
            }
        },
        {"Aggregation": {"Expression": {"Column": {"Expression": FROM_SUBQUERY, "Property": "ghost"}}, "Function": 0}},
        {"Hierarchy": {"Expression": {"PropertyVariationSource": {"Expression": FROM_SUBQUERY, "Property": "ghost"}}}},
    ],
)
def test_field_of_a_subquery_is_reported(root, capsys, field):
    p.change_json(root, p.TABLE_VISUAL, lambda data: data.update(filterConfig=subquery_filter(field)))
    assert_fails(root, capsys, "visual.json", "subquery", "ghost")


def test_top_n_filter_passes(root, capsys):
    field = {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "name"}}
    p.change_json(root, p.TABLE_VISUAL, lambda data: data.update(filterConfig=subquery_filter(field)))
    assert_passes(root, capsys)
