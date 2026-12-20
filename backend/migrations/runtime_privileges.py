"""Shared runtime policy. Only the local installer changes database-wide TEMP here."""
from psycopg import sql

ROLE = 'local_runtime'
TABLE_PRIVILEGES = {
    **dict.fromkeys(('progress_attempt_binding', 'progress_event', 'progress_completion',
                     'progress_self_report_receipt'), 'SELECT, INSERT'),
    'progress_user_skill_state': 'SELECT, INSERT, UPDATE',
    **dict.fromkeys(('assessment_exposure', 'assessment_attempt'), 'SELECT, INSERT, UPDATE'),
    'assessment_ai_run': 'SELECT, INSERT, UPDATE',
    'adaptive_run': 'SELECT, INSERT, UPDATE',
    'assessment_practice_work': 'SELECT, INSERT, UPDATE',
    'assessment_practice_answer': 'SELECT, INSERT',
    'assessment_practice_solution': 'SELECT, INSERT',
    'assessment_solution_step': 'SELECT, INSERT, UPDATE, DELETE',
    **dict.fromkeys(('assessment_action', 'assessment_attempt_event',
                     'assessment_analysis_record', 'assessment_completion_fact'), 'SELECT, INSERT'),
    'assessment_reviewed_hint': 'SELECT',
    # Staff manage users, groups, and their relationship rows.
    **dict.fromkeys(('auth_user', 'auth_group'), 'SELECT, INSERT, UPDATE, DELETE'),
    **dict.fromkeys(('auth_user_groups', 'auth_user_user_permissions', 'auth_group_permissions',
                     'django_admin_log'), 'SELECT, INSERT, DELETE'),
    # The staff deletion collector locks referenced permission and content-type
    # rows with SELECT FOR UPDATE, which needs UPDATE on at least one column.
    # Grant only a non-PK field on each table; keep the original lock strength.
    'auth_permission': 'SELECT',
    'django_content_type': 'SELECT',
    # Runtime writes use row locks, including idempotency and login throttling.
    **dict.fromkeys(('users_studentprofile', 'users_identityreceipt', 'users_loginwindow',
                     'target_receipt_bridge'), 'SELECT, INSERT, UPDATE'),
    'users_topic_note': 'SELECT, INSERT, UPDATE, DELETE',
    'target_session': 'SELECT, INSERT, UPDATE, DELETE',
    # Identity account/recovery, row locks, throttling and retention cleanup.
    **dict.fromkeys(('identity_recovery_address', 'identity_action_token',
                     'identity_request_window'), 'SELECT, INSERT, UPDATE, DELETE'),
    'identity_security_event': 'SELECT, INSERT, DELETE',
    # The publication authority uses the separate schema role for writes.
    **dict.fromkeys(('content_grade', 'content_subject', 'content_section', 'content_contentpage',
                     'content_lessonpublication', 'content_mediaasset', 'content_redirect',
                     'knowledge_skill', 'knowledge_skill_dependency', 'content_topic_skill',
                     'assessment_exercise', 'assessment_exercise_version', 'assessment_exercise_skill',
                     'target_publication_journal', 'target_publication_gate', 'target_active_release',
                     'target_identity_cutover', 'django_session', 'django_migrations'), 'SELECT'),
}
LOCK_COLUMNS = {'auth_permission': 'name', 'django_content_type': 'model',
                # SELECT FOR SHARE on create needs one UPDATE column; the
                # immutable version trigger rejects all provenance changes.
                'assessment_exercise_version': 'provenance'}
READ_COLUMNS = {'assessment_exercise_validation': ('version_id', 'answer_key', 'canonical_solution',
    'checker_type', 'checker_version', 'accepted_variants', 'validation_spec', 'digest')}
TABLE_RIGHTS = ('SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER')
SEQUENCE_RIGHTS = ('USAGE', 'SELECT', 'UPDATE')


def grant_runtime_privileges(connection):
    # PostgreSQL identity columns generate values as part of INSERT and do not
    # require an independent sequence grant. This also denies nextval/setval.
    connection.execute(sql.SQL('REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC').format(
        sql.Identifier(connection.info.dbname)))
    grant_runtime_tables(connection, ROLE)


def grant_runtime_tables(connection, role):
    for table, privileges in TABLE_PRIVILEGES.items():
        connection.execute(sql.SQL('GRANT {} ON TABLE public.{} TO {}').format(
            sql.SQL(privileges), sql.Identifier(table), sql.Identifier(role)))
    for table, column in LOCK_COLUMNS.items():
        connection.execute(sql.SQL('GRANT UPDATE ({}) ON TABLE public.{} TO {}').format(
            sql.Identifier(column), sql.Identifier(table), sql.Identifier(role)))
    for table, columns in READ_COLUMNS.items():
        connection.execute(sql.SQL('GRANT SELECT ({}) ON TABLE public.{} TO {}').format(
            sql.SQL(', ').join(map(sql.Identifier, columns)), sql.Identifier(table), sql.Identifier(role)))
    check_runtime_privileges(connection, role)


def check_runtime_privileges(connection, role=ROLE):
    allowed, = connection.execute("""
        SELECT NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication
                    OR r.rolbypassrls)
           AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member = r.oid)
           AND NOT EXISTS (SELECT 1 FROM pg_database WHERE datdba = r.oid)
           AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspowner = r.oid)
           AND NOT EXISTS (SELECT 1 FROM pg_class WHERE relowner = r.oid)
           AND NOT has_database_privilege(r.oid, current_database(), 'CREATE')
           AND NOT has_database_privilege(r.oid, current_database(), 'TEMP')
           AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE has_schema_privilege(r.oid, oid, 'CREATE'))
           AND has_database_privilege(r.oid, current_database(), 'CONNECT')
           AND has_schema_privilege(r.oid, 'public', 'USAGE')
        FROM pg_roles r WHERE r.rolname = %s
    """, (role,)).fetchone()
    if not allowed:
        raise RuntimeError(f'Unsafe {role} role, ownership or DDL privileges')
    tables = connection.execute("""
        SELECT c.relname, p.privilege_name, has_table_privilege(%s, c.oid, p.privilege_name)
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        CROSS JOIN unnest(%s::text[]) AS p(privilege_name)
        WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
    """, (role, list(TABLE_RIGHTS)))
    seen = set()
    for table, right, actual in tables:
        seen.add(table)
        if actual != (right in TABLE_PRIVILEGES.get(table, '').split(', ')):
            raise RuntimeError(f'Unexpected {role} table privilege: {table} {right}')
    if TABLE_PRIVILEGES.keys() - seen or 'alembic_version' not in seen:
        raise RuntimeError(f'Missing tables in {role} privilege audit')
    columns = connection.execute("""
        SELECT c.relname, a.attname, p.privilege_name, has_column_privilege(%s, c.oid, a.attnum, p.privilege_name)
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
        CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','REFERENCES']) AS p(privilege_name)
        WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
    """, (role,))
    for table, column, right, actual in columns:
        expected = right in TABLE_PRIVILEGES.get(table, '').split(', ')
        expected |= right == 'UPDATE' and LOCK_COLUMNS.get(table) == column
        expected |= right == 'SELECT' and column in READ_COLUMNS.get(table, ())
        if actual != expected:
            raise RuntimeError(f'Unexpected {role} column privilege: {table}.{column} {right}')
    sequences, = connection.execute("""
        SELECT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            CROSS JOIN unnest(%s::text[]) AS p(privilege_name)
            WHERE n.nspname = 'public' AND c.relkind = 'S' AND has_sequence_privilege(%s, c.oid, p.privilege_name)
        )
    """, (list(SEQUENCE_RIGHTS), role)).fetchone()
    if sequences:
        raise RuntimeError(f'Unexpected {role} sequence privilege')
