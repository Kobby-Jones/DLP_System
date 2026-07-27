"""Import Base and all models so Alembic autogenerate sees full metadata."""
from app.db.base_class import Base  # noqa: F401
import app.models  # noqa: F401,E402  (registers all models on Base.metadata)
