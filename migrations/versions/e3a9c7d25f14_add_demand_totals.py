"""add demand totals, receipts and failed events

Revision ID: e3a9c7d25f14
Revises: d8b1f4a07c63
Create Date: 2026-12-24 03:30:00

"""
from alembic import op
import sqlalchemy as sa


revision = 'e3a9c7d25f14'
down_revision = 'd8b1f4a07c63'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('communities', sa.Column('counted_from', sa.Date(), nullable=True))
    op.create_table(
        'processing_receipts',
        sa.Column('event_id', sa.Uuid(), nullable=False),
        sa.Column('worker', sa.String(length=64), nullable=False),
        sa.Column('handled_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['demand_events.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('event_id'),
    )
    op.create_table(
        'failed_events',
        sa.Column('event_id', sa.Uuid(), nullable=False),
        sa.Column('reason', sa.String(length=80), nullable=False),
        sa.Column('failed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['demand_events.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('event_id'),
    )
    op.create_table(
        'demand_aggregates',
        sa.Column('community_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=False),
        sa.Column('time_window', sa.String(length=20), nullable=False),
        sa.Column('signal', sa.String(length=20), nullable=False),
        sa.Column('people', sa.Integer(), nullable=False),
        sa.Column('formula_version', sa.SmallInteger(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint(
            "category IN ('meals', 'coffee', 'groceries', 'shopping', 'personal_care', 'repairs', "
            "'study_space', 'sports', 'entertainment', 'transport', 'other')",
            name='ck_demand_aggregates_category',
        ),
        sa.CheckConstraint(
            "time_window IN ('morning', 'afternoon', 'evening', 'late_night', 'any')",
            name='ck_demand_aggregates_time_window',
        ),
        sa.CheckConstraint(
            "signal IN ('requested', 'not_found', 'searched')",
            name='ck_demand_aggregates_signal',
        ),
        sa.CheckConstraint('people > 0', name='ck_demand_aggregates_people'),
        sa.ForeignKeyConstraint(['community_id'], ['communities.id']),
        sa.PrimaryKeyConstraint('community_id', 'day', 'category', 'time_window', 'signal'),
    )


def downgrade():
    op.drop_table('demand_aggregates')
    op.drop_table('failed_events')
    op.drop_table('processing_receipts')
    op.drop_column('communities', 'counted_from')
