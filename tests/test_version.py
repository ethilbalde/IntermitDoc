"""Sanity checks on version.py constants."""
import re

from version import __version__, SOUTIEN_URL


def test_version_format():
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_soutien_url_is_https():
    assert SOUTIEN_URL.startswith("https://")
