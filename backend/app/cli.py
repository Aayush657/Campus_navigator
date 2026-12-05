"""Command-line tasks.

    python -m app.cli seed     create the administrator from ADMIN_EMAIL / ADMIN_PASSWORD (idempotent)
    python -m app.cli check    load the campus graph and print its size (validates the data files)

The campus graph itself is not seeded: it lives in version-controlled JSON (frontend/src/data) and is
loaded into memory at startup. Only users, saved routes, reports and closures are in PostgreSQL.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import make_engine
from app.models import Role, User
from app.routing.graph import load_network


def seed_admin(db: Session, settings: Settings) -> str:
    """Create the admin account if missing, or promote an existing account with that email.

    Safe to run on every deploy: it never deletes anything and never changes an existing password.
    """
    if not settings.admin_email or not settings.admin_password:
        return "ADMIN_EMAIL / ADMIN_PASSWORD not set: no administrator created."
    email = settings.admin_email.lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        db.add(
            User(
                email=email,
                password_hash=hash_password(settings.admin_password.get_secret_value()),
                display_name="Administrator",
                role=Role.ADMIN,
            )
        )
        message = f"Created administrator {email}."
    elif user.role is not Role.ADMIN:
        user.role = Role.ADMIN
        message = f"Promoted {email} to administrator."
    else:
        message = f"Administrator {email} already exists."
    db.commit()
    return message


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    parser.add_argument("command", choices=["seed", "check"])
    args = parser.parse_args(argv)
    settings = get_settings()

    if args.command == "check":
        net = load_network(settings.campus_data_dir)
        print(f"{len(net.adj)} nodes, {net.edge_count} directed edges, {len(net.segments)} segments")
        print(f"{len(net.places)} locations")
        return 0

    engine = make_engine(settings.database_url)
    with Session(engine) as db:
        print(seed_admin(db, settings))
    engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
