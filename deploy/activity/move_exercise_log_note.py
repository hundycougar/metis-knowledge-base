"""One-off: move the rows of James's "Exercise Log" note (knowledge document
1a12cc6d-4b36-4bfb-b4e5-f77682bd2fd6) into exercise_activities.

Idempotent: each row is keyed source='note', source_id='<note id>:<date>:<type>', so running it
again changes nothing. Audited as HERMES/activity-migration. Run inside the activity API image:
  python /move.py            (dry run: prints what it would insert)
  python /move.py --apply
"""

import json
import sys

from personal_assistant_api.core import AuditActor
from personal_assistant_api.database import session_factory
from personal_assistant_api.exercise_service import ExerciseService

NOTE = "1a12cc6d-4b36-4bfb-b4e5-f77682bd2fd6"
ROWS = [
    {"activity_date": "2026-11-02", "activity_type": "push_ups", "reps": 11, "notes": "first entry"},
]


def main() -> int:
    apply = "--apply" in sys.argv
    session = session_factory()()
    try:
        service = ExerciseService(session, AuditActor("HERMES", "activity-migration"))
        out = []
        for row in ROWS:
            key = f"{NOTE}:{row['activity_date']}:{row['activity_type'].replace('_', '-')}"
            result = service.log(None, source="note", source_id=key, **row)
            out.append({"id": result["id"], "created": result["created"], "source_id": key,
                        "activity_type": result["activity_type"], "reps": result["reps"],
                        "activity_date": result["activity_date"]})
        if apply:
            session.commit()
        else:
            session.rollback()
        print(json.dumps({"applied": apply, "rows": out}, indent=1))
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
