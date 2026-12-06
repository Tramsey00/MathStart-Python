"""Store separate Practice answer and solution revisions."""
from alembic import op
from backend.assessment.practice_flow_models import PRACTICE_FLOW_TABLES

revision = 'v01_0010'
down_revision = 'v01_0009'
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    for table in PRACTICE_FLOW_TABLES:
        table.create(connection, checkfirst=False)
    if connection.dialect.name != 'postgresql':
        return
    for table in PRACTICE_FLOW_TABLES:
        op.execute(f'CREATE TRIGGER {table.name}_truncate_guard BEFORE TRUNCATE ON public.{table.name} '
                   'FOR EACH STATEMENT EXECUTE FUNCTION public.assessment_guard_truncate()')
    for table in PRACTICE_FLOW_TABLES[1:]:
        op.execute(f'CREATE TRIGGER {table.name}_guard BEFORE UPDATE OR DELETE ON public.{table.name} '
                   'FOR EACH ROW EXECUTE FUNCTION public.assessment_guard_history()')


def downgrade():
    raise RuntimeError('Practice history requires additive forward repair')
