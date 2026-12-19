"""Durable practice analysis reservations and validated feedback."""
from alembic import op
from backend.assessment.ai_run import runs

revision = 'v01_0012'
down_revision = 'v01_0011'


def upgrade():
    runs.create(op.get_bind())


def downgrade():
    raise RuntimeError('Preserve learner history and spent authorizations')
