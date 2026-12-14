"""Shared fixtures for the Fridge web tests.

FakeDB has the call surface the app uses from couch.CouchDB
(all_docs, get, insert, update, delete) with plain dict storage. The
client fixture mounts the blueprint through the real register()
contract on a fresh Flask app, so routes behave exactly as they do
under the shared web-tools host. Every fixture is fake or disposable:
no test touches a real CouchDB, holds a production credential, or
names one (run-checks enforces that).
"""

from datetime import date

import pytest
from flask import Flask

import fridge_web.blueprint as blueprint_module
from fridge_web import register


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
        # A stray doc with a different type: must never be listed.
        item("other", "not food", "2026-11-10") | {"type": "non-food"},
    ])
    monkeypatch.setattr(blueprint_module, "DB_NAME", "fridge")
    monkeypatch.setattr(blueprint_module, "_db", lambda: db)
    monkeypatch.setattr(blueprint_module, "_today", lambda: date(2026, 11, 17))
    app = Flask(__name__)
    register(app, "")
    return app.test_client(), db
