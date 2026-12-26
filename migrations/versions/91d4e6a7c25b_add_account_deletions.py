"""remember deleted accounts, and keep used places without the person

Revision ID: 91d4e6a7c25b
Revises: 7c2f5b8d1e90
Create Date: 2026-12-25 21:30:00

"""
from alembic import op
import sqlalchemy as sa

revision = '91d4e6a7c25b'
down_revision = '7c2f5b8d1e90'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'account_deletions',
        sa.Column('user_id', sa.Integer(), autoincrement=False, nullable=False),
        sa.Column('account_created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('user_id', 'account_created_at'),
    )
    op.alter_column('offer_claims', 'user_id', nullable=True)
    op.create_check_constraint(
        'ck_offer_claims_user',
        'offer_claims',
        "user_id IS NOT NULL OR (state = 'redeemed' AND code_hash IS NULL)",
    )


def downgrade():
    # Without a person, these can't go back to the older table.
    op.execute('DELETE FROM offer_claims WHERE user_id IS NULL')
    op.drop_constraint('ck_offer_claims_user', 'offer_claims')
    op.alter_column('offer_claims', 'user_id', nullable=False)
    op.drop_table('account_deletions')
