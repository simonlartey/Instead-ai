"""add opportunities

Revision ID: a1d6e3f82c47
Revises: f4a92c6d17b8
Create Date: 2026-12-24 20:43:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'a1d6e3f82c47'
down_revision = 'f4a92c6d17b8'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'opportunities',
        sa.Column('decision_id', sa.Integer(), nullable=False),
        sa.Column('need_id', sa.Uuid(), nullable=False),
        sa.Column('score', sa.SmallInteger(), nullable=False),
        sa.Column('score_version', sa.SmallInteger(), nullable=False),
        sa.Column('demand', sa.SmallInteger(), nullable=False),
        sa.Column('unmet', sa.SmallInteger(), nullable=True),
        sa.Column('trend', sa.SmallInteger(), nullable=True),
        sa.Column('direction', sa.String(length=20), nullable=False),
        sa.Column('change_percent', sa.Integer(), nullable=True),
        sa.Column('sureness', sa.String(length=20), nullable=False),
        sa.Column('doubts', postgresql.ARRAY(sa.String(length=20)), nullable=False),
        sa.Column('made_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('score BETWEEN 0 AND 100', name='ck_opportunities_score'),
        sa.CheckConstraint('demand BETWEEN 0 AND 100', name='ck_opportunities_demand'),
        sa.CheckConstraint('unmet BETWEEN 0 AND 100', name='ck_opportunities_unmet'),
        sa.CheckConstraint('trend BETWEEN 0 AND 100', name='ck_opportunities_trend'),
        sa.CheckConstraint("direction IN ('up', 'down', 'steady', 'not_enough_data')", name='ck_opportunities_direction'),
        sa.CheckConstraint("sureness IN ('high', 'medium', 'low')", name='ck_opportunities_sureness'),
        sa.CheckConstraint("sureness = 'low' OR cardinality(doubts) < 2", name='ck_opportunities_doubts'),
        sa.ForeignKeyConstraint(['decision_id'], ['gap_decisions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('decision_id')
    )
    op.create_index(op.f('ix_opportunities_need_id'), 'opportunities', ['need_id'], unique=False)


def downgrade():
    op.drop_table('opportunities')
