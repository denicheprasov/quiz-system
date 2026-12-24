from fastapi import FastAPI, Request, Depends, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.limiter import limiter, rate_limit
from app.database import engine, Base, get_db
from app.routes import auth, quizzes, bank, variants, student, groups
from app.auth import get_current_user, get_user_from_request, get_display_name, greeting
from app import models
from app.utils import answer_status
from sqlalchemy.orm import Session, joinedload
from contextlib import asynccontextmanager
from typing import Optional
import logging
import os
import secrets

from sqlalchemy import func, case, inspect, text

logger = logging.getLogger(__name__)

# Колонки, добавленные в моделях после первого релиза. Ключ - таблица,
# значение - {колонка: DDL}. DDL использует типы, совместимые с SQLite.
_COLUMN_MIGRATIONS = {
    "users": {
        "last_name": "VARCHAR(100)",
        "first_name": "VARCHAR(100)",
        "patronymic": "VARCHAR(100)",
    },
    "variant_assignments": {
        "score": "INTEGER DEFAULT 0",
        "total": "INTEGER DEFAULT 0",
        "results": "JSON",
        "due_date": "TIMESTAMP",
        "completed_at": "TIMESTAMP",
    },
    "task_bank": {
        "file_url": "VARCHAR(500)",
    },
}

# Индексы для часто фильтруемых колонок. Создаются идемпотентно, чтобы
# существующие базы (созданные до добавления index=True в моделях) тоже
# получили ускорение без ручной миграции.
_INDEXES = [
    ("ix_task_bank_task_number", "task_bank", "task_number", False),
    ("ix_task_bank_source_file", "task_bank", "source_file", False),
    ("ix_questions_quiz_id", "questions", "quiz_id", False),
    ("ix_variant_tasks_variant_id", "variant_tasks", "variant_id", False),
    ("ix_variant_tasks_task_bank_id", "variant_tasks", "task_bank_id", False),
    ("ix_variant_assignments_variant_id", "variant_assignments", "variant_id", False),
    ("ix_variant_assignments_student_id", "variant_assignments", "student_id", False),
    ("ix_variant_assignments_assigned_by", "variant_assignments", "assigned_by", False),
    ("ix_group_members_group_id", "group_members", "group_id", False),
    ("ix_group_members_student_id", "group_members", "student_id", False),
    ("ix_practice_tasks_session_id", "practice_tasks", "session_id", False),
    ("ix_practice_tasks_task_bank_id", "practice_tasks", "task_bank_id", False),
    ("ix_practice_sessions_user_id", "practice_sessions", "user_id", False),
    ("ix_results_user_id", "results", "user_id", False),
    ("ix_results_quiz_id", "results", "quiz_id", False),
    ("ix_quizzes_created_by", "quizzes", "created_by", False),
    ("ix_variants_created_by", "variants", "created_by", False),
    ("ix_assigned_tests_user_id", "assigned_tests", "user_id", False),
    ("ix_assigned_tests_quiz_id", "assigned_tests", "quiz_id", False),
    ("ix_student_groups_created_by", "student_groups", "created_by", False),
    ("ix_student_groups_invite_code", "student_groups", "invite_code", True),
]

# Расширение длины legacy-колонок. Поддерживается только PostgreSQL.
_TYPE_WIDENINGS = [
    ("task_bank", "correct_answer"),
    ("task_bank", "image_url"),
    ("task_bank", "file_url"),
]


def _run_startup_migrations():
    """Идемпотентно приводит схему БД в актуальное состояние.

    Создаёт отсутствующие таблицы и добавляет новые колонки. В отличие от
    прежнего набора ``try/except: pass``, ошибки логируются, а не глотаются.
    """
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        logger.error("Failed to create tables: %s", e)
        return

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    for table, columns in _COLUMN_MIGRATIONS.items():
        if table not in existing_tables:
            continue
        existing_columns = {c["name"] for c in inspector.get_columns(table)}
        for column, ddl in columns.items():
            if column in existing_columns:
                continue
            try:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
                    logger.info("Added column %s.%s", table, column)
            except Exception as e:
                logger.warning("Could not add column %s.%s: %s", table, column, e)

    if engine.dialect.name == "postgresql":
        for table, column in _TYPE_WIDENINGS:
            try:
                with engine.begin() as conn:
                    conn.execute(text(
                        f"ALTER TABLE {table} ALTER COLUMN {column} TYPE TEXT USING {column}::text"
                    ))
            except Exception as e:
                logger.warning("Could not widen %s.%s: %s", table, column, e)

    for name, table, column, unique in _INDEXES:
        if table not in existing_tables:
            continue
        unique_sql = "UNIQUE " if unique else ""
        try:
            with engine.begin() as conn:
                conn.execute(text(
                    f"CREATE {unique_sql}INDEX IF NOT EXISTS {name} ON {table} ({column})"
                ))
        except Exception as e:
            logger.warning("Could not create index %s: %s", name, e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.supabase_rest import supabase_enabled

    if not supabase_enabled():
        _run_startup_migrations()
    yield


app = FastAPI(title="Quiz App", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

templates = Jinja2Templates(directory="app/templates")
templates.env.globals["display_name"] = lambda u: (
    " ".join(p for p in [u.last_name or "", u.first_name or "", u.patronymic or ""] if p).strip() or u.username
)
templates.env.globals["greeting"] = greeting

ALLOWED_ORIGINS = ["http://localhost:8000", "http://127.0.0.1:8000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(quizzes.router)
app.include_router(bank.router)
app.include_router(variants.router)
app.include_router(student.router)
app.include_router(groups.router)

UPLOAD_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads"))
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ===== ВЕБ-СТРАНИЦЫ =====


@app.get("/", response_class=HTMLResponse)
async def home(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)
    return templates.TemplateResponse("index.html", {"request": request, "user": user})


@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, next: str = ""):
    return templates.TemplateResponse("login.html", {"request": request, "next": next})


@app.get("/profile", response_class=HTMLResponse)
async def profile_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)
    if not user:
        return RedirectResponse(url="/login")
    return templates.TemplateResponse("profile.html", {"request": request, "user": user})


@app.post("/profile/update")
def update_profile(
    last_name: str = Form(""),
    first_name: str = Form(""),
    patronymic: str = Form(""),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    current_user.last_name = last_name or None
    current_user.first_name = first_name or None
    current_user.patronymic = patronymic or None
    db.commit()
    return {"message": "Profile updated"}


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard_redirect(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user:
        return RedirectResponse(url="/login")

    if user.is_teacher:
        return RedirectResponse(url="/admin")
    else:
        return RedirectResponse(url="/student/dashboard")


@app.get("/teacher/dashboard", response_class=HTMLResponse)
async def teacher_dashboard(request: Request, db: Session = Depends(get_db)):
    return RedirectResponse(url="/admin")


@app.get("/teacher/stats", response_class=HTMLResponse)
async def teacher_stats_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)
    if not user or not user.is_teacher:
        return RedirectResponse(url="/login")
    return templates.TemplateResponse("teacher_stats.html", {"request": request, "user": user})


@app.get("/api/teacher/stats")
def get_teacher_stats(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)

    # Статистика по номерам заданий: один join вместо запроса на каждое задание
    difficulty_rows = db.query(
        models.TaskBank.task_number,
        func.count(models.PracticeTask.id),
        func.sum(case((models.PracticeTask.is_correct == True, 1), else_=0)),
    ).join(
        models.PracticeTask, models.PracticeTask.task_bank_id == models.TaskBank.id
    ).filter(
        models.PracticeTask.answered_at.isnot(None)
    ).group_by(models.TaskBank.task_number).all()

    task_difficulty = [
        {
            "number": number,
            "total": total or 0,
            "correct": correct or 0,
            "percent": round((correct or 0) / total * 100) if total else 0,
        }
        for number, total, correct in sorted(difficulty_rows, key=lambda row: row[0])
    ]

    # Статистика по вариантам (средний балл)
    variant_stats_raw = db.query(
        models.VariantAssignment.student_id,
        models.VariantAssignment.score,
        models.VariantAssignment.total,
    ).filter(
        models.VariantAssignment.status == "completed",
        models.VariantAssignment.total > 0,
    ).all()

    variant_scores = [{"score": v.score, "total": v.total, "percent": round(v.score / v.total * 100)} for v in variant_stats_raw]

    avg_variant_percent = round(sum(v["percent"] for v in variant_scores) / len(variant_scores)) if variant_scores else 0

    # Статистика по ученикам: агрегаты по всем ученикам сразу
    students_raw = db.query(models.User).filter(models.User.is_teacher == False).all()

    per_student_variants = db.query(
        models.VariantAssignment.student_id,
        func.avg(models.VariantAssignment.score * 100.0 / models.VariantAssignment.total),
        func.count(models.VariantAssignment.id),
    ).filter(
        models.VariantAssignment.status == "completed",
        models.VariantAssignment.total > 0,
    ).group_by(models.VariantAssignment.student_id).all()

    variant_stats_by_student = {
        student_id: (round(float(avg or 0)), count)
        for student_id, avg, count in per_student_variants
    }

    practice_correct_rows = db.query(
        models.PracticeSession.user_id,
        func.count(models.PracticeTask.id),
    ).join(
        models.PracticeTask, models.PracticeTask.session_id == models.PracticeSession.id
    ).filter(
        models.PracticeTask.is_correct == True
    ).group_by(models.PracticeSession.user_id).all()

    practice_correct_by_student = dict(practice_correct_rows)

    students = []
    for s in students_raw:
        avg, variants_done = variant_stats_by_student.get(s.id, (0, 0))
        students.append({
            "id": s.id,
            "display_name": get_display_name(s),
            "avg_percent": avg,
            "variants_done": variants_done,
            "practice_correct": practice_correct_by_student.get(s.id, 0),
        })

    students.sort(key=lambda x: x["avg_percent"], reverse=True)

    return {
        "task_difficulty": task_difficulty,
        "variant_scores": variant_scores,
        "avg_variant_percent": avg_variant_percent,
        "students": students,
        "total_students": len(students_raw),
        "total_variants_completed": len(variant_scores),
    }


@app.get("/api/teacher/variant-results")
def get_teacher_variant_results(
    student_id: Optional[int] = None,
    variant_id: Optional[int] = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Статистика решённых вариантов: по каждому заданию верно/неверно/пропущено."""
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)

    query = (
        db.query(models.VariantAssignment)
        .options(
            joinedload(models.VariantAssignment.student),
            joinedload(models.VariantAssignment.variant),
        )
        .filter(
            models.VariantAssignment.status == "completed",
            models.VariantAssignment.results.isnot(None),
        )
    )
    if student_id:
        query = query.filter(models.VariantAssignment.student_id == student_id)
    if variant_id:
        query = query.filter(models.VariantAssignment.variant_id == variant_id)

    assignments = query.order_by(models.VariantAssignment.id.desc()).limit(limit).all()

    results = []
    for va in assignments:
        counts = {"correct": 0, "incorrect": 0, "skipped": 0}
        tasks = []
        for r in va.results or []:
            status = answer_status(r)
            counts[status] += 1
            tasks.append({
                "order_number": r.get("order_number"),
                "task_number": r.get("task_number"),
                "status": status,
                "user_answer": r.get("user_answer", ""),
                "correct_answer": r.get("correct_answer", ""),
            })
        tasks.sort(key=lambda item: (item["order_number"] is None, item["order_number"]))
        results.append({
            "assignment_id": va.id,
            "student_id": va.student_id,
            "student_name": get_display_name(va.student) if va.student else "",
            "variant_id": va.variant_id,
            "variant_title": va.variant.title if va.variant else "Вариант",
            "score": va.score or 0,
            "total": va.total or 0,
            "completed_at": (
                va.completed_at.isoformat()
                if va.completed_at
                else (va.assigned_at.isoformat() if va.assigned_at else None)
            ),
            "counts": counts,
            "tasks": tasks,
        })

    return {"results": results, "total": len(results)}


@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user or not user.is_teacher:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse("admin.html", {"request": request, "user": user})


@app.get("/bank", response_class=HTMLResponse)
async def bank_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user or not user.is_teacher:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse("bank.html", {"request": request, "user": user})


@app.get("/import", response_class=HTMLResponse)
async def import_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user or not user.is_teacher:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse("import.html", {"request": request, "user": user})


@app.get("/variant-builder", response_class=HTMLResponse)
async def variant_builder_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user or not user.is_teacher:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse(
        "variant_builder.html", {"request": request, "user": user}
    )


@app.get("/create-quiz", response_class=HTMLResponse)
async def create_quiz_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user or not user.is_teacher:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse(
        "create_quiz.html", {"request": request, "user": user}
    )


# ===== СТРАНИЦЫ ДЛЯ УЧЕНИКА =====


@app.get("/student/dashboard", response_class=HTMLResponse)
async def student_dashboard_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse(
        "student_dashboard.html", {"request": request, "user": user}
    )


@app.get("/student/bank", response_class=HTMLResponse)
async def student_bank_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse(
        "student_bank.html", {"request": request, "user": user}
    )


@app.get("/student/practice", response_class=HTMLResponse)
async def student_practice_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse(
        "practice.html", {"request": request, "user": user}
    )


@app.get("/student/generate", response_class=HTMLResponse)
async def student_generate_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)
    if not user:
        return RedirectResponse(url="/login")
    return templates.TemplateResponse(
        "student_generate.html", {"request": request, "user": user}
    )


@app.get("/student/variant/{variant_id}", response_class=HTMLResponse)
async def student_take_variant_page(request: Request, variant_id: int, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)
    if not user:
        return RedirectResponse(url="/login")
    return templates.TemplateResponse(
        "take_variant.html", {"request": request, "user": user, "variant_id": variant_id}
   )


@app.get("/student/history", response_class=HTMLResponse)
async def student_history_page(request: Request, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse(
        "student_history.html", {"request": request, "user": user}
    )


# ===== ОБЩИЕ СТРАНИЦЫ =====


@app.get("/take-quiz/{quiz_id}", response_class=HTMLResponse)
async def take_quiz_page(request: Request, quiz_id: int, db: Session = Depends(get_db)):
    user = get_user_from_request(request, db)

    if not user:
        return RedirectResponse(url="/login")

    return templates.TemplateResponse(
        "take_quiz.html", {"request": request, "user": user, "quiz_id": quiz_id}
    )


@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/")
    response.delete_cookie("access_token", path="/")
    return response


UPLOAD_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


@app.post("/upload")
@rate_limit("20/minute")
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    current_user: models.User = Depends(get_current_user),
):
    if not current_user.is_teacher:
        raise HTTPException(status_code=403, detail="Only teachers can upload files")

    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in UPLOAD_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"File type {ext} not allowed")

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File too large (max 10 MB)")

    filename = f"{os.urandom(8).hex()}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)

    with open(filepath, "wb") as f:
        f.write(content)

    return {"url": f"/uploads/{filename}", "filename": filename}


PROMOTE_SECRET = os.environ.get("PROMOTE_SECRET")


@app.post("/admin/promote")
@rate_limit("5/minute")
def promote_to_teacher(
    request: Request,
    username: str = Form(...),
    secret: str = Form(...),
    db: Session = Depends(get_db),
):
    if not PROMOTE_SECRET or not secrets.compare_digest(secret, PROMOTE_SECRET):
        raise HTTPException(status_code=403)

    user = db.query(models.User).filter(models.User.username == username).first()
    if not user:
        raise HTTPException(status_code=404)

    user.is_teacher = True
    db.commit()
    return {"message": f"User '{username}' is now a teacher"}


@app.get("/users")
def list_users(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)

    users = db.query(models.User).order_by(models.User.created_at).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "display_name": get_display_name(u),
            "is_teacher": u.is_teacher,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


@app.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)

    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")

    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404)

    created_group_ids = db.query(models.StudentGroup.id).filter(
        models.StudentGroup.created_by == user_id
    )
    db.query(models.GroupMember).filter(
        (models.GroupMember.student_id == user_id)
        | (models.GroupMember.group_id.in_(created_group_ids))
    ).delete(synchronize_session=False)
    db.query(models.StudentGroup).filter(models.StudentGroup.created_by == user_id).delete()

    created_variant_ids = db.query(models.Variant.id).filter(
        models.Variant.created_by == user_id
    )
    db.query(models.VariantAssignment).filter(
        (models.VariantAssignment.student_id == user_id)
        | (models.VariantAssignment.assigned_by == user_id)
        | (models.VariantAssignment.variant_id.in_(created_variant_ids))
    ).delete(synchronize_session=False)

    created_quiz_ids = db.query(models.Quiz.id).filter(
        models.Quiz.created_by == user_id
    )
    created_assigned_test_ids = db.query(models.AssignedTest.id).filter(
        (models.AssignedTest.user_id == user_id)
        | (models.AssignedTest.assigned_by == user_id)
        | (models.AssignedTest.quiz_id.in_(created_quiz_ids))
    )
    db.query(models.Result).filter(
        (models.Result.user_id == user_id)
        | (models.Result.quiz_id.in_(created_quiz_ids))
        | (models.Result.assigned_test_id.in_(created_assigned_test_ids))
    ).delete(synchronize_session=False)

    db.query(models.PracticeTask).filter(
        models.PracticeTask.session_id.in_(
            db.query(models.PracticeSession.id).filter(models.PracticeSession.user_id == user_id)
        )
    ).delete(synchronize_session=False)
    db.query(models.PracticeSession).filter(models.PracticeSession.user_id == user_id).delete()
    db.query(models.AssignedTest).filter(
        (models.AssignedTest.user_id == user_id)
        | (models.AssignedTest.assigned_by == user_id)
        | (models.AssignedTest.quiz_id.in_(created_quiz_ids))
    ).delete(synchronize_session=False)
    db.query(models.VariantTask).filter(
        models.VariantTask.variant_id.in_(
            db.query(models.Variant.id).filter(models.Variant.created_by == user_id)
        )
    ).delete(synchronize_session=False)
    db.query(models.Variant).filter(models.Variant.created_by == user_id).delete()
    db.query(models.Question).filter(
        models.Question.quiz_id.in_(
            db.query(models.Quiz.id).filter(models.Quiz.created_by == user_id)
        )
    ).delete(synchronize_session=False)
    db.query(models.Quiz).filter(models.Quiz.created_by == user_id).delete()

    db.delete(user)
    db.commit()
    return {"message": "User deleted"}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/debug/uploads")
async def debug_uploads(current_user: models.User = Depends(get_current_user)):
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)
    files = []
    if os.path.exists(UPLOAD_DIR):
        for f in os.listdir(UPLOAD_DIR):
            fp = os.path.join(UPLOAD_DIR, f)
            files.append({"name": f, "size": os.path.getsize(fp), "url": f"/uploads/{f}"})
    return {"dir": UPLOAD_DIR, "exists": os.path.exists(UPLOAD_DIR), "files": files[:20]}


@app.get("/debug/db")
async def debug_db(current_user: models.User = Depends(get_current_user)):
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)
    from app.supabase_rest import supabase_enabled

    if supabase_enabled():
        return {"backend": "supabase_rest", "tables": []}
    insp = inspect(engine)
    tables = insp.get_table_names()
    columns = {}
    for t in tables:
        cols = [c["name"] for c in insp.get_columns(t)]
        columns[t] = cols
    return {"tables": tables, "columns": columns}


@app.get("/api/v1/info")
async def info():
    return {
        "name": "Quiz App",
        "version": "1.0.0",
        "description": "Система тестирования для подготовки к ЕГЭ по информатике",
    }
