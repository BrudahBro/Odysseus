"""Regression for #344 (deep research "Search unavailable").

DuckDuckGo's HTML results return the destination as a *protocol-relative*
redirect wrapper:

    //duckduckgo.com/l/?uddg=<percent-encoded-target>&rut=...

That URL has no scheme, so the fetch layer's public-URL guard
(`_public_http_url`) rejects it before any request is made. Deep research
therefore fetched 0 of N "found" URLs, reported 0 findings, and surfaced the
misleading "Search unavailable — check your search provider" error.

`_ddg_unwrap` pulls the real destination out of the wrapper so the guard
allows it and the page is actually fetched.
"""
from src.search.providers import _ddg_unwrap
from src.search.content import _public_http_url


def test_protocol_relative_ddg_link_is_unwrapped():
    raw = "//duckduckgo.com/l/?uddg=https%3A%2F%2Farxiv.org%2Fpdf%2F2203.05603v3.pdf&rut=deadbeef"
    # Root cause: the raw wrapper has no scheme, so the fetch guard blocks it.
    assert _public_http_url(raw) is False
    # Fix: unwrap to the real destination URL.
    assert _ddg_unwrap(raw) == "https://arxiv.org/pdf/2203.05603v3.pdf"


def test_absolute_ddg_redirect_is_unwrapped_preserving_target_query():
    raw = "https://duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa%3Fx%3D1&rut=z"
    assert _ddg_unwrap(raw) == "https://example.com/a?x=1"


def test_plain_and_empty_urls_pass_through():
    assert _ddg_unwrap("https://en.wikipedia.org/wiki/Topological_data_analysis") == \
        "https://en.wikipedia.org/wiki/Topological_data_analysis"
    assert _ddg_unwrap("") == ""
