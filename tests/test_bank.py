def test_list_tasks_empty(client, teacher_headers):
    r = client.get("/bank/tasks", headers=teacher_headers)
    assert r.status_code == 200
    assert r.json() == []


def test_student_cannot_access_bank(client, student_headers):
    r = client.get("/bank/tasks", headers=student_headers)
    assert r.status_code == 403


def test_unauthorized_cannot_access_bank(client):
    r = client.get("/bank/tasks")
    assert r.status_code == 401


def test_student_bank_hides_correct_answer(client, student_headers, sample_task):
    r = client.get("/student/api/bank?task_number=3", headers=student_headers)
    assert r.status_code == 200
    tasks = r.json()
    assert len(tasks) == 1
    assert "correct_answer" not in tasks[0]


def test_task_counts(client, teacher_headers, sample_task):
    r = client.get("/bank/tasks/counts", headers=teacher_headers)
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 1
    assert data["counts"]["3"] == 1


def test_search_tasks(client, teacher_headers, sample_task):
    r = client.get("/bank/tasks?search=Test", headers=teacher_headers)
    assert r.status_code == 200
    assert len(r.json()) == 1

    r = client.get("/bank/tasks?search=nomatchterm", headers=teacher_headers)
    assert r.status_code == 200
    assert r.json() == []


def test_student_cannot_get_task_counts(client, student_headers):
    r = client.get("/bank/tasks/counts", headers=student_headers)
    assert r.status_code == 403


def test_update_task_sanitizes_html(client, teacher_headers, sample_task):
    r = client.put(
        f"/bank/tasks/{sample_task.id}",
        json={"text": "<script>alert(1)</script>ответ <sup>2</sup>"},
        headers=teacher_headers,
    )
    assert r.status_code == 200
    text = r.json()["text"]
    assert "<script" not in text
    assert "<sup>2</sup>" in text


def test_update_task_rejects_unknown_difficulty(client, teacher_headers, sample_task):
    r = client.put(
        f"/bank/tasks/{sample_task.id}",
        json={"difficulty": "nonsense"},
        headers=teacher_headers,
    )
    assert r.status_code == 422


def test_update_task_accepts_known_difficulty(client, teacher_headers, sample_task):
    r = client.put(
        f"/bank/tasks/{sample_task.id}",
        json={"difficulty": "hard"},
        headers=teacher_headers,
    )
    assert r.status_code == 200
    assert r.json()["difficulty"] == "hard"
