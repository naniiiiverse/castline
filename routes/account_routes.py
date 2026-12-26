"""Account deletion. Foreign keys cascade-remove profiles, files and messages."""
from flask import (
    Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
)

from auth import login_required
from db import run

bp = Blueprint("account", __name__)


@bp.route("/account/delete", methods=["GET", "POST"])
@login_required
def delete():
    if g.user["role"] == "admin":
        abort(403, "Admin accounts cannot be deleted from this page.")
    if request.method == "POST":
        if request.form.get("confirm") != "DELETE":
            abort(400, "Type DELETE to confirm.")
        run("DELETE FROM users WHERE id = ?", (g.user["id"],))
        session.clear()
        flash("Your account and uploaded files have been deleted.")
        return redirect(url_for("main.home"))
    return render_template("account/delete.html")
