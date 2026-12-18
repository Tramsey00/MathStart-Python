"""One durable authorization per learner and exercise version."""
import sqlalchemy as sa
from .attempt_models import attempt
from .models import JSON_VALUE, metadata

runs = sa.Table(
    'assessment_ai_run', metadata,
    sa.Column('user_id', sa.Integer, primary_key=True),
    sa.Column('version_id', sa.Uuid, primary_key=True),
    sa.Column('attempt_id', sa.Uuid, sa.ForeignKey(attempt.c.id), unique=True, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, index=True),
    sa.Column('status', sa.String(32), nullable=False),
    sa.Column('model', sa.String(128), nullable=False),
    sa.Column('reported_model', sa.String(128)),
    sa.Column('versions', JSON_VALUE, nullable=False),
    sa.Column('reserved_units', sa.BigInteger, nullable=False),
    sa.Column('cost_units', sa.BigInteger),
    sa.Column('duration_ms', sa.Integer),
    *(sa.Column(name + '_tokens', sa.Integer) for name in ('input', 'output', 'cached', 'reasoning')),
    sa.Column('review', JSON_VALUE),
)
