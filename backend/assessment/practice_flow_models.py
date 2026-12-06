"""Mutable practice draft and immutable checks, scoped by owner and version."""
import sqlalchemy as sa

from backend.models.baseline import metadata
from .attempt_models import attempt, exposure
from .models import JSON_VALUE

work = sa.Table(
    'assessment_practice_work', metadata,
    sa.Column('user_id', exposure.c.user_id.type, primary_key=True),
    sa.Column('version_id', sa.Uuid, primary_key=True),
    sa.Column('answer_revision', sa.Integer, nullable=False),
    sa.Column('solution_revision', sa.Integer, nullable=False),
    sa.Column('answer', sa.Text, nullable=False),
    sa.Column('solution', JSON_VALUE, nullable=False),
    sa.ForeignKeyConstraint(['user_id', 'version_id'], [exposure.c.user_id, exposure.c.version_id],
                            name='practice_work_exposure_fk', ondelete='RESTRICT'),
)
answer_check = sa.Table(
    'assessment_practice_answer', metadata,
    sa.Column('user_id', exposure.c.user_id.type, primary_key=True),
    sa.Column('version_id', sa.Uuid, primary_key=True),
    sa.Column('answer_revision', sa.Integer, primary_key=True),
    sa.Column('attempt_id', sa.Uuid, nullable=False),
    sa.ForeignKeyConstraint(['user_id', 'version_id'], [work.c.user_id, work.c.version_id],
                            name='practice_answer_work_fk', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['attempt_id', 'user_id', 'version_id'],
                            [attempt.c.id, attempt.c.user_id, attempt.c.version_id],
                            name='practice_answer_attempt_fk', ondelete='RESTRICT'),
)
solution_check = sa.Table(
    'assessment_practice_solution', metadata,
    sa.Column('user_id', exposure.c.user_id.type, primary_key=True),
    sa.Column('version_id', sa.Uuid, primary_key=True),
    sa.Column('answer_revision', sa.Integer, primary_key=True),
    sa.Column('solution_revision', sa.Integer, primary_key=True),
    sa.Column('document', JSON_VALUE, nullable=False),
    sa.Column('result', JSON_VALUE, nullable=False),
    sa.ForeignKeyConstraint(['user_id', 'version_id', 'answer_revision'],
                            [answer_check.c.user_id, answer_check.c.version_id, answer_check.c.answer_revision],
                            name='practice_solution_answer_fk', ondelete='RESTRICT'),
)
PRACTICE_FLOW_TABLES = (work, answer_check, solution_check)
