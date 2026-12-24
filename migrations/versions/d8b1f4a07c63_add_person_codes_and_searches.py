"""add person codes and finished searches

Revision ID: d8b1f4a07c63
Revises: ac4af1b858c0
Create Date: 2026-12-24 02:20:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'd8b1f4a07c63'
down_revision = 'ac4af1b858c0'
branch_labels = None
depends_on = None


def replace_check(name, condition):
    op.drop_constraint(name, 'demand_events', type_='check')
    op.create_check_constraint(name, 'demand_events', condition)


def upgrade():
    op.create_table(
        'demand_person_codes',
        sa.Column('code', sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint('code'),
    )
    op.execute(
        'INSERT INTO demand_person_codes (code) '
        'SELECT DISTINCT person_code FROM demand_events'
    )
    op.create_foreign_key(
        'fk_demand_events_person_code',
        'demand_events',
        'demand_person_codes',
        ['person_code'],
        ['code'],
        ondelete='CASCADE',
    )
    replace_check(
        'ck_demand_events_type',
        "event_type IN ('need_requested', 'result_feedback', 'search_completed')",
    )
    replace_check(
        'ck_demand_events_source',
        "source IN ('app', 'simulator')",
    )
    op.create_check_constraint(
        'ck_demand_events_simulator',
        'demand_events',
        "source <> 'simulator' OR is_synthetic",
    )


def downgrade():
    # The older version has no place for these events.
    op.execute(
        "DELETE FROM demand_events "
        "WHERE event_type = 'search_completed' OR source = 'simulator'"
    )
    op.drop_constraint('ck_demand_events_simulator', 'demand_events', type_='check')
    replace_check('ck_demand_events_source', "source = 'app'")
    replace_check(
        'ck_demand_events_type',
        "event_type IN ('need_requested', 'result_feedback')",
    )
    op.drop_constraint('fk_demand_events_person_code', 'demand_events', type_='foreignkey')
    op.drop_table('demand_person_codes')
