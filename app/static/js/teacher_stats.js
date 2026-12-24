async function loadStats() {
    const r = await fetch('/api/teacher/stats', {credentials: 'include'});
    if (!r.ok) { document.querySelector('.card-body').innerHTML = '<div class="alert alert-danger">Ошибка загрузки</div>'; return; }
    const data = await r.json();

    document.getElementById('statStudents').textContent = data.total_students;
    document.getElementById('statVariants').textContent = data.total_variants_completed;
    document.getElementById('statAvgPercent').textContent = data.avg_variant_percent + '%';

    // Самое сложное задание
    if (data.task_difficulty && data.task_difficulty.length > 0) {
        var hardest = data.task_difficulty.reduce(function(a, b) { return a.percent < b.percent ? a : b; });
        document.getElementById('statHardest').textContent = '№' + hardest.number + ' (' + hardest.percent + '%)';
    }

    // График сложности заданий
    if (data.task_difficulty && data.task_difficulty.length > 0) {
        var taskLabels = data.task_difficulty.map(function(t) { return '№' + t.number; });
        var taskPercents = data.task_difficulty.map(function(t) { return t.percent; });

        new Chart(document.getElementById('taskChart'), {
            type: 'bar',
            data: {
                labels: taskLabels,
                datasets: [{
                    label: '% правильных ответов',
                    data: taskPercents,
                    backgroundColor: taskPercents.map(function(p) {
                        return p >= 70 ? '#198754' : p >= 40 ? '#ffc107' : '#dc3545';
                    }),
                    borderRadius: 4,
                }]
            },
            options: {
                responsive: true,
                scales: { y: { beginAtZero: true, max: 100 } },
                plugins: { legend: { display: false } }
            }
        });
    }

    // График прогресса учеников
    if (data.students && data.students.length > 0) {
        new Chart(document.getElementById('studentChart'), {
            type: 'bar',
            data: {
                labels: data.students.map(function(s) { return s.display_name; }),
                datasets: [{
                    label: 'Средний % по вариантам',
                    data: data.students.map(function(s) { return s.avg_percent; }),
                    backgroundColor: data.students.map(function(s) {
                        return s.avg_percent >= 70 ? '#198754' : s.avg_percent >= 40 ? '#ffc107' : '#dc3545';
                    }),
                    borderRadius: 4,
                }]
            },
            options: {
                responsive: true,
                scales: { y: { beginAtZero: true, max: 100 } },
                plugins: { legend: { display: false } }
            }
        });
    }

    // Таблица учеников
    if (data.students && data.students.length > 0) {
        var html = '<div class="table-responsive"><table class="table table-sm">';
        html += '<thead><tr><th>#</th><th>Ученик</th><th>Решено вариантов</th><th>Средний %</th><th>Правильных в тренировках</th></tr></thead><tbody>';
        data.students.forEach(function(s, i) {
            var color = s.avg_percent >= 70 ? 'success' : s.avg_percent >= 40 ? 'warning' : 'danger';
            html += '<tr><td>' + (i+1) + '</td><td>' + s.display_name + '</td><td>' + s.variants_done + '</td>';
            html += '<td><span class="badge bg-' + color + '">' + s.avg_percent + '%</span></td><td>' + s.practice_correct + '</td></tr>';
        });
        html += '</tbody></table></div>';
        document.getElementById('studentTable').innerHTML = html;
    }
}

var STATUS_META = {
    correct: {label: 'Верно', icon: '✅'},
    incorrect: {label: 'Неверно', icon: '❌'},
    skipped: {label: 'Пропущено', icon: '⚠️'}
};

var VARIANT_RESULTS = [];

function escapeHtml(value) {
    return String(value === null || value === undefined ? '' : value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function renderVariantResults() {
    var container = document.getElementById('variantResultsList');
    if (!container) return;

    var selected = document.getElementById('vrStudentFilter').value;
    var items = VARIANT_RESULTS.filter(function(vr) {
        return !selected || String(vr.student_id) === selected;
    });

    if (!items.length) {
        container.innerHTML = '<div class="alert alert-info">📭 Решённых вариантов пока нет</div>';
        return;
    }

    var html = '';
    items.forEach(function(vr) {
        var counts = vr.counts || {correct: 0, incorrect: 0, skipped: 0};
        html += '<div class="variant-result">';
        html += '<div class="d-flex justify-content-between align-items-start flex-wrap gap-2">';
        html += '<div><strong>' + escapeHtml(vr.student_name) + '</strong>';
        html += ' <span class="text-muted">·</span> ' + escapeHtml(vr.variant_title);
        html += '<div class="text-muted small">' + (vr.completed_at ? new Date(vr.completed_at).toLocaleString('ru-RU') : '') + '</div></div>';
        html += '<div class="text-end"><span class="badge bg-primary fs-6">' + (vr.score || 0) + ' / ' + (vr.total || 0) + '</span></div>';
        html += '</div>';

        html += '<div class="mt-2">';
        html += '<span class="task-badge correct">✅ Верно: ' + (counts.correct || 0) + '</span>';
        html += '<span class="task-badge incorrect">❌ Неверно: ' + (counts.incorrect || 0) + '</span>';
        html += '<span class="task-badge skipped">⚠️ Пропущено: ' + (counts.skipped || 0) + '</span>';
        html += '</div>';

        html += '<div class="mt-2">';
        (vr.tasks || []).forEach(function(task) {
            var meta = STATUS_META[task.status] || STATUS_META.skipped;
            var label = 'Задание ' + task.order_number;
            if (task.task_number) label += ' (№' + task.task_number + ')';
            var title = meta.label;
            if (task.user_answer) title += ': ' + task.user_answer;
            else title += ': ответ не дан';
            if (task.correct_answer) title += ' · верный: ' + task.correct_answer;
            html += '<span class="task-badge ' + task.status + '" title="' + escapeHtml(title) + '">' +
                meta.icon + ' ' + label + '</span>';
        });
        html += '</div>';
        html += '</div>';
    });
    container.innerHTML = html;
}

async function loadVariantResults() {
    var container = document.getElementById('variantResultsList');
    if (container) {
        container.innerHTML = '<div class="text-center"><div class="spinner-border spinner-border-sm"></div></div>';
    }

    var r = await fetch('/api/teacher/variant-results', {credentials: 'include'});
    if (!r.ok) {
        if (container) container.innerHTML = '<div class="alert alert-danger">Ошибка загрузки статистики вариантов</div>';
        return;
    }
    var data = await r.json();
    VARIANT_RESULTS = data.results || [];

    var filter = document.getElementById('vrStudentFilter');
    if (filter) {
        var students = {};
        VARIANT_RESULTS.forEach(function(vr) { students[vr.student_id] = vr.student_name; });
        filter.innerHTML = '<option value="">Все ученики</option>';
        Object.keys(students).forEach(function(id) {
            filter.innerHTML += '<option value="' + id + '">' + escapeHtml(students[id]) + '</option>';
        });
    }

    renderVariantResults();
}

var vrFilter = document.getElementById('vrStudentFilter');
if (vrFilter) vrFilter.addEventListener('change', renderVariantResults);

loadStats();
loadVariantResults();
