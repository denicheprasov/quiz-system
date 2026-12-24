"""Перенос данных из локальной SQLite-базы в PostgreSQL (Supabase).

Пример:
    $env:DATABASE_URL="postgresql://postgres.<ref>:<password>@<host>:5432/postgres?sslmode=require"
    python scripts/migrate_sqlite_to_postgres.py

По умолчанию источник — data/quiz.db. Если в целевой базе уже есть данные,
скрипт остановится; флаг --replace предварительно очищает целевые таблицы.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, func, inspect, select, text

from app import database, models  # noqa: F401  (models регистрирует таблицы)
from app.database import Base, DATABASE_URL

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TABLE_ORDER = [
    models.User.__table__,
    models.TaskBank.__table__,
    models.Quiz.__table__,
    models.Question.__table__,
    models.Variant.__table__,
    models.VariantTask.__table__,
    models.AssignedTest.__table__,
    models.Result.__table__,
    models.PracticeSession.__table__,
    models.PracticeTask.__table__,
    models.StudentGroup.__table__,
    models.GroupMember.__table__,
    models.VariantAssignment.__table__,
]

BATCH_SIZE = 500


def parse_args():
    parser = argparse.ArgumentParser(description="Перенос данных SQLite -> PostgreSQL")
    parser.add_argument(
        "--source",
        default=os.path.join(PROJECT_ROOT, "data", "quiz.db"),
        help="путь к исходной SQLite-базе (по умолчанию data/quiz.db)",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="очистить таблицы в целевой базе перед переносом",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if not os.path.exists(args.source):
        print(f"ERROR: исходная база не найдена: {args.source}")
        return 1

    if database.IS_SQLITE:
        print(
            "ERROR: DATABASE_URL не задан или указывает на SQLite.\n"
            "Задайте строку подключения PostgreSQL/Supabase в переменной DATABASE_URL."
        )
        return 1

    source_engine = create_engine(f"sqlite:///{os.path.abspath(args.source)}")
    target_engine = create_engine(
        DATABASE_URL, pool_pre_ping=True, pool_recycle=300
    )

    if target_engine.dialect.name != "postgresql":
        print(f"ERROR: целевая БД должна быть PostgreSQL, а не {target_engine.dialect.name}")
        return 1

    print("Создаю таблицы в целевой базе (если их нет)...")
    Base.metadata.create_all(bind=target_engine)
    alembic_cfg = AlembicConfig(os.path.join(PROJECT_ROOT, "alembic.ini"))
    alembic_cfg.set_main_option(
        "script_location", os.path.join(PROJECT_ROOT, "migrations")
    )
    alembic_command.stamp(alembic_cfg, "head")

    with target_engine.begin() as dst:
        existing = {}
        for table in TABLE_ORDER:
            count = dst.execute(
                select(func.count()).select_from(table)
            ).scalar_one()
            if count:
                existing[table.name] = count

        if existing and not args.replace:
            print("ERROR: в целевой базе уже есть данные:")
            for name, count in existing.items():
                print(f"  {name}: {count}")
            print("Запустите с --replace, чтобы очистить таблицы и перенести заново.")
            return 1

        if args.replace:
            print("Очищаю целевые таблицы...")
            for table in reversed(TABLE_ORDER):
                dst.execute(table.delete())

    source_inspector = inspect(source_engine)
    source_tables = set(source_inspector.get_table_names())
    source_columns = {
        name: {c["name"] for c in source_inspector.get_columns(name)}
        for name in source_tables
    }

    with source_engine.connect() as src, target_engine.begin() as dst:
        for table in TABLE_ORDER:
            if table.name not in source_tables:
                print(f"SKIP {table.name}: таблицы нет в исходной БД")
                continue

            columns = [
                column
                for column in table.columns
                if column.name in source_columns[table.name]
            ]
            if not columns:
                continue

            rows = src.execute(select(*columns)).mappings().all()
            for start in range(0, len(rows), BATCH_SIZE):
                batch = [dict(row) for row in rows[start:start + BATCH_SIZE]]
                dst.execute(table.insert(), batch)
            print(f"OK {table.name}: {len(rows)} строк")

        if target_engine.dialect.name == "postgresql":
            for table in TABLE_ORDER:
                if "id" not in table.c:
                    continue
                dst.execute(
                    text(
                        f"SELECT setval("
                        f"pg_get_serial_sequence('{table.name}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {table.name}), 1), "
                        f"EXISTS (SELECT 1 FROM {table.name}))"
                    )
                )

    print("Готово: данные перенесены.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
