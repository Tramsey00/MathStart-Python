"""Run as ms_schema after reviewed migrations, on a dedicated PostgreSQL cluster."""
import psycopg
from psycopg import sql

from backend.infrastructure.database import DatabaseConfig
from backend.migrations.runtime_privileges import grant_runtime_tables
from backend.migrations.schema import HEAD


def grant(connection):
    if connection.execute("SELECT current_user, current_database(), version_num FROM public.alembic_version").fetchall() != [
        ('ms_schema', 'mathstart', HEAD)
    ]:
        raise RuntimeError('Unexpected role, database or revision')
    for role in ('ms_publisher', 'ms_importer'):
        safe = connection.execute("""
            SELECT rolcanlogin AND NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
              AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
              AND NOT EXISTS (SELECT FROM pg_class WHERE relowner=r.oid)
              AND NOT EXISTS (SELECT FROM pg_namespace WHERE has_schema_privilege(r.oid, oid, 'CREATE'))
              AND NOT has_database_privilege(r.oid, current_database(), 'CREATE,TEMP')
              AND has_database_privilege(r.oid, current_database(), 'CONNECT')
              AND has_schema_privilege(r.oid, 'public', 'USAGE')
            FROM pg_roles r WHERE rolname=%s
        """, (role,)).fetchone()
        if safe != (True,):
            raise RuntimeError('Unsafe operator role')
        # Dedicated roles only. Reset grants by this owner, including column grants.
        for kind in ('TABLES', 'SEQUENCES'):
            connection.execute(sql.SQL('REVOKE ALL ON ALL {} IN SCHEMA public FROM {}').format(
                sql.SQL(kind), sql.Identifier(role)))

    grant_runtime_tables(connection, 'ms_runtime')
    connection.execute("""
        GRANT SELECT, INSERT, UPDATE ON content_grade, content_subject, content_section,
          content_contentpage, content_lessonpublication, content_mediaasset, content_redirect,
          target_publication_gate, target_publication_journal, target_active_release TO ms_publisher;
        GRANT INSERT, SELECT (id) ON target_publication_history TO ms_publisher;
        GRANT SELECT ON target_identity_cutover, assessment_exercise, assessment_exercise_version TO ms_publisher;
        GRANT SELECT (id) ON django_migrations TO ms_publisher;
        GRANT SELECT (session_key) ON django_session TO ms_publisher;
        GRANT SELECT (id, operation, scope) ON users_identityreceipt TO ms_publisher;
        GRANT SELECT (id, original_scope) ON target_receipt_bridge TO ms_publisher;

        GRANT SELECT, INSERT ON knowledge_skill, knowledge_skill_dependency, content_topic_skill,
          assessment_exercise, assessment_exercise_version, assessment_exercise_validation,
          assessment_exercise_skill TO ms_importer;
        GRANT UPDATE (status) ON assessment_exercise_version TO ms_importer;
        -- PostgreSQL row locks in resolve(), install_grades() and store_grade_mappings().
        GRANT SELECT, UPDATE (slug) ON content_grade, content_subject, content_section,
          content_contentpage TO ms_importer;
        GRANT UPDATE (description) ON knowledge_skill TO ms_importer;
        GRANT UPDATE (position) ON content_topic_skill TO ms_importer;
    """)
    # editions.apply advances only the sequences attached to the seven Content PKs.
    from backend.content.editions import TABLES
    for table in TABLES:
        sequence = connection.execute("""
            SELECT s.relname FROM pg_class s JOIN pg_depend d ON d.objid=s.oid
            WHERE s.relnamespace='public'::regnamespace AND s.relkind='S'
              AND d.classid='pg_class'::regclass AND d.refclassid='pg_class'::regclass
              AND d.refobjid=%s::regclass AND d.deptype IN ('i','a')
        """, ('public.' + table,)).fetchall()
        if len(sequence) != 1:
            raise RuntimeError('Unexpected content sequence ownership: ' + table)
        connection.execute(sql.SQL('GRANT SELECT, UPDATE ON SEQUENCE public.{} TO ms_publisher').format(
            sql.Identifier(sequence[0][0])))


if __name__ == '__main__':
    url = DatabaseConfig.from_environment().url
    if (url.host, url.database, url.username) != ('db', 'mathstart', 'ms_schema') or url.query:
        raise SystemExit('Expected dedicated schema URL')
    with psycopg.connect(host='db', port=5432, dbname='mathstart', user='ms_schema',
                         password=url.password, connect_timeout=5,
                         options='-c search_path=public -c lock_timeout=5000') as db:
        grant(db)
    print('Applied production grants')
