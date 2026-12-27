"""Write the public page from the published warehouse: ``python -m public_page``.

Exit code 0 means the site was written; on anything that stops it, a message and exit code 1.
"""

import argparse
import sys
from pathlib import Path

import psycopg

from pipeline import db
from public_page.numbers import Stop, page_data, read_truth
from public_page.render import render

# Seconds to wait for the database to answer.
CONNECT_TIMEOUT = 10


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m public_page", description=__doc__.splitlines()[0])
    parser.add_argument("--truth", type=Path, required=True, help="truth file of the simulator, for the fault table")
    parser.add_argument("--output", type=Path, required=True, help="folder of the site")
    arguments = parser.parse_args(argv)

    try:
        truth = read_truth(arguments.truth)
        with db.connect(connect_timeout=CONNECT_TIMEOUT) as connection:
            data = page_data(connection, truth)
        render(data, arguments.output)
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
