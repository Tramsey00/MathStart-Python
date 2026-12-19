"""Resolve private notes against the current published catalogue."""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from backend.infrastructure.http import transport as wire
from backend.models.baseline import utc_now
from .notes_model import notes


def project(row, topic, grades, subjects):
    grade = grades.get(topic['grade_id'])
    subject = subjects.get(topic['subject_id'])
    if grade not in ('5', '6', '7', '8', '9', '10') or not subject:
        raise wire.unavailable()
    return dict(slug=row.slug, title=topic['title'], url=topic['url'], grade=int(grade),
                subject=subject, comment=row.comment, created_at=wire.timestamp(row.created_at))


def operate(session, user_id, catalogue, slug, method, comment):
    topics = {topic['slug']: topic for topic in catalogue['topics']}
    grades = {grade['id']: grade['slug'].split('-')[0] for grade in catalogue['grades']}
    subjects = {subject['id']: subject['title'] for subject in catalogue['subjects']}
    owned = notes.c.user_id == user_id
    if slug is None:
        query = sa.select(notes).where(owned).order_by(notes.c.created_at.desc(), notes.c.slug)
        # Keep unpublished bookmarks private until their lesson is published again.
        return [project(row, topics[row.slug], grades, subjects)
                for row in session.execute(query) if row.slug in topics]

    if slug not in topics:
        raise wire.missing()
    key = sa.and_(owned, notes.c.slug == slug)
    if method == 'DELETE':
        # Atomically compare with the exact text the learner agreed to remove.
        deleted = session.execute(notes.delete().where(key, notes.c.comment == comment))
        if not deleted.rowcount:
            raise wire.APIError(409, 'REVISION_CONFLICT', 'Note changed.')
        return None
    if method == 'PATCH':
        row = session.execute(notes.update().where(key).values(comment=comment).returning(*notes.c)).first()
        if row is None:
            raise wire.missing()
    else:
        if method == 'PUT':
            statement = insert(notes).values(user_id=user_id, slug=slug, created_at=utc_now(), comment='')
            session.execute(statement.on_conflict_do_nothing())
        row = session.execute(sa.select(notes).where(key)).first()
        if row is None:
            if method == 'PUT':
                raise wire.APIError(409, 'REVISION_CONFLICT', 'Note changed.')
            return None
    return project(row, topics[slug], grades, subjects)
