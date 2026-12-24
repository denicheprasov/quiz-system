async function loadDashboard() {
    try {
        const response = await fetch('/student/api/dashboard', {credentials: 'include'});
        const data = await response.json();

        document.getElementById('totalAssigned').textContent = data.total_assigned || 0;
        document.getElementById('completedAssigned').textContent = data.unique_tasks_completed || 0;
        document.getElementById('totalPractice').textContent = data.total_practice_completed || 0;

        // Отображаем выданные варианты (только ожидающие)
        const container = document.getElementById('assignedTests');
        let html = '';

        if (data.variant_assignments && data.variant_assignments.length > 0) {
            html += '<div class="row">';
            data.variant_assignments.forEach(function(va) {
                html += '<div class="col-md-4 mb-3">';
                html += '<div class="card h-100">';
                html += '<div class="card-body">';
                html += '<h5 class="card-title">' + (va.variant_title || 'Вариант') + '</h5>';
                html += '<p class="card-text text-muted small">Выдан: ' + new Date(va.assigned_at).toLocaleDateString();
                if (va.due_date) {
                    var due = new Date(va.due_date);
                    var isOverdue = due < new Date();
                    html += '<br><span class="' + (isOverdue ? 'text-danger fw-bold' : '') + '">⏳ Дедлайн: ' + due.toLocaleDateString() + (isOverdue ? ' (просрочено!)' : '') + '</span>';
                }
                html += '</p>';
                html += '<a href="/student/variant/' + va.variant_id + '" class="btn btn-success w-100">📋 Пройти вариант</a>';
                html += '</div></div></div>';
            });
            html += '</div>';
        }

        if (data.assigned_tests && data.assigned_tests.length > 0) {
            html += '<h6 class="mt-3">📝 Назначенные тесты</h6><div class="list-group mb-3">';
            data.assigned_tests.forEach(function(test) {
                const statusMap = {pending:'⏳ Ожидает',in_progress:'🔄 В процессе',completed:'✅ Завершен',expired:'⏰ Истек'};
                html += '<a href="/take-quiz/' + test.quiz_id + '" class="list-group-item list-group-item-action">';
                html += '<div class="d-flex w-100 justify-content-between">';
                html += '<h6 class="mb-1">' + (test.quiz ? test.quiz.title : 'Тест') + '</h6>';
                html += '<small>' + (statusMap[test.status] || test.status) + '</small>';
                html += '</div>';
                html += '<small class="text-muted">Выдан: ' + new Date(test.assigned_at).toLocaleDateString() + '</small>';
                html += '</a>';
            });
            html += '</div>';
        }

        if (!html) {
            html = '<div class="alert alert-info">📭 Нет выданных вариантов</div>';
        }
        container.innerHTML = html;

        // Отображаем группы
        const groupContainer = document.getElementById('studentGroups');
        if (data.student_groups && data.student_groups.length > 0) {
            let groupHtml = '<div class="list-group">';
            data.student_groups.forEach(function(g) {
                groupHtml += '<a href="/groups/' + g.id + '/view" class="list-group-item list-group-item-action">👥 ' + g.name + '</a>';
            });
            groupHtml += '</div>';
            groupContainer.innerHTML = groupHtml;
        } else {
            groupContainer.innerHTML = '<div class="alert alert-info">📭 Вы не состоите в группах</div>';
        }

    } catch (error) {
        console.error('Error:', error);
    }
}

document.addEventListener('DOMContentLoaded', loadDashboard);

async function generateAndRedirect() {
    const r = await fetch('/student/api/generate-variant', {
        method: 'POST',
        credentials: 'include',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({})
    });
    if (!r.ok) { alert('Ошибка генерации'); return; }
    const data = await r.json();
    window.location.href = '/student/variant/' + data.id;
}
