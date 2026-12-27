"""The written files in a real browser: narrow screen and keyboard."""

import pytest

from public_page.downloads import find_downloads
from public_page.render import REPOSITORY, render
from tests.public_page.sample import download_files, sample_data

PAGES = {"pt": ("index.html", "en/index.html"), "en": ("en/index.html", "index.html")}
FOCUSABLE = "a[href], [tabindex='0']"
# The place of the focused element among the focusable ones, and whether an outline or a ring shows it.
FOCUSED = f"""() => {{
    const element = document.activeElement;
    const style = getComputedStyle(element);
    const outline = style.outlineStyle !== "none" && parseFloat(style.outlineWidth) > 0;
    return [[...document.querySelectorAll("{FOCUSABLE}")].indexOf(element), outline || style.boxShadow !== "none"];
}}"""


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp("site")
    render(sample_data(), folder, find_downloads(*download_files(tmp_path_factory.mktemp("sources"))))
    return folder


def open_page(page, site, path, width=390):
    page.set_viewport_size({"width": width, "height": 844})
    page.goto((site / path).as_uri())


def tab_to(page, index):
    """Presses Tab from the top of the page up to the focusable element *index*."""
    for place in range(index + 1):
        page.keyboard.press("Tab")
        assert page.evaluate(FOCUSED) == [place, True]


@pytest.mark.parametrize("lang", PAGES)
def test_a_narrow_screen_does_not_scroll_sideways(page, site, lang):
    requests = []
    page.on("request", lambda request: requests.append(request.url))

    open_page(page, site, PAGES[lang][0])

    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    # The pictures are wider than the screen, so they were loaded and then fitted to it.
    assert page.locator("img").evaluate_all("all => all.map(e => e.naturalWidth > 390 && e.width <= 390)") == [True] * 3
    assert page.evaluate("document.styleSheets.length") == 2
    assert all(url.startswith("file:") for url in requests)


@pytest.mark.parametrize("lang", PAGES)
def test_tab_reaches_every_link_and_table_with_visible_focus(page, site, lang):
    open_page(page, site, PAGES[lang][0])

    # The language link, the two tables, the three downloads and the repository link.
    tags = page.locator(FOCUSABLE).evaluate_all("all => all.map(e => e.tagName)")
    assert tags == ["A", "DIV", "DIV", "A", "A", "A", "A"]
    tab_to(page, 6)


@pytest.mark.parametrize("lang", PAGES)
def test_enter_on_the_language_link_opens_the_other_language_and_back(page, site, lang):
    path, other = PAGES[lang]
    open_page(page, site, path)

    for target in (other, path):
        tab_to(page, 0)
        page.keyboard.press("Enter")
        page.wait_for_url((site / target).as_uri())


@pytest.mark.parametrize("lang", PAGES)
def test_enter_on_the_repository_link_opens_it(page, site, lang):
    page.context.route("https://github.com/**", lambda route: route.fulfill(body="stopped here"))
    open_page(page, site, PAGES[lang][0])

    tab_to(page, 6)
    page.keyboard.press("Enter")

    page.wait_for_url(REPOSITORY)


@pytest.mark.parametrize("lang", PAGES)
def test_a_table_too_wide_for_the_screen_scrolls_with_the_keyboard(page, site, lang):
    # Narrower than a phone, so that the fault table does not fit.
    open_page(page, site, PAGES[lang][0], width=280)
    table = page.locator("[role=region]").nth(1)
    assert table.evaluate("e => e.scrollWidth > e.clientWidth")

    tab_to(page, 2)
    page.keyboard.press("ArrowRight")

    page.wait_for_function("document.activeElement.scrollLeft > 0")
    assert page.evaluate("document.documentElement.scrollWidth") <= 280
