"""hide the rows of other businesses

Revision ID: 5e9d3c71ab84
Revises: 0b8e4d2f6a17
Create Date: 2026-12-25 08:00:00

"""
from alembic import op

revision = '5e9d3c71ab84'
down_revision = '0b8e4d2f6a17'
branch_labels = None
depends_on = None

ROLE = 'instead_business'
# Empty without a business, and then no row fits.
OWN = "business_id = nullif(current_setting('app.business_id', true), '')::integer"
OWN_OFFER = 'offer_id IN (SELECT id FROM limited_offers)'

# The private rows, and which of them the role may see and write.
HIDDEN = {
    'business_members': OWN,
    'business_changes': OWN,
    'limited_offers': OWN,
    'offer_claims': OWN,
    'offer_redemptions': OWN,
    # These have no business. The offers are hidden already.
    'offer_interests': OWN_OFFER,
    'offer_messages': OWN_OFFER,
    'message_jobs': OWN_OFFER,
}
READ = (
    'businesses',
    'business_locations',
    'catalog_offerings',
    'communities',
    'demand_aggregates',
    'gap_decisions',
    'need_group_members',
    'need_groups',
    'offer_interests',
    'offer_messages',
    'opening_exceptions',
    'opening_intervals',
    'opportunities',
    'users',
)
GRANTS = (
    *(f'SELECT ON {name}' for name in READ),
    # PostgreSQL asks for this before it locks a row.
    'UPDATE (created_at) ON businesses',
    'SELECT, INSERT, UPDATE, DELETE ON business_members',
    'SELECT, INSERT ON business_changes',
    'SELECT, INSERT, UPDATE ON limited_offers',
    'SELECT, UPDATE ON offer_claims',
    'SELECT, INSERT ON offer_redemptions',
    'SELECT, INSERT ON message_jobs',
    'INSERT, UPDATE, DELETE ON catalog_offerings',
    'UPDATE ON business_locations',
    'INSERT, DELETE ON opening_intervals',
    'INSERT, DELETE ON opening_exceptions',
    'USAGE ON SEQUENCE business_changes_id_seq',
    'USAGE ON SEQUENCE limited_offers_id_seq',
    'USAGE ON SEQUENCE message_jobs_id_seq',
    'USAGE ON SEQUENCE catalog_offerings_id_seq',
    'USAGE ON SEQUENCE opening_intervals_id_seq',
    'USAGE ON SEQUENCE opening_exceptions_id_seq',
)

# Also used by tests/conftest.py, which makes the tables without this file.
UPGRADE = (
    # Roles belong to the whole server, so another database may have it.
    # The app has to be able to change into it.
    f"""
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{ROLE}') THEN
            BEGIN
                CREATE ROLE {ROLE} NOLOGIN;
            EXCEPTION WHEN duplicate_object OR unique_violation THEN
                NULL;
            END;
        END IF;

        IF NOT pg_has_role('{ROLE}', 'SET') THEN
            GRANT {ROLE} TO CURRENT_USER;
        END IF;
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE EXCEPTION USING MESSAGE =
            'The pages of a business need the role {ROLE}, and this database '
            'role could not add it. Nothing was changed. Run "CREATE ROLE '
            '{ROLE} NOLOGIN" if it is missing, and "GRANT {ROLE} TO '
            || current_user || '" as an administrator, and then upgrade again.';
    END $$
    """,
    *(f'GRANT {grant} TO {ROLE}' for grant in GRANTS),
    *(
        statement
        for table, rule in HIDDEN.items()
        for statement in (
            f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY',
            # The workers have their own limits, so nothing changes for them.
            f'CREATE POLICY everybody ON {table} USING (true) WITH CHECK (true)',
            f'CREATE POLICY own_business ON {table} AS RESTRICTIVE TO {ROLE} USING ({rule}) WITH CHECK ({rule})',
        )
    ),
)


def upgrade():
    for statement in UPGRADE:
        op.execute(statement)


def downgrade():
    for table in HIDDEN:
        op.execute(f'DROP POLICY own_business ON {table}')
        op.execute(f'DROP POLICY everybody ON {table}')
        op.execute(f'ALTER TABLE {table} DISABLE ROW LEVEL SECURITY')

    # The role stays, because another database may use it. This takes away
    # everything that it may do in this one.
    op.execute(f'DROP OWNED BY {ROLE}')
