"""The worked example as its sources would deliver it: files of a landing folder, and the answers of the CRM's API.

They are written here from the contracts alone, so that the loader is not tested only against files made by the
project's own data generator.
"""

import csv
import io
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import httpx2
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
INPUTS_PATH = ROOT / "tests" / "fixtures" / "worked_example" / "inputs.json"
ERP_INPUTS = {"erp_invoice_lines": "invoice_lines", "erp_cancellations": "cancellations", "erp_returns": "returns"}
CRM_INPUTS = {
    "crm_accounts": "accounts",
    "crm_sales_reps": "sales_reps",
    "crm_territory_assignments": "territory_assignments",
    "crm_opportunities": "deals",
}
CRM_PAGE_SIZE = 100


def _contract(name):
    return json.loads((ROOT / "contracts" / f"{name}.json").read_text(encoding="utf-8"))


def _write(folder, contract, received_on, name, content):
    assert re.fullmatch(contract["file_pattern"], name), f"{name} does not fit the contract {contract['name']}"
    target = folder / contract["source"] / received_on
    target.mkdir(parents=True, exist_ok=True)
    (target / name).write_bytes(content)


def _weekly_deliveries(inputs):
    """Every (period, version, delivery date): each week from the first delivery to the example's ``as_of``."""
    monday = min(date.fromisoformat(row["received_on"]) for name in ERP_INPUTS.values() for row in inputs[name])
    while monday <= date.fromisoformat(inputs["as_of"]):
        year, week, _ = (monday - timedelta(weeks=1)).isocalendar()
        yield f"{year}-W{week:02d}", 1, monday.isoformat()
        monday += timedelta(weeks=1)


def _csv_bytes(contract, rows):
    text = io.StringIO()
    names = [column["name"] for column in contract["columns"]]
    # The rows also have the fields of their delivery, which are not columns. None is written as an empty value.
    writer = csv.DictWriter(
        text, names, delimiter=contract["delimiter"], lineterminator="\n", extrasaction="ignore"
    )
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode(contract["encoding"])


def _write_erp_files(folder, inputs):
    for contract_name, input_name in ERP_INPUTS.items():
        contract = _contract(contract_name)
        # The three files come every week, even with 0 rows. Corrected files are added to them.
        files = {delivery: [] for delivery in _weekly_deliveries(inputs)}
        for row in inputs[input_name]:
            files.setdefault((row["file_week"], row["version"], row["received_on"]), []).append(row)
        for (period, version, received_on), rows in files.items():
            name = f"{input_name}_{period}_v{version}.csv"
            _write(folder, contract, received_on, name, _csv_bytes(contract, rows))


def _without_clock(content):
    """The same workbook without the time of writing, so that equal cells give equal bytes."""
    result = io.BytesIO()
    with ZipFile(io.BytesIO(content)) as source, ZipFile(result, "w") as target:
        for name in source.namelist():
            data = source.read(name)
            if name == "docProps/core.xml":
                data = re.sub(rb"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", b"2000-01-01T00:00:00Z", data)
            target.writestr(ZipInfo(name), data)  # ZipInfo has a fixed date unless one is given.
    return result.getvalue()


def _workbook_bytes(contract, header, rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = contract["sheet"]
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return _without_clock(buffer.getvalue())


def _write_target_files(folder, inputs):
    contract = _contract("targets")
    codes = [column["name"] for column in contract["columns"]]
    files = {}
    for row in inputs["targets"]:
        lines = files.setdefault((row["month"][:4], row["version"], row["received_on"]), {})
        lines.setdefault(tuple(row[code] for code in codes), {})[row["month"]] = Decimal(row["target_amount"])
    for (year, version, received_on), lines in files.items():
        months = [f"{year}-{month:02d}" for month in range(1, 13)]
        # A month without a target is an empty cell.
        rows = [[*line, *(amounts.get(month) for month in months)] for line, amounts in lines.items()]
        content = _workbook_bytes(contract, [*codes, *months], rows)
        _write(folder, contract, received_on, f"targets_{year}_v{version}.xlsx", content)


def write_landing(folder):
    """Write the delivery files below ``folder``, as ``erp/<date>/…`` and ``targets/<date>/…``, and return it.

    Equal calls write equal bytes. Both versions of the corrected week are there.
    """
    inputs = json.loads(INPUTS_PATH.read_text(encoding="utf-8"))
    folder = Path(folder)
    _write_erp_files(folder, inputs)
    _write_target_files(folder, inputs)
    return folder


def _crm_page(contract, rows, params):
    """One answer of the API: records from ``updated_since`` on, ordered by ``updated_at`` and then the key."""
    since, page = params.get("updated_since", ""), int(params.get("page", 1))
    # Timestamps all have the same form, so their text order is their time order.
    found = sorted(
        (row for row in rows if row["updated_at"] >= since),
        key=lambda row: (row["updated_at"], *(row[name] for name in contract["key"])),
    )
    end = page * CRM_PAGE_SIZE
    return {"items": found[end - CRM_PAGE_SIZE : end], "next_page": page + 1 if end < len(found) else None}


def crm_transport():
    """The CRM of the worked example as a transport for ``httpx2.Client``: the API's answers, without a network."""
    inputs = json.loads(INPUTS_PATH.read_text(encoding="utf-8"))
    contracts = {contract["endpoint"]: contract for contract in map(_contract, CRM_INPUTS)}

    def respond(request):
        contract = contracts.get(request.url.path)
        if contract is None:
            return httpx2.Response(404, json={"detail": "Not Found"})
        rows = inputs[CRM_INPUTS[contract["name"]]]
        return httpx2.Response(200, json=_crm_page(contract, rows, request.url.params))

    return httpx2.MockTransport(respond)
