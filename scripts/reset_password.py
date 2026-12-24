import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy import func

from app import auth, database, models

MIN_LENGTH = 8
MAX_BYTES = 72  # ограничение bcrypt


def find_user(db, identifier: str):
    ident = identifier.strip()
    return (
        db.query(models.User)
        .filter(
            (func.lower(models.User.email) == ident.lower())
            | (models.User.username == ident)
        )
        .first()
    )


def read_password(cli_password):
    if cli_password is not None:
        return cli_password

    password = getpass.getpass("Новый пароль: ")
    confirm = getpass.getpass("Повторите пароль: ")
    if password != confirm:
        print("ERROR: пароли не совпадают")
        sys.exit(1)
    return password


def validate_password(password: str) -> None:
    if len(password) < MIN_LENGTH:
        print(f"ERROR: пароль короче {MIN_LENGTH} символов")
        sys.exit(1)
    if len(password.encode("utf-8")) > MAX_BYTES:
        print(f"ERROR: пароль длиннее {MAX_BYTES} байт (ограничение bcrypt)")
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Сброс пароля пользователя")
    parser.add_argument("identifier", help="email или username пользователя")
    parser.add_argument(
        "--password",
        default=None,
        help="новый пароль (если не указан, будет запрошен скрытно)",
    )
    args = parser.parse_args()

    password = read_password(args.password)
    validate_password(password)

    db = database.new_session()
    try:
        user = find_user(db, args.identifier)
        if user is None:
            print(f"ERROR: пользователь '{args.identifier}' не найден")
            sys.exit(1)

        user.hashed_password = auth.get_password_hash(password)
        db.commit()

        print(f"OK: пароль обновлён для {user.email} (username: {user.username})")
        print(
            "Блокировка после неудачных попыток хранится в памяти сервера "
            "(app/security.py), поэтому при ней нужно перезапустить сервер."
        )
    except Exception as exc:
        db.rollback()
        print(f"ERROR: {exc}")
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
