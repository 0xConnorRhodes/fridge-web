"""Fridge: what food went into the fridge, and when.

Served by the estate's shared web-tools host behind the host's own
login, at a tool prefix the host chooses. Backed by the user's own
CouchDB server (the `fridge` database by default).

Minimal v1: add an item (name + date it went in), list items with age
in days, update an item's date in place, remove an item. No expiry
rules, no notifications, no quantities. The name + date_in shape is
deliberately bare so a per-food-type aging view can be added later.

No app-level API key: the host's authentication fronts every path,
on any mount. Server-side CouchDB access
uses credentials from the host environment (no defaults),
like the other tools on the host.

Document shape per item:
    {
      "_id": "<couchdb uuid>",
      "type": "fridge-item",
      "name": "white basmati rice",
      "date_in": "2026-11-15",                  # ISO date, the day it went in
      "created_at": "2026-11-17T09:14:00.000Z"  # ISO, when the doc was written
    }
"""

import os
import sys
from datetime import date, datetime, timezone

from flask import Flask, jsonify, render_template, request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _couch import CouchDB  # noqa: E402

app = Flask(__name__)
app.json.ensure_ascii = False

DB_NAME = os.getenv("FRIDGE_DB", "fridge")


def _db():
    return CouchDB(DB_NAME)


def _today():
    """Indirection so tests can pin the current date."""
    return date.today()


def _parse_date(value):
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return None


def _items(db=None):
    db = db or _db()
    docs = [d for d in db.all_docs() if d.get("type") == "fridge-item"]
    # Longest in the fridge first: oldest date_in at the top.
    docs.sort(key=lambda d: (d.get("date_in") or "", d.get("created_at") or ""))
    return docs


def _clean(doc):
    date_in = _parse_date(doc.get("date_in"))
    return {
        "id": doc.get("_id"),
        "name": doc.get("name", ""),
        "date_in": doc.get("date_in", ""),
        "created_at": doc.get("created_at", ""),
        "age_days": (_today() - date_in).days if date_in else None,
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.route("/api/items")
def list_items():
    items = [_clean(doc) for doc in _items()]
    return jsonify({"total": len(items), "items": items})


@app.route("/api/items", methods=["POST"])
def add_item():
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name is required"}), 400
    raw_date = (body.get("date_in") or "").strip() or _today().isoformat()
    date_in = _parse_date(raw_date)
    if not date_in:
        return jsonify({"error": "date_in must be a YYYY-MM-DD date"}), 400
    doc = _db().insert(
        {
            "type": "fridge-item",
            "name": name,
            "date_in": date_in.isoformat(),
            "created_at": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%f"
            )[:-3] + "Z",
        }
    )
    return jsonify({"status": "ok", "id": doc["_id"]}), 201


@app.route("/api/items/<item_id>/delete", methods=["POST"])
def delete_item(item_id):
    db = _db()
    doc = db.get(item_id)
    if not doc or doc.get("type") != "fridge-item":
        return jsonify({"error": "not found"}), 404
    db.delete(item_id)
    return jsonify({"status": "ok"})


@app.route("/api/items/<item_id>/update", methods=["POST"])
def update_item(item_id):
    db = _db()
    doc = db.get(item_id)
    if not doc or doc.get("type") != "fridge-item":
        return jsonify({"error": "not found"}), 404
    body = request.get_json(silent=True) or {}
    date_in = _parse_date((body.get("date_in") or "").strip())
    if not date_in:
        return jsonify({"error": "date_in must be a YYYY-MM-DD date"}), 400
    doc["date_in"] = date_in.isoformat()
    db.update(doc)
    return jsonify({"status": "ok"})
