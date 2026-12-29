"""add permission grants, member invitations and approval decisions

Revision ID: f4a6c8b91d20
Revises: da9dbff5c619
Create Date: 2026-12-29
"""

from datetime import datetime, timezone
from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision: str = "f4a6c8b91d20"
down_revision: Union[str, None] = "da9dbff5c619"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "permission_grants",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("business_membership_id", sa.String(length=36), nullable=False),
        sa.Column("permission_code", sa.String(length=80), nullable=False),
        sa.Column("book_id", sa.String(length=36), nullable=True),
        sa.Column("granted_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["business_membership_id"], ["business_memberships.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["granted_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "business_membership_id",
            "permission_code",
            "book_id",
            name="uq_permission_membership_code_book",
        ),
    )
    op.create_index(
        op.f("ix_permission_grants_business_membership_id"),
        "permission_grants",
        ["business_membership_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_permission_grants_book_id"), "permission_grants", ["book_id"], unique=False
    )

    op.create_table(
        "member_invitations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("business_id", sa.String(length=36), nullable=False),
        sa.Column("invited_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("email_normalized", sa.String(length=254), nullable=False),
        sa.Column("membership_type", sa.String(length=20), nullable=False),
        sa.Column("permission_codes", sa.JSON(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "membership_type IN ('PARTNER', 'REPRESENTATIVE')",
            name="ck_invitation_membership_type",
        ),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        op.f("ix_member_invitations_business_id"),
        "member_invitations",
        ["business_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_member_invitations_email_normalized"),
        "member_invitations",
        ["email_normalized"],
        unique=False,
    )

    op.add_column(
        "approval_requests",
        sa.Column("decision_by_user_id", sa.String(length=36), nullable=True),
    )
    op.add_column(
        "approval_requests", sa.Column("decision_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "approval_requests", sa.Column("decision_note", sa.String(length=500), nullable=True)
    )
    op.create_foreign_key(
        "fk_approval_requests_decision_by_user_id_users",
        "approval_requests",
        "users",
        ["decision_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    bind = op.get_bind()
    legacy_representatives = bind.execute(
        sa.text(
            "SELECT bm.id, b.created_by_user_id "
            "FROM business_memberships AS bm "
            "JOIN businesses AS b ON b.id = bm.business_id "
            "WHERE bm.membership_type = 'REPRESENTATIVE' AND bm.is_active = true"
        )
    ).all()
    grant_table = sa.table(
        "permission_grants",
        sa.column("id", sa.String(36)),
        sa.column("business_membership_id", sa.String(36)),
        sa.column("permission_code", sa.String(80)),
        sa.column("book_id", sa.String(36)),
        sa.column("granted_by_user_id", sa.String(36)),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("revoked_at", sa.DateTime(timezone=True)),
    )
    for membership_id, owner_user_id in legacy_representatives:
        op.bulk_insert(
            grant_table,
            [
                {
                    "id": str(uuid4()),
                    "business_membership_id": membership_id,
                    "permission_code": permission_code,
                    "book_id": None,
                    "granted_by_user_id": owner_user_id,
                    "created_at": datetime.now(timezone.utc),
                    "revoked_at": None,
                }
                for permission_code in (
                    "category.view",
                    "transaction.create",
                    "transaction.view",
                    "transaction.request_change",
                )
            ],
        )


def downgrade() -> None:
    op.drop_constraint(
        "fk_approval_requests_decision_by_user_id_users", "approval_requests", type_="foreignkey"
    )
    op.drop_column("approval_requests", "decision_note")
    op.drop_column("approval_requests", "decision_at")
    op.drop_column("approval_requests", "decision_by_user_id")
    op.drop_index(op.f("ix_member_invitations_email_normalized"), table_name="member_invitations")
    op.drop_index(op.f("ix_member_invitations_business_id"), table_name="member_invitations")
    op.drop_table("member_invitations")
    op.drop_index(op.f("ix_permission_grants_book_id"), table_name="permission_grants")
    op.drop_index(
        op.f("ix_permission_grants_business_membership_id"), table_name="permission_grants"
    )
    op.drop_table("permission_grants")
