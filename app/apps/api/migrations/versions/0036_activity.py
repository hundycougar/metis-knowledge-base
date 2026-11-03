"""Activity tracker: workouts, daily metrics (steps, sleep, heart rate, weight), imports, settings.

Revision ID: 0036_activity
Revises: 0035_tag_grooming
Create Date: 2026-11-02

Additive only: four new tables and one settings row; no existing rows are changed.

- ``exercise_activities``: one row per workout or quick log ("11 push-ups", a Samsung Health
  exercise session). ``source`` + ``source_id`` is the idempotency key (Samsung ``datauuid``, or
  ``<note id>:<date>:<type>`` for rows moved from the Exercise Log note); manual logs have no
  ``source_id``.
- ``daily_metrics``: one row per local day per source (steps, active minutes, distance, sleep,
  lowest heart rate, weight). Re-importing a newer export overwrites values for the same day and
  never blanks a value the new file lacks.
- ``exercise_imports``: one row per imported file (sha256), with the counts and anything the
  importer did not recognise, so the same zip is never applied twice by accident.
- ``activity_settings``: key/value settings; ``steps_goal`` (default 8000) drives the streak.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0036_activity"
down_revision: str | None = "0035_tag_grooming"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE exercise_activities (
            id UUID PRIMARY KEY,
            activity_date DATE NOT NULL,
            started_at TIMESTAMPTZ,
            activity_type TEXT NOT NULL CHECK (activity_type ~ '^[a-z0-9_]{1,40}$'),
            label TEXT,
            reps INTEGER CHECK (reps IS NULL OR reps BETWEEN 0 AND 100000),
            sets INTEGER CHECK (sets IS NULL OR sets BETWEEN 0 AND 1000),
            duration_s INTEGER CHECK (duration_s IS NULL OR duration_s BETWEEN 0 AND 172800),
            distance_m NUMERIC(10, 1) CHECK (distance_m IS NULL OR distance_m >= 0),
            calories NUMERIC(8, 1) CHECK (calories IS NULL OR calories >= 0),
            avg_hr INTEGER CHECK (avg_hr IS NULL OR avg_hr BETWEEN 20 AND 260),
            notes TEXT,
            source TEXT NOT NULL CHECK (source ~ '^[a-z0-9_]{1,40}$'),
            source_id TEXT,
            details JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX ux_exercise_activities_source ON exercise_activities (source, source_id)"
        " WHERE source_id IS NOT NULL"
    )
    op.execute("CREATE INDEX ix_exercise_activities_date ON exercise_activities (activity_date)")
    op.execute(
        """
        CREATE TABLE daily_metrics (
            metric_date DATE NOT NULL,
            source TEXT NOT NULL CHECK (source ~ '^[a-z0-9_]{1,40}$'),
            steps INTEGER CHECK (steps IS NULL OR steps BETWEEN 0 AND 300000),
            active_minutes INTEGER CHECK (active_minutes IS NULL OR active_minutes BETWEEN 0 AND 1440),
            distance_m NUMERIC(10, 1) CHECK (distance_m IS NULL OR distance_m >= 0),
            active_kcal NUMERIC(8, 1) CHECK (active_kcal IS NULL OR active_kcal >= 0),
            sleep_minutes INTEGER CHECK (sleep_minutes IS NULL OR sleep_minutes BETWEEN 0 AND 1440),
            sleep_start TIMESTAMPTZ,
            sleep_end TIMESTAMPTZ,
            lowest_hr INTEGER CHECK (lowest_hr IS NULL OR lowest_hr BETWEEN 20 AND 260),
            weight_kg NUMERIC(5, 2) CHECK (weight_kg IS NULL OR weight_kg BETWEEN 20 AND 400),
            details JSONB NOT NULL DEFAULT '{}'::jsonb,
            synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (metric_date, source)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE exercise_imports (
            id UUID PRIMARY KEY,
            source TEXT NOT NULL,
            file_name TEXT NOT NULL,
            file_sha256 TEXT NOT NULL UNIQUE CHECK (file_sha256 ~ '^[0-9a-f]{64}$'),
            imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            runs INTEGER NOT NULL DEFAULT 1,
            counts JSONB NOT NULL DEFAULT '{}'::jsonb,
            unrecognised JSONB NOT NULL DEFAULT '[]'::jsonb
        )
        """
    )
    op.execute(
        """
        CREATE TABLE activity_settings (
            key TEXT PRIMARY KEY CHECK (key ~ '^[a-z0-9_]{1,40}$'),
            value JSONB NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("INSERT INTO activity_settings (key, value) VALUES ('steps_goal', '8000'::jsonb)")


def downgrade() -> None:
    op.execute("DROP TABLE activity_settings")
    op.execute("DROP TABLE exercise_imports")
    op.execute("DROP TABLE daily_metrics")
    op.execute("DROP TABLE exercise_activities")
