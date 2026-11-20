"""Who can do what, up to which limits."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.enums import AuthorityKind, Line, Palette, RoleKey, Theme
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum


class Organisation(Base, IdMixin, TimestampMixin):
    """The tenant. The only table without an organisation_id, because it is one."""

    __tablename__ = "organisation"

    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    # Where "today" is reckoned (depth contract DP16, DP17): the brief's hour, windows, days.
    timezone: Mapped[str] = mapped_column(
        String(60), default="America/New_York", server_default="America/New_York"
    )
    # "Today" as an administrator set it on a review link (DP17). Read only through
    # `app.clock`, and only when the setting ALLOW_SET_DATE is on; empty at work.
    today_override: Mapped[date | None] = mapped_column(Date)


class Role(Base, IdMixin, TenantMixin):
    __tablename__ = "role"
    __table_args__ = (UniqueConstraint("organisation_id", "key"),)

    key: Mapped[RoleKey] = mapped_column(text_enum(RoleKey, "role_key"))
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(300))


class UserRole(Base, TenantMixin):
    __tablename__ = "user_role"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("role.id", ondelete="CASCADE"), primary_key=True
    )


class User(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "app_user"  # "user" is a reserved word in PostgreSQL
    __table_args__ = (UniqueConstraint("organisation_id", "email"),)

    email: Mapped[str] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(String(200))
    title: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Subject claim from the identity provider once OpenID Connect replaces the dev login (M8).
    external_subject: Mapped[str | None] = mapped_column(String(255), unique=True)
    # Light, dark or whatever the device is set to; follows the person to any device.
    theme: Mapped[Theme] = mapped_column(
        text_enum(Theme, "theme"), default=Theme.DEVICE, server_default=Theme.DEVICE.value
    )
    # Ciel (the default, the owner, 20 November 2026) or monochrome (DP19); follows the
    # person to any device, like the theme.
    palette: Mapped[Palette] = mapped_column(
        text_enum(Palette, "palette"),
        default=Palette.CIEL,
        server_default=Palette.CIEL.value,
    )

    # Read-only: grant a role by adding a UserRole row, which carries the organisation.
    roles: Mapped[list[Role]] = relationship(secondary="user_role", lazy="selectin", viewonly=True)
    authority_limits: Mapped[list[AuthorityLimit]] = relationship(
        lazy="selectin", order_by="AuthorityLimit.kind"
    )

    @property
    def role_keys(self) -> set[RoleKey]:
        return {role.key for role in self.roles}


class AuthorityLimit(Base, IdMixin, TenantMixin, TimestampMixin):
    """The most a user may commit without referral. Enforced from M4."""

    __tablename__ = "authority_limit"
    __table_args__ = (UniqueConstraint("user_id", "line", "kind"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    line: Mapped[Line] = mapped_column(text_enum(Line, "line"))
    kind: Mapped[AuthorityKind] = mapped_column(text_enum(AuthorityKind, "authority_kind"))
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
