"""Durable owner-scoped sessions."""
import sqlalchemy as sa
from backend.models.baseline import metadata

runs = sa.Table('adaptive_run', metadata,
    sa.Column('id', sa.Uuid, primary_key=True),
    sa.Column('owner', sa.Integer, sa.ForeignKey('auth_user.id'), nullable=False),
    sa.Column('active', sa.Boolean, nullable=False),
    sa.Column('started', sa.DateTime(timezone=True), nullable=False),
    sa.Column('snapshot', sa.JSON, nullable=False))
sa.Index('adaptive_one_active', runs.c.owner, unique=True,
         postgresql_where=runs.c.active, sqlite_where=runs.c.active)
