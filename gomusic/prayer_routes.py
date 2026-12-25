"""Prayer settings, playback status and manual schedule refresh."""

from flask import jsonify, redirect, render_template, request


def register_prayer_routes(app, socketio, store, prayer_scheduler, request_is_host):
    @app.get("/settings/prayer")
    def prayer_settings_page():
        if not prayer_scheduler.active:
            return redirect("/")
        return render_template("prayer_settings.html", show_admin=request_is_host())

    @app.get("/api/prayer-settings")
    def get_prayer_settings():
        return jsonify(store.prayer_settings())

    @app.patch("/api/prayer-settings")
    def update_prayer_settings():
        if not prayer_scheduler.active:
            return jsonify(error="Prayer times are turned off by Admin."), 409
        body = request.get_json(force=True)
        district = str(body.get("district", "brunei-muara"))
        if district not in {"brunei-muara", "tutong", "belait"}:
            return jsonify({"error": "Invalid district"}), 400
        try:
            duration = int(body.get("duration_minutes", 20))
        except (TypeError, ValueError):
            return jsonify({"error": "Duration must be a number"}), 400
        if duration < 1 or duration > 120:
            return jsonify({"error": "Duration must be between 1 and 120 minutes"}), 400
        settings = {"enabled": bool(body.get("enabled", True)), "district": district, "duration_minutes": duration}
        store.save_prayer_settings(settings)
        socketio.emit("prayer_status", prayer_scheduler.status())
        return jsonify(settings)

    @app.get("/api/prayer-status")
    def prayer_status():
        return jsonify(prayer_scheduler.status()), 200, {"Cache-Control": "no-store"}

    @app.post("/api/prayer-schedule/refresh")
    def refresh_prayer_schedule():
        if not prayer_scheduler.active:
            return jsonify(error="Prayer times are turned off by Admin."), 409
        try:
            count = prayer_scheduler.refresh()
        except Exception as error:
            prayer_scheduler.last_error = str(error)
            return jsonify({"error": str(error)}), 502
        status = prayer_scheduler.status()
        socketio.emit("prayer_status", status)
        return jsonify({"rows": count, "status": status})
