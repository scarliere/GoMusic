"""SQLite settings operations for Store."""

class SettingsQueries:
    def register_device(self, device_id: str, name: str, ip: str, mac: str | None, user_agent: str) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO devices(id,name,ip,mac,user_agent) VALUES(?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, ip=excluded.ip,
                mac=COALESCE(excluded.mac,devices.mac), user_agent=excluded.user_agent,
                last_seen=CURRENT_TIMESTAMP""",
                (device_id, name[:80], ip, mac, user_agent[:500]),
            )

    def prayer_settings(self) -> dict:
        defaults = {"enabled": True, "district": "brunei-muara", "duration_minutes": 20}
        with self.connect() as db:
            rows = db.execute("SELECT key,value FROM settings WHERE key LIKE 'prayer.%'").fetchall()
        values = {row["key"].removeprefix("prayer."): row["value"] for row in rows}
        if "enabled" in values:
            defaults["enabled"] = values["enabled"] == "1"
        if "district" in values:
            defaults["district"] = values["district"]
        if "duration_minutes" in values:
            defaults["duration_minutes"] = int(values["duration_minutes"])
        return defaults

    def save_prayer_settings(self, settings: dict) -> None:
        values = {
            "prayer.enabled": "1" if settings["enabled"] else "0",
            "prayer.district": settings["district"],
            "prayer.duration_minutes": str(settings["duration_minutes"]),
        }
        with self.connect() as db:
            db.executemany(
                "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                values.items(),
            )

    def setting(self, key: str, default: str | None = None) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return str(row["value"]) if row else default

    def save_setting(self, key: str, value: str) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO settings(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def replace_prayer_times(self, rows: list[dict]) -> None:
        if not rows:
            return
        dates = sorted({row["date"] for row in rows})
        with self.connect() as db:
            db.executemany("DELETE FROM prayer_times WHERE prayer_date=?", ((date,) for date in dates))
            db.executemany(
                "INSERT INTO prayer_times(prayer_date,prayer,time,source) VALUES(?,?,?,'mora')",
                ((row["date"], row["prayer"], row["time"]) for row in rows),
            )

    def prayer_times(self, start_date: str | None = None) -> list[dict]:
        sql = "SELECT prayer_date date,prayer,time,source,fetched_at FROM prayer_times"
        params: tuple = ()
        if start_date:
            sql += " WHERE prayer_date>=?"
            params = (start_date,)
        sql += " ORDER BY prayer_date,time"
        with self.connect() as db:
            return [dict(row) for row in db.execute(sql, params).fetchall()]
