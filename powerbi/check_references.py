"""Checks of the Power BI project that neither the report validator nor Tabular Editor makes.

Names that do not exist, the list of pages, local paths, other servers, passwords and files that must not be in Git.
A form this script does not understand is reported, never skipped. Standard library only.

    python powerbi/check_references.py [--root <folder with a powerbi/ folder>]
"""

import argparse
import html
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

REPOSITORY = Path(__file__).resolve().parents[1]
EXPECTED_PAGES = ["Resultado contra a meta", "CRM contra ERP", "Posso confiar neste mês?"]  # in the report's order
# The one .pbix that may be in Git: the report with its data, saved by hand in Power BI Desktop.
DOWNLOAD = "powerbi/download/commercial-kpi.pbix"
ALLOWED_SERVER = "127.0.0.1"
# The files of the project that Power BI Desktop does not write.
OWN_FILES = {"powerbi/check.py", "powerbi/check_references.py", "powerbi/model_rules.json"}
IMAGES = {".png", ".jpg", ".jpeg", ".gif"}
JSON_SUFFIXES = {".json", ".pbip", ".pbir", ".pbism"}

# TMDL objects and properties whose "=" is followed by DAX.
DAX_KEYWORDS = {
    "measure",
    "column",
    "formatStringDefinition",
    "detailRowsDefinition",
    "defaultDetailRowsDefinition",
    "calculationItem",
    "tablePermission",
    "targetExpression",
    "statusExpression",
    "trendExpression",
    "noSelectionExpression",
    "multipleOrEmptySelectionExpression",
}
M_KEYWORDS = {"expression", "sourceExpression", "pollingExpression"}
# "=" is followed by something that names nothing in the model.
PLAIN_KEYWORDS = {"annotation", "changedProperty", "extendedProperty", "linguisticMetadata"}

DAX_TOKEN = re.compile(
    r"""(?P<skip>\s+|//[^\n]*|--[^\n]*|/\*.*?\*/)
    |(?P<open>/\*)
    |(?P<string>"(?:[^"]|"")*")
    |(?P<table>'(?:[^']|'')*')
    |(?P<bracket>\[(?:[^\]]|\]\])*\])
    |(?P<word>[^\W\d][\w.]*)
    |(?P<number>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+)
    |(?P<punct>&&|\|\||<>|<=|>=|==|[-+*/^&=<>(),{};])
    |(?P<unknown>.)""",
    re.VERBOSE | re.DOTALL,
)
# Words that may come before a [name] without being its table.
OPERATORS = {"return", "in", "not", "and", "or", "by"}
KEYWORDS = OPERATORS | set(
    "var true false asc desc evaluate define order start at dense skip string integer double currency datetime "
    "boolean decimal variant year quarter month week day hour minute second both none oneway "
    "oneway_leftfiltersright oneway_rightfiltersleft alphabetical keep rel abs blanks first last default".split()
)
# Functions whose text arguments may be the name of a new column.
NAMING_FUNCTIONS = set(
    "addcolumns selectcolumns summarizecolumns summarize groupby row datatable addmissingitems "
    "substitutewithindex rollupaddissubtotal rollupissubtotal".split()
)
FIXED_COLUMNS = {"generateseries": "value", "calendar": "date", "calendarauto": "date"}

M_TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|#"(?:[^"]|"")*"|"(?:[^"]|"")*"|[A-Za-z_][\w.]*|\S', re.DOTALL)
# M functions whose first argument says where the data is.
SOURCE_FUNCTION = re.compile(
    r"(?!(?:File|Folder)\.)[A-Za-z]\w*\."
    r"(?:Database|Databases|DataSource|Query|Catalogs|Contents|Feed|Files|Tables|Blobs|BlobContents)"
)
M_NAME = re.compile(r"[A-Za-z_]\w*(?:\.\w+)+")
# Namespaces of the M standard library that reach no data source (Value.NativeQuery is the exception).
M_LIBRARY = set(
    "Any Binary BinaryEncoding Byte Character Combiner Comparer Compression Currency Date DateTime DateTimeZone Day "
    "Decimal Double Duration Error ExtraValues Function GroupKind Guid Int8 Int16 Int32 Int64 JoinAlgorithm JoinKind "
    "JoinSide Lines List Logical MissingField None Null Number Occurrence Order Percentage Precision QuoteStyle Record "
    "Replacer RoundingMode Single Splitter Table Text TextEncoding Time Type Uri Value".split()
)
# They read a file or what another call returned; a path written in the query is checked as a local path.
M_FILE_READERS = set(
    "Csv.Document Excel.Workbook File.Contents Folder.Contents Folder.Files "
    "Json.Document Xml.Document Xml.Tables".split()
)
# A dotted name that is no function: "Enter data" writes it in the type of a text column.
M_PLAIN_NAMES = {"Serialized.Text"}
CONNECTION = re.compile(
    r"(?i)\b(?:data source|server|host|address|addr|network address)\s*=\s*([^\s;\"'][^;\"\r\n]*)"
)
URL = re.compile(r"\bhttps?://[^\s\"']+")
LOCAL_PATH = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/]|(?<![\\\w])\\\\[A-Za-z0-9][\w.$-]*|/home/|/Users/")

# A password is a fixed text given to a name that holds one of these words. The names and values are found first,
# by the form of each file; is_password alone decides.
PASSWORD_WORDS = "password|passwd|pwd"
PASSWORD_NAME = re.compile(PASSWORD_WORDS, re.IGNORECASE)
# "name=value" or "name: value" inside a text. A quoted name may go on after the word, up to its closing quote.
PAIR = re.compile(
    rf"(?P<name>(?:{PASSWORD_WORDS})(?:[^\"'=:;\n]*[\"']|\w*(?:[.-]\w+)*))\]?"
    r"(?P<separator>\s*=\s*|[ \t]*:[ \t]*)"
    r"(?P<value>\"(?:[^\"\n]|\"\")*\"|'[^'\n]*'|[\"']|[^\s;]*)",
    re.IGNORECASE,
)
CONNECTION_KEY = re.compile(r"[\w .:-]*")  # what may stand before "=" between two ";" of a connection string
URL_PASSWORD = re.compile(r"://[^/\s\"':]+:[^/\s\"'@]+@")
# DAX and Power Query, only as far as it takes to tell names, texts and comments apart.
CODE_TOKEN = re.compile(
    r"""(?P<comment>//[^\n]*|--[^\n]*|/\*.*?\*/)
    |(?P<name>\#"(?:[^"]|"")*"|'(?:[^']|'')*'|[^\W\d]\w*(?:\.\w+)*)
    |(?P<string>"(?:[^"]|"")*")
    |(?P<number>\d+(?:\.\d+)?)
    |(?P<punct><=|>=|<>|=>|\S)""",
    re.VERBOSE | re.DOTALL,
)


class Node:
    """One line of a TMDL file, with its expression and the lines indented under it."""

    def __init__(self, keyword, name="", expression=None, value=None, line=0, expression_line=0):
        self.keyword, self.name, self.expression, self.value = keyword, name, expression, value
        self.line, self.expression_line = line, expression_line
        self.children = []

    def walk(self):
        for child in self.children:
            yield self, child
            yield from child.walk()


def unquote(name):
    name = name.strip()
    return name[1:-1].replace("''", "'") if len(name) > 1 and name[0] == name[-1] == "'" else name


def parse_tmdl(text, report):
    lines = text.split("\n")
    root = Node("file")
    stack = [(-1, root)]
    position = 0
    while position < len(lines):
        line = lines[position]
        position += 1
        body = line.strip()
        if not body or body.startswith("///"):
            continue
        indent = len(line) - len(line.lstrip("\t"))
        if line[indent] == " ":
            report(f"line {position} is indented with spaces and cannot be read: '{body}'")
        match = re.match(r"((?:'(?:[^']|'')*'|[^'=:])+?)\s*([=:])\s*(.*)$", body)
        head, separator, rest = match.groups() if match else (body, None, None)
        keyword, _, name = head.partition(" ")
        node = Node(keyword, unquote(name), line=position)
        if separator == ":":
            node.value = rest
        elif separator == "=":
            block, first = [], position + 1
            if rest.startswith("```"):
                while position < len(lines) and lines[position].strip() != "```":
                    block.append(lines[position])
                    position += 1
                if position == len(lines):
                    report(f"'{head}' opens ``` and never closes it")
                position += 1
            elif not rest:
                # The body of a partition source may start one tab deeper than "source"; other bodies, two.
                body_indent = "\t" * (indent + (1 if keyword == "source" else 2))
                while position < len(lines) and (
                    not lines[position].strip() or lines[position].startswith(body_indent)
                ):
                    block.append(lines[position])
                    position += 1
            node.expression = "\n".join(block) if block else rest
            node.expression_line = first if block else node.line
        while stack[-1][0] >= indent:
            stack.pop()
        stack[-1][1].children.append(node)
        stack.append((indent, node))
    return root


def collect_model(trees):
    """Tables with their columns, measures and hierarchies. Names are compared without case, as DAX does."""
    tables = {}
    for tree in trees:
        for node in tree.children:
            if node.keyword != "table":
                continue
            table = tables.setdefault(node.name.casefold(), {"column": set(), "measure": set(), "hierarchy": {}})
            for child in node.children:
                if child.keyword in ("column", "measure"):
                    table[child.keyword].add(child.name.casefold())
                elif child.keyword == "hierarchy":
                    levels = {level.name.casefold() for level in child.children if level.keyword == "level"}
                    table["hierarchy"][child.name.casefold()] = levels
    return tables


def check_dax(expression, tables, report):
    tokens = []
    for match in DAX_TOKEN.finditer(expression):
        kind, text = match.lastgroup, match.group()
        if kind in ("unknown", "open"):
            report(f"has DAX that cannot be read at '{text}'")
            return
        if kind != "skip":
            tokens.append((kind, text))

    lower = [text.lower() for _, text in tokens]
    variables = {lower[i + 1] for i in range(len(tokens) - 1) if lower[i] == "var"}
    created, frames, constructor = set(), [], False
    for i, (kind, text) in enumerate(tokens):
        if text in ("(", "{"):
            frames.append(lower[i - 1] if text == "(" and i else text)
            constructor = constructor or text == "{"
            if text == "(" and i and lower[i - 1] in FIXED_COLUMNS:
                created.add(FIXED_COLUMNS[lower[i - 1]])
        elif text in (")", "}"):
            if not frames:
                report(f"has DAX with a '{text}' that opens nowhere")
                return
            frames.pop()
        elif kind == "string" and frames and frames[-1] in NAMING_FUNCTIONS:
            created.add(text[1:-1].replace('""', '"').casefold())
    if frames:
        report("has DAX with a bracket that is never closed")

    columns = {name for table in tables.values() for name in table["column"]}
    measures = {name for table in tables.values() for name in table["measure"]}
    for i, (kind, text) in enumerate(tokens):
        following = tokens[i + 1] if i + 1 < len(tokens) else ("", "")
        if kind == "bracket":
            name = text[1:-1].replace("]]", "]")
            key = name.casefold()
            previous = tokens[i - 1] if i else ("", "")
            if previous[0] == "table" or (previous[0] == "word" and previous[1].lower() not in OPERATORS):
                table = tables.get(unquote(previous[1]).casefold())
                if table is None:
                    report(f"uses a table that does not exist: '{unquote(previous[1])}'")
                elif key not in table["column"] | table["measure"]:
                    report(f"uses a name that does not exist: '{unquote(previous[1])}[{name}]'")
            elif key not in measures | columns | created and not (constructor and re.fullmatch(r"value\d*", key)):
                report(f"uses a name that does not exist: '[{name}]'")
        elif kind == "table" and following[0] != "bracket":
            if unquote(text).casefold() not in tables:
                report(f"uses a table that does not exist: '{unquote(text)}'")
        elif kind == "word" and following[1] != "(" and following[0] != "bracket":
            word = text.lower()
            date_literal = word == "dt" and following[0] == "string"
            declaration = i and lower[i - 1] == "var"
            if not (date_literal or declaration or word in KEYWORDS | variables or text.casefold() in tables):
                report(f"uses a name that is not a table, a variable or a known word: '{text}'")


def server_problems(value):
    """What is wrong with a text that says where the data is."""
    if "=" in value and not value.lower().startswith("http"):
        places = CONNECTION.findall(value)
        if not places:
            return [f"cannot tell which server is in the connection string '{value}'"]
    else:
        places = [value]
    problems = []
    for place in places:
        place = place.strip()
        if "://" in place:
            host = urlsplit(place).hostname
        else:
            host = re.split(r"[:,\\/]", place.removeprefix("tcp:"))[0]
        if host != ALLOWED_SERVER:
            problems.append(f"names a server other than {ALLOWED_SERVER}: '{host}'")
    return problems


def literal(expression):
    match = re.match(r'\s*"((?:[^"]|"")*)"\s*(?:meta\b.*)?$', expression, re.DOTALL)
    return match.group(1).replace('""', '"') if match else None


def check_m(expression, parameters, report):
    tokens = [token for token in M_TOKEN.findall(expression) if not token.startswith(("//", "/*"))]
    for token in tokens:
        if token.startswith('"') and CONNECTION.search(token[1:-1]):
            for problem in server_problems(token[1:-1]):
                report(problem)
    for i, token in enumerate(tokens):
        before, after, argument = (tokens[j] if 0 <= j < len(tokens) else "" for j in (i - 1, i + 1, i + 2))
        if before == "#" and token == "shared":
            report("uses '#shared', which this check cannot vouch for")
        if not M_NAME.fullmatch(token) or (before == "[" and after == "]"):  # [a.b] is the name of a field
            continue
        library = token.split(".")[0] in M_LIBRARY and token != "Value.NativeQuery"
        if library or token in M_FILE_READERS | M_PLAIN_NAMES:
            continue
        if not SOURCE_FUNCTION.fullmatch(token) or after != "(":
            report(f"uses '{token}', which this check cannot vouch for")
            continue
        alone = i + 3 < len(tokens) and tokens[i + 3] in (",", ")")
        value = None
        if alone and argument.startswith('"'):
            value = argument[1:-1].replace('""', '"')
        elif alone:
            value = parameters.get(argument.removeprefix('#"').removesuffix('"'))
        if value is None:
            report(f"'{token}' takes its server from something that cannot be read: '{argument}'")
        else:
            for problem in server_problems(value):
                report(problem)


def check_model(files, root, problems):
    trees = {}
    for path in files:
        name = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        trees[name] = parse_tmdl(text, lambda message, name=name: problems.append(f"{name}: {message}"))
    tables = collect_model(trees.values())
    if not tables:
        problems.append("powerbi: no table of a model was found")

    parameters = {}
    for tree in trees.values():
        for node in tree.children:
            if node.keyword == "expression" and (value := literal(node.expression or "")) is not None:
                parameters[node.name] = value

    def has(table, kind, name):
        return name.casefold() in tables.get(table.casefold(), {}).get(kind, ())

    for name, tree in trees.items():

        def visit(node, table, parent, file=name):
            if node.keyword == "table":
                table = node.name
            own = f"partition '{parent.name}'" if node.keyword == "source" else f"{node.keyword} '{node.name}'"
            if table and node.keyword != "table":
                own = f"table '{table}', {own}"

            def report(message, label=own):
                problems.append(f"{file}: {label} {message}")

            if node.expression is not None:
                if node.keyword in DAX_KEYWORDS:
                    check_dax(node.expression, tables, report)
                elif node.keyword in M_KEYWORDS:
                    check_m(node.expression, parameters, report)
                elif node.keyword == "partition":
                    if node.expression not in ("m", "calculated"):
                        report(f"is of a type that cannot be checked: '{node.expression}'")
                elif node.keyword == "source" and parent.keyword == "partition" and parent.expression == "m":
                    check_m(node.expression, parameters, report)
                elif node.keyword == "source" and parent.keyword == "partition":
                    check_dax(node.expression, tables, report)
                elif node.keyword not in PLAIN_KEYWORDS:
                    report("has an expression that this check does not read")
            if node.keyword == "expression" and re.search("server|host", node.name, re.IGNORECASE):
                value = parameters.get(node.name)
                for problem in ["is not a fixed text"] if value is None else server_problems(value):
                    report(problem)
            value = (node.value or "").strip()
            if node.keyword == "connectionString":
                for problem in server_problems(value):
                    report(problem)
            if node.keyword in ("fromColumn", "toColumn", "defaultColumn", "defaultHierarchy"):
                kind = "hierarchy" if node.keyword == "defaultHierarchy" else "column"
                parts = [unquote(part) for part in re.findall(r"'(?:[^']|'')*'|[^.\s]+", value)]
                if len(parts) != 2 or not has(parts[0], kind, parts[1]):
                    label = f"{parent.keyword} '{parent.name}'"
                    report(f"uses a {kind} that does not exist: '{value}'", label)
            if node.keyword == "sortByColumn" or (node.keyword == "column" and parent.keyword == "level"):
                if not has(table, "column", unquote(value)):
                    report(f"uses a column that does not exist: '{unquote(value)}'", f"table '{table}'")
            for child in node.children:
                visit(child, table, node)

        for node in tree.children:
            visit(node, "", tree)
    return tables


def check_report_json(data, tables, report):
    def entity_of(expression, aliases):
        reference = expression.get("SourceRef") if isinstance(expression, dict) else None
        if not isinstance(reference, dict):
            return None
        return reference.get("Entity") or aliases.get(reference.get("Source"))

    def check_field(kind, field, aliases):
        expression = field.get("Expression")
        name = field.get({"Hierarchy": "Hierarchy", "HierarchyLevel": "Level"}.get(kind, "Property"), "")
        inner = {}
        if kind == "HierarchyLevel":
            inner = expression.get("Hierarchy", {}) if isinstance(expression, dict) else {}
            expression = inner.get("Expression")
        elif not isinstance(expression, dict) or "SourceRef" not in expression:
            report(f"has a form of {kind} that cannot be checked: {json.dumps(expression)}")
            return
        entity = entity_of(expression, aliases)
        if entity is False:  # the alias of a subquery, which has no table of the model
            alias = expression["SourceRef"]["Source"]
            report(f"uses a {kind} of a subquery, which cannot be checked: '{alias}.{name}'")
            return
        if kind == "HierarchyLevel":
            levels = tables.get(str(entity).casefold(), {}).get("hierarchy", {})
            if name.casefold() not in levels.get(inner.get("Hierarchy", "").casefold(), ()):
                report(f"uses a hierarchy level that does not exist: '{entity}.{inner.get('Hierarchy')}.{name}'")
            return
        if entity is None:  # an unknown alias or table, reported at the SourceRef
            return
        key = {"Column": "column", "Measure": "measure", "Hierarchy": "hierarchy", "PropertyVariationSource": "column"}
        if name.casefold() not in tables.get(entity.casefold(), {}).get(key[kind], ()):
            report(f"uses a {key[kind]} that does not exist: '{entity}.{name}'")

    def walk(node, aliases, parent):
        if isinstance(node, list):
            for item in node:
                walk(item, aliases, parent)
        if not isinstance(node, dict):
            return
        if isinstance(node.get("From"), list):
            # False stands for a subquery: a known alias with no table of the model behind it.
            aliases = aliases | {entry.get("Name"): entry.get("Entity", False) for entry in node["From"]}
            for entry in node["From"]:
                if "Entity" in entry and entry["Entity"].casefold() not in tables:
                    report(f"uses a table that does not exist: '{entry['Entity']}'")
        if "Property" in node and parent not in ("Column", "Measure", "PropertyVariationSource"):
            report(f"has a field expression that cannot be checked: '{parent}'")
        for key, value in node.items():
            if key == "SourceRef":
                if value.get("Schema"):
                    report(f"uses a report-level object that cannot be checked: {json.dumps(value)}")
                elif "Entity" in value:
                    if value["Entity"].casefold() not in tables:
                        report(f"uses a table that does not exist: '{value['Entity']}'")
                elif value.get("Source") not in aliases:
                    report(f"uses an alias that does not exist: '{value.get('Source')}'")
            elif key in ("Column", "Measure", "Hierarchy", "HierarchyLevel", "PropertyVariationSource"):
                if isinstance(value, dict):
                    check_field(key, value, aliases)
            elif key in ("NativeVisualCalculation", "SelectRef", "TransformTableRef"):
                report(f"has a form that cannot be checked: '{key}'")
            elif key == "field" and isinstance(value, dict):
                unknown = set(value) - {"Column", "Measure", "Aggregation", "Hierarchy", "HierarchyLevel"}
                if unknown:
                    report(f"has a field expression that cannot be checked: '{', '.join(sorted(unknown))}'")
            walk(value, aliases, key)

    walk(data, {}, "")


def check_pages(root, problems):
    missing = list(EXPECTED_PAGES)
    titles, wrong = {}, False
    for folder in sorted(root.glob("powerbi/*.Report/definition/pages/*")):
        if not folder.is_dir():
            continue
        name = folder.relative_to(root).as_posix()
        try:
            page = json.loads((folder / "page.json").read_text(encoding="utf-8-sig"))
            title = page["displayName"]
            titles[page["name"]] = title
        except (OSError, ValueError, KeyError, TypeError):
            problems.append(f"{name}: unexpected page folder '{folder.name}' with no readable page.json")
            wrong = True
            continue
        if title in missing:
            missing.remove(title)
        else:
            problems.append(f"{name}: unexpected page '{title}'")
            wrong = True
    problems += [f"powerbi: missing page '{title}'" for title in missing]
    # With the right pages there, their order and the page the report opens on.
    if not (wrong or missing):
        for path in sorted(root.glob("powerbi/*.Report/definition/pages")):
            check_page_order(path / "pages.json", path.relative_to(root).as_posix(), titles, problems)


def check_page_order(path, folder, titles, problems):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        order = [titles[page] for page in data["pageOrder"]]
        first, opening = data["pageOrder"][0], data["activePageName"]
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        problems.append(f"{folder}/pages.json: the order of the pages cannot be read")
        return
    if order != EXPECTED_PAGES:
        problems.append(f"{folder}/pages.json: the pages are not in the expected order: {', '.join(order)}")
    elif opening != first:
        problems.append(f"{folder}/pages.json: the report does not open on page 1")


def listed_files(root):
    """Files in Git, or about to be. Outside a Git repository, every file."""
    try:
        top = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if top.returncode == 0 and Path(top.stdout.strip()).resolve() == root:
            command = ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
            output = subprocess.run(command, capture_output=True, check=True).stdout.decode("utf-8")
            return [name for name in output.split("\0") if name]
    except FileNotFoundError:
        pass
    skipped = {".git", ".venv", "__pycache__"}
    paths = (path.relative_to(root) for path in root.rglob("*") if path.is_file())
    return [path.as_posix() for path in paths if not skipped & set(path.parts)]


def json_strings(node, key=""):
    if isinstance(node, dict):
        for name, value in node.items():
            yield key, name
            yield from json_strings(value, name)
    elif isinstance(node, list):
        for value in node:
            yield from json_strings(value, key)
    elif isinstance(node, str):
        yield key, node


def is_password(name, value):
    """The one decision: value is the fixed text given to name, or "" when there is none."""
    return bool(value) and PASSWORD_NAME.search(name) is not None


def written_value(text):
    """The fixed text in a value written as is: "" for nothing, empty quotes, null, false and empty brackets."""
    if len(text) > 1 and text[0] in "\"'":
        return text[1:-1]
    bare = text.rstrip(",")
    return "" if bare in ("{}", "[]") or bare.rstrip(")]}").lower() in ("", "null", "false") else bare


def text_pairs(text, colon):
    """Offset, name and value of the pairs inside a text. Prose is read only for "name=value" (colon=False)."""
    for match in PAIR.finditer(text):
        if colon or "=" in match["separator"]:
            yield match.start(), match["name"], written_value(match["value"])
    if ";" in text:  # a connection string, where a name may be of several words
        offset = 0
        for segment in text.split(";"):
            name, separator, value = segment.partition("=")
            name = name.rsplit("\n", 1)[-1]
            if separator and CONNECTION_KEY.fullmatch(name):
                yield offset, name, written_value(value.strip())
            offset += len(segment) + 1


def embedded_json(text):
    """The object or list that a text holds as JSON, or None."""
    if not text.lstrip().startswith(("{", "[")):
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def text_passwords(text, colon=True):
    """Offsets of the passwords inside a text."""
    data = embedded_json(text)
    if data is not None:
        if any(True for _ in json_passwords(data)):
            yield 0
        return
    for match in URL_PASSWORD.finditer(text):
        yield match.start()
    for offset, name, value in text_pairs(text, colon):
        if is_password(name, value):
            yield offset


def holds_value(node):
    if isinstance(node, (dict, list)):
        return any(map(holds_value, node.values() if isinstance(node, dict) else node))
    return node is not None and node is not False and node != ""


def json_passwords(node, key=""):
    """For each password in a JSON value, the key it is under and whether that key is its name."""
    if isinstance(node, dict):
        for name, value in node.items():
            if is_password(name, holds_value(value)):
                yield name, True
            yield from json_passwords(value, name)
    elif isinstance(node, list):
        for value in node:
            yield from json_passwords(value, key)
    elif isinstance(node, str) and any(True for _ in text_passwords(node)):
        yield key, False


def code_tokens(expression):
    return [(match.lastgroup, match.group(), match.start()) for match in CODE_TOKEN.finditer(expression)]


def string_text(token):
    return token[1:-1].replace('""', '"')


def fixed_text(tokens):
    """The text that an expression starts with, written in it: literals joined by "&", a number or true."""
    parts, expects_value = [], True
    for kind, text, _ in tokens:
        if kind == "comment" or text in ("(", "{"):  # the first item of a list counts
            continue
        if expects_value and kind == "string":
            parts.append(string_text(text))
        elif expects_value and not parts and (kind == "number" or text.lower() == "true"):
            return text
        elif expects_value or text not in ("&", ")"):
            break
        expects_value = text == "&"
    return "".join(parts)


def declared_value(expression, dax):
    """The fixed text given to a declaration. A DAX expression that computes something, a number included, is none."""
    tokens = code_tokens(expression)
    if dax and not all(kind in ("string", "comment") or text in ("(", ")", "&") for kind, text, _ in tokens):
        return ""
    return fixed_text(tokens)


def code_passwords(expression):
    """Offsets of the passwords in DAX or Power Query: record fields, steps, variables, texts and comments."""
    tokens = code_tokens(expression)
    for i, (kind, text, offset) in enumerate(tokens):
        if text == "=":
            # The words before "=". A column in brackets that is compared has "]" there, so it gives no name.
            start = i
            while start and tokens[start - 1][0] == "name":
                start -= 1
            name = " ".join(token[1] for token in tokens[start:i])
            if is_password(name, fixed_text(tokens[i + 1 :])):
                yield offset
        piece = None
        if kind == "comment":
            piece = text
        elif kind == "string" and not (i > 1 and tokens[i - 1][1] == "&" and tokens[i - 2][0] == "string"):
            piece, following = string_text(text), i + 1
            while following + 1 < len(tokens) and tokens[following][1] == "&" and tokens[following + 1][0] == "string":
                piece += string_text(tokens[following + 1][1])
                following += 2
        if piece is not None:
            for _ in text_passwords(piece):
                yield offset


def tmdl_passwords(text):
    """Line numbers of the passwords in a TMDL file."""
    for number, line in enumerate(text.split("\n"), 1):
        if line.strip().startswith("///") and any(True for _ in text_passwords(line.strip()[3:], colon=False)):
            yield number
    # What cannot be parsed is reported by the check of the model.
    for parent, node in parse_tmdl(text, lambda message: None).walk():
        name = node.name or node.keyword
        source = node.keyword == "source" and parent.keyword == "partition"
        dax = node.keyword in DAX_KEYWORDS or (source and parent.expression != "m")
        if node.expression is not None and (dax or source or node.keyword in M_KEYWORDS):
            if is_password(name, declared_value(node.expression, dax)):
                yield node.line
            for offset in code_passwords(node.expression):
                yield node.expression_line + node.expression.count("\n", 0, offset)
        elif node.keyword != "partition":  # the "value" of a partition is its type
            value = (node.expression if node.expression is not None else node.value or "").strip()
            if is_password(name, written_value(value)) or any(True for _ in text_passwords(value)):
                yield node.line


def check_passwords(text, report, colon=True):
    for offset in text_passwords(text, colon):
        report(f"line {text.count(chr(10), 0, offset) + 1} holds a password")


def check_connections(strings, report):
    for key, value in strings:
        if "connectionstring" in key.lower() or (";" in value and CONNECTION.search(value)):
            for problem in server_problems(value):
                report(problem)


def check_paths(strings, report):
    for _, value in strings:
        if match := LOCAL_PATH.search(URL.sub("", value)):
            report(f"holds a local path: '{match.group()}'")


def check_workbook(path, report):
    """A workbook is a zip of XML parts: each gets the checks of a text file."""
    try:
        with zipfile.ZipFile(path) as archive:
            parts = {part: archive.read(part) for part in archive.namelist() if not part.endswith("/")}
    except Exception as error:  # a damaged zip raises errors of many types
        report(f"cannot be read as a workbook: {error}")
        return
    for part, content in parts.items():
        if Path(part).suffix.lower() in IMAGES:
            continue

        def report_part(message, part=part):
            report(f"part '{part}' {message}")

        try:
            if not part.lower().endswith((".xml", ".rels", ".vml")):
                raise ValueError("not an XML part")
            text = content.decode("utf-8-sig")
        except ValueError:
            report_part("cannot be checked")
            continue
        # Tags and contents apart, so that "&quot;" and the like are read as the characters they stand for.
        pieces = [html.unescape(piece) for piece in re.split("[<>]", text)]
        check_passwords("\n".join(pieces), report_part)
        if any(embedded_json(piece) is not None and any(True for _ in text_passwords(piece)) for piece in pieces):
            report_part("holds a password")
        strings = [("", piece) for piece in pieces]
        check_connections(strings, report_part)
        check_paths(strings, report_part)


def check_content(name, path, tables, problems):
    def report(message):
        problems.append(f"{name}: {message}")

    if path.suffix.lower() == ".xlsx":
        check_workbook(path, report)
        return
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        report("is not UTF-8 text and cannot be checked")
        return
    if "\0" in text:
        report("is a binary file that cannot be checked")
        return
    unix_text = text.replace("\r\n", "\n")
    strings = [("", line) for line in text.splitlines()]
    parsed = False
    if path.suffix in JSON_SUFFIXES or path.name == ".platform":
        try:
            data = json.loads(text)
        except ValueError as error:
            report(f"cannot be read as JSON: {error}")
        else:
            parsed = True
            strings = list(json_strings(data))
            if ".Report/definition" in name:
                if path.name == "reportExtensions.json":
                    report("has report-level measures, which cannot be checked")
                check_report_json(data, tables, report)
            for key, named in json_passwords(data):
                under = f" under the key '{key}'" if key else ""
                report(f"holds a password{under}" if named else f"holds a password in a text{under}")
            check_connections(strings, report)
    if path.suffix.lower() == ".tmdl":
        for number in tmdl_passwords(unix_text):
            report(f"line {number} holds a password")
    elif not parsed:
        check_passwords(unix_text, report, colon=path.suffix.lower() != ".md")
    check_paths(strings, report)


def find_problems(root):
    problems = []
    tables = check_model(sorted(root.glob("powerbi/*.SemanticModel/definition/**/*.tmdl")), root, problems)
    if not any(root.glob("powerbi/*.Report/definition/**/*.json")):
        problems.append("powerbi: no report was found")
    check_pages(root, problems)
    for name in listed_files(root):
        path = root / name
        if name == DOWNLOAD:  # binary: saved by Desktop, not read here
            continue
        if path.suffix.lower() == ".pbix" or path.name.lower() in ("cache.abf", "localsettings.json"):
            problems.append(f"{name}: must not be in Git")
        elif name.startswith("powerbi/") and name not in OWN_FILES and path.suffix.lower() not in IMAGES:
            if path.is_file():
                check_content(name, path, tables, problems)
    return list(dict.fromkeys(problems))


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=REPOSITORY, help="folder that holds the powerbi/ folder")
    problems = find_problems(parser.parse_args(arguments).root.resolve())
    for problem in problems:
        print(" ".join(problem.split()))
    print(f"check_references: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
