"""Simulated tax IDs can never belong to a real company."""

import re
from datetime import date

import pytest

from simulator.build import build_world
from simulator.tax_id import check_digits

AS_OF = date(2025, 2, 1)


def expected_check_digits(base):
    """The rule of docs/sources.md, written again so the test does not trust the simulator."""

    def digit(characters):
        total = sum((ord(character) - 48) * (2 + place % 8) for place, character in enumerate(reversed(characters)))
        return "0" if total % 11 < 2 else str(11 - total % 11)

    first = digit(base)
    return first + digit(base + first)


@pytest.mark.parametrize(("base", "digits"), [("12ABC34501DE", "35"), ("112223330001", "81")])
def test_known_answers(base, digits):
    assert check_digits(base) == digits


@pytest.mark.parametrize("seed", [1, 7, 42])
def test_tax_ids_are_distinct_and_have_wrong_check_digits(seed):
    tax_ids = [account.tax_id for account in build_world(seed, AS_OF).accounts]

    assert len(tax_ids) == 80
    assert len(set(tax_ids)) == 80
    for tax_id in tax_ids:
        assert re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", tax_id), tax_id
        assert tax_id[12:] != expected_check_digits(tax_id[:12]), f"{tax_id} could belong to a real company"


def test_about_one_in_ten_has_letters():
    with_letters = [a for a in build_world(42, AS_OF).accounts if re.search("[A-Z]", a.tax_id)]

    assert 1 <= len(with_letters) <= 16
