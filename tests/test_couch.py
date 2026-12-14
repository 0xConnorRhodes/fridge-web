"""The couch client's no-defaults rule: it refuses to construct
without credentials, and takes everything it does use from the
environment (the host's), never from code.
"""

import pytest

from fridge_web import couch


def test_client_refuses_to_construct_without_credentials(monkeypatch):
    for name in ("FRIDGE_COUCH_USER", "FRIDGE_COUCH_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError):
        couch.CouchDB("fridge")


def test_client_refuses_an_empty_user(monkeypatch):
    monkeypatch.setenv("FRIDGE_COUCH_USER", "")
    monkeypatch.setenv("FRIDGE_COUCH_PASSWORD", "example-password")
    with pytest.raises(RuntimeError):
        couch.CouchDB("fridge")


def test_client_takes_coordinates_from_the_environment(monkeypatch):
    monkeypatch.setenv("FRIDGE_COUCH_URL", "http://couch.example:5984")
    monkeypatch.setenv("FRIDGE_COUCH_USER", "example-user")
    monkeypatch.setenv("FRIDGE_COUCH_PASSWORD", "example-password")
    db = couch.CouchDB("fridge")
    assert db.url == "http://couch.example:5984"
    assert db.auth == ("example-user", "example-password")
    assert db._db_url("_all_docs") == "http://couch.example:5984/fridge/_all_docs"


def test_explicit_arguments_win(monkeypatch):
    db = couch.CouchDB("fridge",
                       url="http://couch.example:5984",
                       auth=("example-user", "example-password"))
    assert db.auth == ("example-user", "example-password")


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError(f"unexpected HTTP {self.status_code}")

    def json(self):
        return self._payload


def test_all_docs_drops_design_docs():
    class FakeSession:
        auth = None

        def get(self, url, params=None):
            assert url.endswith("/fridge/_all_docs")
            assert params["include_docs"] == "true"
            return FakeResponse({"rows": [
                {"id": "d1", "doc": {"_id": "d1", "name": "eggs"}},
                {"id": "_design/idx", "doc": {"_id": "_design/idx"}},
                {"id": "x", "value": {}},  # no doc: include_docs missed it
            ]})

    db = couch.CouchDB.__new__(couch.CouchDB)
    db.db_name = "fridge"
    db.url = "http://couch.example:5984"
    db.session = FakeSession()
    assert db.all_docs() == [{"_id": "d1", "name": "eggs"}]


def test_get_returns_none_on_404():
    class FakeSession:
        auth = None

        def get(self, url):
            return FakeResponse({}, status=404)

    db = couch.CouchDB.__new__(couch.CouchDB)
    db.db_name = "fridge"
    db.url = "http://couch.example:5984"
    db.session = FakeSession()
    assert db.get("missing") is None


def test_insert_posts_the_document_body():
    """The doc id travels in the response body, never in a URL path."""
    seen = {}

    class FakeSession:
        auth = None

        def post(self, url, json=None):
            seen["url"] = url
            seen["body"] = json
            return FakeResponse({"id": "gen-1", "rev": "1-a"})

    db = couch.CouchDB.__new__(couch.CouchDB)
    db.db_name = "fridge"
    db.url = "http://couch.example:5984"
    db.session = FakeSession()
    doc = db.insert({"type": "fridge-item", "name": "eggs"})
    assert seen["url"].endswith("/fridge")
    assert seen["body"]["name"] == "eggs"
    assert doc["_id"] == "gen-1"
    assert doc["_rev"] == "1-a"


def test_update_puts_by_id_and_delete_carries_the_rev():
    puts, deletes = [], []

    class FakeSession:
        auth = None

        def put(self, url, json=None):
            puts.append((url, json))
            return FakeResponse({"rev": "2-b"})

        def delete(self, url, params=None):
            deletes.append((url, params))
            return FakeResponse({"ok": True})

    db = couch.CouchDB.__new__(couch.CouchDB)
    db.db_name = "fridge"
    db.url = "http://couch.example:5984"
    db.session = FakeSession()
    db.update({"_id": "d1", "_rev": "1-a", "name": "eggs"})
    assert puts[0][0].endswith("/fridge/d1")
    assert deletes == []
    db.get = lambda doc_id: {"_id": doc_id, "_rev": "2-b"}
    assert db.delete("d1") is True
    assert deletes[0][0].endswith("/fridge/d1")
    assert deletes[0][1] == {"rev": "2-b"}
