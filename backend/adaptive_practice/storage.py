"""Durable owner-scoped sessions."""
import sqlalchemy as sa
from backend.models.baseline import User, metadata

runs = sa.Table('adaptive_run', metadata,
    sa.Column('id', sa.Uuid, primary_key=True),
    sa.Column('owner', sa.Integer, sa.ForeignKey('auth_user.id'), nullable=False),
    sa.Column('active', sa.Boolean, nullable=False),
    sa.Column('started', sa.DateTime(timezone=True), nullable=False),
    sa.Column('snapshot', sa.JSON, nullable=False))
sa.Index('adaptive_one_active', runs.c.owner, unique=True,
         postgresql_where=runs.c.active, sqlite_where=runs.c.active)


def lock_owner(db, owner):
    # FOR NO KEY UPDATE serializes transitions without blocking FK key checks.
    db.execute(sa.select(User.id).where(User.id == owner).with_for_update(key_share=True)).one()


def active_diagnostic_task(db, owner, version_id):
    run = db.scalar(sa.select(runs.c.snapshot).where(runs.c.owner == owner, runs.c.active))
    return bool(run and not run['target'] and run['items'] and run['items'][-1]['vid'] == str(version_id))


def current_step(db, owner, version_id, token):
    # Held until the Assessment submission commits or rolls back.
    lock_owner(db, owner)
    run = db.scalar(sa.select(runs.c.snapshot).where(runs.c.owner == owner, runs.c.active))
    return (run is not None and not run['target'] and run['token'] == token
            and run['items'][-1]['vid'] == str(version_id))
