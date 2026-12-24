from fastapi import APIRouter, Depends, HTTPException, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from typing import Optional
from datetime import datetime
from urllib.parse import quote
import random
import re
from app import models, schemas, auth, database
from app.services import pdf_export

router = APIRouter(prefix="/variants", tags=["variants"])
templates = Jinja2Templates(directory="app/templates")
templates.env.globals["display_name"] = auth.get_display_name
templates.env.globals["greeting"] = auth.greeting


@router.get("/create", response_class=HTMLResponse)
async def create_variant_page(request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_user_from_request(request, db)
    if not user or not user.is_teacher:
        return RedirectResponse(url="/login")
    return templates.TemplateResponse("create_variant.html", {"request": request, "user": user})


@router.post("/new")
def create_variant(
    title: str = Form(...),
    request: Request = None,
    db: Session = Depends(database.get_db),
):
    try:
        user = auth.get_user_from_request(request, db) if request else None
    except Exception:
        user = None
    if not user or not user.is_teacher:
        raise HTTPException(status_code=403)
    variant = models.Variant(title=title, created_by=user.id)
    db.add(variant)
    db.commit()
    db.refresh(variant)
    return {"id": variant.id, "title": variant.title, "task_count": 0}


@router.post("/{variant_id}/tasks/{task_id}")
def add_task_to_variant(
    variant_id: int,
    task_id: int,
    order_number: Optional[int] = None,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)

    variant = db.query(models.Variant).filter(models.Variant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")

    task = db.query(models.TaskBank).filter(models.TaskBank.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    existing = db.query(models.VariantTask).filter(
        models.VariantTask.variant_id == variant_id,
        models.VariantTask.task_bank_id == task_id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Task already in variant")

    max_order = db.query(func.max(models.VariantTask.order_number)).filter(
        models.VariantTask.variant_id == variant_id
    ).scalar() or 0

    vt = models.VariantTask(
        variant_id=variant_id,
        task_bank_id=task_id,
        order_number=order_number or (max_order + 1),
    )
    db.add(vt)
    db.commit()
    return {"message": "Task added to variant", "variant_id": variant_id, "task_id": task_id}


@router.delete("/{variant_id}/tasks/{task_id}")
def remove_task_from_variant(
    variant_id: int,
    task_id: int,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    """Убрать задание из варианта и перенумеровать оставшиеся."""
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)

    variant = db.query(models.Variant).filter(models.Variant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")

    variant_task = db.query(models.VariantTask).filter(
        models.VariantTask.variant_id == variant_id,
        models.VariantTask.task_bank_id == task_id,
    ).first()
    if not variant_task:
        raise HTTPException(status_code=404, detail="Task is not in variant")

    db.delete(variant_task)
    db.flush()

    remaining = db.query(models.VariantTask).filter(
        models.VariantTask.variant_id == variant_id
    ).order_by(models.VariantTask.order_number).all()
    for index, vt in enumerate(remaining, 1):
        vt.order_number = index

    db.commit()
    return {"message": "Task removed from variant", "variant_id": variant_id, "task_id": task_id}


@router.post("/generate", response_model=schemas.VariantResponse)
def generate_variant(
    data: schemas.GenerateVariantRequest,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    """Сгенерировать новый вариант из банка заданий"""
    if not current_user.is_teacher:
        raise HTTPException(status_code=403, detail="Only teachers can generate variants")

    all_tasks = db.query(models.TaskBank).all()
    if not all_tasks:
        raise HTTPException(status_code=404, detail="No tasks in bank")

    grouped = {}
    for task in all_tasks:
        if task.task_number not in grouped:
            grouped[task.task_number] = []
        grouped[task.task_number].append(task)

    selected = []
    for number in range(1, 28):
        if number in grouped and grouped[number]:
            selected.append(random.choice(grouped[number]))

    variant = models.Variant(
        title=data.title or f"Вариант {datetime.now().strftime('%d.%m.%Y %H:%M')}",
        created_by=current_user.id,
    )
    db.add(variant)
    db.flush()

    for i, task in enumerate(selected, 1):
        variant_task = models.VariantTask(
            variant_id=variant.id, task_bank_id=task.id, order_number=i
        )
        db.add(variant_task)

    db.commit()
    db.refresh(variant)
    return variant

@router.get("/", response_model=None)
def get_variants(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    """Получить список всех вариантов.

    Учителям возвращаются карточки с ответами и группами,
    ученикам - публичные карточки без правильных ответов.
    """
    variants = db.query(models.Variant).offset(skip).limit(limit).all()
    if not current_user.is_teacher:
        return [schemas.VariantPublic.model_validate(v) for v in variants]

    variant_ids = [v.id for v in variants]
    if not variant_ids:
        return []

    creators = {
        u.id: u
        for u in db.query(models.User).filter(
            models.User.id.in_({v.created_by for v in variants})
        ).all()
    }

    assignments = db.query(models.VariantAssignment).filter(
        models.VariantAssignment.variant_id.in_(variant_ids)
    ).all()

    students_by_variant = {}
    student_ids = set()
    for a in assignments:
        students_by_variant.setdefault(a.variant_id, []).append(a.student_id)
        student_ids.add(a.student_id)

    students = {
        u.id: u
        for u in db.query(models.User).filter(models.User.id.in_(student_ids)).all()
    } if student_ids else {}

    group_names_by_student = {}
    if student_ids:
        rows = db.query(models.GroupMember.student_id, models.StudentGroup.name).join(
            models.StudentGroup, models.StudentGroup.id == models.GroupMember.group_id
        ).filter(models.GroupMember.student_id.in_(student_ids)).all()
        for student_id, group_name in rows:
            group_names_by_student.setdefault(student_id, set()).add(group_name)

    result = []
    for v in variants:
        r = schemas.VariantResponse.model_validate(v)
        creator = creators.get(v.created_by)
        r.created_by_name = auth.get_display_name(creator) if creator else "Неизвестно"

        assigned_ids = students_by_variant.get(v.id, [])
        r.assigned_students = sorted(
            {auth.get_display_name(students[sid]) for sid in assigned_ids if sid in students}
        )

        group_names = set()
        for sid in assigned_ids:
            group_names |= group_names_by_student.get(sid, set())
        r.assigned_groups = sorted(group_names)

        result.append(r)
    return result

@router.get("/{variant_id}", response_model=None)
def get_variant(
    variant_id: int,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    """Получить вариант по ID.

    Учителю возвращается полная карточка с правильными ответами,
    ученику - публичная карточка без ответов.
    """
    variant = db.query(models.Variant).filter(models.Variant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")
    if current_user.is_teacher:
        return schemas.VariantResponse.model_validate(variant)
    return schemas.VariantPublic.model_validate(variant)


@router.get("/{variant_id}/pdf")
def export_variant_pdf(
    variant_id: int,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    """Скачать вариант в PDF (без правильных ответов)."""
    if not current_user.is_teacher:
        raise HTTPException(status_code=403, detail="Only teachers can export variants")

    variant = db.query(models.Variant).filter(models.Variant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")

    variant_tasks = (
        db.query(models.VariantTask)
        .options(joinedload(models.VariantTask.task))
        .filter(models.VariantTask.variant_id == variant_id)
        .order_by(models.VariantTask.order_number)
        .all()
    )

    subtitle = "Заданий: %d" % len(variant_tasks)
    try:
        content = pdf_export.build_variant_pdf(variant.title, variant_tasks, subtitle=subtitle)
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))

    safe_title = re.sub(r"[^\w\-. ]+", "_", variant.title, flags=re.UNICODE).strip() or "variant"
    filename = "%s.pdf" % safe_title
    disposition = "attachment; filename=\"variant-%d.pdf\"; filename*=UTF-8''%s" % (
        variant_id,
        quote(filename),
    )
    return Response(content=content, media_type="application/pdf", headers={"Content-Disposition": disposition})


@router.post("/{variant_id}/assign/{group_id}")
def assign_variant_to_group(
    variant_id: int,
    group_id: int,
    due_date: Optional[str] = Form(None),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    user = current_user
    if not user.is_teacher:
        raise HTTPException(status_code=403)

    variant = db.query(models.Variant).filter(models.Variant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")

    group = db.query(models.StudentGroup).filter(models.StudentGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    members = db.query(models.GroupMember).filter(models.GroupMember.group_id == group_id).all()
    if not members:
        raise HTTPException(status_code=400, detail="Group has no members")

    parsed_date = None
    if due_date:
        try:
            parsed_date = datetime.strptime(due_date, "%Y-%m-%d")
        except:
            raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")

    assigned = 0
    for member in members:
        existing = db.query(models.VariantAssignment).filter(
            models.VariantAssignment.variant_id == variant_id,
            models.VariantAssignment.student_id == member.student_id,
        ).first()
        if existing:
            continue
        assignment = models.VariantAssignment(
            variant_id=variant_id,
            student_id=member.student_id,
            assigned_by=user.id,
            due_date=parsed_date,
        )
        db.add(assignment)
        assigned += 1

    db.commit()
    return {"message": f"Variant assigned to {assigned} students"}


def _parse_due_date(due_date: Optional[str]):
    if not due_date:
        return None
    try:
        return datetime.strptime(due_date, "%Y-%m-%d")
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")


def _create_assignment(db: Session, variant_id: int, student_id: int, assigned_by: int, parsed_date):
    """Создать выдачу, если её ещё нет. True — создана, False — уже была."""
    existing = db.query(models.VariantAssignment).filter(
        models.VariantAssignment.variant_id == variant_id,
        models.VariantAssignment.student_id == student_id,
    ).first()
    if existing:
        if parsed_date is not None:
            existing.due_date = parsed_date
        return False
    db.add(models.VariantAssignment(
        variant_id=variant_id,
        student_id=student_id,
        assigned_by=assigned_by,
        due_date=parsed_date,
    ))
    return True


@router.post("/{variant_id}/assign-student/{student_id}")
def assign_variant_to_student(
    variant_id: int,
    student_id: int,
    due_date: Optional[str] = Form(None),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    """Выдать вариант конкретному ученику."""
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)

    variant = db.query(models.Variant).filter(models.Variant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")

    student = db.query(models.User).filter(models.User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if student.is_teacher:
        raise HTTPException(status_code=400, detail="Cannot assign variant to a teacher")

    parsed_date = _parse_due_date(due_date)

    if not _create_assignment(db, variant_id, student_id, current_user.id, parsed_date):
        db.commit()
        existing = db.query(models.VariantAssignment).filter(
            models.VariantAssignment.variant_id == variant_id,
            models.VariantAssignment.student_id == student_id,
        ).first()
        return {
            "message": "Variant already assigned to this student",
            "assignment_id": existing.id,
            "student_id": student_id,
        }

    db.commit()
    assignment = db.query(models.VariantAssignment).filter(
        models.VariantAssignment.variant_id == variant_id,
        models.VariantAssignment.student_id == student_id,
    ).first()
    return {
        "message": "Variant assigned to student",
        "assignment_id": assignment.id,
        "student_id": student_id,
        "student_name": auth.get_display_name(student),
    }


@router.post("/{variant_id}/assign-students")
def assign_variant_to_students(
    variant_id: int,
    data: schemas.AssignVariantStudentsRequest,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    """Выдать вариант сразу нескольким ученикам."""
    if not current_user.is_teacher:
        raise HTTPException(status_code=403)

    variant = db.query(models.Variant).filter(models.Variant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")

    unique_ids = list(dict.fromkeys(data.student_ids or []))
    if not unique_ids:
        raise HTTPException(status_code=400, detail="No students selected")

    parsed_date = _parse_due_date(data.due_date)

    students = db.query(models.User).filter(models.User.id.in_(unique_ids)).all()
    valid_ids = {s.id for s in students if not s.is_teacher}

    assigned = 0
    skipped = len(unique_ids) - len(valid_ids)
    for student_id in unique_ids:
        if student_id not in valid_ids:
            continue
        if _create_assignment(db, variant_id, student_id, current_user.id, parsed_date):
            assigned += 1
        else:
            skipped += 1

    db.commit()
    return {
        "message": f"Variant assigned to {assigned} students",
        "assigned": assigned,
        "skipped": skipped,
    }


@router.delete("/{variant_id}")
def delete_variant(
    variant_id: int,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    """Удалить вариант"""
    variant = db.query(models.Variant).filter(models.Variant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")
    
    if not current_user.is_teacher and variant.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only teachers or the creator can delete this variant")

    db.query(models.VariantTask).filter(models.VariantTask.variant_id == variant_id).delete()
    db.query(models.VariantAssignment).filter(models.VariantAssignment.variant_id == variant_id).delete()
    db.delete(variant)
    db.commit()
    return {"message": "Variant deleted successfully"}