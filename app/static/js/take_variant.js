async function loadVariant() {
    const container = document.getElementById('tasks');
    container.innerHTML = '<div class="text-center"><div class="spinner-border"></div></div>';

    const r = await fetch('/variants/' + VARIANT_ID, {credentials: 'include'});
    if (!r.ok) { container.innerHTML = '<div class="alert alert-danger">Ошибка загрузки варианта</div>'; return; }

    const variant = await r.json();
    document.getElementById('variantHeader').innerHTML = '<h5>' + variant.title + '</h5>';

    if (!variant.variant_tasks || variant.variant_tasks.length === 0) {
        container.innerHTML = '<div class="alert alert-info">В варианте нет заданий</div>';
        return;
    }

    var html = '';
    variant.variant_tasks.forEach(function(vt) {
        var task = vt.task;
        if (!task) return;
        html += '<div class="task-card" data-id="' + vt.id + '">';
        html += '<h6>Задание ' + vt.order_number + '</h6>';
        html += '<p>' + task.text.replace(/\n/g, '<br>') + '</p>';
        html += taskImagesHtml(task.image_url);
        if (task.file_url) html += '<p class="mt-2"><a href="' + task.file_url + '" class="btn btn-outline-primary btn-sm" target="_blank"><i class="bi bi-download"></i> Скачать файл</a></p>';
        html += '<div class="mb-3" data-answer-count="' + (task.answer_count || 1) + '">';
        html += '<label class="form-label">Ваш ответ:</label>';
        var ac = task.answer_count || 1;
        if (task.task_number == 19) {
            var layout = [1, 2, 1];
            var labels = ['№ 19', '№ 20', '№ 21'];
            var ai = 0;
            for (var row = 0; row < layout.length; row++) {
                html += '<div class="mb-2"><small class="text-muted fw-bold">' + labels[row] + '</small><div class="d-flex gap-2 mt-1">';
                for (var j = 0; j < layout[row]; j++) {
                    html += '<input type="text" class="form-control answer-input" data-ai="' + ai + '" data-id="' + vt.id + '" style="width:120px">';
                    ai++;
                }
                html += '</div></div>';
            }
        } else if (task.task_number == 25) {
            var ai = 0;
            for (var row = 0; row < 8; row++) {
                html += '<div class="mb-2"><small class="text-muted fw-bold">' + (row + 1) + '</small><div class="d-flex gap-2 mt-1">';
                for (var j = 0; j < 2; j++) {
                    html += '<input type="text" class="form-control answer-input" data-ai="' + ai + '" data-id="' + vt.id + '" style="width:120px">';
                    ai++;
                }
                html += '</div></div>';
            }
        } else {
            html += '<div class="d-flex gap-2">';
            for (var ai2 = 0; ai2 < ac; ai2++) {
                html += '<input type="text" class="form-control answer-input" data-ai="' + ai2 + '" data-id="' + vt.id + '" style="width:120px">';
            }
            html += '</div>';
        }
        html += '</div>';
        html += '<div class="result-feedback mt-1"></div>';
        html += '<div class="retry-btn mt-1"></div>';
        html += '</div>';
    });
    html += '<div class="d-flex gap-2 mt-3">';
    html += '<button class="btn btn-success flex-fill" onclick="checkAll()" id="checkBtn">✅ Проверить</button>';
    html += '<button class="btn btn-primary flex-fill" onclick="finalSubmit()" id="finalBtn">💾 Сохранить вариант</button>';
    html += '</div>';
    container.innerHTML = html;
}

function collectAnswers() {
    var groups = {};
    document.querySelectorAll('.answer-input').forEach(function(inp) {
        var id = inp.dataset.id;
        if (!groups[id]) groups[id] = [];
        groups[id].push(inp.value.trim());
    });
    var answers = {};
    Object.keys(groups).forEach(function(id) {
        answers[id] = groups[id].join(' ');
    });
    return answers;
}

function hasUnansweredTasks() {
    var answered = {};
    document.querySelectorAll('.answer-input').forEach(function(inp) {
        var id = inp.dataset.id;
        if (answered[id] === undefined) answered[id] = false;
        if (inp.value.trim() !== '') answered[id] = true;
    });
    return Object.keys(answered).some(function(id) { return !answered[id]; });
}

async function checkAll() {
    var inputs = document.querySelectorAll('.answer-input');
    var allCorrect = true;
    var groups = {};

    inputs.forEach(function(inp) {
        var id = inp.dataset.id;
        if (!groups[id]) groups[id] = {inputs: [], card: inp.closest('.task-card')};
        groups[id].inputs.push(inp);
    });

    var answers = collectAnswers();

    var checkBtn = document.getElementById('checkBtn');
    var original = checkBtn.innerHTML;
    checkBtn.disabled = true;
    checkBtn.innerHTML = '⏳ Проверка...';

    try {
        const r = await fetch('/student/variant/' + VARIANT_ID + '/check', {
            method: 'POST',
            credentials: 'include',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(answers)
        });
        if (!r.ok) throw new Error('Ошибка проверки: ' + r.status);
        const data = await r.json();

        data.results.forEach(function(res) {
            var g = groups[String(res.variant_task_id)];
            if (!g) return;
            var card = g.card;
            var feedback = card.querySelector('.result-feedback');
            var retryBtn = card.querySelector('.retry-btn');
            var answered = g.inputs.some(function(inp) { return inp.value.trim() !== ''; });

            card.classList.remove('correct', 'incorrect');

            if (!answered) {
                feedback.innerHTML = '<span class="text-muted fw-bold">⚠️ Нет ответа</span>';
                retryBtn.innerHTML = '';
                allCorrect = false;
                return;
            }

            card.classList.add(res.is_correct ? 'correct' : 'incorrect');

            if (res.is_correct) {
                feedback.innerHTML = '<span class="text-success fw-bold">✅ Верно</span>';
                g.inputs.forEach(function(inp) { inp.disabled = true; });
                retryBtn.innerHTML = '';
            } else {
                feedback.innerHTML = '<span class="text-danger fw-bold">❌ Неверно</span>';
                retryBtn.innerHTML = '<button class="btn btn-sm btn-outline-warning" onclick="retryTask(this)">🔄 Перерешать</button>';
                allCorrect = false;
            }
        });
    } catch (error) {
        alert('Ошибка проверки ответов');
        console.error('Error:', error);
    } finally {
        checkBtn.disabled = false;
        checkBtn.innerHTML = original;
    }

    if (allCorrect) {
        finalSubmit();
    }
}

function retryTask(btn) {
    var card = btn.closest('.task-card');
    var inputs = card.querySelectorAll('.answer-input');
    var feedback = card.querySelector('.result-feedback');

    inputs.forEach(function(inp) {
        inp.disabled = false;
        inp.value = '';
    });
    if (inputs.length > 0) inputs[0].focus();
    card.classList.remove('correct', 'incorrect');
    feedback.innerHTML = '';
    btn.remove();
}

async function finalSubmit() {
    var answers = collectAnswers();

    if (hasUnansweredTasks() && !confirm('Не все задания решены. Сохранить вариант с пустыми ответами?')) {
        return;
    }

    var checkBtn = document.getElementById('checkBtn');
    var finalBtn = document.getElementById('finalBtn');
    var originalFinal = finalBtn.innerHTML;
    checkBtn.disabled = true;
    finalBtn.disabled = true;
    finalBtn.innerHTML = '⏳ Сохранение...';

    try {
        const r = await fetch('/student/variant/' + VARIANT_ID + '/submit', {
            method: 'POST',
            credentials: 'include',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(answers)
        });

        if (!r.ok) throw new Error('Ошибка отправки: ' + r.status);

        const data = await r.json();

        data.results.forEach(function(res) {
            var card = document.querySelector('.task-card[data-id="' + res.variant_task_id + '"]');
            if (!card) return;
            card.classList.remove('correct', 'incorrect');
            var feedback = card.querySelector('.result-feedback');
            var answered = res.user_answer && String(res.user_answer).trim() !== '';
            if (!answered) {
                feedback.innerHTML = '<span class="text-muted fw-bold">⚠️ Нет ответа. Правильный ответ: ' + res.correct_answer + '</span>';
            } else if (res.is_correct) {
                card.classList.add('correct');
                feedback.innerHTML = '<span class="text-success fw-bold">✅ Верно</span>';
            } else {
                card.classList.add('incorrect');
                feedback.innerHTML = '<span class="text-danger fw-bold">❌ Неверно. Правильный ответ: ' + res.correct_answer + '</span>';
            }
            card.querySelector('.retry-btn').innerHTML = '';
            card.querySelectorAll('.answer-input').forEach(function(inp) { inp.disabled = true; });
        });

        document.getElementById('finalSection').classList.remove('d-none');
        document.getElementById('finalResults').innerHTML = '<div class="alert alert-info fs-5">✅ Верно: ' + data.score + ' из ' + data.total + '</div>';
        document.getElementById('tasks').scrollIntoView({behavior: 'smooth'});

        setTimeout(function() {
            window.location.href = '/student/dashboard';
        }, 2000);
    } catch (error) {
        alert('Ошибка сохранения ответов');
        console.error('Error:', error);
        checkBtn.disabled = false;
        finalBtn.disabled = false;
        finalBtn.innerHTML = originalFinal;
    }
}

loadVariant();
