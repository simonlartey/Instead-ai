"""add need readings

Revision ID: c9f2a7d41e83
Revises: a4d8c1e65b20
Create Date: 2026-12-24 16:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'c9f2a7d41e83'
down_revision = 'a4d8c1e65b20'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'need_readings',
        sa.Column('event_id', sa.Uuid(), nullable=False),
        sa.Column('method', sa.String(length=20), nullable=False),
        sa.Column('asks', sa.String(length=20), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=True),
        sa.Column('category_sureness', sa.Double(), nullable=True),
        sa.Column('max_price_cents', sa.Integer(), nullable=True),
        sa.Column('time_window', sa.String(length=20), nullable=True),
        sa.Column('days', sa.String(length=20), nullable=True),
        sa.Column('needs', postgresql.ARRAY(sa.String(length=20)), nullable=False),
        sa.Column('excluded', postgresql.ARRAY(sa.String(length=280)), nullable=False),
        sa.Column('read_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("asks IN ('something', 'nothing', 'not_sure')", name='ck_need_readings_asks'),
        sa.CheckConstraint("category IN ('meals', 'coffee', 'groceries', 'shopping', 'personal_care', 'repairs', 'study_space', 'sports', 'entertainment', 'transport', 'other')", name='ck_need_readings_category'),
        sa.CheckConstraint("(asks = 'something') = (category IS NOT NULL) AND (category IS NULL) = (category_sureness IS NULL)", name='ck_need_readings_has_category'),
        sa.CheckConstraint("time_window IN ('morning', 'afternoon', 'evening', 'late_night')", name='ck_need_readings_time_window'),
        sa.CheckConstraint("days IN ('today', 'weekend')", name='ck_need_readings_days'),
        sa.ForeignKeyConstraint(['event_id'], ['need_phrases.event_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('event_id')
    )


def downgrade():
    op.drop_table('need_readings')
