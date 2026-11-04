"""Activity tracker: workouts and daily metrics (steps, sleep, heart rate, weight).

Workouts are logged by James ("11 push-ups") or imported from Samsung Health exports
(``samsung_import``). Every write is audited. Day boundaries and "today" use the owner's zone.
A streak day is a day with any logged workout OR steps at or above the steps goal.

Daily steps and weight can also be entered by hand (``set_daily``): they live in
``daily_metrics`` as the ``source = 'manual'`` row for that date, which Samsung imports never
touch (imports only upsert their own ``samsung_health`` rows). Precedence: for a given day a
manual value wins over imported ones, per field (manual steps beat imported steps; manual
weight beats imported weight); a field left blank falls back to the imported value. Clearing
a manual value restores the imported one. Weight is stored in kg; James enters and reads lb.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.core import AuditActor, NotFoundError, ValidationError
from personal_assistant_api.samsung_import import SOURCE as SAMSUNG, parse_zip

DEFAULT_STEPS_GOAL = 8000
MANUAL = "manual"
LB = 0.45359237  # kg per pound
STEPS_MAX = 100000
WEIGHT_LB_MIN, WEIGHT_LB_MAX = 50, 700
_DAILY_KEYS = ("steps", "weight_kg", "weight_lb")
_TYPE = re.compile(r"^[a-z0-9_]{1,40}$")
_FILE = re.compile(r"^[A-Za-z0-9._ ()-]{1,160}\.zip$")

# Spoken names -> canonical activity types (also the display labels below).
ALIASES = {
    "push_ups": ("push-ups", "pushups", "push ups", "push-up", "pushup", "press-ups", "press ups"),
    "pull_ups": ("pull-ups", "pullups", "pull ups", "pull-up", "pullup", "chin-ups", "chinups"),
    "sit_ups": ("sit-ups", "situps", "sit ups", "sit-up"),
    "squats": ("squats", "squat", "air squats"),
    "lunges": ("lunges", "lunge"),
    "burpees": ("burpees", "burpee"),
    "crunches": ("crunches", "crunch"),
    "plank": ("plank", "planks"),
    "jumping_jacks": ("jumping jacks", "jumping-jacks"),
    "running": ("run", "ran", "running", "jog", "jogged", "jogging"),
    "walking": ("walk", "walked", "walking"),
    "cycling": ("bike", "biked", "biking", "cycle", "cycled", "cycling", "ride", "rode"),
    "swimming": ("swim", "swam", "swimming"),
    "hiking": ("hike", "hiked", "hiking"),
    "yoga": ("yoga",),
    "stretching": ("stretch", "stretched", "stretching"),
    "weight_training": ("weights", "lifting", "lifted", "weight training", "strength", "gym"),
    "rowing": ("row", "rowed", "rowing"),
    "elliptical": ("elliptical",),
}
_ALIAS = {name: key for key, names in ALIASES.items() for name in names}
LABELS = {
    "push_ups": "Push-ups", "pull_ups": "Pull-ups", "sit_ups": "Sit-ups",
    "jumping_jacks": "Jumping jacks", "weight_training": "Weight training",
    "circuit_training": "Circuit training", "table_tennis": "Table tennis",
    "jump_rope": "Jump rope", "rowing_machine": "Rowing machine",
    "exercise_bike": "Exercise bike", "step_machine": "Step machine",
}
_SETS = re.compile(r"\b(\d{1,3})\s*(?:x|×|sets?\s+of)\s*(\d{1,5})\b", re.I)
_DURATION = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(hours?|hrs?|h|minutes?|mins?|min|seconds?|secs?|sec|s)\b", re.I
)
_DISTANCE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(km|k|kilometers?|mi|miles?|meters?|metres?)\b", re.I)
_NUMBER = re.compile(r"\b(\d{1,5})\b")
_FILLER = re.compile(r"\b(did|i|of|in|for|a|an|the|reps?|today|this morning|tonight|and)\b", re.I)


def label_for(activity_type: str) -> str:
    return LABELS.get(activity_type) or activity_type.replace("_", " ").capitalize()


def canonical_type(name: str) -> str:
    cleaned = re.sub(r"\s+", " ", name.strip().lower())
    if cleaned in _ALIAS:
        return _ALIAS[cleaned]
    if cleaned.replace("_", " ") in _ALIAS:
        return _ALIAS[cleaned.replace("_", " ")]
    slug = re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")[:40]
    if not slug or not _TYPE.fullmatch(slug):
        raise ValidationError("activity type must contain letters or digits")
    return _ALIAS.get(slug.replace("_", " "), slug)


def parse_quick_log(line: str) -> dict[str, object]:
    """'11 push-ups', '3x12 squats', 'ran 5k in 28 min', '45 min walk', '60 sec plank'."""
    rest = f" {line.strip()} "
    if not line.strip():
        raise ValidationError("say what you did, e.g. '11 push-ups'")
    if len(line) > 200:
        raise ValidationError("a quick log line must not exceed 200 characters")
    result: dict[str, object] = {}
    match = _SETS.search(rest)
    if match:
        result["sets"], result["reps"] = int(match.group(1)), int(match.group(2))
        rest = rest.replace(match.group(0), " ")
    match = _DISTANCE.search(rest)
    if match:
        value, unit = float(match.group(1)), match.group(2).lower()
        factor = 1609.344 if unit.startswith("mi") else (1.0 if unit.startswith("met") else 1000.0)
        result["distance_m"] = round(value * factor, 1)
        rest = rest.replace(match.group(0), " ")
    match = _DURATION.search(rest)
    if match:
        value, unit = float(match.group(1)), match.group(2).lower()
        factor = 3600 if unit.startswith("h") else (1 if unit.startswith("s") else 60)
        result["duration_s"] = int(value * factor)
        rest = rest.replace(match.group(0), " ")
    if "reps" not in result:
        match = _NUMBER.search(rest)
        if match:
            result["reps"] = int(match.group(1))
            rest = rest.replace(match.group(0), " ", 1)
    words = re.sub(r"\s+", " ", _FILLER.sub(" ", rest)).strip(" ,.-")
    if not words:
        raise ValidationError("which activity? e.g. '11 push-ups'")
    result["activity_type"] = canonical_type(words)
    return result


def _int(value: object, name: str, low: int, high: int) -> int | None:
    if value in (None, ""):
        return None
    try:
        number = int(float(str(value)))
    except ValueError as error:
        raise ValidationError(f"{name} must be a number") from error
    if not low <= number <= high:
        raise ValidationError(f"{name} must be between {low} and {high}")
    return number


def _float(value: object, name: str, high: float) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(str(value))
    except ValueError as error:
        raise ValidationError(f"{name} must be a number") from error
    if not 0 <= number <= high:
        raise ValidationError(f"{name} must be between 0 and {high:g}")
    return number


def _date(value: object, name: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as error:
        raise ValidationError(f"{name} must be YYYY-MM-DD") from error


def _json(row: object) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, value in dict(row).items():  # type: ignore[call-overload]
        if isinstance(value, (date, datetime)):
            out[key] = value.isoformat()
        elif isinstance(value, Decimal):
            out[key] = float(value)
        elif isinstance(value, UUID):
            out[key] = str(value)
        else:
            out[key] = value
    return out


def to_lb(kg: object) -> float | None:
    return None if kg is None else round(float(kg) / LB, 1)  # type: ignore[arg-type]


def import_dir() -> Path:
    return Path(os.environ.get("ACTIVITY_IMPORT_DIR") or "/imports/samsung")


class ExerciseService:
    def __init__(self, session: Session, actor: AuditActor, zone: ZoneInfo | None = None) -> None:
        self.session = session
        self.actor = actor
        self.zone = zone or ZoneInfo(os.environ.get("OWNER_TIMEZONE") or "America/Chicago")

    def today(self) -> date:
        return datetime.now(self.zone).date()

    # ----------------------------------------------------------------- audit
    def _audit(self, action: str, before: object, after: object) -> None:
        self.session.execute(
            text(
                """
                INSERT INTO audit_events (id, entity_id, actor_type, actor_id, action,
                    before_state, after_state, reason, created_at)
                VALUES (:id, NULL, :actor_type, :actor_id, :action, CAST(:before AS jsonb),
                    CAST(:after AS jsonb), NULL, now())
                """
            ),
            {
                "id": uuid4(),
                "actor_type": self.actor.actor_type,
                "actor_id": self.actor.actor_id,
                "action": action,
                "before": json.dumps(before, default=str) if before is not None else None,
                "after": json.dumps(after, default=str),
            },
        )

    # ----------------------------------------------------------------- workouts
    def _fields(self, values: dict[str, object], partial: bool) -> dict[str, object]:
        out: dict[str, object] = {}
        if "activity_type" in values or not partial:
            out["activity_type"] = canonical_type(str(values.get("activity_type") or ""))
        if "activity_date" in values or not partial:
            raw = values.get("activity_date")
            out["activity_date"] = _date(raw, "date") if raw else self.today()
            if out["activity_date"] > self.today() + timedelta(days=1):  # type: ignore[operator]
                raise ValidationError("date must not be in the future")
        if "reps" in values or not partial:
            out["reps"] = _int(values.get("reps"), "reps", 0, 100000)
        if "sets" in values or not partial:
            out["sets"] = _int(values.get("sets"), "sets", 0, 1000)
        if "duration_s" in values or not partial:
            out["duration_s"] = _int(values.get("duration_s"), "duration", 0, 172800)
        if "distance_m" in values or not partial:
            out["distance_m"] = _float(values.get("distance_m"), "distance", 1_000_000)
        if "calories" in values or not partial:
            out["calories"] = _float(values.get("calories"), "calories", 20_000)
        if "notes" in values or not partial:
            notes = str(values.get("notes") or "").strip()
            if len(notes) > 2000:
                raise ValidationError("notes must not exceed 2000 characters")
            out["notes"] = notes or None
        if "label" in values:
            out["label"] = (str(values.get("label") or "").strip() or None)
        return out

    def log(
        self,
        text_line: str | None = None,
        *,
        source: str = "manual",
        source_id: str | None = None,
        **values: object,
    ) -> dict[str, object]:
        """Log one workout from a quick line and/or explicit fields (explicit fields win)."""
        parsed = parse_quick_log(text_line) if text_line else {}
        merged = {**parsed, **{k: v for k, v in values.items() if v not in (None, "")}}
        if not merged.get("activity_type"):
            raise ValidationError("activity type is required, e.g. '11 push-ups'")
        fields = self._fields(merged, partial=False)
        if not any(fields.get(k) for k in ("reps", "duration_s", "distance_m", "sets")):
            raise ValidationError("add an amount: reps, sets, duration or distance")
        if not _TYPE.fullmatch(source):
            raise ValidationError("source must be lowercase letters, digits, underscores")
        row = self.session.execute(
            text(
                """
                INSERT INTO exercise_activities (id, activity_date, activity_type, label, reps,
                    sets, duration_s, distance_m, calories, notes, source, source_id, details)
                VALUES (:id, :activity_date, :activity_type, :label, :reps, :sets, :duration_s,
                    :distance_m, :calories, :notes, :source, :source_id, CAST(:details AS jsonb))
                ON CONFLICT (source, source_id) WHERE source_id IS NOT NULL DO NOTHING
                RETURNING *
                """
            ),
            {
                "id": uuid4(),
                "label": fields.pop("label", None) or None,
                "source": source,
                "source_id": source_id,
                "details": json.dumps({"text": text_line} if text_line else {}),
                **fields,
            },
        ).mappings().first()
        if row is None:  # same source_id logged before: idempotent
            existing = self.session.execute(
                text("SELECT * FROM exercise_activities WHERE source = :s AND source_id = :i"),
                {"s": source, "i": source_id},
            ).mappings().one()
            return {**self._activity(existing), "created": False}
        result = self._activity(row)
        self._audit("exercise.logged", None, result)
        return {**result, "created": True}

    def _activity(self, row: object) -> dict[str, object]:
        item = _json(row)
        item["label"] = item.get("label") or label_for(str(item["activity_type"]))
        return item

    def _get(self, activity_id: UUID) -> dict[str, object]:
        row = self.session.execute(
            text("SELECT * FROM exercise_activities WHERE id = :id"), {"id": activity_id}
        ).mappings().first()
        if row is None:
            raise NotFoundError("activity not found")
        return self._activity(row)

    def update(self, activity_id: UUID, values: dict[str, object]) -> dict[str, object]:
        before = self._get(activity_id)
        allowed = {"activity_type", "activity_date", "reps", "sets", "duration_s", "distance_m",
                   "calories", "notes"}
        unknown = set(values) - allowed
        if unknown:
            raise ValidationError(f"cannot change {sorted(unknown)}")
        fields = self._fields(values, partial=True)
        if not fields:
            raise ValidationError("nothing to change")
        sets = ", ".join(f"{key} = :{key}" for key in fields)
        row = self.session.execute(
            text(f"UPDATE exercise_activities SET {sets}, updated_at = now() WHERE id = :id RETURNING *"),
            {"id": activity_id, **fields},
        ).mappings().one()
        after = self._activity(row)
        self._audit("exercise.updated", before, after)
        return after

    def delete(self, activity_id: UUID) -> dict[str, object]:
        before = self._get(activity_id)
        self.session.execute(
            text("DELETE FROM exercise_activities WHERE id = :id"), {"id": activity_id}
        )
        self._audit("exercise.deleted", before, {"id": str(activity_id), "deleted": True})
        return {"id": str(activity_id), "deleted": True}

    # ----------------------------------------------------------------- settings
    def steps_goal(self) -> int:
        value = self.session.execute(
            text("SELECT value FROM activity_settings WHERE key = 'steps_goal'")
        ).scalar()
        try:
            return int(value) if value is not None else DEFAULT_STEPS_GOAL
        except (TypeError, ValueError):
            return DEFAULT_STEPS_GOAL

    def set_steps_goal(self, goal: object) -> dict[str, object]:
        number = _int(goal, "steps goal", 500, 100000)
        before = self.steps_goal()
        self.session.execute(
            text(
                """
                INSERT INTO activity_settings (key, value, updated_at)
                VALUES ('steps_goal', CAST(:v AS jsonb), now())
                ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
                """
            ),
            {"v": json.dumps(number)},
        )
        self._audit("activity.steps_goal_set", {"steps_goal": before}, {"steps_goal": number})
        return {"steps_goal": number, "previous": before}

    # ----------------------------------------------------------------- reads
    def list(self, start: date, end: date) -> dict[str, object]:
        if end < start:
            raise ValidationError("end must not be before start")
        if (end - start).days > 731:
            raise ValidationError("range must be at most two years")
        window = {"start": start, "end": end}
        activities = self.session.execute(
            text(
                """
                SELECT id, activity_date, started_at, activity_type, label, reps, sets, duration_s,
                    distance_m, calories, avg_hr, notes, source, created_at
                FROM exercise_activities WHERE activity_date BETWEEN :start AND :end
                ORDER BY activity_date DESC, started_at DESC NULLS LAST, created_at DESC
                """
            ),
            window,
        ).mappings()
        return {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "activities": [self._activity(row) for row in activities],
            "days": self._days(start, end),
        }

    def _days(self, start: date, end: date) -> list[dict[str, object]]:
        """One merged row per day that has metrics.

        Steps and weight: the manual row wins when it has a value (``steps_source`` /
        ``weight_source`` say "manual" or "imported"; ``steps_imported`` /
        ``weight_kg_imported`` keep the imported value it overrides). Otherwise the largest
        steps across sources and the most recently synced weight. Other fields: across sources.
        """
        rows = self.session.execute(
            text(
                """
                SELECT metric_date,
                    COALESCE(max(steps) FILTER (WHERE source = 'manual'), max(steps)) AS steps,
                    max(steps) FILTER (WHERE source <> 'manual') AS steps_imported,
                    CASE WHEN max(steps) FILTER (WHERE source = 'manual') IS NOT NULL THEN 'manual'
                         WHEN max(steps) IS NOT NULL THEN 'imported' END AS steps_source,
                    max(active_minutes) AS active_minutes,
                    max(distance_m) AS distance_m, max(sleep_minutes) AS sleep_minutes,
                    min(lowest_hr) AS lowest_hr,
                    COALESCE(max(weight_kg) FILTER (WHERE source = 'manual'),
                        (array_agg(weight_kg ORDER BY synced_at DESC)
                            FILTER (WHERE weight_kg IS NOT NULL))[1]) AS weight_kg,
                    (array_agg(weight_kg ORDER BY synced_at DESC)
                        FILTER (WHERE weight_kg IS NOT NULL AND source <> 'manual'))[1]
                        AS weight_kg_imported,
                    CASE WHEN max(weight_kg) FILTER (WHERE source = 'manual') IS NOT NULL
                         THEN 'manual' WHEN max(weight_kg) IS NOT NULL THEN 'imported' END
                         AS weight_source
                FROM daily_metrics WHERE metric_date BETWEEN :start AND :end
                GROUP BY metric_date ORDER BY metric_date
                """
            ),
            {"start": start, "end": end},
        ).mappings()
        out = []
        for row in rows:
            item = _json(row)
            item["weight_lb"] = to_lb(item.get("weight_kg"))
            out.append(item)
        return out

    # ----------------------------------------------------------------- manual daily metrics
    def _manual_row(self, day: date) -> dict[str, object] | None:
        row = self.session.execute(
            text("SELECT steps, weight_kg, synced_at FROM daily_metrics"
                 " WHERE metric_date = :d AND source = :s"),
            {"d": day, "s": MANUAL},
        ).mappings().first()
        if row is None:
            return None
        item = _json(row)
        return {"steps": item["steps"], "weight_kg": item["weight_kg"],
                "weight_lb": to_lb(item["weight_kg"]), "updated_at": item["synced_at"]}

    def daily(self, day: date | None = None) -> dict[str, object]:
        """One day's steps and weight: the manual entry, the imported values, and the result."""
        day = day or self.today()
        merged = next(iter(self._days(day, day)), {})
        return {
            "date": day.isoformat(),
            "manual": self._manual_row(day),
            "imported": {"steps": merged.get("steps_imported"),
                         "weight_kg": merged.get("weight_kg_imported"),
                         "weight_lb": to_lb(merged.get("weight_kg_imported"))},
            "effective": {"steps": merged.get("steps"), "steps_source": merged.get("steps_source"),
                          "weight_kg": merged.get("weight_kg"),
                          "weight_lb": merged.get("weight_lb"),
                          "weight_source": merged.get("weight_source")},
        }

    def set_daily(self, day: object = None, **values: object) -> dict[str, object]:
        """Enter (or correct) steps and/or weight for a day by hand; default today (Central).

        Pass ``steps``, ``weight_lb`` or ``weight_kg`` to set a value; pass it as None to clear
        that manual value (the imported one, if any, shows again); omit it to leave it as is.
        Editing the same date again updates the same row. Audited as ``activity.daily_set``.
        """
        unknown = set(values) - set(_DAILY_KEYS)
        if unknown:
            raise ValidationError(f"cannot set {sorted(unknown)}; use steps, weight_lb or weight_kg")
        if not values:
            raise ValidationError("give steps and/or weight (weight_lb or weight_kg)")
        if "weight_lb" in values and "weight_kg" in values:
            raise ValidationError("give weight in lb or in kg, not both")
        target = _date(day, "date") if day not in (None, "") else self.today()
        if target > self.today():
            raise ValidationError("date must not be in the future")
        if target < date(2000, 1, 1):
            raise ValidationError("date must be 2000-01-01 or later")
        changes: dict[str, object] = {}
        if "steps" in values:
            changes["steps"] = _int(values["steps"], "steps", 0, STEPS_MAX)
        if "weight_lb" in values or "weight_kg" in values:
            if "weight_lb" in values:
                lb = _float(values["weight_lb"], "weight (lb)", 10_000)
            else:
                kg = _float(values["weight_kg"], "weight (kg)", 10_000)
                lb = None if kg is None else kg / LB
            if lb is not None and not WEIGHT_LB_MIN <= lb <= WEIGHT_LB_MAX:
                raise ValidationError(
                    f"weight must be between {WEIGHT_LB_MIN} and {WEIGHT_LB_MAX} lb")
            if lb is None:
                changes["weight_kg"] = None
            elif "weight_kg" in values:
                changes["weight_kg"] = round(float(values["weight_kg"]), 2)  # type: ignore[arg-type]
            else:
                changes["weight_kg"] = round(lb * LB, 2)
        before = self._manual_row(target)
        current = {"steps": (before or {}).get("steps"), "weight_kg": (before or {}).get("weight_kg")}
        new = {**current, **changes}
        if new["steps"] is None and new["weight_kg"] is None:
            if before is not None:
                self.session.execute(
                    text("DELETE FROM daily_metrics WHERE metric_date = :d AND source = :s"),
                    {"d": target, "s": MANUAL},
                )
        else:
            self.session.execute(
                text(
                    """
                    INSERT INTO daily_metrics (metric_date, source, steps, weight_kg, details)
                    VALUES (:d, :s, :steps, :weight_kg, CAST(:details AS jsonb))
                    ON CONFLICT (metric_date, source) DO UPDATE SET steps = EXCLUDED.steps,
                        weight_kg = EXCLUDED.weight_kg, synced_at = now()
                    """
                ),
                {"d": target, "s": MANUAL, **new,
                 "details": json.dumps({"entered_by": self.actor.actor_id})},
            )
        after = self._manual_row(target)
        self._audit("activity.daily_set",
                    {"date": target.isoformat(), "manual": before},
                    {"date": target.isoformat(), "manual": after,
                     "changed": sorted(k for k in changes if changes[k] is not None),
                     "cleared": sorted(k for k in changes if changes[k] is None)})
        return {**self.daily(target),
                "changed": sorted(k for k in changes if changes[k] is not None),
                "cleared": sorted(k for k in changes if changes[k] is None)}

    def summary(self, day: date | None = None) -> dict[str, object]:
        """Today, this week (Mon-Sun), streaks, totals by activity, 30-day steps, 90-day weight."""
        today = day or self.today()
        goal = self.steps_goal()
        week_start = today - timedelta(days=today.weekday())
        year_ago = today - timedelta(days=365)
        listing = self.list(year_ago, today)
        activities = listing["activities"]
        days = {str(d["metric_date"]): d for d in listing["days"]}  # type: ignore[union-attr,index]

        def on(d: date) -> list[dict[str, object]]:
            return [a for a in activities if a["activity_date"] == d.isoformat()]  # type: ignore[union-attr]

        def qualifies(d: date) -> bool:
            steps = (days.get(d.isoformat()) or {}).get("steps")
            return bool(on(d)) or (steps is not None and int(steps) >= goal)  # type: ignore[call-overload]

        current, cursor = 0, today
        if not qualifies(cursor):  # today still counts as open: start from yesterday
            cursor -= timedelta(days=1)
        while cursor >= year_ago and qualifies(cursor):
            current += 1
            cursor -= timedelta(days=1)
        best = run = 0
        cursor = year_ago
        while cursor <= today:
            run = run + 1 if qualifies(cursor) else 0
            best = max(best, run)
            cursor += timedelta(days=1)

        def totals(items: list[dict[str, object]]) -> list[dict[str, object]]:
            by: dict[str, dict[str, object]] = {}
            for a in items:
                t = by.setdefault(
                    str(a["activity_type"]),
                    {"activity_type": a["activity_type"], "label": label_for(str(a["activity_type"])),
                     "sessions": 0, "reps": 0, "duration_s": 0, "distance_m": 0.0,
                     "days": set()},
                )
                t["sessions"] = int(t["sessions"]) + 1  # type: ignore[call-overload]
                t["reps"] = int(t["reps"]) + int(a.get("reps") or 0) * max(1, int(a.get("sets") or 1))  # type: ignore[call-overload]
                t["duration_s"] = int(t["duration_s"]) + int(a.get("duration_s") or 0)  # type: ignore[call-overload]
                t["distance_m"] = float(t["distance_m"]) + float(a.get("distance_m") or 0)  # type: ignore[arg-type]
                t["days"].add(a["activity_date"])  # type: ignore[union-attr]
            out = []
            for t in by.values():
                t["days"] = len(t["days"])  # type: ignore[arg-type]
                t["distance_m"] = round(float(t["distance_m"]), 1)  # type: ignore[arg-type]
                out.append(t)
            return sorted(out, key=lambda t: (-int(t["sessions"]), str(t["label"])))  # type: ignore[call-overload]

        week_days = [week_start + timedelta(days=i) for i in range(7)]
        week_items = [a for d in week_days if d <= today for a in on(d)]
        week_steps = [int(days[d.isoformat()]["steps"]) for d in week_days  # type: ignore[call-overload]
                      if d.isoformat() in days and days[d.isoformat()].get("steps") is not None]
        steps_series = []
        for i in range(29, -1, -1):
            d = today - timedelta(days=i)
            m = days.get(d.isoformat()) or {}
            steps_series.append({"date": d.isoformat(), "steps": m.get("steps"),
                                 "steps_source": m.get("steps_source"),
                                 "workouts": len(on(d)), "qualifies": qualifies(d)})
        weight_series = [
            {"date": key, "weight_kg": value["weight_kg"], "weight_lb": value.get("weight_lb"),
             "source": value.get("weight_source")}
            for key, value in sorted(days.items())
            if value.get("weight_kg") is not None and key >= (today - timedelta(days=90)).isoformat()
        ]
        last_import = self.session.execute(
            text(
                "SELECT file_name, imported_at, runs, counts FROM exercise_imports"
                " ORDER BY imported_at DESC LIMIT 1"
            )
        ).mappings().first()
        thirty = today - timedelta(days=29)
        return {
            "date": today.isoformat(),
            "steps_goal": goal,
            "today": {
                "activities": on(today),
                "metrics": days.get(today.isoformat()) or {},
                "qualifies": qualifies(today),
            },
            "week": {
                "start": week_start.isoformat(),
                "end": (week_start + timedelta(days=6)).isoformat(),
                "workouts": len(week_items),
                "active_days": sum(1 for d in week_days if d <= today and qualifies(d)),
                "steps_total": sum(week_steps),
                "steps_avg": round(sum(week_steps) / len(week_steps)) if week_steps else None,
                "by_activity": totals(week_items),
            },
            "streak": {"current": current, "best_365d": best,
                       "rule": f"a day with any workout or at least {goal:,} steps"},
            "totals_30d": totals([a for a in activities if a["activity_date"] >= thirty.isoformat()]),  # type: ignore[operator]
            "totals_365d": totals(activities),  # type: ignore[arg-type]
            "steps_30d": steps_series,
            "weight_90d": weight_series,
            "recent": activities[:20],  # type: ignore[index]
            "last_import": _json(last_import) if last_import else None,
        }

    # ----------------------------------------------------------------- Samsung import
    def import_samsung(
        self, data: bytes, file_name: str, *, force: bool = False
    ) -> dict[str, object]:
        """Apply one export zip. The same file (sha256) is skipped unless force; rows upsert."""
        digest = hashlib.sha256(data).hexdigest()
        seen = self.session.execute(
            text("SELECT file_name, imported_at, runs, counts FROM exercise_imports"
                 " WHERE file_sha256 = :h"),
            {"h": digest},
        ).mappings().first()
        if seen is not None and not force:
            return {"file": file_name, "sha256": digest, "skipped": True,
                    "reason": "this exact file was already imported", "previous": _json(seen)}
        try:
            parsed = parse_zip(data, self.zone)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        before = self._counts()
        for activity in parsed.activities:
            self.session.execute(
                text(
                    """
                    INSERT INTO exercise_activities (id, activity_date, started_at, activity_type,
                        reps, duration_s, distance_m, calories, avg_hr, source, source_id, details)
                    VALUES (:id, :activity_date, :started_at, :activity_type, :reps, :duration_s,
                        :distance_m, :calories, :avg_hr, :source, :source_id,
                        CAST(:details AS jsonb))
                    ON CONFLICT (source, source_id) WHERE source_id IS NOT NULL DO UPDATE SET
                        activity_date = EXCLUDED.activity_date, started_at = EXCLUDED.started_at,
                        activity_type = EXCLUDED.activity_type, reps = EXCLUDED.reps,
                        duration_s = EXCLUDED.duration_s, distance_m = EXCLUDED.distance_m,
                        calories = EXCLUDED.calories, avg_hr = EXCLUDED.avg_hr,
                        details = exercise_activities.details || EXCLUDED.details,
                        updated_at = now()
                    """
                ),
                {**activity, "id": uuid4(), "source": SAMSUNG,
                 "details": json.dumps(activity["details"])},
            )
        columns = ("steps", "active_minutes", "distance_m", "active_kcal", "sleep_minutes",
                   "sleep_start", "sleep_end", "lowest_hr", "weight_kg")
        for day, values in parsed.days.items():
            self.session.execute(
                text(
                    f"""
                    INSERT INTO daily_metrics (metric_date, source, {", ".join(columns)})
                    VALUES (:metric_date, :source, {", ".join(":" + c for c in columns)})
                    ON CONFLICT (metric_date, source) DO UPDATE SET
                        {", ".join(f"{c} = COALESCE(EXCLUDED.{c}, daily_metrics.{c})" for c in columns)},
                        synced_at = now()
                    """
                ),
                {"metric_date": day, "source": SAMSUNG, **{c: values.get(c) for c in columns}},
            )
        after = self._counts()
        counts = {
            "files": parsed.files,
            "workouts_in_file": len(parsed.activities),
            "days_in_file": len(parsed.days),
            "workouts_added": after["activities"] - before["activities"],
            "days_added": after["days"] - before["days"],
            "rejected_rows": parsed.rejected,
            "unknown_exercise_types": parsed.unknown_types,
        }
        if parsed.days:
            counts["first_day"] = min(parsed.days).isoformat()
            counts["last_day"] = max(parsed.days).isoformat()
        self.session.execute(
            text(
                """
                INSERT INTO exercise_imports (id, source, file_name, file_sha256, counts,
                    unrecognised)
                VALUES (:id, :source, :file_name, :h, CAST(:counts AS jsonb),
                    CAST(:unrecognised AS jsonb))
                ON CONFLICT (file_sha256) DO UPDATE SET runs = exercise_imports.runs + 1,
                    imported_at = now(), counts = EXCLUDED.counts,
                    unrecognised = EXCLUDED.unrecognised
                """
            ),
            {"id": uuid4(), "source": SAMSUNG, "file_name": file_name[:200], "h": digest,
             "counts": json.dumps(counts), "unrecognised": json.dumps(parsed.unrecognised)},
        )
        result = {"file": file_name, "sha256": digest, "skipped": False, "forced": bool(seen),
                  **counts, "unrecognised": parsed.unrecognised}
        self._audit("activity.samsung_imported", None,
                    {k: v for k, v in result.items() if k != "unrecognised"})
        return result

    def _counts(self) -> dict[str, int]:
        row = self.session.execute(
            text(
                "SELECT (SELECT count(*) FROM exercise_activities WHERE source = :s) AS activities,"
                " (SELECT count(*) FROM daily_metrics WHERE source = :s) AS days"
            ),
            {"s": SAMSUNG},
        ).mappings().one()
        return {"activities": int(row["activities"]), "days": int(row["days"])}

    def import_file(self, name: str | None, *, force: bool = False) -> dict[str, object]:
        """Import a zip already in the import dir (default: the newest one)."""
        root = import_dir()
        if name:
            if not _FILE.fullmatch(name) or "/" in name or name.startswith("."):
                raise ValidationError("file must be a .zip file name inside the import folder")
            path = root / name
        else:
            zips = sorted(root.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not zips:
                raise ValidationError(f"no .zip files in {root}; upload one from the Activity tab")
            path = zips[0]
        if not path.is_file():
            raise NotFoundError(f"{path.name} is not in the import folder")
        return self.import_samsung(path.read_bytes(), path.name, force=force)

    def imports(self, limit: int = 10) -> list[dict[str, object]]:
        rows = self.session.execute(
            text(
                "SELECT file_name, imported_at, runs, counts, unrecognised FROM exercise_imports"
                " ORDER BY imported_at DESC LIMIT :n"
            ),
            {"n": max(1, min(limit, 50))},
        ).mappings()
        return [_json(row) for row in rows]
