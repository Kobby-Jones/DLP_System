"""access_windows table

Revision ID: c7d1e93af408
Revises: b3c9a41e7d02
Create Date: 2026-07-28 14:40:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c7d1e93af408'
down_revision: Union[str, None] = 'b3c9a41e7d02'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'access_windows',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('label', sa.String(length=255), nullable=False),
        sa.Column('days', sa.String(length=32), nullable=False),
        sa.Column('start_minute', sa.Integer(), nullable=False),
        sa.Column('end_minute', sa.Integer(), nullable=False),
        sa.Column('outside_response', sa.String(length=20), nullable=False),
        sa.Column('sensitive_only', sa.Boolean(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('access_windows', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_access_windows_user_id'), ['user_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('access_windows', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_access_windows_user_id'))
    op.drop_table('access_windows')
