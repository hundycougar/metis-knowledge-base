"""Activity tracker: quick-log parser, Samsung Health export parser, and (against a migrated
database, ACTIVITY_TEST_DATABASE_URL) logging, streaks, goal changes and idempotent imports.

The Samsung fixtures are synthetic, built from Samsung's documented export layout: a metadata
line, then the header (some columns prefixed with the data type), data rows with a trailing
empty column, UTC times plus ``time_offset``, ``day_time`` in epoch ms.
"""

from __future__ import annotations

import io
import os
import zipfile
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from personal_assistant_api.core import AuditActor, ValidationError
from personal_assistant_api.exercise_service import ExerciseService, parse_quick_log
from personal_assistant_api.samsung_import import data_type, parse_zip, read_rows

STAMP = "20261102093000"
EX = "com.samsung.health.exercise."


def _csv(kind: str, header: list[str], rows: list[list[object]]) -> str:
    lines = [f"{kind},6313001,{len(rows)}", ",".join(header) + ","]
    lines += [",".join("" if v is None else str(v) for v in row) + "," for row in rows]
    return "\n".join(lines) + "\n"


def _ms(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp() * 1000)


def samsung_zip(
    days: list[date],
    *,
    extra_exercise: bool = False,
    folder: str = "samsunghealth_james_20261102093000",
    steps_for=lambda i: 6000 + 1500 * i,
) -> bytes:
    """A small export: steps (phone + watch + merged rows), exercise, sleep, weight, HR, junk."""
    exercise_rows = []
    for i, day in enumerate(days):
        # 07:15 Central = 13:15 UTC (CDT -5 until Nov 1, CST -6 after; offset carried per row)
        offset = "UTC-0500" if day < date(2026, 11, 1) else "UTC-0600"
        hours = 5 if offset == "UTC-0500" else 6
        start = datetime(day.year, day.month, day.day, 7, 15) + timedelta(hours=hours)
        exercise_rows.append([
            1002 if i % 2 == 0 else 10004, start.strftime("%Y-%m-%d %H:%M:%S.000"),
            (start + timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S.000"), offset,
            1800000, 5000.0 if i % 2 == 0 else 0, 320.5, 141.0, 0 if i % 2 == 0 else 25,
            f"ex-{day.isoformat()}",
        ])
    if extra_exercise:
        exercise_rows.append([99999, "2026-10-30 12:00:00.000", "2026-10-30 12:20:00.000",
                              "UTC-0500", 1200000, 0, 100, None, 0, "ex-unknown-type"])
        exercise_rows.append(["", "", "", "", "", "", "", "", "", ""])  # blank: skipped
        exercise_rows.append([1001, "not a time", "", "UTC-0500", 1, 0, 0, None, 0, "ex-bad"])
    exercise = _csv(
        "com.samsung.shealth.exercise",
        [EX + "exercise_type", EX + "start_time", EX + "end_time", EX + "time_offset",
         EX + "duration", EX + "distance", EX + "calorie", EX + "mean_heart_rate", EX + "count",
         EX + "datauuid"],
        exercise_rows,
    )
    steps_rows = []
    for i, day in enumerate(days):
        base = steps_for(i)
        steps_rows += [
            [_ms(day), base - 2000, 2400000, 3500.0, 150.0, "phone"],
            [_ms(day), base - 500, 3000000, 4200.0, 180.0, "watch"],
            [_ms(day), base, 3600000, 5000.0, 210.0, "merged"],
        ]
    steps = _csv(
        "com.samsung.shealth.tracker.pedometer_day_summary",
        ["day_time", "step_count", "active_time", "distance", "calorie", "deviceuuid"],
        steps_rows,
    )
    trend = _csv(
        "com.samsung.shealth.step_daily_trend",
        ["day_time", "count", "source_type", "deviceuuid"],
        [[_ms(day), steps_for(i) - 100, -2, "x"] for i, day in enumerate(days)],
    )
    sleep_rows = []
    for day in days:
        start = datetime(day.year, day.month, day.day, 4, 30)  # 22:30/23:30 Central the night before
        sleep_rows.append([(start).strftime("%Y-%m-%d %H:%M:%S.000"),
                           (start + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M:%S.000"),
                           "UTC-0600", f"sl-{day}"])
        sleep_rows.append([(start + timedelta(hours=7, minutes=30)).strftime("%Y-%m-%d %H:%M:%S.000"),
                           (start + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S.000"),
                           "UTC-0600", f"sl2-{day}"])
    sleep = _csv("com.samsung.shealth.sleep",
                 ["com.samsung.health.sleep.start_time", "com.samsung.health.sleep.end_time",
                  "com.samsung.health.sleep.time_offset", "com.samsung.health.sleep.datauuid"],
                 sleep_rows)
    weight = _csv(
        "com.samsung.health.weight",
        ["start_time", "time_offset", "weight", "body_fat", "datauuid"],
        [[f"{days[0]} 13:00:00.000", "UTC-0500", 90.4, 22.1, "w1"],
         [f"{days[0]} 23:00:00.000", "UTC-0500", 90.1, 22.0, "w2"],
         [f"{days[-1]} 13:00:00.000", "UTC-0600", 89.7, 21.8, "w3"]],
    )
    hr = _csv(
        "com.samsung.shealth.tracker.heart_rate",
        ["com.samsung.health.heart_rate.start_time", "com.samsung.health.heart_rate.time_offset",
         "com.samsung.health.heart_rate.heart_rate", "com.samsung.health.heart_rate.datauuid"],
        [[f"{d} 15:00:00.000", "UTC-0600", 72 - i, f"h{i}"] for i, d in enumerate(days)]
        + [[f"{days[0]} 16:00:00.000", "UTC-0600", 58, "hlow"]],
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{folder}/com.samsung.shealth.exercise.{STAMP}.csv", exercise)
        archive.writestr(f"{folder}/com.samsung.shealth.tracker.pedometer_day_summary.{STAMP}.csv", steps)
        archive.writestr(f"{folder}/com.samsung.shealth.step_daily_trend.{STAMP}.csv", trend)
        archive.writestr(f"{folder}/com.samsung.shealth.sleep.{STAMP}.csv", sleep)
        archive.writestr(f"{folder}/com.samsung.health.weight.{STAMP}.csv", weight)
        archive.writestr(f"{folder}/com.samsung.shealth.tracker.heart_rate.{STAMP}.csv", hr)
        archive.writestr(f"{folder}/com.samsung.shealth.food_intake.{STAMP}.csv",
                         _csv("com.samsung.shealth.food_intake", ["a"], [[1]]))
        archive.writestr(f"{folder}/jsons/com.samsung.shealth.exercise/x.json", "{}")
    return out.getvalue()


WEEK = [date(2026, 10, 27) + timedelta(days=i) for i in range(7)]  # Tue Oct 27 - Mon Nov 2


# --------------------------------------------------------------------------- quick log
@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("11 push-ups", {"activity_type": "push_ups", "reps": 11}),
        ("did 25 pushups", {"activity_type": "push_ups", "reps": 25}),
        ("3x12 squats", {"activity_type": "squats", "sets": 3, "reps": 12}),
        ("3 sets of 10 pull-ups", {"activity_type": "pull_ups", "sets": 3, "reps": 10}),
        ("ran 5k in 28 min", {"activity_type": "running", "distance_m": 5000.0, "duration_s": 1680}),
        ("45 min walk", {"activity_type": "walking", "duration_s": 2700}),
        ("60 sec plank", {"activity_type": "plank", "duration_s": 60}),
        ("2 miles hike", {"activity_type": "hiking", "distance_m": 3218.7}),
        ("1 hour yoga", {"activity_type": "yoga", "duration_s": 3600}),
        ("20 kettlebell swings", {"activity_type": "kettlebell_swings", "reps": 20}),
    ],
)
def test_quick_log_parser(line: str, expected: dict[str, object]) -> None:
    assert parse_quick_log(line) == expected


@pytest.mark.parametrize("line", ["", "   ", "11", "x" * 201])
def test_quick_log_parser_rejects(line: str) -> None:
    with pytest.raises(ValidationError):
        parse_quick_log(line)


# --------------------------------------------------------------------------- Samsung parser
def test_header_and_type_normalisation() -> None:
    assert data_type(f"a/b/com.samsung.shealth.exercise.{STAMP}.csv") == "com.samsung.shealth.exercise"
    assert data_type("com.samsung.health.weight.csv") == "com.samsung.health.weight"
    rows = read_rows("meta,1,1\ncom.x.start_time,weight,\n2026-01-01 00:00:00.000,80,,\n")
    assert rows == [{"start_time": "2026-01-01 00:00:00.000", "weight": "80"}]


def test_parse_zip_maps_every_data_type() -> None:
    parsed = parse_zip(samsung_zip(WEEK, extra_exercise=True))
    assert parsed.files == {"exercise": 9, "steps": 21, "steps_trend": 7, "sleep": 14,
                            "weight": 3, "heart_rate": 8}
    assert {u["type"] for u in parsed.unrecognised} == {"com.samsung.shealth.food_intake"}
    assert parsed.unknown_types == {"99999": 1}
    assert parsed.rejected == {"exercise": 1}
    assert len(parsed.activities) == 8
    first = next(a for a in parsed.activities if a["source_id"] == "ex-2026-10-27")
    assert first["activity_type"] == "running" and first["activity_date"] == date(2026, 10, 27)
    assert first["duration_s"] == 1800 and first["distance_m"] == 5000.0 and first["avg_hr"] == 141
    pushups = next(a for a in parsed.activities if a["source_id"] == "ex-2026-10-28")
    assert pushups["activity_type"] == "push_ups" and pushups["reps"] == 25
    day0, day6 = parsed.days[WEEK[0]], parsed.days[WEEK[6]]
    assert day0["steps"] == 6000 and day6["steps"] == 15000  # merged row, never a sum
    assert day0["active_minutes"] == 60
    assert day0["sleep_minutes"] == 450  # 7h + 30 min, ending that morning
    assert day0["weight_kg"] == 90.1  # last weighing of the day
    assert day6["weight_kg"] == 89.7
    assert day0["lowest_hr"] == 58
    assert not any(k.startswith("_") for d in parsed.days.values() for k in d)


def test_parse_zip_rejects_non_exports() -> None:
    with pytest.raises(ValueError, match="not a zip"):
        parse_zip(b"hello")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("notes.txt", "hi")
    with pytest.raises(ValueError, match="no Samsung Health CSV"):
        parse_zip(out.getvalue())


# --------------------------------------------------------------------------- database
DB = os.environ.get("ACTIVITY_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not DB, reason="ACTIVITY_TEST_DATABASE_URL (migrated to 0036) not set")


@pytest.fixture()
def service():
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    engine = create_engine(DB)
    connection = engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    for table in ("exercise_activities", "daily_metrics", "exercise_imports"):
        session.execute(text(f"DELETE FROM {table}"))  # rolled back at the end
    session.execute(text("UPDATE activity_settings SET value = '8000' WHERE key = 'steps_goal'"))
    try:
        yield ExerciseService(session, AuditActor("USER", "pytest"))
    finally:
        session.close()
        outer.rollback()
        connection.close()
        engine.dispose()


def _count(service: ExerciseService, sql: str) -> int:
    from sqlalchemy import text

    return int(service.session.execute(text(sql)).scalar())


@needs_db
def test_double_import_adds_no_duplicate_rows(service: ExerciseService) -> None:
    data = samsung_zip(WEEK, extra_exercise=True)
    first = service.import_samsung(data, "export.zip")
    assert first["skipped"] is False and first["workouts_added"] == 8 and first["days_added"] == 7
    counts = (_count(service, "SELECT count(*) FROM exercise_activities"),
              _count(service, "SELECT count(*) FROM daily_metrics"))
    assert counts == (8, 7)
    again = service.import_samsung(data, "export.zip")
    assert again["skipped"] is True
    forced = service.import_samsung(data, "export.zip", force=True)
    assert forced["skipped"] is False and forced["workouts_added"] == 0 and forced["days_added"] == 0
    assert (_count(service, "SELECT count(*) FROM exercise_activities"),
            _count(service, "SELECT count(*) FROM daily_metrics")) == counts
    assert _count(service, "SELECT runs FROM exercise_imports") == 2
    # A newer export overlapping three days plus four new ones: only new rows appear, and the
    # overlapping days keep values the new file lacks.
    later = [WEEK[-3] + timedelta(days=i) for i in range(7)]
    newer = samsung_zip(later, folder="samsunghealth_james_20261109093000")
    third = service.import_samsung(newer, "export2.zip")
    assert third["days_added"] == 4 and third["workouts_added"] == 4
    assert _count(service, "SELECT count(*) FROM daily_metrics") == 11
    assert _count(service, "SELECT count(DISTINCT source_id) FROM exercise_activities") == \
        _count(service, "SELECT count(*) FROM exercise_activities") == 12
    assert _count(service, "SELECT count(*) FROM audit_events WHERE action = 'activity.samsung_imported' AND actor_id = 'pytest'") == 3


@needs_db
def test_log_update_delete_and_audit(service: ExerciseService) -> None:
    row = service.log("11 push-ups", activity_date="2026-11-02")
    assert row["created"] and row["reps"] == 11 and row["label"] == "Push-ups"
    updated = service.update(row["id"], {"reps": 12, "notes": "slow"})
    assert updated["reps"] == 12 and updated["notes"] == "slow"
    with pytest.raises(ValidationError):
        service.update(row["id"], {"source": "x"})
    with pytest.raises(ValidationError):
        service.log("push-ups")  # no amount
    note = service.log(None, activity_type="push-ups", reps=11, activity_date="2026-11-02",
                       source="note", source_id="n1:2026-11-02:push-ups")
    again = service.log(None, activity_type="push-ups", reps=11, activity_date="2026-11-02",
                        source="note", source_id="n1:2026-11-02:push-ups")
    assert note["created"] and not again["created"] and again["id"] == note["id"]
    service.delete(row["id"])
    actions = [r[0] for r in service.session.execute(__import__("sqlalchemy").text(
        "SELECT action FROM audit_events WHERE actor_id = 'pytest' ORDER BY created_at, action"))]
    assert actions.count("exercise.logged") == 2
    assert "exercise.updated" in actions and "exercise.deleted" in actions


@needs_db
def test_streak_counts_workouts_or_steps_goal(service: ExerciseService) -> None:
    service.import_samsung(samsung_zip(WEEK), "export.zip")
    # steps per day: 6000, 7500, 9000, 10500, 12000, 13500, 15000; workouts every day
    summary = service.summary(date(2026, 11, 2))
    assert summary["streak"]["current"] == 7
    service.session.execute(__import__("sqlalchemy").text("DELETE FROM exercise_activities"))
    summary = service.summary(date(2026, 11, 2))
    assert summary["streak"]["current"] == 5  # Oct 29 (9000) .. Nov 2; Oct 28 7500 < 8000
    service.set_steps_goal(12000)
    assert service.summary(date(2026, 11, 2))["streak"]["current"] == 3
    service.log("10 squats", activity_date="2026-10-30")  # 10500 steps + a workout now counts
    summary = service.summary(date(2026, 11, 2))
    assert summary["streak"]["current"] == 4 and summary["steps_goal"] == 12000
    # today with nothing yet keeps yesterday's streak open
    assert service.summary(date(2026, 11, 3))["streak"]["current"] == 4
    assert service.summary(date(2026, 11, 4))["streak"]["current"] == 0
    with pytest.raises(ValidationError):
        service.set_steps_goal(10)
    week = summary["week"]
    assert week["start"] == "2026-11-02" and week["steps_total"] == 15000
    assert [p["weight_kg"] for p in summary["weight_90d"]] == [90.1, 89.7]
    assert len(summary["steps_30d"]) == 30 and summary["last_import"]["file_name"] == "export.zip"


@needs_db
def test_import_file_reads_newest_zip(service: ExerciseService, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ACTIVITY_IMPORT_DIR", str(tmp_path))
    with pytest.raises(ValidationError):
        service.import_file(None)
    (tmp_path / "a.zip").write_bytes(samsung_zip(WEEK))
    assert service.import_file(None)["days_added"] == 7
    with pytest.raises(ValidationError):
        service.import_file("../etc/passwd.zip")
    assert service.import_file("a.zip")["skipped"] is True


@needs_db
def test_manual_daily_steps_and_weight(service: ExerciseService) -> None:
    from sqlalchemy import text

    nov2, nov1 = date(2026, 11, 2), date(2026, 11, 1)
    manual_rows = "SELECT count(*) FROM daily_metrics WHERE source = 'manual'"
    # weight only (lb), on a day with nothing imported yet
    first = service.set_daily(nov2, weight_lb=174)
    assert first["manual"]["weight_kg"] == 78.93 and first["manual"]["steps"] is None
    assert first["manual"]["weight_lb"] == 174.0 and first["effective"]["weight_source"] == "manual"
    assert first["changed"] == ["weight_kg"] and first["cleared"] == []
    # same date again: steps added to the same row, weight kept (no duplicate)
    second = service.set_daily("2026-11-02", steps=4321)
    assert second["manual"] == {**second["manual"], "steps": 4321, "weight_kg": 78.93}
    assert _count(service, manual_rows) == 1
    # an import covering that day never overwrites the manual row; re-imports stay idempotent
    data = samsung_zip(WEEK)
    service.import_samsung(data, "export.zip")
    service.import_samsung(data, "export.zip", force=True)
    assert _count(service, manual_rows) == 1
    assert _count(service, "SELECT count(*) FROM daily_metrics WHERE source = 'samsung_health'") == 7
    day = service.daily(nov2)
    assert day["manual"]["steps"] == 4321 and day["manual"]["weight_kg"] == 78.93
    assert day["imported"] == {"steps": 15000, "weight_kg": 89.7, "weight_lb": 197.8}
    assert day["effective"] == {"steps": 4321, "steps_source": "manual", "weight_kg": 78.93,
                                "weight_lb": 174.0, "weight_source": "manual"}
    summary = service.summary(nov2)
    assert summary["today"]["metrics"]["steps"] == 4321
    assert summary["weight_90d"][-1] == {"date": "2026-11-02", "weight_kg": 78.93,
                                         "weight_lb": 174.0, "source": "manual"}
    assert summary["steps_30d"][-1]["steps_source"] == "manual"
    assert summary["week"]["steps_total"] == 4321  # manual wins over 15000 imported
    # kg input, and a day where only the import has data
    assert service.daily(nov1)["effective"]["steps_source"] == "imported"
    service.set_daily(nov1, weight_kg=80.5)
    assert service.daily(nov1)["effective"]["steps"] == 13500  # steps still imported
    assert service.daily(nov1)["effective"]["weight_kg"] == 80.5
    # clearing restores the imported value; clearing everything removes the manual row
    cleared = service.set_daily(nov2, steps=None)
    assert cleared["cleared"] == ["steps"] and cleared["effective"]["steps"] == 15000
    assert cleared["effective"]["steps_source"] == "imported"
    assert cleared["effective"]["weight_source"] == "manual"
    service.set_daily(nov2, weight_lb=None)
    assert service.daily(nov2)["manual"] is None
    assert service.daily(nov2)["effective"]["weight_kg"] == 89.7
    assert _count(service, manual_rows) == 1  # nov1 only
    # validation
    for bad in ({"steps": 100001}, {"steps": -1}, {"weight_lb": 49.9}, {"weight_lb": 700.1},
                {"weight_kg": 10}, {"weight_lb": 170, "weight_kg": 77}, {"calories": 5}, {},
                {"steps": "abc"}):
        with pytest.raises(ValidationError):
            service.set_daily(nov2, **bad)
    with pytest.raises(ValidationError):
        service.set_daily(service.today() + timedelta(days=1), steps=10)
    assert service.set_daily(None, steps=0)["date"] == service.today().isoformat()  # default today
    assert service.set_daily(nov2, steps=100000)["manual"]["steps"] == 100000
    audits = service.session.execute(text(
        "SELECT before_state, after_state FROM audit_events WHERE actor_id = 'pytest'"
        " AND action = 'activity.daily_set' ORDER BY created_at")).all()
    assert len(audits) == 7
    assert audits[1][0]["manual"]["weight_kg"] == 78.93 and audits[1][1]["manual"]["steps"] == 4321


# --------------------------------------------------------------------------- MCP + UI routes
def test_exercise_tools_forward_to_the_service() -> None:
    from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, build_server

    calls: list[tuple] = []

    class Fake:
        def exercise_log(self, text_line, values):
            calls.append(("log", text_line, values))
            return {"ok": True}

        def exercise_summary(self, day):
            calls.append(("summary", day))
            return {"ok": True}

        def exercise_import_samsung(self, file, force):
            calls.append(("import", file, force))
            return {"ok": True}

        def exercise_set_daily(self, day, values):
            calls.append(("daily", day, values))
            return {"ok": True}

    import asyncio

    server = build_server(tool_service=Fake())  # type: ignore[arg-type]
    asyncio.run(server.call_tool("assistant.exercise.log", {"text": "11 push-ups", "date": "2026-11-02"}))
    asyncio.run(server.call_tool("assistant.exercise.summary", {}))
    asyncio.run(server.call_tool("assistant.exercise.import_samsung", {"force": True}))
    assert calls[0][0] == "log" and calls[0][1] == "11 push-ups"
    assert calls[0][2]["activity_date"] == date(2026, 11, 2)
    assert calls[1] == ("summary", None) and calls[2] == ("import", None, True)
    assert {"assistant.exercise.list", "assistant.exercise.summary"} <= READ_ONLY_TOOL_NAMES
    assert "assistant.exercise.log" not in READ_ONLY_TOOL_NAMES
    assert "assistant.exercise.import_samsung" not in READ_ONLY_TOOL_NAMES
    asyncio.run(server.call_tool("assistant.exercise.set_daily", {"weight_lb": 174}))
    asyncio.run(server.call_tool("assistant.exercise.set_daily",
                                 {"date": "2026-11-01", "steps": 9000, "clear": ["weight"]}))
    assert calls[3] == ("daily", None, {"weight_lb": 174})
    assert calls[4] == ("daily", date(2026, 11, 1), {"steps": 9000, "weight_lb": None})
    for bad in ({}, {"clear": ["sleep"]}, {"weight_lb": 170, "clear": ["weight"]}):
        with pytest.raises(Exception):
            asyncio.run(server.call_tool("assistant.exercise.set_daily", bad))
    assert len(calls) == 5
    assert "assistant.exercise.set_daily" not in READ_ONLY_TOOL_NAMES
    readonly = build_server(tool_service=Fake(), read_only=True)  # type: ignore[arg-type]
    names = {t.name for t in asyncio.run(readonly.list_tools())}
    assert "assistant.exercise.summary" in names and "assistant.exercise.set_daily" not in names
    assert not {n for n in names if n.startswith("assistant.exercise.")} - {
        "assistant.exercise.list", "assistant.exercise.summary"}
    full = {t.name for t in asyncio.run(server.list_tools())}
    assert "assistant.exercise.set_daily" in full


@needs_db
def test_ui_routes_upload_twice(monkeypatch, tmp_path) -> None:
    activity = pytest.importorskip("personal_assistant_api.metis_activity")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    engine = create_engine(DB)
    connection = engine.connect()
    outer = connection.begin()
    monkeypatch.setattr(activity, "session_factory", lambda: (
        lambda: Session(bind=connection, join_transaction_mode="create_savepoint")))
    monkeypatch.setenv("ACTIVITY_IMPORT_DIR", str(tmp_path))
    try:
        Session(bind=connection, join_transaction_mode="create_savepoint").execute(
            text("DELETE FROM exercise_imports; DELETE FROM daily_metrics;"
                 " DELETE FROM exercise_activities WHERE source = 'samsung_health'"))
        app = FastAPI()
        app.include_router(activity.router, prefix="/api/plugins/personal-assistant")
        client = TestClient(app)
        data = samsung_zip(WEEK, extra_exercise=True)
        url = "/api/plugins/personal-assistant/activity/upload"
        one = client.post(url, files={"file": ("export.zip", data, "application/zip")}).json()
        two = client.post(url, files={"file": ("export.zip", data, "application/zip")}).json()
        assert one["workouts_added"] == 8 and two["skipped"] is True
        assert one["saved_as"] == two["saved_as"] and len(list(tmp_path.glob("*.zip"))) == 1
        assert one["unrecognised"][0]["type"] == "com.samsung.shealth.food_intake"
        bad = client.post(url, files={"file": ("x.zip", b"nope", "application/zip")})
        assert bad.status_code == 422
        logged = client.post("/api/plugins/personal-assistant/activity/log",
                             json={"text": "11 push-ups"}).json()
        assert logged["reps"] == 11
        assert client.put("/api/plugins/personal-assistant/activity/goal",
                          json={"steps_goal": 9000}).json()["steps_goal"] == 9000
        summary = client.get("/api/plugins/personal-assistant/activity/summary").json()
        assert summary["steps_goal"] == 9000
        daily = "/api/plugins/personal-assistant/activity/daily"
        put = client.put(daily, json={"date": "2026-11-02", "weight_lb": 174}).json()
        assert put["manual"]["weight_kg"] == 78.93 and put["effective"]["weight_source"] == "manual"
        put = client.put(daily, json={"date": "2026-11-02", "steps": "5000"}).json()
        assert put["manual"]["steps"] == 5000 and put["manual"]["weight_lb"] == 174.0
        got = client.get(daily, params={"date": "2026-11-02"}).json()
        assert got["effective"]["steps"] == 5000 and got["imported"]["steps"] == 15000
        assert client.put(daily, json={"date": "2026-11-02", "steps": ""}).json()["effective"]["steps"] == 15000
        assert client.put(daily, json={"date": "2026-11-02", "weight_lb": 20}).status_code == 422
        assert client.put(daily, json={"date": "nope", "steps": 1}).status_code == 400
        assert client.delete(f"/api/plugins/personal-assistant/activity/{logged['id']}").json()["deleted"]
        assert client.delete(f"/api/plugins/personal-assistant/activity/{uuid4()}").status_code == 404
    finally:
        outer.rollback()
        connection.close()
        engine.dispose()
