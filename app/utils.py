from datetime import datetime, timezone


def utcnow() -> datetime:
    
    return datetime.now(timezone.utc).replace(tzinfo=None)


def answer_status(result: dict) -> str:
    """Статус задания в сохранённом результате варианта.

    Возвращает ``correct`` / ``incorrect`` / ``skipped``. Новые результаты
    хранят поле ``status``, для старых оно вычисляется по ответу ученика.
    """
    status = result.get("status")
    if status in ("correct", "incorrect", "skipped"):
        return status
    if result.get("is_correct"):
        return "correct"
    if not (result.get("user_answer") or "").strip():
        return "skipped"
    return "incorrect"
