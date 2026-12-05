"""Database-level guarantees: constraints and cascades enforced by PostgreSQL itself,
so they hold even if application code has a bug."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cli import seed_admin
from app.models import (
    EdgeClosure,
    ObstacleReport,
    ReportCategory,
    ReportStatusHistory,
    Role,
    SavedRoute,
    User,
)
from tests.conftest import make_settings


def _expect_integrity_error(db: Session, obj: object) -> None:
    db.add(obj)
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def saved(user: User, **kw: object) -> SavedRoute:
    values: dict[str, object] = {
        "user_id": user.id, "name": "Trip", "source_id": "a", "destination_id": "b",
        "transport_mode": "walk", "algorithm": "dijkstra", "distance_m": 10.0, **kw,
    }  # fmt: skip
    return SavedRoute(**values)


def test_migrations_created_every_table(db: Session) -> None:
    tables = set(inspect(db.get_bind()).get_table_names())
    assert {
        "users",
        "saved_routes",
        "computed_routes",
        "obstacle_reports",
        "report_status_history",
        "edge_closures",
        "alembic_version",
    } <= tables


def test_email_is_unique(db: Session, make_user: Callable[..., User]) -> None:
    make_user("same@example.com")
    _expect_integrity_error(db, User(email="same@example.com", password_hash="x", display_name="Two"))


def test_email_must_be_lowercase(db: Session) -> None:
    _expect_integrity_error(db, User(email="Upper@Example.com", password_hash="x", display_name="U"))


def test_role_check_constraint(db: Session, make_user: Callable[..., User]) -> None:
    user = make_user()
    with pytest.raises(IntegrityError):
        db.execute(text("UPDATE users SET role = 'superuser' WHERE id = :id"), {"id": user.id})
    db.rollback()


def test_saved_route_constraints(db: Session, make_user: Callable[..., User]) -> None:
    user = make_user()
    db.add(saved(user))
    db.commit()
    _expect_integrity_error(db, saved(user))  # same name for the same user
    _expect_integrity_error(db, saved(user, name="Bad mode", transport_mode="teleport"))
    _expect_integrity_error(db, saved(user, name="Loop", destination_id="a"))
    _expect_integrity_error(db, saved(user, name="Orphan", user_id=999999))  # foreign key


def test_same_route_name_allowed_for_different_users(db: Session, make_user: Callable[..., User]) -> None:
    a, b = make_user("a@example.com"), make_user("b@example.com")
    db.add_all([saved(a), saved(b)])
    db.commit()


def test_deleting_user_cascades_saved_routes_and_keeps_reports(
    db: Session, make_user: Callable[..., User]
) -> None:
    user = make_user()
    db.add(saved(user))
    report = ObstacleReport(
        reporter_id=user.id,
        category=ReportCategory.BLOCKED_PATH,
        description="Blocked here",
        segment_id="1:1",
    )
    db.add(report)
    db.commit()
    db.delete(user)
    db.commit()
    db.expire_all()
    assert db.query(SavedRoute).count() == 0
    kept = db.get(ObstacleReport, report.id)
    assert kept is not None and kept.reporter_id is None  # community data outlives the account


def test_report_needs_a_target(db: Session) -> None:
    _expect_integrity_error(db, ObstacleReport(category=ReportCategory.BLOCKED_PATH, description="Somewhere"))


def test_report_status_check(db: Session) -> None:
    db.add(ObstacleReport(category=ReportCategory.BLOCKED_PATH, description="Blocked here", segment_id="1:1"))
    db.commit()
    with pytest.raises(IntegrityError):
        db.execute(text("UPDATE obstacle_reports SET status = 'maybe'"))
    db.rollback()


def test_history_is_deleted_with_report(db: Session) -> None:
    report = ObstacleReport(
        category=ReportCategory.BLOCKED_PATH, description="Blocked here", segment_id="1:1"
    )
    report.history.append(ReportStatusHistory(to_status="pending"))
    db.add(report)
    db.commit()
    db.delete(report)
    db.commit()
    assert db.query(ReportStatusHistory).count() == 0


def test_closure_window_and_single_closure_per_report(db: Session) -> None:
    now = datetime.now(UTC)
    _expect_integrity_error(
        db,
        EdgeClosure(
            segment_id="1:1",
            reason="Backwards",
            starts_at=now,
            ends_at=now - timedelta(hours=1),
            approved_at=now,
        ),
    )
    report = ObstacleReport(
        category=ReportCategory.BLOCKED_PATH, description="Blocked here", segment_id="1:1"
    )
    db.add(report)
    db.commit()
    db.add(EdgeClosure(segment_id="1:1", reason="First", starts_at=now, approved_at=now, report_id=report.id))
    db.commit()
    _expect_integrity_error(
        db,
        EdgeClosure(segment_id="1:1", reason="Second", starts_at=now, approved_at=now, report_id=report.id),
    )


def test_closure_is_active(db: Session) -> None:
    now = datetime.now(UTC)
    c = EdgeClosure(
        segment_id="1:1",
        reason="r",
        starts_at=now - timedelta(hours=1),
        ends_at=now + timedelta(hours=1),
        approved_at=now,
    )
    assert c.is_active(now)
    assert not c.is_active(now + timedelta(hours=2))
    c.lifted_at = now
    assert not c.is_active(now)


def test_seed_is_idempotent_and_keeps_user_data(db: Session, make_user: Callable[..., User]) -> None:
    settings = make_settings(admin_email="Boss@Example.com", admin_password="boss-pass-1")
    student = make_user("student@example.com")
    db.add(saved(student))
    db.commit()

    assert seed_admin(db, settings) == "Created administrator boss@example.com."
    first_hash = db.query(User).filter_by(email="boss@example.com").one().password_hash
    assert seed_admin(db, settings) == "Administrator boss@example.com already exists."
    admins = db.query(User).filter_by(role=Role.ADMIN).all()
    assert [a.email for a in admins] == ["boss@example.com"]
    assert admins[0].password_hash == first_hash  # never resets an existing password
    assert db.query(SavedRoute).count() == 1


def test_seed_promotes_existing_account(db: Session, make_user: Callable[..., User]) -> None:
    make_user("promote@example.com")
    settings = make_settings(admin_email="promote@example.com", admin_password="whatever-1")
    assert seed_admin(db, settings) == "Promoted promote@example.com to administrator."


def test_seed_without_credentials_does_nothing(db: Session) -> None:
    assert "not set" in seed_admin(db, make_settings())
