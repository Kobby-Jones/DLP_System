"""authorizations table + decisions.authorization_id

Revision ID: b3c9a41e7d02
Revises: ff5a7edf0ab5
Create Date: 2026-07-26 20:45:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b3c9a41e7d02'
down_revision: Union[str, None] = 'ff5a7edf0ab5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'authorizations',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('device_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=50), nullable=True),
        sa.Column('channel', sa.String(length=50), nullable=True),
        sa.Column('granted_by', sa.Integer(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revoked_by', sa.Integer(), nullable=True),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True),
                  server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.ForeignKeyConstraint(['device_id'], ['devices.id']),
        sa.ForeignKeyConstraint(['granted_by'], ['users.id']),
        sa.ForeignKeyConstraint(['revoked_by'], ['users.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('authorizations', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_authorizations_user_id'), ['user_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_authorizations_expires_at'), ['expires_at'], unique=False)

    with op.batch_alter_table('decisions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('authorization_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_decisions_authorization_id'),
                              ['authorization_id'], unique=False)
        batch_op.create_foreign_key('fk_decisions_authorization_id_authorizations',
                                    'authorizations', ['authorization_id'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('decisions', schema=None) as batch_op:
        batch_op.drop_constraint('fk_decisions_authorization_id_authorizations', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_decisions_authorization_id'))
        batch_op.drop_column('authorization_id')

    with op.batch_alter_table('authorizations', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_authorizations_expires_at'))
        batch_op.drop_index(batch_op.f('ix_authorizations_user_id'))
    op.drop_table('authorizations')
