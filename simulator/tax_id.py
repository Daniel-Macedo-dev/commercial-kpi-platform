"""Tax identifiers of the simulated customers.

Every identifier gets check digits that are wrong on purpose, so it cannot belong to a real company.
"""

import random

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CHARACTERS = "0123456789" + LETTERS


def _check_digit(characters: str) -> str:
    total = sum((ord(character) - 48) * (2 + place % 8) for place, character in enumerate(reversed(characters)))
    remainder = total % 11
    return "0" if remainder < 2 else str(11 - remainder)


def check_digits(base: str) -> str:
    """Return the two right check digits of the first 12 characters."""
    first = _check_digit(base)
    return first + _check_digit(base + first)


def draw_tax_id(rng: random.Random, with_letters: bool) -> str:
    """Draw 14 characters without punctuation, with a wrong check pair."""

    def below(limit: int) -> int:
        return int(rng.random() * limit)

    if with_letters:
        characters = [CHARACTERS[below(len(CHARACTERS))] for _ in range(12)]
        characters[below(12)] = LETTERS[below(len(LETTERS))]
        base = "".join(characters)
    else:
        base = f"{below(10**8):08d}0001"
    wrong = (int(check_digits(base)) + 1 + below(99)) % 100
    return f"{base}{wrong:02d}"
