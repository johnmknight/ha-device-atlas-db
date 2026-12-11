"""Tests for the rules on notes, photos and documents."""
from __future__ import annotations

import pytest

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
GIF = b"GIF89a" + b"0" * 64
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"0" * 64
PDF = b"%PDF-1.7\n" + b"0" * 64
TEXT = b"hello world"
HTML = b"<html><script>alert(1)</script></html>"
WHEN = "2026-12-11T12:00:00+00:00"


@pytest.fixture(scope="session")
def att():
    from conftest import _load

    return _load("attachments")


# --- notes --------------------------------------------------------------------

def test_set_change_and_clear_note(att):
    data = att.empty()
    assert att.set_note(data, "d1", "  Fuse 3, behind the dryer \r\n second line ") is True
    assert data["notes"] == {"d1": "Fuse 3, behind the dryer \n second line"}
    assert att.set_note(data, "d1", "Fuse 3, behind the dryer \n second line") is False
    assert att.set_note(data, "d1", "") is True
    assert att.set_note(data, "d1", None) is False
    assert data["notes"] == {}


def test_note_limits(att):
    data = att.empty()
    att.set_note(data, "d1", "x" * att.MAX_NOTE_LENGTH)
    with pytest.raises(ValueError, match="at most"):
        att.set_note(data, "d1", "x" * (att.MAX_NOTE_LENGTH + 1))
    with pytest.raises(ValueError, match="text"):
        att.set_note(data, "d1", 5)


@pytest.mark.parametrize("bad", ["", "../etc", "a/b", "a\\b", "a b", "a.b", None, 7, "x" * 65])
def test_ids_that_could_be_paths_are_refused(att, bad):
    assert att.valid_id(bad) is False
    with pytest.raises(ValueError):
        att.set_note(att.empty(), bad, "note")
    with pytest.raises(ValueError):
        att.plan_file(att.empty(), bad, "a.jpg", JPEG, WHEN)


# --- what kind of file it is ----------------------------------------------------

@pytest.mark.parametrize(
    "content, expected",
    [(JPEG, "jpg"), (PNG, "png"), (GIF, "gif"), (WEBP, "webp"), (PDF, "pdf"), (TEXT, None), (HTML, None), (b"", None)],
)
def test_sniff(att, content, expected):
    assert att.sniff(content) == expected


@pytest.mark.parametrize(
    "name, content, kind, ext",
    [
        ("IMG_0001.JPG", JPEG, "photo", "jpg"),
        ("label.png", PNG, "photo", "png"),
        ("photo.txt", JPEG, "photo", "jpg"),        # the bytes decide, not the name
        ("manual.pdf", PDF, "doc", "pdf"),
        ("manual", PDF, "doc", "pdf"),
        ("wiring.xlsx", TEXT, "doc", "xlsx"),
        ("config.yaml", TEXT, "doc", "yaml"),
        ("noext", TEXT, "doc", "bin"),
        ("fake.pdf", HTML, "doc", "bin"),           # claims an inline type it is not
        ("fake.png", HTML, "doc", "bin"),
        ("page.html", HTML, "doc", "html"),
        ("weird.e x t", TEXT, "doc", "bin"),
    ],
)
def test_plan_file_decides_kind_and_extension(att, name, content, kind, ext):
    record = att.plan_file(att.empty(), "d1", name, content, WHEN)
    assert (record["kind"], record["ext"], record["size"], record["added"]) == (kind, ext, len(content), WHEN)
    assert att.valid_id(record["id"])


def test_only_real_images_and_pdfs_are_ever_shown_inline(att):
    """HTML, SVG and anything unknown must be a plain download so nothing in it can run."""
    for name, content in [("page.html", HTML), ("pic.svg", b"<svg onload=alert(1)>"), ("fake.pdf", HTML), ("x.js", TEXT)]:
        record = att.plan_file(att.empty(), "d1", name, content, WHEN)
        assert att.content_type(record) == ("application/octet-stream", False), name
    assert att.content_type(att.plan_file(att.empty(), "d1", "a.jpg", JPEG, WHEN)) == ("image/jpeg", True)
    assert att.content_type(att.plan_file(att.empty(), "d1", "a.pdf", PDF, WHEN)) == ("application/pdf", True)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\photo.jpg", "photo.jpg"),
        ("a<b>:c?.txt", "abc.txt"),
        ("  .hidden. ", "hidden"),
        ("", "file"),
        (None, "file"),
        ("tab\tname\n.txt", "tabname.txt"),
        ("n" * 300 + ".txt", "n" * 120),
    ],
)
def test_safe_name(att, raw, expected):
    assert att.safe_name(raw) == expected


# --- limits ---------------------------------------------------------------------

def test_empty_file_is_refused(att):
    with pytest.raises(ValueError, match="empty"):
        att.plan_file(att.empty(), "d1", "a.jpg", b"", WHEN)


def test_size_limits(att):
    data = att.empty()
    big_photo = b"\xff\xd8\xff" + b"0" * att.MAX_PHOTO_BYTES
    with pytest.raises(ValueError, match="too large"):
        att.plan_file(data, "d1", "a.jpg", big_photo, WHEN)
    ok_doc = b"x" * (att.MAX_PHOTO_BYTES + 10)            # over the photo limit, under the document limit
    assert att.plan_file(data, "d1", "dump.bin", ok_doc, WHEN)["kind"] == "doc"
    with pytest.raises(ValueError, match="too large"):
        att.plan_file(data, "d1", "dump.bin", b"x" * (att.MAX_DOC_BYTES + 1), WHEN)


def test_count_limit_is_per_device(att):
    data = att.empty()
    for _ in range(att.MAX_FILES_PER_DEVICE):
        att.commit_file(data, "d1", att.plan_file(data, "d1", "a.jpg", JPEG, WHEN))
    with pytest.raises(ValueError, match="at most"):
        att.plan_file(data, "d1", "a.jpg", JPEG, WHEN)
    assert att.plan_file(data, "d2", "a.jpg", JPEG, WHEN)["kind"] == "photo"


def test_plan_changes_nothing(att):
    data = att.empty()
    att.plan_file(data, "d1", "a.jpg", JPEG, WHEN)
    assert data == att.empty()


# --- storing, finding, removing -------------------------------------------------

def test_commit_find_remove(att):
    data = att.empty()
    photo = att.plan_file(data, "d1", "a.jpg", JPEG, WHEN)
    doc = att.plan_file(data, "d1", "m.pdf", PDF, WHEN)
    att.commit_file(data, "d1", photo)
    att.commit_file(data, "d1", doc)
    assert att.find_file(data, doc["id"]) == ("d1", doc)
    assert att.files_of(data, "d1") == [photo, doc]
    assert att.remove_file(data, photo["id"]) == ("d1", photo)
    assert att.remove_file(data, photo["id"]) is None
    assert att.remove_file(data, doc["id"]) == ("d1", doc)
    assert data["files"] == {}
    assert att.find_file(data, "../x") is None


def test_relative_path_never_uses_the_given_name(att):
    record = att.plan_file(att.empty(), "d1", "../../evil.jpg", JPEG, WHEN)
    path = att.relative_path("d1", record)
    assert path == f"d1/{record['id']}.jpg"
    assert ".." not in path and "evil" not in path


@pytest.mark.parametrize("tamper", [{"id": "../x"}, {"ext": "j/pg"}, {"ext": "../../x"}, {"id": ""}])
def test_relative_path_refuses_tampered_records(att, tamper):
    record = {**att.plan_file(att.empty(), "d1", "a.jpg", JPEG, WHEN), **tamper}
    with pytest.raises(ValueError):
        att.relative_path("d1", record)
    with pytest.raises(ValueError):
        att.relative_path("../d1", att.plan_file(att.empty(), "d1", "a.jpg", JPEG, WHEN))


# --- loading and reporting ------------------------------------------------------

def test_clean_keeps_good_data(att):
    data = att.empty()
    att.set_note(data, "d1", "note")
    record = att.plan_file(data, "d1", "a.jpg", JPEG, WHEN)
    att.commit_file(data, "d1", record)
    assert att.clean(data) == data


@pytest.mark.parametrize("damaged", [None, [], "x", {"notes": [], "files": []}, {"files": {"d1": "x"}}, {"notes": {"d1": 5, "../x": "n", "d2": "  "}}])
def test_clean_survives_damaged_data(att, damaged):
    assert att.clean(damaged) == att.empty()


def test_clean_drops_bad_file_records(att):
    good = {"id": "abc", "name": "a.jpg", "kind": "photo", "ext": "jpg", "size": 3, "added": WHEN}
    stored = {"files": {"d1": [good, {"id": "../x", "kind": "photo", "ext": "jpg"}, {"id": "ok", "kind": "virus", "ext": "jpg"},
                                {"id": "ok2", "kind": "doc", "ext": "../x"}, "junk"], "../d": [good]}}
    assert att.clean(stored) == {**att.empty(), "files": {"d1": [good]}}


def test_annotate(att):
    data = att.empty()
    att.set_note(data, "d1", "behind the dryer")
    for name, content in [("a.jpg", JPEG), ("b.png", PNG), ("m.pdf", PDF)]:
        att.commit_file(data, "d1", att.plan_file(data, "d1", name, content, WHEN))
    records = [{"id": "d1"}, {"id": "d2"}]
    att.annotate(records, data)
    assert records == [
        {"id": "d1", "note": "behind the dryer", "photos": 2, "docs": 1, "links": 0},
        {"id": "d2", "note": None, "photos": 0, "docs": 0, "links": 0},
    ]


# --- links ----------------------------------------------------------------------

def test_add_and_remove_link(att):
    data = att.empty()
    link = att.add_link(data, "d1", " https://a.example/m.pdf ", "  User   guide ", "user", WHEN)
    assert (link["url"], link["title"], link["source"], link["added"]) == ("https://a.example/m.pdf", "User guide", "user", WHEN)
    assert att.add_link(data, "d1", "https://a.example/m.pdf", "again", "ai", WHEN) is None     # same address
    ai = att.add_link(data, "d1", "https://b.example/x", None, "ai", WHEN)
    assert ai["title"] == "Manual"
    assert att.add_link(data, "d2", "https://c.example/y", "", "user", WHEN)["title"] == "https://c.example/y"
    assert [l["url"] for l in att.links_of(data, "d1")] == ["https://a.example/m.pdf", "https://b.example/x"]
    records = [{"id": "d1"}]
    att.annotate(records, data)
    assert records[0]["links"] == 2
    assert att.remove_link(data, link["id"]) is True
    assert att.remove_link(data, link["id"]) is False
    assert att.remove_link(data, ai["id"]) is True
    assert "d1" not in data["links"]
    assert att.remove_link(data, "../x") is False


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "file:///etc/passwd", "https://user:pw@a.example/", "", None, "not a url"])
def test_link_addresses_are_checked(att, bad):
    data = att.empty()
    with pytest.raises(ValueError):
        att.add_link(data, "d1", bad, "x", "user", WHEN)
    assert data["links"] == {}


def test_link_limits_and_sources(att):
    data = att.empty()
    for n in range(att.MAX_LINKS_PER_DEVICE):
        att.add_link(data, "d1", f"https://a.example/{n}", "x", "user", WHEN)
    with pytest.raises(ValueError, match="at most"):
        att.add_link(data, "d1", "https://a.example/more", "x", "user", WHEN)
    with pytest.raises(ValueError, match="source"):
        att.add_link(data, "d2", "https://a.example/z", "x", "robot", WHEN)
    with pytest.raises(ValueError):
        att.add_link(data, "../d", "https://a.example/z", "x", "user", WHEN)


def test_clean_keeps_good_links_and_drops_bad_ones(att):
    good = {"id": "abc", "url": "https://a.example/m.pdf", "title": "Guide", "source": "ai", "added": WHEN}
    stored = {"links": {"d1": [good, {"id": "x1", "url": "javascript:1", "source": "user"}, {"id": "x2", "url": "https://a.example/", "source": "robot"}, "junk"],
                        "../d": [good]},
              "manual_cache": {"a|b1": {"url": None, "kind": None, "checked": WHEN}, "bad": 5}}
    cleaned = att.clean(stored)
    assert cleaned["links"] == {"d1": [good]}
    assert cleaned["manual_cache"] == {"a|b1": {"url": None, "kind": None, "checked": WHEN}}
