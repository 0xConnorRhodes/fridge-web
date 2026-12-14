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
    db.docs["other"] = {"_id": "other", "type": "non-food", "name": "x"}
    r = tc.get("/api/items")
    assert [i["id"] for i in r.get_json()["items"]] == ["rice", "milk"]


def test_responses_carry_the_package_version(client):
    tc, _ = client
    from fridge_web import VERSION

    r = tc.get("/api/items")
    assert r.headers["X-Fridge-Web"] == VERSION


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
    db.docs["stray"] = {"_id": "stray", "type": "non-food",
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
    db.docs["stray"] = {"_id": "stray", "type": "non-food"}
    r = tc.post("/api/items/stray/delete")
    assert r.status_code == 404
    assert "stray" in db.docs


# ------------------------------------------------------------ index page

def test_index_page_serves(client):
    tc, _ = client
    r = tc.get("/")
    assert r.status_code == 200
    assert b"Fridge" in r.data


def test_index_page_serves_the_fridge_template_not_another_packages(client):
    """Regression: the shared web-tools host mounts several blueprint
    packages, and Flask resolves a bare "index.html" to the
    first-registered blueprint that has one. The page must render
    THIS package's template (the add-item placeholder only exists
    here), not another package's.
    """
    tc, _ = client
    r = tc.get("/")
    assert b"What went in?" in r.data
