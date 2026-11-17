"""Named views a person saves of a table: its filters, sort and columns."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.enums import ViewScreen
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, text_enum


class SavedView(Base, IdMixin, TenantMixin, TimestampMixin):
    __tablename__ = "saved_view"
    __table_args__ = (UniqueConstraint("user_id", "screen", "name"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    screen: Mapped[ViewScreen] = mapped_column(text_enum(ViewScreen, "view_screen"))
    name: Mapped[str] = mapped_column(String(80))
    # The screen's address parameters: filters, sort, columns. Only the screen reads them.
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
