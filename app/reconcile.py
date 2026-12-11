"""Queue a verify-only recovery job for an ambiguous transfer or failed provider event."""
import argparse
from uuid import UUID

from app.config import Settings
from app.db import Database
from app.finance import FinanceError
from app.runtime import request_event_reconciliation, request_transfer_reconciliation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", help="Stored provider transfer reference or inbox UUID")
    parser.add_argument("--event", action="store_true", help="Interpret reference as a failed provider inbox UUID")
    args = parser.parse_args()
    settings = Settings()
    if not settings.database_url:
        parser.exit(2, "Database configuration is missing.\n")
    db = Database(settings.database_url)
    try:
        if args.event:
            try:
                event_id = UUID(args.reference)
            except ValueError:
                parser.exit(2, "Invalid provider inbox UUID.\n")
            request_event_reconciliation(db, event_id)
        else:
            request_transfer_reconciliation(db, args.reference)
    except FinanceError as error:
        parser.exit(2, f"{error.code}\n")
    finally:
        db.engine.dispose()
    print("Verify-only job queued or already outstanding.")


if __name__ == "__main__":
    main()
