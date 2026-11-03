"""Parse a Samsung Health "Download personal data" zip into activity rows (no database, no model).

Format (Samsung Health app export, one CSV per data type, e.g.
``samsunghealth_<name>_<stamp>/com.samsung.shealth.exercise.<stamp>.csv``):

- line 1 is a metadata line (``<data type>,<version>,<count>``), line 2 the column header;
  data rows often carry one trailing empty column, so rows are cut to the header length.
- column names are either bare (``start_time``, ``weight``) or carry the data-type prefix
  (``com.samsung.health.exercise.start_time``); both are reduced to the part after the last dot.
- ``start_time`` / ``end_time`` are UTC ``YYYY-MM-DD HH:MM:SS.fff``; ``time_offset`` is the local
  offset at the time (``UTC-0600``). Day summaries carry ``day_time`` = epoch ms of the local day.
- ``datauuid`` is Samsung's record id: the idempotency key for exercise sessions.

Files used (anything else is reported as unrecognised, never guessed):

- ``com.samsung.shealth.exercise``: sessions (type code, duration ms, distance m, calories,
  mean heart rate, ``count`` = reps for counted exercises).
- ``com.samsung.shealth.tracker.pedometer_day_summary``, ``com.samsung.shealth.step_daily_trend``:
  steps per day. Phone and watch each report a row, and Samsung also writes a merged row, so the
  day's value is the largest one (the merged total), never a sum.
- ``com.samsung.shealth.sleep``: sleep sessions, summed onto the local date the session ends.
- ``com.samsung.health.weight``: the last weighing of each local day (kg).
- ``com.samsung.shealth.tracker.heart_rate``: the lowest reading of each local day.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

SOURCE = "samsung_health"
MAX_ZIP_BYTES = 300 * 1024 * 1024
MAX_MEMBER_BYTES = 400 * 1024 * 1024
_STAMP = re.compile(r"\.\d{8,}$")
_OFFSET = re.compile(r"^(?:UTC|GMT)?([+-])(\d{2}):?(\d{2})$")

# Samsung Health predefined exercise types (developer.samsung.com, "Predefined Exercise Type").
EXERCISE_TYPES: dict[int, str] = {
    0: "other", 1001: "walking", 1002: "running", 2001: "baseball", 3001: "golf",
    4003: "basketball", 4004: "soccer", 6002: "tennis", 6003: "badminton", 6004: "table_tennis",
    7002: "boxing", 7003: "martial_arts", 8002: "dancing", 9001: "pilates", 9002: "yoga",
    10001: "stretching", 10002: "jump_rope", 10004: "push_ups", 10005: "pull_ups",
    10006: "sit_ups", 10007: "circuit_training", 10008: "mountain_climbers",
    10009: "jumping_jacks", 10010: "burpees", 10011: "bench_press", 10012: "squats",
    10013: "lunges", 10014: "leg_press", 10019: "deadlifts", 10020: "shoulder_press",
    10023: "crunches", 10024: "leg_raises", 10025: "plank", 10026: "arm_curls",
    11001: "inline_skating", 11007: "cycling", 12001: "aerobics", 13001: "hiking",
    13002: "rock_climbing", 13004: "mountain_biking", 14001: "swimming", 14007: "kayaking",
    14010: "rowing", 15001: "step_machine", 15002: "weight_training", 15003: "exercise_bike",
    15004: "rowing_machine", 15005: "treadmill", 15006: "elliptical",
}

KNOWN = {
    "com.samsung.shealth.exercise": "exercise",
    "com.samsung.shealth.tracker.pedometer_day_summary": "steps",
    "com.samsung.shealth.step_daily_trend": "steps_trend",
    "com.samsung.shealth.sleep": "sleep",
    "com.samsung.health.weight": "weight",
    "com.samsung.shealth.tracker.heart_rate": "heart_rate",
}


@dataclass
class ParsedExport:
    activities: list[dict[str, object]] = field(default_factory=list)
    days: dict[date, dict[str, object]] = field(default_factory=dict)
    files: dict[str, int] = field(default_factory=dict)  # kind -> rows read
    rejected: dict[str, int] = field(default_factory=dict)  # kind -> rows skipped as unusable
    unrecognised: list[dict[str, object]] = field(default_factory=list)
    unknown_types: dict[str, int] = field(default_factory=dict)  # exercise codes not in the table

    def day(self, value: date) -> dict[str, object]:
        return self.days.setdefault(value, {})


def data_type(member: str) -> str:
    """``dir/com.samsung.shealth.exercise.20261102120000.csv`` -> ``com.samsung.shealth.exercise``."""
    base = member.rsplit("/", 1)[-1]
    if base.lower().endswith(".csv"):
        base = base[:-4]
    return _STAMP.sub("", base)


def read_rows(text: str) -> list[dict[str, str]]:
    """Rows of one Samsung CSV as dicts keyed by the bare column name."""
    lines = list(csv.reader(io.StringIO(text)))
    if len(lines) < 2:
        return []
    header = [name.strip().rsplit(".", 1)[-1] for name in lines[1]]
    while header and not header[-1]:
        header.pop()
    rows = []
    for line in lines[2:]:
        if not any(cell.strip() for cell in line):
            continue
        rows.append(dict(zip(header, (cell.strip() for cell in line[: len(header)]), strict=False)))
    return rows


def _zone(offset: str | None, default: tzinfo) -> tzinfo:
    match = _OFFSET.match((offset or "").strip())
    if not match:
        return default
    sign, hours, minutes = match.groups()
    delta = timedelta(hours=int(hours), minutes=int(minutes))
    return timezone(-delta if sign == "-" else delta)


def _utc(value: str | None) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    if raw.isdigit():
        return datetime.fromtimestamp(int(raw) / 1000, UTC)
    return None


def _num(value: str | None) -> float | None:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        number = float(raw)
    except ValueError:
        return None
    return number if number == number else None  # NaN


def _day_time(value: str | None) -> date | None:
    number = _num(value)
    if number is None:
        return None
    return datetime.fromtimestamp(number / 1000, UTC).date()


def _exercise(rows: list[dict[str, str]], out: ParsedExport, zone: tzinfo) -> None:
    for row in rows:
        start = _utc(row.get("start_time"))
        uuid = row.get("datauuid") or ""
        code_value = _num(row.get("exercise_type"))
        if start is None or not uuid or code_value is None:
            out.rejected["exercise"] = out.rejected.get("exercise", 0) + 1
            continue
        code = int(code_value)
        kind = EXERCISE_TYPES.get(code)
        if kind is None:
            out.unknown_types[str(code)] = out.unknown_types.get(str(code), 0) + 1
            kind = "other"
        local = start.astimezone(_zone(row.get("time_offset"), zone))
        end = _utc(row.get("end_time"))
        duration_ms = _num(row.get("duration"))
        duration = int(duration_ms / 1000) if duration_ms is not None else (
            int((end - start).total_seconds()) if end and end > start else None
        )
        count = _num(row.get("count"))
        hr = _num(row.get("mean_heart_rate"))
        distance = _num(row.get("distance"))
        calories = _num(row.get("calorie"))
        out.activities.append(
            {
                "activity_date": local.date(),
                "started_at": start,
                "activity_type": kind,
                "reps": int(count) if count and count > 0 else None,
                "duration_s": duration if duration and duration > 0 else None,
                "distance_m": round(distance, 1) if distance and distance > 0 else None,
                "calories": round(calories, 1) if calories and calories > 0 else None,
                "avg_hr": int(hr) if hr and 20 <= hr <= 260 else None,
                "source_id": uuid,
                "details": {"samsung_exercise_type": code},
            }
        )


def _steps(rows: list[dict[str, str]], out: ParsedExport, kind: str) -> None:
    count_column = "step_count" if kind == "steps" else "count"
    for row in rows:
        day = _day_time(row.get("day_time"))
        steps = _num(row.get(count_column))
        if day is None or steps is None or steps < 0:
            out.rejected[kind] = out.rejected.get(kind, 0) + 1
            continue
        target = out.day(day)
        if int(steps) >= int(target.get("steps") or -1):
            target["steps"] = int(steps)
            distance = _num(row.get("distance"))
            calories = _num(row.get("calorie"))
            active = _num(row.get("active_time"))
            if distance is not None:
                target["distance_m"] = round(distance, 1)
            if calories is not None:
                target["active_kcal"] = round(calories, 1)
            if active is not None:
                target["active_minutes"] = min(1440, int(active / 60000))


def _sleep(rows: list[dict[str, str]], out: ParsedExport, zone: tzinfo) -> None:
    for row in rows:
        start, end = _utc(row.get("start_time")), _utc(row.get("end_time"))
        if start is None or end is None or end <= start or end - start > timedelta(hours=20):
            out.rejected["sleep"] = out.rejected.get("sleep", 0) + 1
            continue
        local_end = end.astimezone(_zone(row.get("time_offset"), zone))
        target = out.day(local_end.date())
        uuid = row.get("datauuid") or f"{start.isoformat()}|{end.isoformat()}"
        seen = target.setdefault("_sleep_ids", set())
        if uuid in seen:  # type: ignore[operator]
            continue
        seen.add(uuid)  # type: ignore[attr-defined]
        target["sleep_minutes"] = min(
            1440, int(target.get("sleep_minutes") or 0) + int((end - start).total_seconds() // 60)
        )
        if target.get("sleep_start") is None or start < target["sleep_start"]:  # type: ignore[operator]
            target["sleep_start"] = start
        if target.get("sleep_end") is None or end > target["sleep_end"]:  # type: ignore[operator]
            target["sleep_end"] = end


def _weight(rows: list[dict[str, str]], out: ParsedExport, zone: tzinfo) -> None:
    for row in rows:
        start, weight = _utc(row.get("start_time")), _num(row.get("weight"))
        if start is None or weight is None or not 20 <= weight <= 400:
            out.rejected["weight"] = out.rejected.get("weight", 0) + 1
            continue
        target = out.day(start.astimezone(_zone(row.get("time_offset"), zone)).date())
        if target.get("_weight_at") is None or start >= target["_weight_at"]:  # type: ignore[operator]
            target["_weight_at"] = start
            target["weight_kg"] = round(weight, 2)


def _heart_rate(rows: list[dict[str, str]], out: ParsedExport, zone: tzinfo) -> None:
    for row in rows:
        start, rate = _utc(row.get("start_time")), _num(row.get("heart_rate"))
        if start is None or rate is None or not 20 <= rate <= 260:
            out.rejected["heart_rate"] = out.rejected.get("heart_rate", 0) + 1
            continue
        target = out.day(start.astimezone(_zone(row.get("time_offset"), zone)).date())
        if target.get("lowest_hr") is None or int(rate) < int(target["lowest_hr"]):  # type: ignore[call-overload]
            target["lowest_hr"] = int(rate)


def parse_zip(data: bytes, zone: tzinfo | None = None) -> ParsedExport:
    """Parse the export; raises ValueError for something that is not a usable zip."""
    zone = zone or ZoneInfo("America/Chicago")
    if len(data) > MAX_ZIP_BYTES:
        raise ValueError("zip exceeds 300 MB")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise ValueError("not a zip file") from error
    out = ParsedExport()
    for info in archive.infolist():
        if info.is_dir() or not info.filename.lower().endswith(".csv"):
            continue
        name = data_type(info.filename)
        kind = KNOWN.get(name)
        if kind is None:
            out.unrecognised.append({"file": info.filename.rsplit("/", 1)[-1], "type": name})
            continue
        if info.file_size > MAX_MEMBER_BYTES:
            raise ValueError(f"{info.filename} is too large")
        rows = read_rows(archive.read(info).decode("utf-8-sig", errors="replace"))
        out.files[kind] = out.files.get(kind, 0) + len(rows)
        if kind == "exercise":
            _exercise(rows, out, zone)
        elif kind in ("steps", "steps_trend"):
            _steps(rows, out, kind)
        elif kind == "sleep":
            _sleep(rows, out, zone)
        elif kind == "weight":
            _weight(rows, out, zone)
        else:
            _heart_rate(rows, out, zone)
    if not out.files:
        raise ValueError(
            "no Samsung Health CSV files found (expected com.samsung.shealth.*.csv inside the zip)"
        )
    for values in out.days.values():
        for key in [key for key in values if key.startswith("_")]:
            del values[key]
    # One session per datauuid even if a file lists it twice.
    unique: dict[str, dict[str, object]] = {}
    for activity in out.activities:
        unique[str(activity["source_id"])] = activity
    out.activities = list(unique.values())
    return out
