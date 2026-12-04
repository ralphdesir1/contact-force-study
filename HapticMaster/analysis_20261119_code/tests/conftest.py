"""Tests of the analysis code. They use made-up signals and made-up people only; the tests that touch real files use the
pilot and the rehearsals and are marked "pilot" (they print and assert nothing that belongs to one setting).

pytest.ini leaves the pilot tests and the slow made-up study out of a plain run and switches value-printing asserts
off. As a second lock, a pilot test is skipped unless asserts are plain: a failing check must never print a value of
a real round."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: the whole made-up study in the real file format (minutes)")
    config.addinivalue_line("markers", "pilot: reads the pilot or the rehearsals (never a participant)")


def pytest_collection_modifyitems(config, items):
    if config.getoption("assertmode", default="rewrite") == "plain":
        return
    skip = pytest.mark.skip(reason="pilot tests run only with --assert=plain: a failing check must not print a value of a real round")
    for item in items:
        if "pilot" in item.keywords:
            item.add_marker(skip)
