document.querySelector('.import-form').addEventListener('submit', async function(e) {
    e.preventDefault();
    const form = e.target;
    const formData = new FormData(form);
    const result = document.getElementById('result');

    form.querySelector('button').disabled = true;
    result.classList.add('d-none');

    var modal = new bootstrap.Modal(document.getElementById('importProgressModal'));
    modal.show();
    var bar = document.getElementById('importProgressBar');
    var text = document.getElementById('importProgressText');
    bar.style.width = '0%';
    text.textContent = '0%';

    // Плавная анимация до 90% пока сервер работает
    var animId;
    var pct = 0;
    function animateProgress() {
        if (pct < 90) {
            pct += Math.random() * 5;
            if (pct > 90) pct = 90;
            bar.style.width = pct + '%';
            text.textContent = Math.round(pct) + '%';
            animId = setTimeout(animateProgress, 400 + Math.random() * 600);
        }
    }
    animateProgress();

    const r = await fetch('/bank/import-url', {
        method: 'POST',
        credentials: 'include',
        body: formData
    });

    clearTimeout(animId);
    const data = await r.json();
    bar.style.width = '100%';
    text.textContent = '100%';
    await new Promise(r => setTimeout(r, 300));
    modal.hide();
    result.classList.remove('d-none');

    if (data.errors && data.errors.length > 0) {
        let html = '<div class="alert alert-danger"><h5>❌ Ошибки:</h5><ul>';
        data.errors.forEach(function(err) { html += '<li>' + err + '</li>'; });
        html += '</ul></div>';
        if (data.imported > 0) {
            html += '<div class="alert alert-warning">Частично импортировано: ' + data.imported + '</div>';
        }
        result.innerHTML = html;
        form.querySelector('button').disabled = false;
        return;
    }

    result.innerHTML = '<div class="alert alert-success">' +
        '<h5>✅ Импорт завершен!</h5>' +
        '<ul><li>Всего: ' + (data.total || 0) + '</li>' +
        '<li>Импортировано: ' + (data.imported || 0) + '</li>' +
        '<li>Пропущено (дубликаты): ' + (data.skipped || 0) + '</li></ul>' +
        '<a href="/bank" class="btn btn-primary mt-2">📚 Перейти в банк</a></div>';

    form.querySelector('button').disabled = false;
});
