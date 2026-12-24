"""Перенос данных из локальной SQLite-базы в Supabase (TatNet) через REST API.

Перед запуском:
  1. Выполните supabase/schema.sql в Studio -> SQL Editor.
  2. Пропишите SUPABASE_URL и SUPABASE_SECRET_KEY в .env.
  3. Запустите: python scripts/migrate_sqlite_to_supabase_rest.py

В целевой базе не должно быть данных; для повторного переноса используйте
--replace (таблицы будут очищены).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, inspect, select

from app import models  # noqa: F401  (регистрирует таблицы в metadata)
from app.supabase_rest import (
    DatabaseError,
    _request,
    _serialize_value,
    supabase_enabled,
)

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

BATCH_SIZE = 200


def parse_args():
    parser = argparse.ArgumentParser(
        description="Перенос данных SQLite -> Supabase REST (TatNet)"
    )
    parser.add_argument(
        "--source",
        default=os.path.join(PROJECT_ROOT, "data", "quiz.db"),
        help="путь к исходной SQLite-базе (по умолчанию data/quiz.db)",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="очистить таблицы в Supabase перед переносом",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if not supabase_enabled():
        print(
            "ERROR: задайте SUPABASE_URL и SUPABASE_SECRET_KEY в .env "
            "(ключ Secret key из Studio -> Project Settings -> API Keys)."
        )
        return 1

    if not os.path.exists(args.source):
        print(f"ERROR: исходная база не найдена: {args.source}")
        return 1

    try:
        _request("GET", "users", params=[("select", "id"), ("limit", "1")])
    except DatabaseError as exc:
        print("ERROR: не удалось обратиться к таблицам Supabase.")
        print("Проверьте SUPABASE_URL/ключ и выполните supabase/schema.sql в Studio.")
        print(exc)
        return 1

    try:
        non_empty = []
        for table in TABLE_ORDER:
            rows = _request(
                "GET", table.name,
                params=[("select", "id"), ("limit", "1")],
            ) or []
            if rows:
                non_empty.append(table.name)

        if non_empty and not args.replace:
            print("ERROR: в целевых таблицах уже есть данные: " + ", ".join(non_empty))
            print("Запустите с --replace, чтобы очистить таблицы и перенести заново.")
            return 1

        if args.replace:
            print("Очищаю таблицы в Supabase...")
            for table in reversed(TABLE_ORDER):
                _request(
                    "DELETE", table.name,
                    params=[("id", "not.is.null")],
                    prefer="return=minimal",
                )

        source_engine = create_engine(f"sqlite:///{os.path.abspath(args.source)}")
        source_inspector = inspect(source_engine)
        source_tables = set(source_inspector.get_table_names())
        source_columns = {
            name: {c["name"] for c in source_inspector.get_columns(name)}
            for name in source_tables
        }

        with source_engine.connect() as src:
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
                    batch = []
                    for row in rows[start:start + BATCH_SIZE]:
                        batch.append({
                            column.name: _serialize_value(column, row[column.name])
                            for column in columns
                        })
                    try:
                        _request(
                            "POST", table.name,
                            json_body=batch,
                            prefer="return=minimal",
                        )
                    except DatabaseError as exc:
                        print(
                            f"ERROR: не удалось вставить {table.name} "
                            f"(строки {start + 1}-{start + len(batch)}): {exc}"
                        )
                        return 1
                print(f"OK {table.name}: {len(rows)} строк")

        try:
            _request("POST", "rpc/reset_identity_sequences", json_body={})
            print("OK последовательности id сброшены")
        except DatabaseError as exc:
            print(
                "WARN: не удалось вызвать reset_identity_sequences(). "
                "Выполните в Studio SQL Editor:\n"
                "  SELECT reset_identity_sequences();\n"
                f"({exc})"
            )

    except DatabaseError as exc:
        print(f"ERROR: {exc}")
        return 1

    print("Готово: данные перенесены в Supabase.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
