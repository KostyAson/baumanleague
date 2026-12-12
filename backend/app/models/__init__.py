"""SQLAlchemy-модели. Все модели импортируются здесь, чтобы Alembic видел их в Base.metadata."""

from app.core.db import Base

__all__ = ["Base"]
