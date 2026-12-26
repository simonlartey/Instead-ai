"""remember the workspace that a person used last

Revision ID: d85b1f6e93a4
Revises: b36d0f8a52c7
Create Date: 2026-12-26 05:50:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'd85b1f6e93a4'
down_revision = 'b36d0f8a52c7'
branch_labels = None
depends_on = None


# The role of the business pages gets no right to this table, because a row
# can name another business of the same person.
def upgrade():
    op.create_table(
        'workspace_choices',
        sa.Column('user_id', sa.Integer(), autoincrement=False, nullable=False),
        sa.Column('is_personal', sa.Boolean(), nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['business_id', 'user_id'], ['business_members.business_id', 'business_members.user_id'], name='fk_workspace_choices_member', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id'),
    )
    op.create_index('ix_workspace_choices_member', 'workspace_choices', ['business_id', 'user_id'], unique=False)


def downgrade():
    op.drop_table('workspace_choices')
