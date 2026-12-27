"""Which error comes out of the CRM step when writing its checks fails too."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from pipeline import __main__ as cli


def fail(message):
    def raising(*_):
        raise RuntimeError(message)

    return raising


def crm_step(monkeypatch, load):
    monkeypatch.setattr(cli, "crm_client", lambda _: nullcontext())
    monkeypatch.setattr(cli, "load_crm", load)
    monkeypatch.setattr(cli.checks, "after_load", fail("checks failed"))
    run = cli.Run(object(), SimpleNamespace(as_of=None, crm_url=None))
    run.loaded = object()
    return run.load_crm


def test_the_error_of_the_load_wins_over_the_error_of_its_checks(monkeypatch, caplog):
    with pytest.raises(RuntimeError, match="load failed"):
        crm_step(monkeypatch, fail("load failed"))()

    assert "checks of the CRM load could not be written" in caplog.text


def test_an_error_of_the_checks_alone_fails_the_step(monkeypatch):
    with pytest.raises(RuntimeError, match="checks failed"):
        crm_step(monkeypatch, lambda *_: None)()
