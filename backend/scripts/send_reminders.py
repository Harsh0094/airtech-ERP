"""Dispatch today's due in-app reminders; schedule this command once per day."""
from pathlib import Path
import sys

backend_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_root))

from app.db.session import SessionLocal
from app.modules.reminders.service import run_due_reminders


if SessionLocal is None:
    raise SystemExit("DATABASE_URL is missing. Set it in backend/.env.")
with SessionLocal() as db:
    print(run_due_reminders(db))
