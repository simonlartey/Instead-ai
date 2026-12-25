"""add need groups

Revision ID: f4a92c6d17b8
Revises: e8c15b7a9d42
Create Date: 2026-12-24 19:52:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'f4a92c6d17b8'
down_revision = 'e8c15b7a9d42'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'need_groups',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('community_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('method', sa.String(length=80), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=False),
        sa.Column('needs', postgresql.ARRAY(sa.String(length=20)), nullable=False),
        sa.Column('words', postgresql.ARRAY(sa.String(length=40)), nullable=False),
        sa.Column('people_at_least', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('is_synthetic', name='ck_need_groups_invented'),
        sa.CheckConstraint("category IN ('meals', 'coffee', 'groceries', 'shopping', 'personal_care', 'repairs', 'study_space', 'sports', 'entertainment', 'transport', 'other')", name='ck_need_groups_category'),
        sa.CheckConstraint('people_at_least > 0 OR cardinality(words) = 0', name='ck_need_groups_words'),
        sa.ForeignKeyConstraint(['community_id', 'is_synthetic'], ['communities.id', 'communities.is_synthetic'], name='fk_need_groups_community', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_need_groups_community', 'need_groups', ['community_id'], unique=False)
    op.create_table(
        'need_group_members',
        sa.Column('event_id', sa.Uuid(), nullable=False),
        sa.Column('group_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['need_vectors.event_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['group_id'], ['need_groups.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('event_id')
    )
    op.create_index(op.f('ix_need_group_members_group_id'), 'need_group_members', ['group_id'], unique=False)


def downgrade():
    op.drop_table('need_group_members')
    op.drop_table('need_groups')
