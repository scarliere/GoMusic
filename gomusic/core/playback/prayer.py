"""Official MoRA prayer timetable retrieval and room scheduling."""

from __future__ import annotations

import json
import re
import threading
import time
import calendar
from html import unescape
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote
from urllib.request import Request, urlopen

PRAYERS = ("Suboh", "Zohor", "Asar", "Maghrib", "Isyak")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
TIMEZONE = timezone(timedelta(hours=8), "Asia/Brunei")
MORA_API = "https://www.mora.gov.bn/_api/web/lists/getbytitle('WaktuSolat')/items"
MORA_RENDER = "https://www.mora.gov.bn/_api/web/lists/getbytitle('WaktuSolat')/RenderListDataAsStream"
MORA_LIST = "https://www.mora.gov.bn/Lists/WaktuSolat/AllItems.aspx"
HEADERS = {"Accept": "application/json", "User-Agent": "Mozilla/5.0 (GoMusic prayer cache)"}
# Verified against the immediately preceding and following rows in MoRA's 2026
# timetable. Keep corrections exact so unexpected source data is rejected rather
# than guessed.
KNOWN_MORA_CORRECTIONS = {
    ("2026-04-08", "Asar", "6.28"): "3.28",
    ("2026-08-05", "Maghrib", "3.36"): "6.36",
}
KNOWN_MORA_DAY_OVERRIDES = {
    # Conflicting duplicate SharePoint rows; these values follow both adjacent
    # official dates. The first 16 July row omits Isyak, whose 19:52 value is
    # unchanged on 15 and 17 July.
    "2026-03-17": ("05:09", "12:30", "15:39", "18:32", "19:41"),
    "2026-06-18": ("04:44", "12:22", "15:48", "18:33", "19:49"),
    "2026-07-16": ("04:51", "12:27", "15:52", "18:38", "19:52"),
}


def _field(item: dict, *names: str):
    normalized = {re.sub(r"[^a-z]", "", key.lower()): value for key, value in item.items()}
    return next((normalized.get(re.sub(r"[^a-z]", "", name.lower())) for name in names if normalized.get(re.sub(r"[^a-z]", "", name.lower()))), None)


def _time_parts(value) -> tuple[int, int] | None:
    text = str(value or "").strip()
    match = re.fullmatch(r"(\d{1,3})[.:](\d{2})", text)
    if match:
        hour_text, minute_text = match.groups()
        if len(hour_text) == 3 and hour_text.startswith("1"):
            hour_text = hour_text[1:]
    else:
        digits = re.fullmatch(r"(\d{3,4})", text)
        if not digits:
            return None
        raw = digits.group(1)
        hour_text, minute_text = raw[:-2], raw[-2:]
    hour, minute = int(hour_text), int(minute_text)
    return (hour, minute) if hour <= 12 and minute < 60 else None


def parse_mora_items(items: list[dict]) -> list[dict]:
    """Normalize SharePoint field names while strictly validating dates and times."""
    rows: list[dict] = []
    for item in items:
        raw_date = _field(item, "Date", "TarikhMasehi", "Tarikh_x0020_Masehi")
        if not raw_date:
            continue
        text = str(raw_date).split("T", 1)[0]
        parsed_date = None
        for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"):
            try:
                parsed_date = datetime.strptime(text, pattern).date()
                break
            except ValueError:
                pass
        if parsed_date is None:
            continue
        imsak_value = _field(item, "Imsak")
        suboh_value = _field(item, "Suboh")
        # MoRA publishes Suboh ten minutes after Imsak. Reject shifted/mislabelled
        # SharePoint fields so fetch_mora can fall back to the public table.
        imsak_parts = _time_parts(imsak_value)
        suboh_parts = _time_parts(suboh_value)
        if imsak_parts and suboh_parts:
            imsak_minutes = imsak_parts[0] * 60 + imsak_parts[1]
            suboh_minutes = suboh_parts[0] * 60 + suboh_parts[1]
            if suboh_minutes - imsak_minutes != 10:
                continue
        for prayer in PRAYERS:
            value = _field(item, prayer)
            value = KNOWN_MORA_CORRECTIONS.get((parsed_date.isoformat(), prayer, str(value).strip()), value)
            parts = _time_parts(value)
            if not parts:
                continue
            hour, minute = parts
            if prayer in {"Zohor", "Asar", "Maghrib", "Isyak"} and hour < 12:
                hour += 12
            if hour < 24 and minute < 60:
                rows.append({"date": parsed_date.isoformat(), "prayer": prayer, "time": f"{hour:02d}:{minute:02d}"})
    return rows


def parse_mora_html(content: str, year: int) -> list[dict]:
    """Parse JSON rows embedded by SharePoint, with visible-table fallback."""
    embedded = []
    for match in re.finditer(r'\{\s*"ID"\s*:\s*"\d+".*?\}', content, re.DOTALL):
        try:
            item = json.loads(match.group(0))
        except json.JSONDecodeError:
            continue
        if str(_field(item, "Year") or "") == str(year):
            embedded.append(item)
    if embedded:
        return parse_mora_items(embedded)
    text = unescape(re.sub(r"<[^>]+>", " ", content))
    text = re.sub(r"\s+", " ", text)
    pattern = re.compile(
        rf"(\d{{1,2}}/\d{{1,2}}/{year})\s+.*?\s"
        r"(\d{1,2}[.:]\d{2})\s+(\d{1,2}[.:]\d{2})\s+(\d{1,2}[.:]\d{2})\s+"
        r"(\d{1,2}[.:]\d{2})\s+(\d{1,2}[.:]\d{2})\s+(\d{1,2}[.:]\d{2})\s+"
        r"(\d{1,2}[.:]\d{2})\s+(\d{1,2}[.:]\d{2})"
    )
    items = []
    for match in pattern.finditer(text):
        values = match.groups()
        items.append({"Date": values[0], "Suboh": values[2], "Zohor": values[5],
                      "Asar": values[6], "Maghrib": values[7], "Isyak": values[8]})
    return parse_mora_items(items)


def complete_days(rows: list[dict]) -> list[dict]:
    """Discard partial days so a lone future prayer cannot hide missing data."""
    by_date: dict[str, list[dict]] = {}
    for row in rows:
        by_date.setdefault(row["date"], []).append(row)
    required = set(PRAYERS)
    valid = []
    for date_rows in by_date.values():
        unique: dict[str, dict] = {}
        conflict = False
        for row in date_rows:
            previous = unique.get(row["prayer"])
            if previous and previous["time"] != row["time"]:
                conflict = True
                break
            unique[row["prayer"]] = row
        if conflict or set(unique) != required:
            continue
        times = [unique[prayer]["time"] for prayer in PRAYERS]
        if times != sorted(times) or len(set(times)) != len(times):
            continue
        valid.extend(unique[prayer] for prayer in PRAYERS)
    return valid


def complete_year(rows: list[dict], year: int) -> bool:
    dates = {row["date"] for row in complete_days(rows) if row["date"].startswith(f"{year}-")}
    expected = 366 if calendar.isleap(year) else 365
    return len(dates) == expected


def apply_verified_day_overrides(rows: list[dict]) -> list[dict]:
    """Replace only known, adjacent-date-verified conflicts in MoRA's data."""
    present = {row["date"] for row in rows}
    override_dates = present.intersection(KNOWN_MORA_DAY_OVERRIDES)
    if not override_dates:
        return rows
    result = [row for row in rows if row["date"] not in override_dates]
    for day in sorted(override_dates):
        result.extend({"date": day, "prayer": prayer, "time": value}
                      for prayer, value in zip(PRAYERS, KNOWN_MORA_DAY_OVERRIDES[day]))
    return result


def _covers(rows: list[dict], required_date: date | None) -> bool:
    return bool(rows) and (required_date is None or any(row["date"] == required_date.isoformat() for row in rows))


def _open_bytes(request: Request, opener, attempts: int = 2) -> bytes:
    """Retry transient MoRA connection failures with a short bounded delay."""
    error = None
    for attempt in range(attempts):
        try:
            with opener(request, timeout=15) as response:
                return response.read()
        except Exception as caught:
            error = caught
            if attempt + 1 < attempts:
                time.sleep(0.35 * (attempt + 1))
    assert error is not None
    raise error


def _render_rows(year: int, month: int | None, opener) -> list[dict]:
    """Use SharePoint's list-render endpoint, independent of OData pagination."""
    year_filter = f"<Eq><FieldRef Name='Year'/><Value Type='Text'>{year}</Value></Eq>"
    where = year_filter if month is None else ("<And>" + year_filter +
        f"<Eq><FieldRef Name='Month'/><Value Type='Text'>{MONTHS[month - 1]}</Value></Eq></And>")
    view_xml = f"<View><Query><Where>{where}</Where></Query><RowLimit Paged='FALSE'>500</RowLimit></View>"
    body = json.dumps({"parameters": {"RenderOptions": 2, "ViewXml": view_xml}}).encode()
    request = Request(MORA_RENDER, data=body, headers={**HEADERS, "Content-Type": "application/json"}, method="POST")
    payload = json.loads(_open_bytes(request, opener).decode("utf-8-sig"))
    items = payload.get("Row") or payload.get("ListData", {}).get("Row") or []
    return complete_days(parse_mora_items(items))


def fetch_mora(year: int, opener=urlopen) -> list[dict]:
    query = quote("$top=5000&$filter=startswith(Title,'Waktu Solat %s')" % year, safe="$=&(),'")
    request = Request(f"{MORA_API}?{query}", headers={**HEADERS, "Accept": "application/json;odata=verbose"})
    errors = []
    rows = []
    try:
        payload = json.loads(_open_bytes(request, opener).decode("utf-8-sig"))
        items = payload.get("d", {}).get("results", payload.get("value", []))
        rows = complete_days(parse_mora_items(items))
    except Exception as error:
        errors.append(str(error))
    if complete_year(rows, year):
        return rows
    try:
        rows = _render_rows(year, None, opener)
    except Exception as error:
        errors.append(str(error))
    if complete_year(rows, year):
        return rows
    rows = []
    for month in range(1, 13):
        try:
            list_url = (f"{MORA_LIST}?FilterField1=Year&FilterValue1={year}"
                        f"&FilterField2=Month&FilterValue2={MONTHS[month - 1]}")
            fallback = Request(list_url, headers=HEADERS)
            parsed = parse_mora_html(_open_bytes(fallback, opener).decode("utf-8", "replace"), year)
            month_rows = complete_days(apply_verified_day_overrides(parsed))
            month_rows = [row for row in month_rows if datetime.fromisoformat(row["date"]).month == month]
            expected_days = calendar.monthrange(year, month)[1]
            if len({row["date"] for row in month_rows}) != expected_days:
                raise RuntimeError(f"{MONTHS[month - 1]} returned an incomplete month")
            rows.extend(month_rows)
        except Exception as error:
            errors.append(f"{MONTHS[month - 1]}: {error}")
    rows = complete_days(rows)
    if not complete_year(rows, year):
        detail = "; ".join(errors)
        raise RuntimeError(f"MoRA returned no complete timetable for {year}{': ' + detail if detail else ''}")
    return rows


class PrayerScheduler:
    def __init__(self, store, room, socketio, now=lambda: datetime.now(TIMEZONE), fetcher=fetch_mora):
        self.store, self.room, self.socketio = store, room, socketio
        self.now, self.fetcher = now, fetcher
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self.active = json.loads(store.setting("room.config", "{}")).get("prayer_active", True)
        self._generation = 0
        self._last_event: str | None = None
        self._resume_at: datetime | None = None
        self._resume_playback = False
        saved = json.loads(store.setting("prayer.active_lock", "null"))
        if saved and not self.active:
            store.save_setting("prayer.active_lock", "null")
        elif saved:
            self._last_event = saved["event"]
            self._resume_at = datetime.fromisoformat(saved["until"])
            self._resume_playback = saved["resume"]
            self.room.start_prayer_lock(saved["prayer"])
        self.last_error: str | None = None
        self._last_refresh_date: date | None = None
        self._next_retry: datetime | None = None

    def set_active(self, active: bool) -> None:
        with self._lock:
            if active == self.active:
                return
            self.active = active
            self._generation += 1
            self._last_refresh_date = self._next_retry = self.last_error = None
            if not active and self.room.prayer_locked:
                self._unlock()
            else:
                self.socketio.emit("prayer_status", self.status())

    def refresh(self) -> int:
        generation = self._generation

        def cancelled():
            return not self.active or generation != self._generation

        def open_schedule(*args, **kwargs):
            if cancelled():
                raise RuntimeError("Prayer lookup stopped")
            return urlopen(*args, **kwargs)

        def fetch(year):
            if self.fetcher is fetch_mora:
                return fetch_mora(year, opener=open_schedule)
            return self.fetcher(year)

        if cancelled():
            return 0
        current = self.now()
        rows = fetch(current.year)
        if current.month == 12 and not cancelled():
            rows += fetch(current.year + 1)
        if cancelled():
            return 0
        today_prayers = {row["prayer"] for row in rows if row["date"] == current.date().isoformat()}
        if today_prayers != set(PRAYERS):
            raise RuntimeError("MoRA did not return all five prayer times for today")
        offset = {"brunei-muara": 0, "tutong": 1, "belait": 3}[self.store.prayer_settings()["district"]]
        if offset:
            adjusted = []
            for row in rows:
                moment = datetime.fromisoformat(f"{row['date']}T{row['time']}") + timedelta(minutes=offset)
                adjusted.append({**row, "date": moment.date().isoformat(), "time": moment.strftime("%H:%M")})
            rows = adjusted
        with self._lock:
            if cancelled():
                return 0
            self.store.replace_prayer_times(rows)
            self.last_error = None
            self._last_refresh_date = current.date()
            self._next_retry = None
            return len(rows)

    def status(self) -> dict:
        now = self.now()
        settings = self.store.prayer_settings()
        if not self.active:
            return {**settings, "active": False, "locked": False, "lock_prayer": None,
                    "resume_at": None, "next": None, "server_now": now.isoformat(), "source_error": None}
        cached = self.store.prayer_times(now.date().isoformat())
        today_rows = [row for row in cached if row["date"] == now.date().isoformat()]
        today_complete = {row["prayer"] for row in today_rows} == set(PRAYERS)
        future = []
        for row in cached if today_complete else []:
            moment = datetime.fromisoformat(f"{row['date']}T{row['time']}").replace(tzinfo=TIMEZONE)
            if moment >= now:
                future.append((moment, row))
        next_item = dict(future[0][1]) if future else None
        if next_item:
            next_item["at"] = future[0][0].isoformat()
            next_item["day"] = "today" if future[0][0].date() == now.date() else "tomorrow"
        return {**settings, "active": True, "locked": self.room.prayer_locked, "lock_prayer": self.room.prayer_name,
                "resume_at": self._resume_at.isoformat() if self._resume_at else None,
                "next": next_item, "server_now": now.isoformat(),
                "source_error": self.last_error or (None if today_complete else "Today's prayer schedule is incomplete")}

    def _unlock(self):
        self.store.save_setting("prayer.active_lock", "null")
        self.room.end_prayer_lock(self._resume_playback)
        target = self.room.master_sid()
        resume = self._resume_playback
        self._resume_at = None
        self._resume_playback = False
        self.socketio.emit("prayer_status", self.status())
        if target and resume:
            self.socketio.emit("prayer_command", {"type": "resume"}, to=target)

    def tick(self) -> None:
        with self._lock:
            if self.active:
                self._tick()

    def _tick(self):
        now = self.now()
        settings = self.store.prayer_settings()
        if self.room.prayer_locked and self._resume_at and now >= self._resume_at:
            self._unlock()
            return
        if not settings["enabled"] or self.room.prayer_locked:
            return
        today = {row["prayer"]: row for row in self.store.prayer_times(now.date().isoformat()) if row["date"] == now.date().isoformat()}
        for prayer in PRAYERS:
            row = today.get(prayer)
            if not row:
                continue
            event = f"{row['date']}:{prayer}"
            moment = datetime.fromisoformat(f"{row['date']}T{row['time']}").replace(tzinfo=TIMEZONE)
            if event != self._last_event and moment <= now < moment + timedelta(seconds=65):
                self._last_event = event
                state = self.room.player_state or {}
                self._resume_playback = bool(state.get("track") and not state.get("paused", True))
                self._resume_at = moment + timedelta(minutes=settings["duration_minutes"])
                self.store.save_setting("prayer.active_lock", json.dumps({
                    "event": event, "prayer": prayer, "until": self._resume_at.isoformat(),
                    "resume": self._resume_playback,
                }))
                self.room.start_prayer_lock(prayer)
                target = self.room.master_sid()
                if target:
                    self.socketio.emit("prayer_command", {"type": "pause", "prayer": prayer}, to=target)
                self.socketio.emit("prayer_status", self.status())
                break

    def run(self) -> None:
        while not self._stop.wait(1):
            if not self.active:
                continue
            generation = self._generation
            now = self.now()
            if self._last_refresh_date != now.date() and (self._next_retry is None or now >= self._next_retry):
                today = [row for row in self.store.prayer_times(now.date().isoformat())
                         if row["date"] == now.date().isoformat()]
                if {row["prayer"] for row in today} == set(PRAYERS):
                    self._last_refresh_date = now.date()
                    self.last_error = None
                else:
                    try:
                        if self.refresh():
                            self.socketio.emit("prayer_status", self.status())
                    except Exception as error:
                        if generation != self._generation:
                            continue
                        self.last_error = str(error)
                        self._next_retry = now + timedelta(hours=1)
                        self.socketio.emit("prayer_status", self.status())
            self.tick()

    def stop(self) -> None:
        self._stop.set()
