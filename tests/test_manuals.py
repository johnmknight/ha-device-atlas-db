"""Tests for the manual search rules: what is sent, and what is believed."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
PUBLIC = "93.184.216.34"
PDF = b"%PDF-1.7 ... MFC-L2760DW User's Guide ..."
PAGE = b"<html><title>Brother MFC-L2760DW manuals</title></html>"


@pytest.fixture(scope="session")
def man():
    from conftest import _load

    return _load("manuals")


def run(coro):
    return asyncio.run(coro)


def net(responses, hosts=None):
    """Fake network: responses maps url -> (status, headers, body); hosts maps host -> [ip]."""
    seen = []

    async def fetch(url):
        seen.append(url)
        return responses[url]

    async def resolve(host):
        return (hosts or {}).get(host, [PUBLIC])

    return fetch, resolve, seen


# --- which models can be searched ------------------------------------------------

@pytest.mark.parametrize(
    "model, expected",
    [
        ("MFC-L2760DW", "mfcl2760dw"), ("HL_PAN3", "hlpan3"), ("TH6320ZW2007", "th6320zw2007"), ("eero Max 7", "eeromax7"),
        ("smart", None), ("FOSS", None), ("5", None), ("2007", None), ("A1", None), ("Smart RGBTW Bulb", None), ("", None), (None, None),
    ],
)
def test_searchable_model(man, model, expected):
    assert man.searchable_model(model) == expected


def test_cache_key_is_shared_by_identical_devices(man):
    assert man.cache_key("Brother", "MFC-L2760DW") == man.cache_key(" brother ", "mfc l2760dw") == "brother|mfcl2760dw"
    assert man.cache_key("Deako", "smart") is None


def test_instructions_carry_maker_and_model_and_nothing_else(man):
    text = man.build_instructions("Brother", "MFC-L2760DW")
    assert "Brother" in text and "MFC-L2760DW" in text
    assert "Never guess" in text
    assert "unknown manufacturer" in man.build_instructions(None, "X100")


# --- what counts as an address ---------------------------------------------------

@pytest.mark.parametrize("good", ["https://support.brother.com/manual.pdf", "http://example.com/a?b=1#c", "  https://example.com/x  "])
def test_good_address_shapes(man, good):
    assert man.check_url_shape(good) == good.strip()


@pytest.mark.parametrize(
    "bad",
    ["", None, 5, "ftp://example.com/a", "file:///etc/passwd", "javascript:alert(1)", "https://user:pw@example.com/", "https://user@example.com/",
     "https:///nohost", "https://exa mple.com/", "https://example.com/a\nb", "https://example.com:99999/", "x" * 2100, "example.com/manual.pdf"],
)
def test_bad_address_shapes(man, bad):
    with pytest.raises(ValueError):
        man.check_url_shape(bad)


@pytest.mark.parametrize(
    "address, expected",
    [(PUBLIC, True), ("8.8.8.8", True), ("2606:4700:4700::1111", True),
     ("192.168.1.10", False), ("10.0.0.1", False), ("172.16.5.5", False), ("127.0.0.1", False), ("169.254.169.254", False),
     ("100.64.0.1", False), ("::1", False), ("fe80::1", False), ("fd00::1", False), ("0.0.0.0", False), ("not-an-ip", False), (None, False)],
)
def test_is_public_ip(man, address, expected):
    assert man.is_public_ip(address) is expected


# --- reading the AI's answer -------------------------------------------------------

def test_answer_needs_confidence_and_a_usable_address(man):
    assert man.parse_answer({"url": "https://a.example/m.pdf", "confident": True}) == "https://a.example/m.pdf"
    assert man.parse_answer({"url": "https://a.example/m.pdf", "confident": False}) is None
    assert man.parse_answer({"url": "https://a.example/m.pdf"}) is None
    assert man.parse_answer({"url": "https://a.example/m.pdf", "confident": "yes"}) is None
    assert man.parse_answer({"url": "", "confident": True}) is None
    assert man.parse_answer({"url": "javascript:alert(1)", "confident": True}) is None
    assert man.parse_answer("https://a.example/m.pdf") is None
    assert man.parse_answer(None) is None


# --- checking an address -----------------------------------------------------------

def test_real_pdf_that_names_the_model_is_accepted(man):
    url = "https://support.example/files/guide.pdf"
    fetch, resolve, _ = net({url: (200, {"content-type": "application/pdf"}, PDF)})
    assert run(man.verify_url(url, "MFC-L2760DW", fetch, resolve)) == (url, "pdf")


def test_web_page_that_names_the_model_is_accepted(man):
    url = "https://support.example/product"
    fetch, resolve, _ = net({url: (200, {"content-type": "text/html; charset=utf-8"}, PAGE)})
    assert run(man.verify_url(url, "MFC-L2760DW", fetch, resolve)) == (url, "page")


def test_model_in_the_address_is_enough(man):
    url = "https://support.example/mfc-l2760dw/guide.pdf"
    fetch, resolve, _ = net({url: (200, {}, b"%PDF-1.4 compressed stream with no readable text")})
    assert run(man.verify_url(url, "MFC-L2760DW", fetch, resolve))[1] == "pdf"


def test_invented_address_that_does_not_exist_is_refused(man):
    url = "https://support.example/made-up.pdf"
    fetch, resolve, _ = net({url: (404, {}, b"")})
    with pytest.raises(ValueError, match="answered 404"):
        run(man.verify_url(url, "MFC-L2760DW", fetch, resolve))


def test_real_page_about_another_product_is_refused(man):
    url = "https://support.example/other"
    fetch, resolve, _ = net({url: (200, {"content-type": "text/html"}, b"<html>HL-L3280CDW manuals</html>")})
    with pytest.raises(ValueError, match="does not mention"):
        run(man.verify_url(url, "MFC-L2760DW", fetch, resolve))


def test_something_that_is_not_a_pdf_or_page_is_refused(man):
    url = "https://support.example/mfc-l2760dw.zip"
    fetch, resolve, _ = net({url: (200, {"content-type": "application/zip"}, b"PK\x03\x04")})
    with pytest.raises(ValueError, match="neither"):
        run(man.verify_url(url, "MFC-L2760DW", fetch, resolve))


@pytest.mark.parametrize("ips", [["192.168.1.10"], ["127.0.0.1"], ["169.254.169.254"], [PUBLIC, "10.0.0.5"], []])
def test_address_that_resolves_inside_the_house_is_never_fetched(man, ips):
    url = "https://sneaky.example/mfc-l2760dw.pdf"
    fetch, resolve, seen = net({url: (200, {}, PDF)}, hosts={"sneaky.example": ips})
    with pytest.raises(ValueError, match="public"):
        run(man.verify_url(url, "MFC-L2760DW", fetch, resolve))
    assert seen == []


def test_redirect_is_followed_and_each_hop_is_checked(man):
    first, second = "http://support.example/m", "https://cdn.example/mfc-l2760dw.pdf"
    fetch, resolve, seen = net({first: (301, {"location": second}, b""), second: (200, {}, PDF)})
    assert run(man.verify_url(first, "MFC-L2760DW", fetch, resolve)) == (second, "pdf")
    assert seen == [first, second]


def test_relative_redirect(man):
    first, second = "https://support.example/a/b", "https://support.example/files/mfc-l2760dw.pdf"
    fetch, resolve, _ = net({first: (302, {"location": "/files/mfc-l2760dw.pdf"}, b""), second: (200, {}, PDF)})
    assert run(man.verify_url(first, "MFC-L2760DW", fetch, resolve))[0] == second


def test_redirect_into_the_house_is_refused_before_fetching(man):
    first, second = "https://support.example/m", "http://router.example/admin"
    fetch, resolve, seen = net({first: (302, {"location": second}, b""), second: (200, {}, PDF)}, hosts={"router.example": ["192.168.1.1"]})
    with pytest.raises(ValueError, match="public"):
        run(man.verify_url(first, "MFC-L2760DW", fetch, resolve))
    assert seen == [first]


@pytest.mark.parametrize("target", ["file:///etc/passwd", "https://user:pw@support.example/x", None])
def test_bad_redirect_targets_are_refused(man, target):
    first = "https://support.example/m"
    fetch, resolve, _ = net({first: (302, {"location": target} if target else {}, b"")})
    with pytest.raises(ValueError):
        run(man.verify_url(first, "MFC-L2760DW", fetch, resolve))


def test_redirect_loop_ends(man):
    url = "https://support.example/loop"
    fetch, resolve, seen = net({url: (302, {"location": url}, b"")})
    with pytest.raises(ValueError, match="Too many redirects"):
        run(man.verify_url(url, "MFC-L2760DW", fetch, resolve))
    assert len(seen) == man.MAX_REDIRECTS + 1


def test_vague_model_is_never_searched(man):
    fetch, resolve, seen = net({})
    with pytest.raises(ValueError, match="too vague"):
        run(man.verify_url("https://support.example/smart.pdf", "smart", fetch, resolve))
    assert seen == []


# --- remembering results -----------------------------------------------------------

def test_cache_remembers_hits_and_misses_for_a_month(man):
    cache = {}
    man.cache_put(cache, "brother|mfcl2760dw", "https://a.example/m.pdf", "pdf", NOW)
    man.cache_put(cache, "acme|x100", None, None, NOW)
    assert man.cache_get(cache, "brother|mfcl2760dw", NOW + timedelta(days=29))["url"] == "https://a.example/m.pdf"
    assert man.cache_get(cache, "acme|x100", NOW + timedelta(days=1)) == {"url": None, "kind": None, "checked": NOW.isoformat()}
    assert man.cache_get(cache, "brother|mfcl2760dw", NOW + timedelta(days=31)) is None
    assert man.cache_get(cache, "unknown", NOW) is None


def test_clean_cache_drops_malformed_entries(man):
    good = {"url": "https://a.example/m.pdf", "kind": "pdf", "checked": NOW.isoformat()}
    stored = {"a|b1": good, "miss|x1": {"url": None, "kind": None, "checked": NOW.isoformat()}, "bad1": "x", "bad2": {"url": "javascript:1", "checked": "t"},
              "bad3": {"url": None}, 5: good}
    assert man.clean_cache(stored) == {"a|b1": good, "miss|x1": {"url": None, "kind": None, "checked": NOW.isoformat()}}
    assert man.clean_cache(None) == {}
    assert man.cache_get({"a|b1": {"url": None, "checked": "not a date"}}, "a|b1", NOW) is None
