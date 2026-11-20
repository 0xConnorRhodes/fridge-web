import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

import app as app_module  # noqa: E402

TODAY = "2026-11-17"


def item(_id, name, date_in, created_at="2026-11-17T09:00:00.000Z"):
    return {
        "_id": _id,
        "_rev": "1-x",
        "type": "fridge-item",
        "name": name,
        "date_in": date_in,
        "created_at": created_at,
    }


class FakeDB:
    def __init__(self, docs):
        self.docs = {d["_id"]: dict(d) for d in docs}
        self.inserted = []
        self.updated = []
        self.deleted = []

    def all_docs(self):
        return [dict(d) for d in self.docs.values()]

    def get(self, doc_id):
        doc = self.docs.get(doc_id)
        return dict(doc) if doc else None

    def insert(self, doc):
        doc = dict(doc)
        doc["_id"] = f"uuid-{len(self.inserted) + 1}"
        self.docs[doc["_id"]] = doc
        self.inserted.append(doc)
        return doc

    def update(self, doc):
        self.docs[doc["_id"]] = dict(doc)
        self.updated.append(doc["_id"])
        return doc

    def delete(self, doc_id):
        doc = self.docs.pop(doc_id, None)
        if doc:
            self.deleted.append(doc_id)
        return doc is not None


@pytest.fixture
def client(monkeypatch):
    db = FakeDB([
        item("rice", "white basmati rice", "2026-11-15"),
        item("milk", "whole milk", "2026-11-17"),
        # A stray doc with a different type — must never be listed.
        item("other", "not food", "2026-11-10") | {"type": "something-else"},
    ])
    monkeypatch.setattr(app_module, "DB_NAME", "fridge")
    monkeypatch.setattr(app_module, "_db", lambda: db)
    monkeypatch.setattr(app_module, "_today", lambda: date(2026, 11, 17))
    return app_module.app.test_client(), db


# ------------------------------------------------------------ list

def test_list_items_oldest_first_with_age(client):
    tc, _ = client
    r = tc.get("/api/items")
    assert r.status_code == 200
    body = r.get_json()
    assert body["total"] == 2
    ids = [i["id"] for i in body["items"]]
    assert ids == ["rice", "milk"]
    rice = body["items"][0]
    assert rice["name"] == "white basmati rice"
    assert rice["date_in"] == "2026-11-15"
    assert rice["age_days"] == 2  # put in 2026-11-15, today 2026-11-17
    assert body["items"][1]["age_days"] == 0


def test_list_skips_foreign_doc_types(client):
    tc, db = client
    db.docs["other"] = {"_id": "other", "type": "tab-group", "name": "x"}
    r = tc.get("/api/items")
    assert [i["id"] for i in r.get_json()["items"]] == ["rice", "milk"]


# ------------------------------------------------------------ add

def test_add_item_writes_document_shape(client):
    tc, db = client
    r = tc.post("/api/items", json={"name": "leftover curry",
                                    "date_in": "2026-11-16"})
    assert r.status_code == 201
    assert r.get_json()["status"] == "ok"
    doc = db.docs[r.get_json()["id"]]
    assert doc["type"] == "fridge-item"
    assert doc["name"] == "leftover curry"
    assert doc["date_in"] == "2026-11-16"
    assert doc["created_at"].startswith("2026-")
    assert "T" in doc["created_at"]


def test_add_item_defaults_date_to_today(client):
    tc, db = client
    r = tc.post("/api/items", json={"name": "eggs"})
    assert r.status_code == 201
    assert db.docs[r.get_json()["id"]]["date_in"] == "2026-11-17"


def test_add_item_rejects_blank_name(client):
    tc, db = client
    before = len(db.docs)
    r = tc.post("/api/items", json={"name": "   "})
    assert r.status_code == 400
    assert len(db.docs) == before


def test_add_item_rejects_bad_date(client):
    tc, db = client
    r = tc.post("/api/items", json={"name": "eggs", "date_in": "11/15/26"})
    assert r.status_code == 400
    r = tc.post("/api/items", json={"name": "eggs", "date_in": "not-a-date"})
    assert r.status_code == 400


# ------------------------------------------------------------ update

def test_update_item_changes_date_in_place(client):
    tc, db = client
    before = len(db.docs)
    r = tc.post("/api/items/rice/update", json={"date_in": "2026-11-17"})
    assert r.status_code == 200
    assert r.get_json()["status"] == "ok"
    assert db.updated == ["rice"]
    assert len(db.docs) == before  # same document, no second entry
    doc = db.docs["rice"]
    assert doc["date_in"] == "2026-11-17"
    assert doc["name"] == "white basmati rice"
    assert doc["created_at"] == "2026-11-17T09:00:00.000Z"


def test_update_item_missing(client):
    tc, _ = client
    r = tc.post("/api/items/nope/update", json={"date_in": "2026-11-17"})
    assert r.status_code == 404


def test_update_only_touches_fridge_items(client):
    tc, db = client
    db.docs["stray"] = {"_id": "stray", "type": "tab-group",
                         "date_in": "2026-11-10"}
    r = tc.post("/api/items/stray/update", json={"date_in": "2026-11-17"})
    assert r.status_code == 404
    assert db.docs["stray"]["date_in"] == "2026-11-10"


def test_update_item_rejects_bad_date(client):
    tc, db = client
    r = tc.post("/api/items/rice/update", json={"date_in": "not-a-date"})
    assert r.status_code == 400
    r = tc.post("/api/items/rice/update", json={})
    assert r.status_code == 400
    assert db.docs["rice"]["date_in"] == "2026-11-15"
    assert db.updated == []


# ------------------------------------------------------------ remove

def test_delete_item(client):
    tc, db = client
    r = tc.post("/api/items/rice/delete")
    assert r.status_code == 200
    assert db.deleted == ["rice"]
    assert "rice" not in db.docs


def test_delete_item_missing(client):
    tc, _ = client
    r = tc.post("/api/items/nope/delete")
    assert r.status_code == 404


def test_delete_only_touches_fridge_items(client):
    tc, db = client
    db.docs["stray"] = {"_id": "stray", "type": "tab-group"}
    r = tc.post("/api/items/stray/delete")
    assert r.status_code == 404
    assert "stray" in db.docs


# ------------------------------------------------------------ index page

def test_index_page_serves(client):
    tc, _ = client
    r = tc.get("/")
    assert r.status_code == 200
    assert b"Fridge" in r.data
