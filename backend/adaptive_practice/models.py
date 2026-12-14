import sqlalchemy as sa

from backend.assessment.session_work import binding, work_item
from backend.assessment.models import JSON_VALUE
from backend.models.baseline import metadata, User

owner = User.__table__.c.id.type
session = sa.Table('adaptive_session', metadata,
    sa.Column('id', sa.Uuid, primary_key=True),
    sa.Column('user_id', owner, sa.ForeignKey('auth_user.id'), nullable=False),
    sa.Column('kind', sa.String(12), nullable=False),
    sa.Column('policy', sa.Text, nullable=False),
    sa.Column('target', sa.Text),
    sa.Column('origin', JSON_VALUE),
    sa.Column('grade', sa.Integer),
    sa.Column('itinerary', JSON_VALUE, nullable=False),
    sa.Column('streak', JSON_VALUE, nullable=False),
    sa.Column('reason', sa.String(24)),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    sa.Column('finished_at', sa.DateTime(timezone=True)),
    sa.UniqueConstraint('id', 'user_id'),
    sa.CheckConstraint("kind IN ('practice','diagnostics')"),
    sa.CheckConstraint("(kind = 'practice') = (target IS NOT NULL AND origin IS NOT NULL)"),
    sa.CheckConstraint("(reason IS NULL) = (finished_at IS NULL)"),
    sa.CheckConstraint("reason IN ('SUCCESS','LIMIT_REACHED','NO_CANDIDATE','ABANDONED')"),
    sa.Index('adaptive_active', 'user_id', 'kind', unique=True, postgresql_where=sa.text('reason IS NULL'),
             sqlite_where=sa.text('reason IS NULL')))

item = sa.Table('adaptive_item', metadata,
    sa.Column('id', sa.Uuid, primary_key=True),
    sa.Column('session_id', sa.Uuid, nullable=False),
    sa.Column('user_id', owner, nullable=False),
    sa.Column('version_id', sa.Uuid, nullable=False),
    sa.Column('position', sa.SmallInteger, nullable=False),
    sa.Column('skill', sa.Text, nullable=False),
    sa.Column('selection', JSON_VALUE, nullable=False),
    sa.Column('outcome', sa.Text),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    sa.ForeignKeyConstraint(['session_id','user_id'], [session.c.id, session.c.user_id]),
    sa.ForeignKeyConstraint(['id','user_id','version_id'], [work_item.c.id,work_item.c.user_id,work_item.c.version_id]),
    sa.CheckConstraint('position BETWEEN 1 AND 10'),
    sa.UniqueConstraint('session_id','position'),
    sa.Index('adaptive_pending', 'session_id', unique=True, postgresql_where=sa.text('outcome IS NULL'),
             sqlite_where=sa.text('outcome IS NULL')))

receipt = sa.Table('adaptive_receipt', metadata,
    sa.Column('user_id', owner, sa.ForeignKey('auth_user.id'), primary_key=True),
    sa.Column('operation', sa.Text, primary_key=True),
    sa.Column('key_digest', sa.String(64), primary_key=True),
    sa.Column('digest', sa.String(64), nullable=False),
    sa.Column('response', JSON_VALUE, nullable=False))

TABLES = work_item, binding, session, item, receipt
