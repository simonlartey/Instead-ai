"""add interest in offers and the agreement to get messages

Revision ID: c61f0b94e7d8
Revises: a83d51c7e2f4
Create Date: 2026-12-25 02:00:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'c61f0b94e7d8'
down_revision = 'a83d51c7e2f4'
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint('uq_limited_offers_kind', 'limited_offers', ['id', 'is_synthetic'])
    op.create_table(
        'offer_interests',
        sa.Column('offer_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['offer_id', 'is_synthetic'], ['limited_offers.id', 'limited_offers.is_synthetic'], name='fk_offer_interests_offer', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id', 'is_synthetic'], ['users.id', 'users.is_synthetic'], name='fk_offer_interests_user', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('offer_id', 'user_id'),
    )
    op.create_index('ix_offer_interests_user', 'offer_interests', ['user_id'], unique=False)
    op.create_table(
        'message_agreements',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('version', sa.SmallInteger(), nullable=False),
        sa.Column('agreed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id'),
    )


def downgrade():
    op.drop_table('message_agreements')
    op.drop_table('offer_interests')
    op.drop_constraint('uq_limited_offers_kind', 'limited_offers', type_='unique')
