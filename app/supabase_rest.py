"""Минимальный клиент Supabase REST (PostgREST) с SQLAlchemy-совместимым API.

Используется, когда заданы SUPABASE_URL и SUPABASE_SECRET_KEY. Позволяет
оставить маршруты приложения без изменений: db.query(...), db.add(...),
db.commit() и т.д. работают через PostgREST вместо прямого подключения к
PostgreSQL (которого у Supabase в Татнете нет).
"""
from __future__ import annotations

import functools
import json
import os
import re
import ssl
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, Numeric, inspect as sa_inspect
from sqlalchemy.orm import object_mapper
from sqlalchemy.sql import operators
from sqlalchemy.sql.elements import (
    BinaryExpression,
    BindParameter,
    BooleanClauseList,
    Case,
    ClauseList,
    False_,
    Grouping,
    Null,
    True_,
    UnaryExpression,
)
from sqlalchemy.sql.functions import Function


class DatabaseError(RuntimeError):
    pass


class ResultRow(tuple):
    """Строка результата, совместимая с tuple и SQLAlchemy Row (атрибуты)."""

    def __new__(cls, values, names):
        obj = super().__new__(cls, values)
        for index, name in enumerate(names):
            if name and not hasattr(obj, name):
                try:
                    setattr(obj, name, values[index])
                except Exception:
                    pass
        return obj


def _env_config() -> tuple[str, str]:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = (
        os.environ.get("SUPABASE_SECRET_KEY")
        or os.environ.get("SUPABASE_SERVICE_KEY")
        or os.environ.get("SUPABASE_KEY")
        or ""
    ).strip()
    return url, key


def supabase_enabled() -> bool:
    url, key = _env_config()
    return bool(url and key)


_http_client: httpx.Client | None = None


def reset_client() -> None:
    global _http_client
    if _http_client is not None:
        try:
            _http_client.close()
        except Exception:
            pass
    _http_client = None


def _ssl_verify():
    ca_bundle = os.environ.get("SUPABASE_CA_BUNDLE", "").strip()
    if ca_bundle:
        return ssl.create_default_context(cafile=ca_bundle)
    root_ye = (
        Path(__file__).resolve().parent.parent / "supabase" / "root_ye.pem"
    )
    try:
        import certifi

        cadata = Path(certifi.where()).read_text(encoding="ascii")
        if root_ye.exists():
            cadata += "\n" + root_ye.read_text(encoding="ascii")
        return ssl.create_default_context(cadata=cadata)
    except Exception:
        return ssl.create_default_context()


def _client() -> httpx.Client:
    global _http_client
    if _http_client is None:
        url, key = _env_config()
        headers = {"apikey": key, "Accept": "application/json"}
        if key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {key}"
        _http_client = httpx.Client(
            base_url=url + "/rest/v1",
            headers=headers,
            timeout=60.0,
            verify=_ssl_verify(),
        )
    return _http_client


def _request(method: str, path: str, *, params=None, json_body=None, prefer=None):
    headers = {}
    if prefer:
        headers["Prefer"] = prefer
    try:
        response = _client().request(
            method, "/" + path.lstrip("/"),
            params=params, json=json_body, headers=headers,
        )
    except httpx.HTTPError as exc:
        raise DatabaseError(f"Supabase REST transport error: {exc}") from exc
    if response.status_code >= 400:
        raise DatabaseError(
            f"Supabase REST {method} /{path}: "
            f"{response.status_code} {response.text[:800]}"
        )
    if response.status_code == 204 or not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return None


_PAGE_SIZE = 100


def _fetch_paged(table: str, params) -> list:
    """GET с постраничной выборкой: обходит лимит max-rows PostgREST."""
    params = list(params or [])
    limit_value = None
    offset_value = 0
    base_params = []
    for key, value in params:
        if key == "limit":
            limit_value = int(value)
        elif key == "offset":
            offset_value = int(value)
        else:
            base_params.append((key, value))

    results = []
    current_offset = offset_value
    while True:
        remaining = None if limit_value is None else limit_value - len(results)
        if remaining is not None and remaining <= 0:
            break
        page_size = _PAGE_SIZE if remaining is None else min(_PAGE_SIZE, remaining)
        page_params = base_params + [
            ("limit", str(page_size)),
            ("offset", str(current_offset)),
        ]
        batch = _request("GET", table, params=page_params) or []
        if not batch:
            break
        results.extend(batch)
        current_offset += len(batch)
        if len(batch) < page_size:
            break
        if limit_value is not None and len(results) >= limit_value:
            break
    return results


_MODEL_BY_TABLE = {}


def _register_models():
    if _MODEL_BY_TABLE:
        return
    from app import models

    for model in (
        models.User, models.Quiz, models.Question, models.Result,
        models.TaskBank, models.Variant, models.VariantTask,
        models.AssignedTest, models.PracticeSession, models.PracticeTask,
        models.StudentGroup, models.GroupMember, models.VariantAssignment,
    ):
        _MODEL_BY_TABLE[model.__tablename__] = model


def _table_name(model_or_table) -> str:
    if isinstance(model_or_table, str):
        return model_or_table
    if hasattr(model_or_table, "__tablename__"):
        return model_or_table.__tablename__
    return model_or_table.name


def _model_of_table(name: str):
    _register_models()
    return _MODEL_BY_TABLE[name]


@functools.lru_cache(maxsize=None)
def _model_info(model):
    table = model.__table__
    columns = {col.name: col for col in table.columns}
    pk = [col.name for col in table.primary_key.columns]
    relationships = {rel.key: rel for rel in sa_inspect(model).relationships}
    return columns, pk, relationships


def _columns(model):
    return _model_info(model)[0]


def _primary_key(model):
    return _model_info(model)[1]


def _relationships(model):
    return _model_info(model)[2]


def _column_kind(col) -> str:
    col_type = col.type
    if isinstance(col_type, DateTime):
        return "datetime"
    if isinstance(col_type, JSON):
        return "json"
    if isinstance(col_type, Boolean):
        return "bool"
    if isinstance(col_type, Integer):
        return "int"
    if isinstance(col_type, (Float, Numeric)):
        return "float"
    return "str"


def _parse_datetime(value):
    if value is None or isinstance(value, datetime):
        if isinstance(value, datetime) and value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return value
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _hydrate_row(model, raw: dict) -> dict:
    columns = _columns(model)
    result = {}
    for name, col in columns.items():
        if name not in raw:
            continue
        value = raw[name]
        kind = _column_kind(col)
        if kind == "datetime":
            value = _parse_datetime(value)
        elif kind == "json" and isinstance(value, str):
            try:
                value = json.loads(value)
            except Exception:
                pass
        elif kind == "bool" and value is not None:
            value = bool(value)
        result[name] = value
    return result


def _serialize_value(col, value):
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    kind = _column_kind(col)
    if kind == "json":
        return value
    if kind == "bool":
        return bool(value)
    return value


def _default_value(col):
    if col.default is None:
        return None
    arg = col.default.arg
    if callable(arg):
        try:
            return arg(None)
        except TypeError:
            return arg()
    return arg


def _rest_scalar(value):
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _rest_in_list(values) -> str:
    parts = []
    for value in values:
        if value is None:
            continue
        if isinstance(value, bool):
            parts.append("true" if value else "false")
        elif isinstance(value, (int, float)):
            parts.append(str(value))
        elif isinstance(value, (datetime, date)):
            parts.append('"' + _rest_scalar(value) + '"')
        else:
            text = str(value).replace("\\", "\\\\").replace('"', '\\"')
            parts.append(f'"{text}"')
    return "(" + ",".join(parts) + ")"


def _expr_column(expr):
    if isinstance(expr, Function):
        return None
    table = getattr(expr, "table", None)
    name = getattr(expr, "name", None)
    if table is not None and name is not None and hasattr(table, "name"):
        return table.name, name
    if hasattr(expr, "__table__") and name is not None:
        return expr.__table__.name, name
    return None


def _expr_model(expr):
    if isinstance(expr, type) and hasattr(expr, "__table__"):
        return expr
    return None


def _walk_expr(expr, on_column=None):
    if expr is None:
        return
    model = _expr_model(expr)
    if model is not None:
        if on_column:
            on_column(model.__tablename__, None, model)
        return
    col = _expr_column(expr)
    if col is not None:
        if on_column:
            on_column(col[0], col[1], None)
        return
    if isinstance(expr, Function):
        for clause in expr.clauses:
            _walk_expr(clause, on_column)
        return
    if isinstance(expr, Case):
        for when in expr.whens:
            if isinstance(when, tuple):
                _walk_expr(when[0], on_column)
                _walk_expr(when[1], on_column)
            else:
                _walk_expr(when, on_column)
        _walk_expr(expr.value, on_column)
        return
    if isinstance(expr, BooleanClauseList):
        for clause in expr.clauses:
            _walk_expr(clause, on_column)
        return
    if isinstance(expr, UnaryExpression):
        _walk_expr(expr.element, on_column)
        return
    if isinstance(expr, Grouping):
        _walk_expr(expr.element, on_column)
        return
    if isinstance(expr, BinaryExpression):
        _walk_expr(expr.left, on_column)
        _walk_expr(expr.right, on_column)
        return
    if isinstance(expr, ClauseList):
        for clause in expr.clauses:
            _walk_expr(clause, on_column)
        return


def _expr_tables(expr) -> set[str]:
    tables: set[str] = set()

    def collect(table, column, model):
        tables.add(table)

    _walk_expr(expr, collect)
    return tables


def _collect_columns(exprs, all_tables: set[str]):
    needed: dict[str, set[str]] = {name: set() for name in all_tables}
    full: set[str] = set()

    def collect(table, column, model):
        if table not in needed:
            needed[table] = set()
        if column is None:
            full.add(table)
        else:
            needed[table].add(column)

    for expr in exprs:
        _walk_expr(expr, collect)
    return needed, full


def _entity_names(entities):
    names = []
    for index, expr in enumerate(entities):
        model = _expr_model(expr)
        if model is not None:
            names.append(model.__tablename__)
            continue
        col = _expr_column(expr)
        if col is not None:
            names.append(col[1])
            continue
        name = getattr(expr, "name", None)
        if isinstance(name, str) and name.isidentifier():
            names.append(name)
        else:
            names.append(f"col_{index}")
    return names


def _make_result(entities, values):
    if len(entities) == 1:
        return values[0]
    return ResultRow(values, _entity_names(entities))


def _order_specs(order_exprs):
    specs = []
    for expr in order_exprs:
        direction = "asc"
        inner = expr
        if isinstance(expr, UnaryExpression) and expr.modifier in (
            operators.desc_op, operators.asc_op
        ):
            inner = expr.element
            if expr.modifier is operators.desc_op:
                direction = "desc"
        specs.append((inner, direction))
    return specs


def _make_sort_key(rows, order_specs):
    directions = [direction for _, direction in order_specs]

    def compare(left_row, right_row):
        left_keys = left_row[1]
        right_keys = right_row[1]
        for index, direction in enumerate(directions):
            result = _compare_values(left_keys[index], right_keys[index])
            if result:
                return -result if direction == "desc" else result
        return 0

    return functools.cmp_to_key(compare)



class RestObject:
    """Объект строки из PostgREST с ленивой загрузкой связей."""

    def __init__(self, session, model, data: dict):
        object.__setattr__(self, "_session", session)
        object.__setattr__(self, "_model", model)
        object.__setattr__(self, "_original", dict(data))
        for key, value in data.items():
            object.__setattr__(self, key, value)
        session._register_loaded(self)

    def __getattr__(self, name):
        session = self.__dict__.get("_session")
        model = self.__dict__.get("_model")
        if session is not None and model is not None and name in _relationships(model):
            value = session._load_relationship(self, model, name)
            object.__setattr__(self, name, value)
            return value
        raise AttributeError(name)

    def keys(self):
        return list(_columns(self._model).keys())

    def __getitem__(self, key):
        return getattr(self, key)

    def __repr__(self):
        pk = _primary_key(self._model)
        key = getattr(self, pk[0], None) if pk else None
        return f"<{self._model.__name__} id={key}>"


def _get_value(obj, name):
    try:
        return getattr(obj, name)
    except AttributeError:
        return None


class SupabaseSession:
    """SQLAlchemy-подобная сессия поверх PostgREST."""

    def __init__(self):
        self._pending_new = []
        self._pending_delete = []
        self._loaded = []
        self._loaded_ids = set()
        self._persisted = []  # (obj, model, snapshot)

    def query(self, *entities):
        return RestQuery(self, entities)

    def add(self, obj):
        if obj not in self._pending_new:
            self._pending_new.append(obj)

    def delete(self, obj):
        if obj not in self._pending_delete:
            self._pending_delete.append(obj)

    def flush(self):
        self._flush_inserts()
        self._flush_updates()
        self._flush_deletes()

    def commit(self):
        self.flush()

    def rollback(self):
        for obj in self._loaded:
            for key, value in list(obj._original.items()):
                object.__setattr__(obj, key, value)
        for obj, model, snapshot in self._persisted:
            for key, value in snapshot.items():
                try:
                    setattr(obj, key, value)
                except Exception:
                    pass
        self._pending_new.clear()
        self._pending_delete.clear()

    def close(self):
        pass

    def refresh(self, obj):
        model = _model_of(obj)
        columns = _columns(model)
        pk_names = _primary_key(model)
        pk_name = pk_names[0]
        pk_value = _get_value(obj, pk_name)
        params = [("select", "*"), (pk_name, f"eq.{_rest_scalar(pk_value)}"), ("limit", "1")]
        rows = _request("GET", model.__tablename__, params=params) or []
        if not rows:
            return obj
        data = _hydrate_row(model, rows[0])
        if isinstance(obj, RestObject):
            for key, value in data.items():
                object.__setattr__(obj, key, value)
            object.__setattr__(obj, "_original", dict(data))
        else:
            for key, value in data.items():
                setattr(obj, key, value)
            self._update_model_snapshot(obj, model)
            self._populate_refreshed_relationships(obj, model)
        return obj

    def _register_loaded(self, obj):
        key = id(obj)
        if key not in self._loaded_ids:
            self._loaded_ids.add(key)
            self._loaded.append(obj)

    def _update_model_snapshot(self, obj, model):
        snapshot = {
            name: _get_value(obj, name)
            for name in _columns(model)
        }
        for index, (existing, existing_model, _) in enumerate(self._persisted):
            if existing is obj:
                self._persisted[index] = (obj, model, snapshot)
                return
        self._persisted.append((obj, model, snapshot))

    def _populate_refreshed_relationships(self, obj, model):
        table = model.__tablename__
        if table == "quizzes":
            _, target_model, rows = self._fetch_related(obj, model, "questions")
            obj.questions = [self._sa_object_from_data(target_model, row) for row in rows]
        elif table == "variants":
            _, target_model, rows = self._fetch_related(obj, model, "variant_tasks")
            items = []
            for row in rows:
                vt = self._sa_object_from_data(target_model, row)
                _, task_model, task_rows = self._fetch_related(vt, target_model, "task")
                vt.task = (
                    self._sa_object_from_data(task_model, task_rows[0])
                    if task_rows else None
                )
                items.append(vt)
            obj.variant_tasks = items
        elif table == "practice_sessions":
            _, target_model, rows = self._fetch_related(obj, model, "practice_tasks")
            items = []
            for row in rows:
                pt = self._sa_object_from_data(target_model, row)
                _, task_model, task_rows = self._fetch_related(pt, target_model, "task")
                pt.task = (
                    self._sa_object_from_data(task_model, task_rows[0])
                    if task_rows else None
                )
                items.append(pt)
            obj.practice_tasks = items
        elif table == "assigned_tests" and "quiz" in _relationships(model):
            _, quiz_model, rows = self._fetch_related(obj, model, "quiz")
            if rows:
                quiz = self._sa_object_from_data(quiz_model, rows[0])
                self._populate_refreshed_relationships(quiz, quiz_model)
                obj.quiz = quiz
            else:
                obj.quiz = None

    @staticmethod
    def _sa_object_from_data(model, data):
        obj = model()
        for key, value in data.items():
            setattr(obj, key, value)
        return obj

    def _fetch_related(self, source, source_model, rel_name):
        rel = _relationships(source_model)[rel_name]
        target_model = rel.mapper.class_
        pairs = list(rel.local_remote_pairs)
        if not pairs:
            return rel, target_model, []
        local_col, remote_col = pairs[0]
        local_value = _get_value(source, local_col.name)
        if local_value is None:
            return rel, target_model, []

        params = [
            ("select", "*"),
            (remote_col.name, f"eq.{_rest_scalar(local_value)}"),
        ]
        pk_names = _primary_key(target_model)
        if pk_names:
            params.append(("order", f"{pk_names[0]}.asc"))

        rows = _fetch_paged(target_model.__tablename__, params)
        return rel, target_model, [_hydrate_row(target_model, row) for row in rows]

    def _load_relationship(self, source, source_model, rel_name):
        rel, target_model, row_data = self._fetch_related(source, source_model, rel_name)
        objects = [
            RestObject(self, target_model, data)
            for data in row_data
        ]
        if rel.uselist:
            return objects
        return objects[0] if objects else None

    def _flush_inserts(self):
        pending = list(self._pending_new)
        for obj in pending:
            model = _model_of(obj)
            payload = {}
            columns = _columns(model)
            pk_names = _primary_key(model)
            for name, col in columns.items():
                value = _get_value(obj, name)
                if value is None and col.default is not None:
                    value = _default_value(col)
                if name in pk_names and value is None:
                    continue
                payload[name] = _serialize_value(col, value)
            result = _request(
                "POST", model.__tablename__,
                json_body=[payload],
                prefer="return=representation",
            )
            row = result[0] if isinstance(result, list) and result else result
            if row:
                data = _hydrate_row(model, row)
                for name, value in data.items():
                    setattr(obj, name, value)
            snapshot = {name: _get_value(obj, name) for name in columns}
            self._persisted.append((obj, model, snapshot))
        self._pending_new.clear()

    def _flush_updates(self):
        deleting = {id(obj) for obj in self._pending_delete}
        for obj in list(self._loaded):
            if id(obj) in deleting:
                continue
            model = obj._model
            columns = _columns(model)
            pk_names = _primary_key(model)
            if not pk_names:
                continue
            pk_name = pk_names[0]
            changes = {}
            for name, col in columns.items():
                current = getattr(obj, name, None)
                if current != obj._original.get(name):
                    changes[name] = _serialize_value(col, current)
            if not changes:
                continue
            pk_value = _get_value(obj, pk_name)
            _request(
                "PATCH", model.__tablename__,
                params=[(pk_name, f"eq.{_rest_scalar(pk_value)}")],
                json_body=changes,
                prefer="return=minimal",
            )
            object.__setattr__(obj, "_original", {
                name: getattr(obj, name, None) for name in columns
            })

        for obj, model, snapshot in list(self._persisted):
            if id(obj) in deleting:
                continue
            columns = _columns(model)
            pk_names = _primary_key(model)
            if not pk_names:
                continue
            pk_name = pk_names[0]
            changes = {}
            for name, col in columns.items():
                current = _get_value(obj, name)
                if current != snapshot.get(name):
                    changes[name] = _serialize_value(col, current)
            if not changes:
                continue
            pk_value = _get_value(obj, pk_name)
            _request(
                "PATCH", model.__tablename__,
                params=[(pk_name, f"eq.{_rest_scalar(pk_value)}")],
                json_body=changes,
                prefer="return=minimal",
            )
            new_snapshot = {name: _get_value(obj, name) for name in columns}
            for index, (existing, _, _) in enumerate(self._persisted):
                if existing is obj:
                    self._persisted[index] = (obj, model, new_snapshot)
                    break

    def _forget_obj(self, obj):
        self._loaded = [item for item in self._loaded if item is not obj]
        self._loaded_ids.discard(id(obj))
        self._persisted = [
            item for item in self._persisted if item[0] is not obj
        ]

    def _flush_deletes(self):
        pending = list(self._pending_delete)
        for obj in pending:
            if obj in self._pending_new:
                self._pending_new.remove(obj)
                continue
            self._delete_object(obj)
            self._forget_obj(obj)
        self._pending_delete.clear()

    def _delete_object(self, obj):
        model = _model_of(obj)
        for rel_name, rel in _relationships(model).items():
            cascade = rel.cascade or ()
            if "delete" not in cascade and "delete-orphan" not in cascade:
                continue
            children = self._load_relationship(obj, model, rel_name)
            if rel.uselist:
                for child in children or []:
                    self._delete_object(child)
                    self._forget_obj(child)
            elif children is not None:
                self._delete_object(children)
                self._forget_obj(children)

        pk_names = _primary_key(model)
        if not pk_names:
            return
        pk_name = pk_names[0]
        pk_value = _get_value(obj, pk_name)
        if pk_value is None:
            return
        _request(
            "DELETE", model.__tablename__,
            params=[(pk_name, f"eq.{_rest_scalar(pk_value)}")],
            prefer="return=minimal",
        )


def _model_of(obj):
    if isinstance(obj, RestObject):
        return obj._model
    if isinstance(obj, type) and hasattr(obj, "__table__"):
        return obj
    model = type(obj)
    if hasattr(model, "__table__"):
        return model
    try:
        return object_mapper(obj).class_
    except Exception as exc:
        raise DatabaseError(f"Не удалось определить модель для {obj!r}") from exc


def _literal_value(expr):
    if isinstance(expr, BindParameter):
        return expr.value
    if isinstance(expr, Null):
        return None
    if isinstance(expr, True_):
        return True
    if isinstance(expr, False_):
        return False
    if hasattr(expr, "value") and not hasattr(expr, "table"):
        return expr.value
    return expr


def _flatten_and(expr):
    if isinstance(expr, BooleanClauseList) and expr.operator is operators.and_:
        result = []
        for clause in expr.clauses:
            result.extend(_flatten_and(clause))
        return result
    if isinstance(expr, BinaryExpression) and expr.operator is operators.and_:
        return _flatten_and(expr.left) + _flatten_and(expr.right)
    return [expr]


def _clause_to_rest(clause):
    """Вернуть (table, param) для простого фильтра или (table, None) при пустом IN."""
    if not isinstance(clause, BinaryExpression):
        return None
    col = _expr_column(clause.left)
    if col is None:
        return None
    table, column_name = col
    if _expr_tables(clause.right):
        return None
    op = clause.operator
    right_raw = _literal_value(clause.right)
    if isinstance(right_raw, (ClauseList, Function, Case, BinaryExpression)):
        return None

    if op is operators.eq:
        if right_raw is None:
            return table, (column_name, "is.null")
        return table, (column_name, f"eq.{_rest_scalar(right_raw)}")
    if op is operators.ne:
        if right_raw is None:
            return table, (column_name, "not.is.null")
        return table, (column_name, f"neq.{_rest_scalar(right_raw)}")
    if op is operators.lt:
        return table, (column_name, f"lt.{_rest_scalar(right_raw)}")
    if op is operators.le:
        return table, (column_name, f"lte.{_rest_scalar(right_raw)}")
    if op is operators.gt:
        return table, (column_name, f"gt.{_rest_scalar(right_raw)}")
    if op is operators.ge:
        return table, (column_name, f"gte.{_rest_scalar(right_raw)}")
    if op is operators.is_:
        if right_raw is None:
            return table, (column_name, "is.null")
        if right_raw is True:
            return table, (column_name, "is.true")
        if right_raw is False:
            return table, (column_name, "is.false")
        return None
    if op is operators.is_not:
        if right_raw is None:
            return table, (column_name, "not.is.null")
        if right_raw is True:
            return table, (column_name, "not.is.true")
        if right_raw is False:
            return table, (column_name, "not.is.false")
        return None
    if op is operators.like_op:
        return table, (column_name, f"like.{right_raw}")
    if op is operators.ilike_op:
        return table, (column_name, f"ilike.{right_raw}")
    if op is operators.in_op:
        values = list(right_raw) if right_raw is not None else []
        if not values:
            return table, None
        return table, (column_name, f"in.{_rest_in_list(values)}")
    if op is operators.not_in_op:
        values = list(right_raw) if right_raw is not None else []
        if not values:
            return table, (column_name, "not.is.null")
        return table, (column_name, f"not.in.{_rest_in_list(values)}")
    return None


def _like_to_regex(pattern: str, case_insensitive: bool):
    parts = ["^"]
    for char in pattern:
        if char == "%":
            parts.append(".*")
        elif char == "_":
            parts.append(".")
        else:
            parts.append(re.escape(char))
    parts.append("$")
    flags = re.S | (re.I if case_insensitive else 0)
    return re.compile("".join(parts), flags)


def _apply_binary_op(op, left, right):
    if op is operators.and_:
        return bool(left) and bool(right)
    if op is operators.or_:
        return bool(left) or bool(right)
    if op is operators.eq:
        if right is None:
            return left is None
        if left is None:
            return False
        return left == right
    if op is operators.ne:
        if right is None:
            return left is not None
        if left is None:
            return True
        return left != right
    if op is operators.lt:
        return left is not None and right is not None and left < right
    if op is operators.le:
        return left is not None and right is not None and left <= right
    if op is operators.gt:
        return left is not None and right is not None and left > right
    if op is operators.ge:
        return left is not None and right is not None and left >= right
    if op is operators.is_:
        if right is None:
            return left is None
        return left is right if isinstance(right, bool) else left == right
    if op is operators.is_not:
        if right is None:
            return left is not None
        return left is not right if isinstance(right, bool) else left != right
    if op is operators.in_op:
        if left is None or right is None:
            return False
        return left in right
    if op is operators.not_in_op:
        if left is None:
            return False
        if right is None:
            return True
        return left not in right
    if op is operators.like_op:
        if left is None or right is None:
            return False
        return bool(_like_to_regex(str(right), False).match(str(left)))
    if op is operators.ilike_op:
        if left is None or right is None:
            return False
        return bool(_like_to_regex(str(right), True).match(str(left)))
    if op is operators.add:
        return None if left is None or right is None else left + right
    if op is operators.sub:
        return None if left is None or right is None else left - right
    if op is operators.mul:
        return None if left is None or right is None else left * right
    if op is operators.truediv or op is getattr(operators, "div", None):
        return None if left is None or right is None else left / right
    if op is operators.mod:
        return None if left is None or right is None else left % right
    raise DatabaseError(f"Неподдерживаемая операция фильтра: {op!r}")


def _eval(expr, ctx):
    if expr is None:
        return None
    model = _expr_model(expr)
    if model is not None:
        return ctx.get(model.__tablename__)
    col = _expr_column(expr)
    if col is not None:
        table, name = col
        row = ctx.get(table)
        return None if row is None else row.get(name)
    if isinstance(expr, BindParameter):
        return expr.value
    if isinstance(expr, Null):
        return None
    if isinstance(expr, True_):
        return True
    if isinstance(expr, False_):
        return False
    if isinstance(expr, BooleanClauseList):
        values = [_eval(clause, ctx) for clause in expr.clauses]
        if expr.operator is operators.or_:
            return any(bool(value) for value in values)
        if expr.operator is operators.and_:
            return all(bool(value) for value in values)
        raise DatabaseError(f"Неподдерживаемый логический оператор: {expr.operator!r}")
    if isinstance(expr, UnaryExpression):
        if expr.modifier is operators.desc_op:
            return _eval(expr.element, ctx)
        return not bool(_eval(expr.element, ctx))
    if isinstance(expr, Grouping):
        return _eval(expr.element, ctx)
    if isinstance(expr, BinaryExpression):
        left = _eval(expr.left, ctx)
        right = _eval(expr.right, ctx)
        return _apply_binary_op(expr.operator, left, right)
    if isinstance(expr, Case):
        for when in expr.whens:
            cond, value = when
            if _eval(cond, ctx):
                return _eval(value, ctx)
        return _eval(expr.value, ctx)
    if isinstance(expr, Function):
        name = expr.name.lower()
        args = list(expr.clauses)
        if name == "lower":
            value = _eval(args[0], ctx)
            return value.lower() if isinstance(value, str) else value
        if name == "upper":
            value = _eval(args[0], ctx)
            return value.upper() if isinstance(value, str) else value
        if name == "coalesce":
            for arg in args:
                value = _eval(arg, ctx)
                if value is not None:
                    return value
            return None
        raise DatabaseError(f"Неподдерживаемая функция в выражении: {name}")
    if isinstance(expr, (str, int, float, bool, datetime, date)) or expr is None:
        return expr
    raise DatabaseError(f"Неподдерживаемое выражение: {expr!r}")


_AGGREGATES = {"count", "sum", "avg", "min", "max"}


def _contains_aggregate(expr) -> bool:
    if expr is None:
        return False
    if isinstance(expr, Function):
        if expr.name.lower() in _AGGREGATES:
            return True
        return any(_contains_aggregate(clause) for clause in expr.clauses)
    if isinstance(expr, BinaryExpression):
        return _contains_aggregate(expr.left) or _contains_aggregate(expr.right)
    if isinstance(expr, UnaryExpression):
        return _contains_aggregate(expr.element)
    if isinstance(expr, Grouping):
        return _contains_aggregate(expr.element)
    if isinstance(expr, Case):
        for when in expr.whens:
            if _contains_aggregate(when[0]) or _contains_aggregate(when[1]):
                return True
        return _contains_aggregate(expr.value)
    if isinstance(expr, BooleanClauseList):
        return any(_contains_aggregate(clause) for clause in expr.clauses)
    return False


def _aggregate_value(expr, rows):
    name = expr.name.lower()
    args = list(expr.clauses)
    if name == "count":
        if not args or (len(args) == 1 and str(args[0]) == "*"):
            return len(rows)
        arg = args[0]
        if isinstance(arg, Function) and arg.name.lower() == "distinct":
            inner = list(arg.clauses)[0]
            values = {_eval(inner, ctx) for ctx in rows}
            values.discard(None)
            return len(values)
        values = [_eval(arg, ctx) for ctx in rows]
        return sum(1 for value in values if value is not None)
    values = [_eval(args[0], ctx) for ctx in rows]
    values = [value for value in values if value is not None]
    if not values:
        return None
    if name == "sum":
        return sum(values)
    if name == "avg":
        return sum(values) / len(values)
    if name == "min":
        return min(values)
    if name == "max":
        return max(values)
    raise DatabaseError(f"Неподдерживаемая агрегатная функция: {name}")


def _eval_agg(expr, rows, first_ctx):
    if expr is None:
        return None
    if isinstance(expr, Function) and expr.name.lower() in _AGGREGATES:
        return _aggregate_value(expr, rows)
    if _contains_aggregate(expr):
        if isinstance(expr, BinaryExpression):
            left = _eval_agg(expr.left, rows, first_ctx)
            right = _eval_agg(expr.right, rows, first_ctx)
            return _apply_binary_op(expr.operator, left, right)
        if isinstance(expr, UnaryExpression):
            return _eval_agg(expr.element, rows, first_ctx)
        if isinstance(expr, Grouping):
            return _eval_agg(expr.element, rows, first_ctx)
        if isinstance(expr, Case):
            for when in expr.whens:
                if _eval_agg(when[0], rows, first_ctx):
                    return _eval_agg(when[1], rows, first_ctx)
            return _eval_agg(expr.value, rows, first_ctx)
    if first_ctx is None:
        return None
    return _eval(expr, first_ctx)


def _compare_values(left, right):
    if left is None and right is None:
        return 0
    if left is None:
        return -1
    if right is None:
        return 1
    try:
        if left < right:
            return -1
        if left > right:
            return 1
        return 0
    except TypeError:
        left_s, right_s = str(left), str(right)
        if left_s < right_s:
            return -1
        if left_s > right_s:
            return 1
        return 0


def _infer_primary_model(entities, filters, joins, order):
    candidates = list(entities) + list(filters) + list(order)
    for expr in candidates:
        found = []

        def collect(table, column, model):
            found.append(model or _model_of_table(table))

        _walk_expr(expr, collect)
        if found:
            return found[0]
    for model, _, _ in joins:
        return model
    raise DatabaseError("Не удалось определить таблицу запроса")


def _infer_join_condition(existing_tables, target_model):
    from app import models  # noqa: F401
    target_table = target_model.__table__
    for table_name in existing_tables:
        other_model = _model_of_table(table_name)
        other_table = other_model.__table__
        for fk in list(other_table.foreign_keys) + list(target_table.foreign_keys):
            if fk.column.table is None:
                continue
            left_table = fk.parent.table
            right_table = fk.column.table
            if {left_table.name, right_table.name} == {other_table.name, target_table.name}:
                return left_table.c[fk.parent.name] == right_table.c[fk.column.name]
    raise DatabaseError(
        f"Не удалось определить JOIN между {existing_tables} и {target_table.name}"
    )


class RestQuery:
    def __init__(self, session: SupabaseSession, entities):
        self.session = session
        self.entities = tuple(entities)
        self._filters = []
        self._joins = []
        self._order = []
        self._group = []
        self._offset = 0
        self._limit = None

    def filter(self, *criteria):
        self._filters.extend(c for c in criteria if c is not None)
        return self

    def order_by(self, *criteria):
        self._order.extend(c for c in criteria if c is not None)
        return self

    def group_by(self, *criteria):
        self._group.extend(c for c in criteria if c is not None)
        return self

    def limit(self, value):
        self._limit = value
        return self

    def offset(self, value):
        self._offset = value
        return self

    def options(self, *args, **kwargs):
        return self

    def join(self, target, onclause=None, isouter=False):
        model = target if isinstance(target, type) else getattr(target, "class_", None)
        if model is None or not hasattr(model, "__table__"):
            raise DatabaseError(f"Неподдерживаемый JOIN target: {target!r}")
        self._joins.append((model, onclause, isouter))
        return self

    def outerjoin(self, target, onclause=None):
        return self.join(target, onclause, isouter=True)

    def all(self):
        return self._execute()

    def first(self):
        old_limit = self._limit
        self._limit = 1
        try:
            results = self._execute()
        finally:
            self._limit = old_limit
        return results[0] if results else None

    def count(self):
        return len(self._execute())

    def scalar(self):
        results = self._execute()
        if not results:
            return None
        first = results[0]
        if isinstance(first, tuple):
            return first[0] if first else None
        return first

    def __iter__(self):
        for row in self._execute():
            if isinstance(row, tuple) and len(row) == 1:
                yield row[0]
            else:
                yield row

    def _primary_model(self):
        return _infer_primary_model(self.entities, self._filters, self._joins, self._order)

    def _matching_pk_values(self):
        model = self._primary_model()
        pk_names = _primary_key(model)
        if not pk_names:
            return []
        sub = RestQuery(self.session, (model,))
        sub._filters = list(self._filters)
        sub._joins = list(self._joins)
        objects = sub._execute()
        values = []
        for obj in objects:
            if obj is None:
                continue
            value = _get_value(obj, pk_names[0])
            if value is not None:
                values.append(value)
        return values

    def delete(self, synchronize_session=False):
        model = self._primary_model()
        pk_name = _primary_key(model)[0]
        values = self._matching_pk_values()
        if not values:
            return 0
        for start in range(0, len(values), 100):
            chunk = values[start:start + 100]
            _request(
                "DELETE", model.__tablename__,
                params=[(pk_name, f"in.{_rest_in_list(chunk)}")],
                prefer="return=minimal",
            )
        return len(values)

    def update(self, values, synchronize_session=False):
        model = self._primary_model()
        columns = _columns(model)
        pk_name = _primary_key(model)[0]
        matching = self._matching_pk_values()
        if not matching:
            return 0
        payload = {}
        for key, value in values.items():
            col = columns.get(key)
            if col is None:
                payload[key] = value
            else:
                payload[key] = _serialize_value(col, value)
        for start in range(0, len(matching), 100):
            chunk = matching[start:start + 100]
            _request(
                "PATCH", model.__tablename__,
                params=[(pk_name, f"in.{_rest_in_list(chunk)}")],
                json_body=payload,
                prefer="return=minimal",
            )
        return len(matching)

    def _prepare(self):
        primary = self._primary_model()
        primary_table = primary.__tablename__
        tables_in_order = [primary]
        existing_names = {primary_table}
        joins = []
        for target_model, onclause, isouter in self._joins:
            target_table = target_model.__tablename__
            if onclause is None:
                onclause = _infer_join_condition(existing_names, target_model)
            joins.append((target_model, onclause, isouter))
            tables_in_order.append(target_model)
            existing_names.add(target_table)

        join_conditions = [cond for _, cond, _ in joins]
        all_exprs = (
            list(self.entities) + list(self._filters) + list(self._order)
            + list(self._group) + join_conditions
        )
        needed, full = _collect_columns(all_exprs, existing_names)

        pushdown: dict[str, list] = {name: [] for name in existing_names}
        all_filters_pushed = True
        for raw_filter in self._filters:
            for clause in _flatten_and(raw_filter):
                converted = _clause_to_rest(clause)
                if converted is None:
                    all_filters_pushed = False
                    continue
                table, param = converted
                if table not in pushdown:
                    all_filters_pushed = False
                    continue
                if param is None:
                    pushdown[table] = None
                    continue
                if pushdown[table] is None:
                    continue
                pushdown[table].append(param)

        has_aggregates = bool(self._group) or any(
            _contains_aggregate(expr) for expr in self.entities
        )
        order_specs = _order_specs(self._order)
        server_paginated = False
        server_order_param = None
        if (
            len(tables_in_order) == 1
            and not has_aggregates
            and all_filters_pushed
            and (self._limit is not None or self._offset)
        ):
            order_parts = []
            order_ok = True
            for inner, direction in order_specs:
                col = _expr_column(inner)
                if col is None or col[0] != primary_table:
                    order_ok = False
                    break
                order_parts.append(f"{col[1]}.{direction}")
            if order_ok and not order_parts:
                pk_names = _primary_key(primary)
                if pk_names:
                    order_parts.append(f"{pk_names[0]}.asc")
            if order_ok:
                server_paginated = True
                if order_parts:
                    server_order_param = ",".join(order_parts)

        fetched: dict[str, list] = {}
        for model in tables_in_order:
            table = model.__tablename__
            if pushdown[table] is None:
                fetched[table] = []
                continue
            projection = "*"
            if table not in full:
                cols = set(needed.get(table, set()))
                pk_names = _primary_key(model)
                if pk_names:
                    cols.add(pk_names[0])
                if cols:
                    projection = ",".join(sorted(cols))
            params = [("select", projection)]
            if pushdown[table]:
                params.extend(pushdown[table])
            pk_names = _primary_key(model)
            if table == primary_table and server_order_param:
                params.append(("order", server_order_param))
            elif pk_names:
                params.append(("order", f"{pk_names[0]}.asc"))
            if table == primary_table and server_paginated:
                if self._limit is not None:
                    params.append(("limit", str(self._limit)))
                if self._offset:
                    params.append(("offset", str(self._offset)))
            rows = _fetch_paged(table, params)
            fetched[table] = [_hydrate_row(model, row) for row in rows]

        contexts = [{primary_table: row} for row in fetched[primary_table]]
        for target_model, condition, isouter in joins:
            target_table = target_model.__tablename__
            target_rows = fetched[target_table]
            new_contexts = []
            for ctx in contexts:
                matched = False
                for target_row in target_rows:
                    candidate = dict(ctx)
                    candidate[target_table] = target_row
                    if _eval(condition, candidate):
                        new_contexts.append(candidate)
                        matched = True
                if not matched and isouter:
                    candidate = dict(ctx)
                    candidate[target_table] = None
                    new_contexts.append(candidate)
            contexts = new_contexts

        contexts = [
            ctx for ctx in contexts
            if all(_eval(expr, ctx) for expr in self._filters)
        ]
        return primary, joins, contexts, server_paginated

    def _execute(self):
        primary, joins, contexts, server_paginated = self._prepare()
        has_aggregates = bool(self._group) or any(
            _contains_aggregate(expr) for expr in self.entities
        )
        order_specs = _order_specs(self._order)

        if has_aggregates:
            groups: dict[tuple, list[dict]] = {}
            for ctx in contexts:
                if self._group:
                    key = tuple(_eval(expr, ctx) for expr in self._group)
                else:
                    key = ()
                groups.setdefault(key, []).append(ctx)
            if not groups and not self._group:
                groups[()] = []

            rows = []
            for group_rows in groups.values():
                first_ctx = group_rows[0] if group_rows else None
                values = [
                    _eval_agg(expr, group_rows, first_ctx)
                    for expr in self.entities
                ]
                result = _make_result(self.entities, values)
                order_keys = [
                    _eval_agg(inner, group_rows, first_ctx)
                    for inner, _ in order_specs
                ]
                rows.append((result, order_keys))
            if order_specs:
                rows.sort(key=_make_sort_key(rows, order_specs))
            results = [row[0] for row in rows]
        else:
            rows = []
            for ctx in contexts:
                values = []
                for expr in self.entities:
                    model = _expr_model(expr)
                    if model is not None:
                        table = model.__tablename__
                        row_data = ctx.get(table)
                        values.append(
                            None if row_data is None
                            else RestObject(self.session, model, row_data)
                        )
                    else:
                        values.append(_eval(expr, ctx))
                result = _make_result(self.entities, values)
                order_keys = [_eval(inner, ctx) for inner, _ in order_specs]
                rows.append((result, order_keys))
            if order_specs:
                rows.sort(key=_make_sort_key(rows, order_specs))
            results = [row[0] for row in rows]

        if server_paginated:
            return results
        start = self._offset or 0
        if self._limit is not None:
            results = results[start:start + self._limit]
        elif start:
            results = results[start:]
        return results

