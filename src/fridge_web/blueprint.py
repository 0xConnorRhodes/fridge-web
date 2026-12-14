"""Fridge: what food went into the fridge, and when.

A minimal inventory tracker for a household: add an item (name + the
date it went in), list items with age in days (longest in the fridge
first), update an item's date in place, remove an item. No expiry
rules, no notifications, no quantities. The name + date_in shape is
deliberately bare so a per-food-type aging view can be added later
without a migration.

The shared web-tools host mounts this blueprint at a tool prefix; a
whole-vhost rewrite in front of the host keeps browser URLs clean, so
every frontend fetch is RELATIVE and the page works on any mount.

The browser never talks to CouchDB and never holds database keys:
CouchDB access is server-side only (couch.py, credentials from the
host environment, no defaults). Documents carry a "fridge-item" type
so other tools can share the same database safely.
"""

import logging
import os
from datetime import date, datetime, timezone

from flask import Blueprint, jsonify, render_template, request

from .couch import CouchDB

bp = Blueprint("fridge_web", __name__, template_folder="templates")

# The package version, stamped on every response this blueprint
# serves. The host deploys this package by fast-forwarding a serving
# clone and restarting, so the header is the live version signal:
# `curl -I` the page and compare with the repo.
VERSION = "0.1.0"


@bp.after_request
def _version_header(response):
    response.headers["X-Fridge-Web"] = VERSION
    return response


@bp.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-cache"
    return response


DB_NAME = os.getenv("FRIDGE_DB", "fridge")

log = logging.getLogger(__name__)
if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO)


def register(host_app, url_prefix):
    """Mount this tool on the shared web-tools host.

    The mount contract: the host calls register() with its Flask app
    and the URL prefix for this tool. The one host-level setting this
    package depends on is unescaped UTF-8 JSON, which the standalone
    app set for itself before the split; register() sets it on the
    host so responses stay byte-identical.
    """
    host_app.json.ensure_ascii = False
    host_app.register_blueprint(bp, url_prefix=url_prefix)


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


@bp.route("/")
def index():
    # A UNIQUE template filename, not the usual index.html: the shared
    # web-tools host mounts several blueprint packages in one process,
    # and Flask resolves a template name against every blueprint's
    # folder in registration order, so a bare index.html renders
    # whichever package registered first (all of them ship one). A
    # name only this package uses pins the page to THIS blueprint.
    return render_template("fridge.html")


@bp.route("/api/items")
def list_items():
    items = [_clean(doc) for doc in _items()]
    return jsonify({"total": len(items), "items": items})


@bp.route("/api/items", methods=["POST"])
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


@bp.route("/api/items/<item_id>/delete", methods=["POST"])
def delete_item(item_id):
    db = _db()
    doc = db.get(item_id)
    if not doc or doc.get("type") != "fridge-item":
        return jsonify({"error": "not found"}), 404
    db.delete(item_id)
    return jsonify({"status": "ok"})


@bp.route("/api/items/<item_id>/update", methods=["POST"])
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
