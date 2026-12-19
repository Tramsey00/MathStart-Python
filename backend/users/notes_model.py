"""Private bookmarks reference published slugs across content revisions."""
import sqlalchemy as sa

from backend.models.baseline import User


notes = sa.Table(
    'users_topic_note', sa.MetaData(),
    sa.Column('user_id', sa.Integer, sa.ForeignKey(User.id, ondelete='CASCADE'), primary_key=True),
    sa.Column('slug', sa.String(255), primary_key=True),
    sa.Column('comment', sa.String(1000), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
)
