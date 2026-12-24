let sessionId = null;
let currentTasks = [];
let currentIndex = 0;
let correctCount = 0;

document.getElementById('startForm').addEventListener('submit', async function(e) {
    e.preventDefault();
    
    const count = parseInt(document.getElementById('taskCount').value);
    const numberVal = document.getElementById('taskNumber').value;
    let taskNumbers = null;
    if (numberVal) {
        taskNumbers = [parseInt(numberVal)];
    }
    
    const data = {
        count: count,
        task_numbers: taskNumbers
    };
    
    document.getElementById('startScreen').style.display = 'none';
    document.getElementById('practiceScreen').style.display = 'block';
    
    try {
        const response = await fetch('/student/api/practice/start', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            credentials: 'include',
            body: JSON.stringify(data)
        });
        
        const session = await response.json();
        sessionId = session.id;
        currentTasks = session.tasks || [];
        currentIndex = 0;
        correctCount = 0;
        
        if (currentTasks.length === 0) {
            alert('Нет заданий для тренировки');
            location.reload();
            return;
        }
        
        showTask(0);
        updateProgress();
        
    } catch (error) {
        alert('Ошибка начала тренировки');
        console.error('Error:', error);
        location.reload();
    }
});

function generateAnswerInputs(taskData, answered, userAnswer) {
    var count = taskData.answer_count || 1;
    var html = '';
    var userParts = userAnswer ? userAnswer.split(/\s+/) : [];

    if (taskData.task_number == 19) {
        var layout = [1, 2, 1];
        var labels = ['№ 19', '№ 20', '№ 21'];
        var idx = 0;
        for (var row = 0; row < layout.length; row++) {
            html += '<div class="mb-2"><small class="text-muted fw-bold">' + labels[row] + '</small><div class="d-flex gap-2 mt-1">';
            for (var j = 0; j < layout[row]; j++) {
                var val = userParts[idx] || '';
                html += '<input type="text" class="form-control answer-input" data-idx="' + idx + '" value="' + val + '" ' + (answered ? 'disabled' : '') + ' style="width:120px">';
                idx++;
            }
            html += '</div></div>';
        }
    } else if (taskData.task_number == 25) {
        var idx = 0;
        for (var row = 0; row < 8; row++) {
            html += '<div class="mb-2"><small class="text-muted fw-bold">' + (row + 1) + '</small><div class="d-flex gap-2 mt-1">';
            for (var j = 0; j < 2; j++) {
                var val = userParts[idx] || '';
                html += '<input type="text" class="form-control answer-input" data-idx="' + idx + '" value="' + val + '" ' + (answered ? 'disabled' : '') + ' style="width:120px">';
                idx++;
            }
            html += '</div></div>';
        }
    } else {
        html = '<div class="d-flex gap-2">';
        for (var i = 0; i < count; i++) {
            var val = userParts[i] || '';
            html += '<input type="text" class="form-control answer-input" data-idx="' + i + '" value="' + val + '" ' + (answered ? 'disabled' : '') + ' style="width:120px">';
        }
        html += '</div>';
    }
    return html;
}

function showTask(index) {
    const container = document.getElementById('taskContainer');
    const task = currentTasks[index];
    
    if (!task) {
        finishPractice();
        return;
    }
    
    const taskData = task.task;
    const answered = task.user_answer !== null && task.user_answer !== undefined;
    
    let html = `
        <div class="card">
            <div class="card-body">
                <h6>Задание №${taskData.task_number}</h6>
                <hr>
                <p>${taskData.text.replace(/\n/g, '<br>')}</p>
                ${taskImagesHtml(taskData.image_url, 'display:block;margin:12px auto')}
                ${taskData.file_url ? `<p class="mt-2"><a href="${taskData.file_url}" class="btn btn-outline-primary btn-sm" target="_blank"><i class="bi bi-download"></i> Скачать файл</a></p>` : ''}
                <div class="mt-3" id="answerFields">
                    <label class="form-label">Ваш ответ:</label>
                    ${generateAnswerInputs(taskData, answered, task.user_answer)}
                    ${answered ? `
                        <div class="mt-2">
                            <span class="badge ${task.is_correct ? 'bg-success' : 'bg-danger'}">
                                ${task.is_correct ? '✅ Правильно' : '❌ Неправильно'}
                            </span>
                        </div>
                    ` : `
                        <button class="btn btn-success mt-2" onclick="submitAnswer(${taskData.id})">
                            <i class="bi bi-check"></i> Проверить
                        </button>
                    `}
                </div>
            </div>
        </div>
    `;
    
    container.innerHTML = html;
    
    // Обновляем кнопки
    document.getElementById('prevBtn').disabled = index === 0;
    var nextBtn = document.getElementById('nextBtn');
    if (index === currentTasks.length - 1) {
        nextBtn.innerHTML = '🏁 Завершить тренировку';
        nextBtn.className = 'btn btn-success';
        nextBtn.onclick = function() { finishPractice(); };
    } else {
        nextBtn.innerHTML = 'Далее <i class="bi bi-arrow-right"></i>';
        nextBtn.className = 'btn btn-primary';
        nextBtn.onclick = function() { nextTask(); };
    }
}

async function submitAnswer(taskId) {
    var inputs = document.querySelectorAll('.answer-input');
    var parts = [];
    inputs.forEach(function(inp) { parts.push(inp.value.trim()); });
    var answer = parts.join(' ');
    
    if (!answer) {
        alert('Введите ответ');
        return;
    }
    
    try {
        const response = await fetch(`/student/api/practice/${sessionId}/answer`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            credentials: 'include',
            body: JSON.stringify({
                task_id: taskId,
                answer: answer
            })
        });
        
        const result = await response.json();
        
        if (result.is_correct) {
            correctCount++;
        }
        
        updateProgress();
        
        // Обновляем задание
        const task = currentTasks[currentIndex];
        task.user_answer = answer;
        task.is_correct = result.is_correct;
        task.points_earned = result.points_earned;
        
        showTask(currentIndex);
        
        if (result.completed) {
            finishPractice();
        }
        
    } catch (error) {
        alert('Ошибка при проверке ответа');
        console.error('Error:', error);
    }
}

function updateProgress() {
    const total = currentTasks.length;
    const answered = currentTasks.filter(t => t.user_answer !== null && t.user_answer !== undefined).length;
    const progress = total > 0 ? (answered / total) * 100 : 0;
    
    document.getElementById('progressText').textContent = `Вопрос ${currentIndex + 1} из ${total}`;
    document.getElementById('progressBar').style.width = progress + '%';
    document.getElementById('scoreText').textContent = `Правильно: ${correctCount}`;
}

function nextTask() {
    if (currentIndex < currentTasks.length - 1) {
        currentIndex++;
        showTask(currentIndex);
        updateProgress();
    }
}

function prevTask() {
    if (currentIndex > 0) {
        currentIndex--;
        showTask(currentIndex);
        updateProgress();
    }
}

async function finishPractice() {
    if (sessionId) {
        await fetch('/student/api/practice/' + sessionId + '/finish', {method: 'POST', credentials: 'include'});
    }
    
    document.getElementById('practiceScreen').style.display = 'none';
    document.getElementById('resultScreen').style.display = 'block';
    
    document.getElementById('finalCorrect').textContent = correctCount;
    document.getElementById('finalTotal').textContent = currentTasks.length;
    document.getElementById('finalPercent').textContent = currentTasks.length > 0 
        ? Math.round((correctCount / currentTasks.length) * 100) 
        : 0;
}
