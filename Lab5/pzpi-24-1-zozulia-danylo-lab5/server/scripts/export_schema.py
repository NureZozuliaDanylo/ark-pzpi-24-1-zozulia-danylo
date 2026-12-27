"""Print the PostgreSQL DDL of all tables (used in the report and for review).

Usage:  python -m scripts.export_schema > docs/schema.sql
"""

from sqlalchemy import create_mock_engine
from sqlalchemy.dialects import postgresql

from app.models import Base


def main() -> None:
    dialect = postgresql.dialect()

    def dump(sql, *_args, **_kwargs) -> None:
        print(str(sql.compile(dialect=dialect)).strip() + ";\n")

    engine = create_mock_engine("postgresql+psycopg://", dump)
    Base.metadata.create_all(engine, checkfirst=False)


if __name__ == "__main__":
    main()
