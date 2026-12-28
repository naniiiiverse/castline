# Castline — live delivery

- **App:** https://castline-liq9.onrender.com
- **Repo:** https://github.com/naniiiiverse/castline (branch `main`)
- **Render service:** `srv-dcfutfc0916s73cd8o4g` (free web service, auto-deploy configured)
- **Deploy commit:** `40ff5304c00cadea79084a8c30bd52eeeb0145fa`

## Included from the first run

All 5 phases, admin/model/agency tabs, Instagram-style messages, casting-call reports,
Poppins font, editable display name, PWA + automatic cache busting, Google login, SEO
(canonical, OG/Twitter, JSON-LD, sitemap.xml, robots.txt), legal/privacy pages,
Android WebView wrapper project, and free-only stack.

Homepage copy: "CASTING NETWORK." with the bridge line and the Hyderabad/free description.

## Live checks

`/`, `/about`, `/legal`, `/healthz`, `/sw.js`, `/manifest.webmanifest`, `/robots.txt`,
`/sitemap.xml` all return 200. `/login` redirects to Google with redirect URI
`https://castline-liq9.onrender.com/auth/callback`.

## Google sign-in (updated)

New OAuth client ID `205313378321-og8efrtt02khv5j0ipmlsu0nu2sgk2nu.apps.googleusercontent.com`
is set on Render (secret stored only as env var). `/login` now redirects to Google with
`redirect_uri=https://castline-liq9.onrender.com/auth/callback`.

**Owner action required in Google Cloud:** on this new OAuth client (Web application), add:
- Authorised JavaScript origin: `https://castline-liq9.onrender.com`
- Authorised redirect URI: `https://castline-liq9.onrender.com/auth/callback`

If you already added them, sign-in is ready. For search visibility, verify
`https://castline-liq9.onrender.com` in Google Search Console and submit
`https://castline-liq9.onrender.com/sitemap.xml`.

## Stale-session fix (deployed)

Deploy/commit `3fd368e` fixes devices that loop back to the homepage when their login expired.
Cause: Render wipes the SQLite file on redeploy while browsers keep a session cookie pointing
to a user row that no longer exists; `/login` saw that `uid`, redirected to `/dashboard`, and
the dashboard bounced home. Now `set_current_user` drops stale uids, `/login` checks the loaded
user rather than the raw cookie, and `login_required` clears stale uids.

Verified locally and live: a signed stale session cookie on `/login` now returns 302 to Google
(not `/dashboard`); a valid session still returns 302 to `/dashboard`.

## Admin page upgrade (deployed)

Commit `1a50196` expands the admin screen. It now shows **all** models and agencies with
approved/rejected/banned status pills (not just pending), all photos and casting calls with
their statuses, all reports with Open/Resolved badges, summary counts, and a status filter
(all / pending / approved / rejected / banned). Action buttons only appear where relevant;
viewing history is read-only. Reports keep their Ban/Resolve actions.

Verified locally: every status appeared, filters worked, admin page rendered 200.

## Persistent-storage upgrade (code ready, awaiting Neon URL)

Commit `fb2d905` (56 files; removed accidental nested duplicate `castline/castline/`):
- Added `psycopg2-binary` and `DATABASE_URL` support. With `DATABASE_URL` set, all records and
  photos/proof documents (`files.data BYTEA`) live in Postgres, so nothing is wiped on deploy.
- Replaced SQLite-only `strftime('%s','now')` with bound timestamps, `INSERT OR IGNORE` with
  `ON CONFLICT DO NOTHING`, `lastrowid` with `RETURNING id`, and local disk uploads with DB blobs.
- All local SQLite smoke suites pass (accounts, admin statuses, uploads, DMs, reports, deletion).

**Done:** owner created a free Neon project; `DATABASE_URL` was set on Render (11 env vars)
and deployed. Full Postgres smoke test against Neon passed (schema, blobs, applications,
shortlist, DMs, admin). Three Postgres fixes were needed and applied: `BIGSERIAL PRIMARY KEY`
order, psycopg2 `cursor.execute()` returning None, and escaping literal `%` before translating
`?` → `%s`. Commit `c61845e` is live.

**Pending (owner):** rename Google OAuth consent screen app name from "Castling" to "Castline"
so Google's sign-in page no longer shows the old name.

## Hosting notes

Render free tier sleeps after ~15 minutes idle (first load ~1 minute) and has an ephemeral
filesystem, so SQLite/uploads are wiped on redeploy. A custom domain and an always-free VM are
described in README for permanent, still-free hosting.
