"""add messages about offers and the jobs that make them

Revision ID: e94a27c3b51f
Revises: c61f0b94e7d8
Create Date: 2026-12-25 03:00:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'e94a27c3b51f'
down_revision = 'c61f0b94e7d8'
branch_labels = None
depends_on = None

KINDS = "kind IN ('asked', 'ready', 'published')"


def upgrade():
    op.create_table(
        'message_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('offer_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('attempts', sa.SmallInteger(), server_default='0', nullable=False),
        sa.Column('next_attempt_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('reason', sa.String(length=80), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('done_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('failed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(KINDS, name='ck_message_jobs_kind'),
        sa.CheckConstraint('done_at IS NULL OR failed_at IS NULL', name='ck_message_jobs_end'),
        sa.ForeignKeyConstraint(['offer_id'], ['limited_offers.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('offer_id', 'kind', name='uq_message_jobs_offer'),
    )
    op.create_index('ix_message_jobs_waiting', 'message_jobs', ['id'], unique=False, postgresql_where=sa.text('done_at IS NULL AND failed_at IS NULL'))
    op.create_table(
        'offer_messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('agreement_id', sa.Integer(), nullable=True),
        sa.Column('offer_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(KINDS, name='ck_offer_messages_kind'),
        sa.CheckConstraint("CASE WHEN kind = 'ready' THEN agreement_id IS NULL ELSE agreement_id IS NOT NULL AND agreement_id = user_id END", name='ck_offer_messages_agreement'),
        sa.ForeignKeyConstraint(['agreement_id'], ['message_agreements.user_id'], name='fk_offer_messages_agreement', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['offer_id', 'is_synthetic'], ['limited_offers.id', 'limited_offers.is_synthetic'], name='fk_offer_messages_offer', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id', 'is_synthetic'], ['users.id', 'users.is_synthetic'], name='fk_offer_messages_user', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'offer_id', 'kind', name='uq_offer_messages_once'),
    )
    op.create_index('ix_offer_messages_agreement', 'offer_messages', ['agreement_id'], unique=False)
    op.create_index('ix_offer_messages_offer', 'offer_messages', ['offer_id'], unique=False)


def downgrade():
    op.drop_table('offer_messages')
    op.drop_table('message_jobs')
