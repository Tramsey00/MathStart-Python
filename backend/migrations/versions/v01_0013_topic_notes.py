"""Account-owned topic notes, independent of assessment and progress."""
from alembic import op
from backend.users.notes_model import notes

revision = 'v01_0013'
down_revision = 'v01_0012'


def upgrade():
    notes.create(op.get_bind())


def downgrade():
    raise RuntimeError('Preserve learner notes')
