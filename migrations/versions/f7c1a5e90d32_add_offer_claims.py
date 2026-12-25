"""add claims of places

Revision ID: f7c1a5e90d32
Revises: e94a27c3b51f
Create Date: 2026-12-25 06:00:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'f7c1a5e90d32'
down_revision = 'e94a27c3b51f'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'offer_claims',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('offer_id', sa.Integer(), nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('request_id', sa.Uuid(), nullable=False),
        sa.Column('state', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("state IN ('held', 'cancelled', 'expired', 'redeemed')", name='ck_offer_claims_state'),
        sa.CheckConstraint("(state = 'held') = (closed_at IS NULL)", name='ck_offer_claims_closed'),
        sa.CheckConstraint('expires_at > created_at', name='ck_offer_claims_time'),
        sa.ForeignKeyConstraint(['offer_id', 'business_id'], ['limited_offers.id', 'limited_offers.business_id'], name='fk_offer_claims_business', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['offer_id', 'is_synthetic'], ['limited_offers.id', 'limited_offers.is_synthetic'], name='fk_offer_claims_offer', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id', 'is_synthetic'], ['users.id', 'users.is_synthetic'], name='fk_offer_claims_user', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('offer_id', 'user_id', 'request_id', name='uq_offer_claims_request'),
    )
    op.create_index('uq_offer_claims_person', 'offer_claims', ['offer_id', 'user_id'], unique=True, postgresql_where=sa.text("state IN ('held', 'redeemed')"))
    op.create_index('ix_offer_claims_user', 'offer_claims', ['user_id'], unique=False)


def downgrade():
    op.drop_table('offer_claims')
