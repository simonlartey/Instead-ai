"""add the codes of claims and their redemptions

Revision ID: 0b8e4d2f6a17
Revises: f7c1a5e90d32
Create Date: 2026-12-25 06:30:00

"""
from alembic import op
import sqlalchemy as sa

revision = '0b8e4d2f6a17'
down_revision = 'f7c1a5e90d32'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('offer_claims', sa.Column('code_hash', sa.LargeBinary(length=32), nullable=True))
    op.create_unique_constraint('uq_offer_claims_business', 'offer_claims', ['id', 'business_id'])
    op.create_unique_constraint('uq_offer_claims_code', 'offer_claims', ['business_id', 'code_hash'])
    op.create_table(
        'offer_redemptions',
        sa.Column('claim_id', sa.Integer(), autoincrement=False, nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('request_id', sa.Uuid(), nullable=False),
        sa.Column('redeemed_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['claim_id', 'business_id'], ['offer_claims.id', 'offer_claims.business_id'], name='fk_offer_redemptions_claim', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('claim_id'),
        sa.UniqueConstraint('business_id', 'request_id', name='uq_offer_redemptions_request'),
    )


def downgrade():
    op.drop_table('offer_redemptions')
    op.drop_constraint('uq_offer_claims_code', 'offer_claims', type_='unique')
    op.drop_constraint('uq_offer_claims_business', 'offer_claims', type_='unique')
    op.drop_column('offer_claims', 'code_hash')
