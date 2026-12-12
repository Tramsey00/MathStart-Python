"""Operator-only publication of the reviewed edition. Never install Knowledge here."""
from collections import Counter

import sqlalchemy as sa

from backend.content.topic_skill_model import content_page
from backend.knowledge.graph import PILOT_VERSION
from backend.knowledge.models import skill
from backend.math_validation.bank_answers import normalize
from backend.models.baseline import metadata

from .bank import lock_bank, store_candidate
from .models import exercise, version
from .package import BankError, PRIMARY_TOPICS, retirement_targets, summarize, validate_row
from .templates import TEMPLATES


def validate_edition(rows, archive):
    counts = Counter()
    codes = set()
    for row in rows:
        validate_row(row, edition=True)
        template = TEMPLATES[row['schema']]
        if not template.retry_flow or row['version'] != 1 or row['variants'] or row['code'] in codes:
            raise BankError('Unexpected edition version, duplicate or schema')
        codes.add(row['code'])
        try:
            normalize(template.answer_form, row['answer'])
        except ValueError:
            raise BankError('Invalid reference for ' + row['code']) from None
        counts[template.practice_kind] += 1
    summary = summarize(rows)
    sizes = (len(rows), len(summary['topics']), counts['ANSWER_ONLY'], counts['ANSWER_AND_SOLUTION'])
    if sizes not in ((150, 66, 84, 66), (25, 9, 14, 11)):
        raise BankError('Edition coverage differs from reviewed plan')
    summary['practice'] = dict(counts)
    summary['pending_skills'] = sorted(set(summary['primary']) - PRIMARY_TOPICS.keys())
    return summary


def resolve(connection, rows):
    grade, subject, section = (metadata.tables[name] for name in
                               ('content_grade', 'content_subject', 'content_section'))
    page = content_page.c
    catalogue = (content_page.join(grade, page.grade_id == grade.c.id)
                 .join(subject, sa.and_(page.subject_id == subject.c.id, subject.c.grade_id == grade.c.id))
                 .join(section, sa.and_(page.section_id == section.c.id, section.c.subject_id == subject.c.id)))
    pages = connection.execute(sa.select(page.slug, page.id, grade.c.slug, subject.c.slug, section.c.slug)
        .select_from(catalogue).where(page.slug.in_({r['topic'] for r in rows}),
            page.page_type == 'topic', page.is_published.is_(True)).order_by(page.id)
        .with_for_update(read=True)).all()
    locations = {slug: (g, s, part) for slug, _, g, s, part in pages}
    for row in rows:
        if locations.get(row['topic']) != tuple(row['catalogue'][k] for k in ('grade', 'subject', 'section')):
            raise BankError('Published catalogue mismatch for ' + row['code'])
    return {slug: pk for slug, pk, *_ in pages}


def publish_edition(engine, rows, archive):
    if validate_edition(rows, archive)['pending_skills']:
        raise BankError('Full edition awaits a reviewed Knowledge and Progress contract')
    incoming = {row['code']: row['version'] for row in rows}
    targets = retirement_targets(rows, archive)
    with engine.connect().execution_options(isolation_level='READ COMMITTED') as connection, connection.begin():
        lock_bank(connection)
        topics = resolve(connection, rows)
        codes = {row['primary'] for row in rows}
        skills = dict(connection.execute(sa.select(skill.c.code, skill.c.id).where(
            skill.c.code.in_(codes), skill.c.active.is_(True), skill.c.graph_version == PILOT_VERSION
        ).order_by(skill.c.id).with_for_update(read=True)).all())
        if skills.keys() != codes:
            raise BankError('Missing active Knowledge skill')
        e, v = exercise.c, version.c
        current = dict(connection.execute(sa.select(e.code, v.version).join(version, v.exercise_id == e.id)
            .where(e.topic_id.in_(list(topics.values())), v.status == 'PUBLISHED')).all())
        if current == incoming:
            return sum(store_candidate(connection, row, topics, skills, 'publish') for row in rows)
        if current != targets:
            raise BankError('Published scope changed. Review the archive plan again')
        for row in rows:
            store_candidate(connection, row, topics, skills, 'import')
        changed = connection.execute(version.update().where(
            v.exercise_id.in_(sa.select(e.id).where(e.code.in_(targets))), v.status == 'PUBLISHED'
        ).values(status='ARCHIVED')).rowcount
        if changed != len(targets):
            raise BankError('Replacement count changed')
        return sum(store_candidate(connection, row, topics, skills, 'publish') for row in rows)
