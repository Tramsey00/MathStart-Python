"""Guided Assessment provenance and adaptive sessions."""
from alembic import op
from backend.adaptive_practice.models import TABLES

revision = 'v01_0011'
down_revision = 'v01_0010'
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    for table in TABLES:
        table.create(connection, checkfirst=False)
        if connection.dialect.name == 'postgresql':
            op.execute(f'CREATE TRIGGER {table.name}_truncate_guard BEFORE TRUNCATE ON public.{table.name} '
                       'FOR EACH STATEMENT EXECUTE FUNCTION public.assessment_guard_truncate()')
    if connection.dialect.name == 'postgresql':
        for name, fields in [('adaptive_session', 'id,user_id,kind,policy,target,origin,grade,itinerary,created_at'),
                             ('adaptive_item', 'id,session_id,user_id,version_id,position,skill,selection,created_at'),
                             ('assessment_guided_work', 'id,user_id,version_id,diagnostic'),
                             ('assessment_guided_attempt', ''), ('adaptive_receipt', '')]:
            update = 'UPDATE OF ' + fields if fields else 'UPDATE'
            op.execute(f'CREATE TRIGGER {name}_guard BEFORE {update} OR DELETE ON public.{name} '
                       'FOR EACH ROW EXECUTE FUNCTION public.assessment_guard_history()')


def downgrade():
    raise RuntimeError('Guided history requires additive forward repair')
