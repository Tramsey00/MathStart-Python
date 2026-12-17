"""General diagnostics and optional foundation practice."""
from alembic import op
from backend.adaptive_practice.storage import runs

revision = 'v01_0011'
down_revision = 'v01_0010'


def upgrade():
    runs.create(op.get_bind())


def downgrade():
    raise RuntimeError('Preserve learner history')
