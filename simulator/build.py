"""Put the simulated world together."""

from datetime import date

from simulator import faults as f
from simulator import world as w

FAULT_NAMES = tuple(f"F{number}" for number in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14))
NOT_IN_ALL = "F4"
# F10 is a behaviour of the API, so it changes nothing in the world.
API_FAULT = "F10"


def parse_faults(text: str) -> tuple[str, ...]:
    """Turn `F1,F5`, `all` (every fault except F4) or an empty text into names sorted by fault number."""
    if not text:
        return ()
    if text == "all":
        return tuple(name for name in FAULT_NAMES if name != NOT_IN_ALL)
    names = set(text.split(","))
    unknown = names - set(FAULT_NAMES)
    if unknown:
        raise ValueError(f"unknown faults: {', '.join(sorted(map(repr, unknown)))}")
    return tuple(name for name in FAULT_NAMES if name in names)


def build_world(
    seed: int,
    as_of: date,
    faults: tuple[str, ...] = (),
    deals_per_week: tuple[int, int] = (50, 70),
) -> w.World:
    unknown = [name for name in faults if name not in FAULT_NAMES]
    if unknown:
        raise ValueError(f"unknown faults: {', '.join(map(repr, unknown))}")

    product_lines = w.load_product_lines()
    prices = w.make_prices(seed, list(product_lines))
    reps = w.make_reps()
    accounts = w.make_accounts(seed, reps)
    deals, invoices = w.make_deals_and_invoices(seed, as_of, accounts, prices, deals_per_week)
    target_years = range(w.FIRST_TARGET_YEAR, max(w.FIRST_TARGET_YEAR, as_of.year + 1) + 1)
    world = w.World(
        seed=seed,
        as_of=as_of,
        accounts=accounts,
        reps=reps,
        territory_assignments=w.make_territory_assignments(accounts, reps),
        prices=prices,
        product_lines=product_lines,
        deals=deals,
        invoices=invoices,
        targets={year: w.yearly_targets(seed, year) for year in target_years},
    )
    planted = tuple(name for name in faults if name != API_FAULT)
    if not planted:
        return world
    full = w.make_deals_and_invoices(seed, as_of + f.HORIZON, accounts, prices, deals_per_week)
    return f.plant(world, *full, planted)
