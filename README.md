# Fridge web

A small Flask web tool that tracks what went into the fridge, and when.

Add an item with the date it went in, see every item with its age in
days (longest in the fridge first), update an item's date in place
through an overlay date picker, and remove an item when it is used
up. No expiry rules, no notifications, no quantities. Items are
stored as documents in a CouchDB database, so the list survives
restarts and can be shared by a household.

It ships as a Flask blueprint package for a shared web-tools host:
the host calls `fridge_web.register(app, url_prefix)` and serves the
tool at that prefix behind its own SSO. The browser never sees
CouchDB; all database access is server-side.

## Configuration

Everything site-specific comes from the environment the host
provides; the package has no built-in addresses, users, or
credentials, and it refuses to run without its CouchDB credentials.
`env.example` shows the shape:

- `FRIDGE_COUCH_USER`, `FRIDGE_COUCH_PASSWORD` (required): CouchDB
  credentials. Use a scoped user that is a member of the inventory
  database only, never a server admin.
- `FRIDGE_COUCH_URL` (optional, default the local CouchDB address).
- `FRIDGE_DB` (optional, default `fridge`).

## Document shape

One document per item: a `fridge-item` type, the item's name,
`date_in` as an ISO date (the day it went in), and `created_at` as an
ISO timestamp. Updating an item rewrites `date_in` on the existing
document in place (same id, `created_at` untouched, no second entry).
The shape is deliberately bare so a per-food-type aging view can be
added later without a migration.

## Development

```
uv run pytest
```

The tests are hermetic: a fake CouchDB, mounted through the real
register() contract, plus credential-refusal coverage for the client.
No test touches a real CouchDB or holds a production credential;
`scripts/bin/run-checks` fails any test code that references one.

## Deployment on the estate

The shared web-tools host runs the package from a dedicated serving
clone (never edited by hand) that a per-minute timer fast-forwards,
so a push to `main` deploys on the next timer tick with no version
bump. The host provides the configuration values; see `env.example`.
Every response carries an `X-Fridge-Web` header with the package
version, so a `curl -I` of the page tells you what is deployed.

## License

MIT.
