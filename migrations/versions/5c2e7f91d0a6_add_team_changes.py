"""add team changes

Revision ID: 5c2e7f91d0a6
Revises: 91bb0f8e8212
Create Date: 2026-12-25 00:20:00

"""
from alembic import op

revision = '5c2e7f91d0a6'
down_revision = '91bb0f8e8212'
branch_labels = None
depends_on = None

CATALOG = "'offer_added', 'offer_changed', 'offer_deleted', 'hours_changed'"
TEAM = "'member_added', 'member_changed', 'member_removed'"


def replace_actions(actions):
    op.drop_constraint('ck_business_changes_action', 'business_changes', type_='check')
    op.create_check_constraint('ck_business_changes_action', 'business_changes', f'action IN ({actions})')


def upgrade():
    replace_actions(f'{CATALOG}, {TEAM}')


def downgrade():
    # The older rule doesn't allow these rows.
    op.execute(f'DELETE FROM business_changes WHERE action IN ({TEAM})')
    replace_actions(CATALOG)
