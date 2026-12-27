"""The files that the site offers beside the page. Each one is optional; all are checked before anything is written."""

import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import quote

from public_page.numbers import Stop

PBIX = "commercial-kpi.pbix"
DATE_FILE = "as_of.txt"
# The pictures of the three pages of the Power BI report, in its order.
IMAGES = ("page-1.png", "page-2.png", "page-3.png")
CATALOGUE = "docs/index.html"


def _in_site(name: str) -> str:
    return f"downloads/{name}"


@dataclass(frozen=True)
class Downloads:
    report: Path | None = None
    power_bi: Path | None = None  # the folder
    power_bi_as_of: date | None = None  # the date of the data inside the .pbix, not of the page
    catalogue: Path | None = None

    def files(self) -> dict[str, Path]:
        """Each file of the site, by its place in it, with where it comes from."""
        files = {}
        if self.report:
            files[_in_site(self.report.name)] = self.report
        if self.power_bi:
            files |= {_in_site(name): self.power_bi / name for name in (PBIX, *IMAGES)}
        if self.catalogue:
            files[CATALOGUE] = self.catalogue
        return files

    def copy(self, output: Path) -> None:
        for place, source in self.files().items():
            (output / place).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, output / place)


def _size(path: Path, lang: str) -> str:
    size = path.stat().st_size
    if size < 1024 * 1024:
        return f"{max(1, round(size / 1024))} KB"
    megabytes = f"{size / (1024 * 1024):.1f}"
    return f"{megabytes.replace('.', ',') if lang == 'pt' else megabytes} MB"


def links(downloads: Downloads, lang: str, root: str) -> dict:
    """What the page in *lang* links, with addresses that start at *root*."""

    def file(source: Path) -> dict[str, str]:
        return {"href": root + quote(_in_site(source.name)), "size": _size(source, lang)}

    return {
        "report": file(downloads.report) if downloads.report else None,
        "power_bi": file(downloads.power_bi / PBIX) if downloads.power_bi else None,
        "images": [root + _in_site(name) for name in IMAGES] if downloads.power_bi else [],
        "catalogue": root + CATALOGUE if downloads.catalogue else None,
    }


def _need(path: Path) -> None:
    if not path.is_file():
        raise Stop(f"Cannot read {path}: there is no such file.")


def find_downloads(report: Path | None, power_bi: Path | None, catalogue: Path | None) -> Downloads:
    """The downloads that were asked for; ``Stop`` names the first file that is missing or has no date."""
    needed = [report, *(power_bi / name for name in (PBIX, DATE_FILE, *IMAGES))] if power_bi else [report]
    for path in (*needed, catalogue):
        if path is not None:
            _need(path)

    power_bi_as_of = None
    if power_bi:
        date_file = power_bi / DATE_FILE
        try:
            power_bi_as_of = date.fromisoformat(date_file.read_text(encoding="utf-8-sig").strip())
        except (OSError, ValueError):
            raise Stop(f"Cannot read a date from {date_file}: it must hold one date as YYYY-MM-DD.") from None
    return Downloads(report, power_bi, power_bi_as_of, catalogue)
