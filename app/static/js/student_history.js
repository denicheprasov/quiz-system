async function loadHistory() {
    const container = document.getElementById('historyList');
    container.innerHTML = '<div class="text-center text-muted py-4">⏳ Загрузка...</div>';

    const r = await fetch('/student/api/task-history', {credentials: 'include'});
    if (!r.ok) { container.innerHTML = '<div class="alert alert-danger">Ошибка загрузки истории</div>'; return; }

    const items = await r.json();

    if (items.length === 0) {
        container.innerHTML = '<div class="text-center text-muted py-5"><div style="font-size:3rem;margin-bottom:8px">📭</div><p class="mb-0">История пуста</p></div>';
        return;
    }

    var html = '';
    items.forEach(function(item) {
        var cls = item.is_correct ? 'correct' : 'incorrect';
        html += '<div class="history-item ' + cls + '">';
        html += '<div class="d-flex justify-content-between align-items-start">';
        html += '<div class="flex-grow-1" style="min-width:0">';
        html += '<div class="mb-1">' + (item.text || '') + '</div>';
        html += '<div class="d-flex flex-wrap gap-2 mt-2">';
        html += '<span class="tag ' + cls + '">' + (item.is_correct ? '✅ Верно' : '❌ Неверно') + '</span>';
        html += '<span class="badge bg-secondary">№' + item.task_number + '</span>';
        html += '</div>';
        html += '</div>';
        html += '<div class="text-end ms-3" style="min-width:140px">';
        html += '<div class="small"><span class="text-muted">Ваш ответ:</span> <strong>' + (item.user_answer || '—') + '</strong></div>';
        html += '<div class="small"><span class="text-muted">Правильный:</span> <strong>' + item.correct_answer + '</strong></div>';
        html += '<div class="small text-muted mt-1">' + (item.date ? new Date(item.date).toLocaleString('ru-RU') : '') + '</div>';
        html += '</div>';
        html += '</div>';
        html += '</div>';
    });

    container.innerHTML = html;
}

loadHistory();

async function clearHistory() {
    if (!confirm('Удалить всю историю? Это действие нельзя отменить.')) return;
    if (!confirm('Точно уверены?')) return;

    const r = await fetch('/student/api/clear-history', {method: 'DELETE', credentials: 'include'});
    if (r.ok) {
        loadHistory();
    } else {
        alert('Ошибка очистки истории');
    }
}
