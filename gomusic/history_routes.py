"""Listening history page and paginated rows."""

from datetime import datetime, timedelta, timezone

from flask import abort, render_template, request

from gomusic.core.playback.prayer import TIMEZONE


def register_history(app, store, request_is_host):
    @app.get("/history")
    def history_page():
        period = request.args.get("period", "all")
        before = request.args.get("before", 2**63 - 1, type=int)
        if period not in {"all", "today", "week"} or not 0 < before < 2**63:
            abort(400)
        start = datetime.now(TIMEZONE).replace(hour=0, minute=0, second=0, microsecond=0)
        if period == "week":
            start -= timedelta(days=start.weekday())
        since = "" if period == "all" else start.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        if request.args.get("stats") == "1":
            return render_template("_statistics.html", **store.statistics(since))
        rows = store.history(since, before)
        for row in rows:
            stamp = datetime.fromisoformat(row["played_at"]).replace(tzinfo=timezone.utc)
            row["played_at"] = stamp.astimezone(TIMEZONE)
        template = "_history_rows.html" if request.args.get("rows") == "1" else "history.html"
        return render_template(template, plays=rows[:50], period=period, more=len(rows) > 50,
                               older="before" in request.args, show_admin=request_is_host())
