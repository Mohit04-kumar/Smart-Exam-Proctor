from __future__ import annotations

from app import create_app
from app.extensions import db
from app.services.schema_service import ensure_schema, seed_default_data


def main() -> None:
    app = create_app()
    with app.app_context():
        db.create_all()
        ensure_schema(app)
        seed_default_data(app)
        print("Legacy schema migration complete.")


if __name__ == "__main__":
    main()
