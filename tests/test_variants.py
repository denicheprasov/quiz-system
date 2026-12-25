def test_create_variant(client, teacher_headers):
    r = client.post("/variants/new", data={"title": "Var1"}, headers=teacher_headers)
    assert r.status_code == 200
    data = r.json()
    assert data["title"] == "Var1"
    assert data["task_count"] == 0


def test_add_task_to_variant(client, teacher_headers, sample_variant, sample_task):
    r = client.post(
        f"/variants/{sample_variant.id}/tasks/{sample_task.id}",
        headers=teacher_headers
    )
    assert r.status_code == 200
    assert r.json()["message"] == "Task added to variant"


def test_add_duplicate_task(client, teacher_headers, sample_variant, sample_task):
    client.post(f"/variants/{sample_variant.id}/tasks/{sample_task.id}", headers=teacher_headers)
    r = client.post(f"/variants/{sample_variant.id}/tasks/{sample_task.id}", headers=teacher_headers)
    assert r.status_code == 400
    assert "already in variant" in r.json()["detail"]


def test_list_variants(client, teacher_headers, sample_variant):
    r = client.get("/variants/", headers=teacher_headers)
    assert r.status_code == 200
    assert len(r.json()) >= 1


def test_view_variant(client, teacher_headers, variant_with_task):
    r = client.get(f"/variants/{variant_with_task.id}", headers=teacher_headers)
    assert r.status_code == 200
    data = r.json()
    assert data["title"] == "Test Variant"
    assert len(data["variant_tasks"]) == 1


def test_delete_variant(client, teacher_headers, sample_variant):
    r = client.delete(f"/variants/{sample_variant.id}", headers=teacher_headers)
    assert r.status_code == 200


def test_generate_variant(client, teacher_headers, sample_task):
    r = client.post("/variants/generate", json={
        "title": "Generated",
        "shuffle": False,
        "fill_missing": True
    }, headers=teacher_headers)
    assert r.status_code == 200


def test_student_cannot_create_variant(client, student_headers):
    r = client.post("/variants/new", data={"title": "X"}, headers=student_headers)
    assert r.status_code == 403


def test_teacher_sees_answers_in_variant(client, teacher_headers, variant_with_task):
    r = client.get(f"/variants/{variant_with_task.id}", headers=teacher_headers)
    assert r.status_code == 200
    task = r.json()["variant_tasks"][0]["task"]
    assert task["correct_answer"] == "42"


def test_student_variant_hides_answers(client, student_headers, variant_with_task):
    r = client.get(f"/variants/{variant_with_task.id}", headers=student_headers)
    assert r.status_code == 200
    assert "correct_answer" not in r.text


def test_assign_variant_to_group(client, teacher_headers, sample_variant, student_group_with_member):
    r = client.post(
        f"/variants/{sample_variant.id}/assign/{student_group_with_member.id}",
        headers=teacher_headers
    )
    assert r.status_code == 200
    assert "assigned" in r.json()["message"]


def test_assign_variant_to_student(client, teacher_headers, sample_variant, student_token):
    r = client.post(
        f"/variants/{sample_variant.id}/assign-student/2",
        headers=teacher_headers
    )
    assert r.status_code == 200
    assert r.json()["student_id"] == 2
    assert "student_name" in r.json()


def test_assign_variant_to_student_idempotent(client, teacher_headers, sample_variant, student_token):
    client.post(f"/variants/{sample_variant.id}/assign-student/2", headers=teacher_headers)
    r = client.post(f"/variants/{sample_variant.id}/assign-student/2", headers=teacher_headers)
    assert r.status_code == 200
    assert "already assigned" in r.json()["message"]


def test_assign_variant_to_teacher_rejected(client, teacher_headers, sample_variant):
    r = client.post(f"/variants/{sample_variant.id}/assign-student/1", headers=teacher_headers)
    assert r.status_code == 400


def test_student_cannot_assign_variant(client, student_headers, sample_variant):
    r = client.post(f"/variants/{sample_variant.id}/assign-student/2", headers=student_headers)
    assert r.status_code == 403


def test_assign_variant_to_student_empty_due_date(client, teacher_headers, sample_variant, student_token):
    r = client.post(
        f"/variants/{sample_variant.id}/assign-student/2",
        headers=teacher_headers,
        data={"due_date": ""},
    )
    assert r.status_code == 200
    assert r.json()["student_id"] == 2


def test_variant_list_shows_assigned_students(client, teacher_headers, sample_variant, student_token):
    client.post(f"/variants/{sample_variant.id}/assign-student/2", headers=teacher_headers)
    r = client.get("/variants/", headers=teacher_headers)
    assert r.status_code == 200
    variant = [v for v in r.json() if v["id"] == sample_variant.id][0]
    assert len(variant["assigned_students"]) == 1


def test_assign_variant_to_multiple_students(client, teacher_headers, sample_variant, db):
    from app.auth import get_password_hash
    from app.models import User

    ids = []
    for name in ("s1", "s2"):
        u = User(
            username=name,
            email=f"{name}@test.com",
            hashed_password=get_password_hash("pass123"),
            is_teacher=False,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        ids.append(u.id)

    r = client.post(
        f"/variants/{sample_variant.id}/assign-students",
        json={"student_ids": ids, "due_date": None},
        headers=teacher_headers,
    )
    assert r.status_code == 200
    assert r.json()["assigned"] == 2

    listing = client.get("/variants/", headers=teacher_headers).json()
    variant = [x for x in listing if x["id"] == sample_variant.id][0]
    assert len(variant["assigned_students"]) == 2


def test_bulk_assign_skips_already_assigned(client, teacher_headers, sample_variant, student_token):
    client.post(f"/variants/{sample_variant.id}/assign-student/2", headers=teacher_headers)
    r = client.post(
        f"/variants/{sample_variant.id}/assign-students",
        json={"student_ids": [2, 2], "due_date": None},
        headers=teacher_headers,
    )
    assert r.status_code == 200
    assert r.json()["assigned"] == 0
    assert r.json()["skipped"] == 1


def test_bulk_assign_rejects_empty_list(client, teacher_headers, sample_variant):
    r = client.post(
        f"/variants/{sample_variant.id}/assign-students",
        json={"student_ids": []},
        headers=teacher_headers,
    )
    assert r.status_code == 400


def test_student_cannot_bulk_assign(client, student_headers, sample_variant):
    r = client.post(
        f"/variants/{sample_variant.id}/assign-students",
        json={"student_ids": [1]},
        headers=student_headers,
    )
    assert r.status_code == 403


def test_submit_variant_with_no_answers(client, student_headers, variant_with_task):
    """Вариант можно сохранить, даже если ни одно поле ответа не заполнено."""
    r = client.post(
        f"/student/variant/{variant_with_task.id}/submit",
        json={},
        headers=student_headers,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["score"] == 0
    assert data["total"] == 1
    assert data["results"][0]["user_answer"] == ""
    assert data["results"][0]["is_correct"] is False


def test_submit_variant_with_partial_answers(
    client, student_headers, variant_with_task, sample_task, db
):
    """Сохранение варианта работает, когда решены не все задания."""
    from app.models import TaskBank, VariantAssignment, VariantTask

    second = TaskBank(
        task_number=4,
        source_file="test.html",
        text="Second task",
        correct_answer="7",
        answer_type="int",
        points=1,
    )
    db.add(second)
    db.commit()
    db.refresh(second)

    vt2 = VariantTask(
        variant_id=variant_with_task.id, task_bank_id=second.id, order_number=2
    )
    db.add(vt2)
    db.commit()
    db.refresh(vt2)

    vt1 = db.query(VariantTask).filter(
        VariantTask.variant_id == variant_with_task.id,
        VariantTask.task_bank_id == sample_task.id,
    ).first()

    r = client.post(
        f"/student/variant/{variant_with_task.id}/submit",
        json={str(vt1.id): "42"},
        headers=student_headers,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["score"] == 1
    assert data["total"] == 2

    by_id = {item["variant_task_id"]: item for item in data["results"]}
    assert by_id[vt1.id]["is_correct"] is True
    assert by_id[vt2.id]["user_answer"] == ""
    assert by_id[vt2.id]["is_correct"] is False

    assignment = db.query(VariantAssignment).filter(
        VariantAssignment.variant_id == variant_with_task.id
    ).first()
    assert assignment is not None
    assert assignment.status == "completed"
    assert assignment.score == 1
    assert assignment.total == 2


def test_submit_variant_marks_task_statuses(
    client, student_headers, variant_with_task, sample_task, db
):
    """По каждому заданию варианта сохраняется статус: верно/неверно/пропущено."""
    from app.models import TaskBank, VariantAssignment, VariantTask

    second = TaskBank(
        task_number=4,
        source_file="test.html",
        text="Second task",
        correct_answer="7",
        answer_type="int",
        points=1,
    )
    third = TaskBank(
        task_number=5,
        source_file="test.html",
        text="Third task",
        correct_answer="9",
        answer_type="int",
        points=1,
    )
    db.add_all([second, third])
    db.commit()
    db.refresh(second)
    db.refresh(third)

    vt2 = VariantTask(variant_id=variant_with_task.id, task_bank_id=second.id, order_number=2)
    vt3 = VariantTask(variant_id=variant_with_task.id, task_bank_id=third.id, order_number=3)
    db.add_all([vt2, vt3])
    db.commit()
    db.refresh(vt2)
    db.refresh(vt3)

    vt1 = db.query(VariantTask).filter(
        VariantTask.variant_id == variant_with_task.id,
        VariantTask.task_bank_id == sample_task.id,
    ).first()

    r = client.post(
        f"/student/variant/{variant_with_task.id}/submit",
        json={str(vt1.id): "42", str(vt2.id): "0"},
        headers=student_headers,
    )
    assert r.status_code == 200
    by_id = {item["variant_task_id"]: item for item in r.json()["results"]}
    assert by_id[vt1.id]["status"] == "correct"
    assert by_id[vt2.id]["status"] == "incorrect"
    assert by_id[vt3.id]["status"] == "skipped"

    assignment = db.query(VariantAssignment).filter(
        VariantAssignment.variant_id == variant_with_task.id
    ).first()
    assert assignment.completed_at is not None


def test_teacher_variant_results_shows_task_stats(
    client, teacher_headers, student_headers, variant_with_task, sample_task, db
):
    """Учитель видит статистику по заданиям решённого варианта."""
    from app.models import TaskBank, VariantTask

    second = TaskBank(
        task_number=4,
        source_file="test.html",
        text="Second task",
        correct_answer="7",
        answer_type="int",
        points=1,
    )
    db.add(second)
    db.commit()
    db.refresh(second)

    vt2 = VariantTask(variant_id=variant_with_task.id, task_bank_id=second.id, order_number=2)
    db.add(vt2)
    db.commit()
    db.refresh(vt2)

    vt1 = db.query(VariantTask).filter(
        VariantTask.variant_id == variant_with_task.id,
        VariantTask.task_bank_id == sample_task.id,
    ).first()

    client.post(
        f"/student/variant/{variant_with_task.id}/submit",
        json={str(vt1.id): "42"},
        headers=student_headers,
    )

    r = client.get("/api/teacher/variant-results", headers=teacher_headers)
    assert r.status_code == 200
    results = r.json()["results"]
    assert len(results) == 1

    entry = results[0]
    assert entry["score"] == 1
    assert entry["total"] == 2
    assert entry["student_name"]
    assert entry["counts"] == {"correct": 1, "incorrect": 0, "skipped": 1}
    statuses = [t["status"] for t in entry["tasks"]]
    assert statuses == ["correct", "skipped"]


def test_student_cannot_view_teacher_variant_results(client, student_headers):
    r = client.get("/api/teacher/variant-results", headers=student_headers)
    assert r.status_code == 403


def test_remove_task_from_variant(client, teacher_headers, variant_with_task, sample_task):
    r = client.delete(
        f"/variants/{variant_with_task.id}/tasks/{sample_task.id}",
        headers=teacher_headers
    )
    assert r.status_code == 200
    data = client.get(f"/variants/{variant_with_task.id}", headers=teacher_headers).json()
    assert len(data["variant_tasks"]) == 0


def test_remove_task_not_in_variant(client, teacher_headers, sample_variant, sample_task):
    r = client.delete(
        f"/variants/{sample_variant.id}/tasks/{sample_task.id}",
        headers=teacher_headers
    )
    assert r.status_code == 404


def test_student_cannot_remove_task(client, student_headers, variant_with_task, sample_task):
    r = client.delete(
        f"/variants/{variant_with_task.id}/tasks/{sample_task.id}",
        headers=student_headers
    )
    assert r.status_code == 403


def test_remove_task_renumbers_remaining(client, teacher_headers, sample_variant, sample_task, db):
    from app.models import TaskBank, VariantTask

    second = TaskBank(
        task_number=4,
        source_file="test.html",
        text="Second task",
        correct_answer="1",
        answer_type="int",
        points=1,
    )
    db.add(second)
    db.commit()
    db.refresh(second)

    db.add(VariantTask(variant_id=sample_variant.id, task_bank_id=sample_task.id, order_number=1))
    db.add(VariantTask(variant_id=sample_variant.id, task_bank_id=second.id, order_number=2))
    db.commit()

    r = client.delete(
        f"/variants/{sample_variant.id}/tasks/{sample_task.id}",
        headers=teacher_headers
    )
    assert r.status_code == 200

    data = client.get(f"/variants/{sample_variant.id}", headers=teacher_headers).json()
    assert len(data["variant_tasks"]) == 1
    assert data["variant_tasks"][0]["order_number"] == 1
    assert data["variant_tasks"][0]["task_bank_id"] == second.id


def test_export_variant_pdf(client, teacher_headers, variant_with_task):
    r = client.get(f"/variants/{variant_with_task.id}/pdf", headers=teacher_headers)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content[:5] == b"%PDF-"
    assert "attachment" in r.headers.get("content-disposition", "")


def test_export_variant_pdf_forbidden_for_student(client, student_headers, variant_with_task):
    r = client.get(f"/variants/{variant_with_task.id}/pdf", headers=student_headers)
    assert r.status_code == 403


def test_export_variant_pdf_not_found(client, teacher_headers):
    r = client.get("/variants/999999/pdf", headers=teacher_headers)
    assert r.status_code == 404


def test_student_generate_variant_returns_id(client, student_headers, sample_task, db):
    from app import models

    r = client.post("/student/api/generate-variant", json={}, headers=student_headers)
    assert r.status_code == 200
    data = r.json()
    assert "id" in data
    assert data["task_count"] == 1

    variant = db.query(models.Variant).filter(models.Variant.id == data["id"]).first()
    assert variant is not None
    assert len(variant.variant_tasks) == 1
