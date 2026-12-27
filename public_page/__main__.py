"""Write the public page from the published warehouse: ``python -m public_page``.

Exit code 0 means the site was written; on anything that stops it, a message and exit code 1.
"""

import argparse
import sys
from pathlib import Path

import psycopg

from pipeline import db
from public_page.downloads import find_downloads
from public_page.numbers import Stop, page_data, read_truth
from public_page.render import render

# Seconds to wait for the database to answer.
CONNECT_TIMEOUT = 10


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m public_page", description=__doc__.splitlines()[0])
    parser.add_argument("--truth", type=Path, required=True, help="truth file of the simulator, for the fault table")
    parser.add_argument("--output", type=Path, required=True, help="folder of the site")
    parser.add_argument("--report", type=Path, help="Excel report to offer for download")
    parser.add_argument("--power-bi", type=Path, help="folder with the .pbix, its date and the three page images")
    parser.add_argument("--catalogue", type=Path, help="data catalogue, one HTML file")
    arguments = parser.parse_args(argv)

    try:
        downloads = find_downloads(arguments.report, arguments.power_bi, arguments.catalogue)
        truth = read_truth(arguments.truth)
        with db.connect(connect_timeout=CONNECT_TIMEOUT) as connection:
            data = page_data(connection, truth)
        render(data, arguments.output, downloads)
    except Stop as error:
        message = str(error)
    except psycopg.Error as error:
        message = f"The database cannot be used: {error}"
    except OSError as error:
        message = f"Cannot write the site to {arguments.output}: {error}"
    else:
        print(f"Wrote the site to {arguments.output}.")
        return 0
    print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
