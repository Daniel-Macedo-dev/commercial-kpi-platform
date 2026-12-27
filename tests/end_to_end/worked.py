"""The worked example for ``python -m pipeline``: its landing folder, its CRM over HTTP and what was published."""

import contextlib
import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx2

from tests.worked_example_files import crm_transport

AS_OF = date(2026, 4, 27)
RAW = (
    "erp_invoice_line",
    "erp_cancellation",
    "erp_return_line",
    "target_cell",
    "crm_account",
    "crm_sales_rep",
    "crm_territory_assignment",
    "crm_opportunity",
)


@contextlib.contextmanager
def crm_server(change=None):
    """The URL of the CRM. ``change(path, records)`` may alter the records of an answer, or return another status."""
    transport = crm_transport()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            response = transport.handle_request(httpx2.Request("GET", f"http://crm.test{self.path}"))
            body, status = response.read(), response.status_code
            if change and status == 200:
                answer = json.loads(body)
                status = change(self.path, answer["items"]) or status
                body = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *arguments):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def rows_of(connection, schema, tables):
    """The rows of each table as texts, in a fixed order."""
    return {
        table: [row for (row,) in connection.execute(f"select t::text from {schema}.{table} as t order by 1")]
        for table in tables
    }


def marts(connection):
    """The published tables, the view of the checks left out."""
    names = connection.execute(
        "select table_name from information_schema.tables "
        "where table_schema = 'marts' and table_type = 'BASE TABLE' order by 1"
    ).fetchall()
    return rows_of(connection, "marts", [name for (name,) in names])
