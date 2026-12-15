"""Admin review screen: full status history plus action buttons."""
from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from auth import admin_required
from db import all_rows, one, run

bp = Blueprint("admin", __name__)

_ORDER = "CASE %s WHEN 'pending' THEN 0 WHEN 'approved' THEN 1 WHEN 'rejected' THEN 2 ELSE 3 END, %s DESC"


@bp.get("/admin")
@admin_required
def review():
    status = request.args.get("status", "all")
    if status not in ("all", "pending", "approved", "rejected", "banned"):
        status = "all"

    account_filter = "" if status == "all" else "AND u.status = ?"
    account_params = () if status == "all" else (status,)
    models = all_rows(
        "SELECT u.id AS uid, u.status AS account_status, u.name, u.email, u.created_at, m.* "
        "FROM users u JOIN models m ON m.user_id = u.id "
        "WHERE u.role = 'model' %s ORDER BY %s" % (account_filter, _ORDER % ("u.status", "u.created_at")),
        account_params,
    )
    agencies = all_rows(
        "SELECT u.id AS uid, u.status AS account_status, u.name, u.email, u.created_at, a.* "
        "FROM users u JOIN agencies a ON a.user_id = u.id "
        "WHERE u.role = 'agency' %s ORDER BY %s" % (account_filter, _ORDER % ("u.status", "u.created_at")),
        account_params,
    )

    item_status = status if status in ("pending", "approved", "rejected") else "all"
    item_filter = "" if item_status == "all" else "AND f.status = ?"
    photos = all_rows(
        "SELECT f.*, u.name AS owner_name FROM files f JOIN users u ON u.id = f.owner_id "
        "WHERE f.kind = 'photo' %s ORDER BY %s" % (item_filter, _ORDER % ("f.status", "f.id")),
        () if item_status == "all" else (item_status,),
    )
    calls = all_rows(
        "SELECT c.*, u.name AS agency_name FROM casting_calls c JOIN users u ON u.id = c.agency_id "
        "WHERE 1=1 %s ORDER BY %s" % (
            "" if item_status == "all" else "AND c.status = ?",
            _ORDER % ("c.status", "c.id"),
        ),
        () if item_status == "all" else (item_status,),
    )

    reports = all_rows(
        "SELECT r.*, u.name AS reporter_name, t.name AS target_name, c.title AS call_title "
        "FROM reports r JOIN users u ON u.id = r.reporter_id "
        "JOIN users t ON t.id = r.target_id LEFT JOIN casting_calls c ON c.id = r.call_id "
        "ORDER BY r.resolved, r.id DESC"
    )

    counts = {
        "models_approved": one("SELECT COUNT(*) AS c FROM users WHERE role='model' AND status='approved'")["c"],
        "agencies_approved": one("SELECT COUNT(*) AS c FROM users WHERE role='agency' AND status='approved'")["c"],
        "reports_open": one("SELECT COUNT(*) AS c FROM reports WHERE resolved=0")["c"],
        "reports_resolved": one("SELECT COUNT(*) AS c FROM reports WHERE resolved=1")["c"],
    }
    return render_template(
        "admin/review.html", models=models, agencies=agencies, photos=photos,
        calls=calls, reports=reports, counts=counts, status=status,
    )


@bp.post("/admin/<kind>/<int:item_id>/<decision>")
@admin_required
def decide(kind, item_id, decision):
    if decision not in ("approved", "rejected"):
        abort(400, "Unknown decision.")

    if kind == "model":
        row = one("SELECT id FROM users WHERE id = ? AND role = 'model'", (item_id,))
        if row is None:
            abort(404)
        run("UPDATE users SET status = ? WHERE id = ?", (decision, item_id))
    elif kind == "agency":
        row = one("SELECT id FROM users WHERE id = ? AND role = 'agency'", (item_id,))
        if row is None:
            abort(404)
        run("UPDATE users SET status = ? WHERE id = ?", (decision, item_id))
        run("UPDATE files SET status = ? WHERE owner_id = ? AND kind = 'proof'", (decision, item_id))
    elif kind == "photo":
        row = one("SELECT id FROM files WHERE id = ? AND kind = 'photo'", (item_id,))
        if row is None:
            abort(404)
        run("UPDATE files SET status = ? WHERE id = ?", (decision, item_id))
    elif kind == "call":
        row = one("SELECT id FROM casting_calls WHERE id = ?", (item_id,))
        if row is None:
            abort(404)
        run("UPDATE casting_calls SET status = ? WHERE id = ?", (decision, item_id))
    else:
        abort(404)

    return redirect(url_for("admin.review"))
