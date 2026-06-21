"""Direct unit tests for ``utils.normalize_proxy_url``.

Covers every alias the function canonicalises (and the cases it should
leave alone). Regression guard for the matrix-gateway crash caused by
``ALL_PROXY=socks5h://...`` — see PR fixing the ``Invalid scheme
component: socks5h`` error in yarl/aiohttp_socks/mautrix.
"""
from __future__ import annotations

import pytest

from utils import normalize_proxy_url


# -- happy path: aliases get rewritten -------------------------------------


@pytest.mark.parametrize("raw, expected", [
    # libcurl-style "remote DNS" alias — the bug under test.
    ("socks5h://127.0.0.1:10810",  "socks5://127.0.0.1:10810"),
    # WSL/Clash shorthand — already handled before this PR.
    ("socks://127.0.0.1:10810",    "socks5://127.0.0.1:10810"),
    # Trailing slash preserved.
    ("socks5h://127.0.0.1:10810/", "socks5://127.0.0.1:10810/"),
    ("socks://127.0.0.1:10810/",   "socks5://127.0.0.1:10810/"),
    # Hostname + non-default port.
    ("socks5h://proxy.example:9050", "socks5://proxy.example:9050"),
    # Upper-case scheme.
    ("SOCKS5H://127.0.0.1:10810",  "socks5://127.0.0.1:10810"),
    ("SOCKS://127.0.0.1:10810",    "socks5://127.0.0.1:10810"),
    # Mixed case (some tools normalise differently).
    ("Socks5H://127.0.0.1:10810",  "socks5://127.0.0.1:10810"),
    # Surrounding whitespace stripped before matching.
    ("  socks5h://127.0.0.1:10810  ", "socks5://127.0.0.1:10810"),
])
def test_normalizes_socks_aliases(raw, expected):
    assert normalize_proxy_url(raw) == expected


# -- passthrough: already-canonical or non-SOCKS schemes are untouched -----


@pytest.mark.parametrize("raw", [
    "socks5://127.0.0.1:10810",          # already canonical SOCKS5
    "socks5://127.0.0.1:10810/",
    "http://127.0.0.1:8080",
    "https://proxy.example.com:8443",
    "http://user:pass@proxy:8080",      # HTTP with credentials
    "socks4://127.0.0.1:1080",           # legitimate SOCKS4 — NOT a typo to fix
])
def test_passes_through_already_canonical_or_unsupported_schemes(raw):
    assert normalize_proxy_url(raw) == raw


# -- empty / None ----------------------------------------------------------


@pytest.mark.parametrize("raw", [None, "", "   ", "\t\n"])
def test_empty_input_returns_none(raw):
    assert normalize_proxy_url(raw) is None


# -- non-string input is coerced, not crashed on --------------------------


def test_non_string_input_is_stringified_and_returned():
    # The function uses str(proxy_url or "").strip() so a non-string
    # passes through unchanged via str() — verify that contract holds.
    # (Some env-var loaders may pass objects; we shouldn't crash.)
    class _StrLike:
        def __str__(self) -> str:
            return "socks5h://127.0.0.1:10810"
    assert normalize_proxy_url(_StrLike()) == "socks5://127.0.0.1:10810"


# -- the bug from the original report --------------------------------------


def test_socks5h_alias_does_not_reach_yarl_with_invalid_scheme():
    """The actual crash: aiohttp_socks.ProxyConnector.from_url() passes
    the URL through ``yarl.URL(...)`` which raises ``ValueError:
    Invalid scheme component: socks5h``. The fix must rewrite BEFORE
    yarl sees the URL.

    We don't import aiohttp/yarl here (they're optional deps and this
    test runs in the lightweight env). Instead we assert that the
    function's output is a string that yarl would accept — i.e. the
    scheme is one of the registered URL schemes.
    """
    result = normalize_proxy_url("socks5h://127.0.0.1:10810")
    assert result is not None
    # "socks5" is not a registered URL scheme either, but aiohttp_socks
    # accepts it via ProxyConnector.from_url — that's the contract we're
    # preserving. The thing that MUST NOT happen is the literal
    # ``socks5h`` scheme slipping through to yarl.
    assert not result.startswith("socks5h://")
    assert result.startswith("socks5://")
