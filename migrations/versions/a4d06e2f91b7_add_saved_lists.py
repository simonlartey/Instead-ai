"""add saved lists

Revision ID: a4d06e2f91b7
Revises: c52e9f0a7b36
Create Date: 2026-12-24 01:05:12.418207

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a4d06e2f91b7'
down_revision = 'c52e9f0a7b36'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'saved_lists',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=40), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'user_id', name='uq_saved_lists_owner'),
    )
    op.create_index(
        'uq_saved_lists_name',
        'saved_lists',
        ['user_id', sa.text('lower(name)')],
        unique=True,
    )
    op.create_table(
        'saved_list_places',
        sa.Column('list_id', sa.Integer(), nullable=False),
        sa.Column('place_id', sa.String(length=255), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['list_id', 'user_id'],
            ['saved_lists.id', 'saved_lists.user_id'],
            name='fk_saved_list_places_list',
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['user_id', 'place_id'],
            ['saved_places.user_id', 'saved_places.place_id'],
            name='fk_saved_list_places_place',
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('list_id', 'place_id'),
    )
    op.create_index(
        'ix_saved_list_places_place',
        'saved_list_places',
        ['user_id', 'place_id'],
    )


def downgrade():
    op.drop_table('saved_list_places')
    op.drop_table('saved_lists')
