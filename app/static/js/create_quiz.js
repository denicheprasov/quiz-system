var questionCounter = 0;

// Шаблон для нового задания
function getQuestionTemplate() {
    questionCounter++;
    var id = 'q' + questionCounter;
    
    return `
        <div class="card mb-3 question-card" data-id="${id}">
            <div class="card-header bg-light d-flex justify-content-between align-items-center">
                <strong>Задание #${questionCounter}</strong>
                <button type="button" class="btn btn-danger btn-sm" onclick="removeQuestion(this)">
                    <i class="bi bi-trash"></i>
                </button>
            </div>
            <div class="card-body">
                <div class="mb-2">
                    <label class="form-label">Номер задания (1-27)</label>
                    <input type="number" class="form-control question-number" min="1" max="27" required>
                </div>
                <div class="mb-2">
                    <label class="form-label">Тип задания</label>
                    <select class="form-control task-type">
                        <option value="standard">1-25 (1 балл за всё задание)</option>
                        <option value="extended">26-27 (по 1 баллу за каждое поле)</option>
                    </select>
                </div>
                <div class="mb-2">
                    <label class="form-label">Текст задания</label>
                    <textarea class="form-control question-text" rows="3" required></textarea>
                </div>
                <div class="mb-2">
                    <label class="form-label">Изображение (перетащите или нажмите для выбора)</label>
                    <div class="drop-zone rounded p-3 text-center text-muted">
                        <i class="bi bi-image fs-3"></i>
                        <p class="mb-0 small">Перетащите файл сюда или кликните, чтобы выбрать</p>
                        <input type="file" class="d-none question-image-input" accept="image/*,.pdf">
                    </div>
                    <div class="image-preview mt-2 d-none">
                        <img class="img-fluid rounded question-image">
                        <button type="button" class="btn btn-sm btn-outline-danger mt-1 remove-image">🗑 Удалить</button>
                    </div>
                    <input type="hidden" class="question-image">
                </div>
                
                <hr>
                <h6 class="mt-3">Настройка ответов</h6>
                <p class="text-muted small">
                    <span id="pointsInfo">Задание 1-25: 1 балл за все правильные ответы</span>
                </p>
                
                <div class="mb-2">
                    <label class="form-label">Количество полей для ответа</label>
                    <input type="number" class="form-control answer-count" value="1" min="1" max="10" 
                           onchange="updateAnswerFields(this)">
                </div>
                
                <div class="answers-container">
                    <div class="answer-row row mb-2">
                        <div class="col-md-12">
                            <label class="form-label">Правильный ответ</label>
                            <input type="text" class="form-control correct-answer" placeholder="Например: 42">
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;
}

// Обновление полей для ответов
function updateAnswerFields(input) {
    var card = input.closest('.question-card');
    var container = card.querySelector('.answers-container');
    var count = parseInt(input.value) || 1;
    var taskType = card.querySelector('.task-type').value;
    
    var html = '';
    for (var i = 1; i <= count; i++) {
        html += `
            <div class="answer-row row mb-2">
                <div class="col-md-12">
                    <label class="form-label">Правильный ответ ${i}</label>
                    <input type="text" class="form-control correct-answer" placeholder="Например: 42" required>
                </div>
            </div>
        `;
    }
    container.innerHTML = html;
    
    // Обновляем информацию о баллах
    updatePointsInfo(card);
}

// Обновление информации о баллах
function updatePointsInfo(card) {
    var taskType = card.querySelector('.task-type').value;
    var infoSpan = card.querySelector('#pointsInfo');
    if (taskType === 'extended') {
        var fields = card.querySelectorAll('.correct-answer');
        infoSpan.textContent = 'Задание 26-27: по 1 баллу за каждое правильное поле (максимум ' + fields.length + ' баллов)';
    } else {
        infoSpan.textContent = 'Задание 1-25: 1 балл за все правильные ответы';
    }
}

// Добавление нового задания
function addQuestion() {
    var container = document.getElementById('questionsContainer');
    container.insertAdjacentHTML('beforeend', getQuestionTemplate());
}

// Удаление задания
function removeQuestion(btn) {
    var card = btn.closest('.question-card');
    if (confirm('Удалить это задание?')) {
        card.remove();
    }
}

// Обработка изменения типа задания
document.addEventListener('change', function(e) {
    if (e.target.classList.contains('task-type')) {
        var card = e.target.closest('.question-card');
        updatePointsInfo(card);
    }
});

// Drag & drop загрузка изображений
document.addEventListener('click', function(e) {
    if (e.target.closest('.drop-zone')) {
        var zone = e.target.closest('.drop-zone');
        var input = zone.querySelector('.question-image-input');
        input.click();
    }
});

document.addEventListener('change', function(e) {
    if (e.target.classList.contains('question-image-input')) {
        handleImageUpload(e.target);
    }
});

document.addEventListener('dragover', function(e) {
    var zone = e.target.closest('.drop-zone');
    if (zone) {
        e.preventDefault();
        zone.style.borderColor = 'var(--bs-primary)';
        zone.style.background = 'var(--bs-primary-bg-subtle)';
    }
});

document.addEventListener('dragleave', function(e) {
    var zone = e.target.closest('.drop-zone');
    if (zone) {
        zone.style.borderColor = '';
        zone.style.background = '';
    }
});

document.addEventListener('drop', function(e) {
    var zone = e.target.closest('.drop-zone');
    if (zone) {
        e.preventDefault();
        zone.style.borderColor = '';
        zone.style.background = '';
        var input = zone.querySelector('.question-image-input');
        input.files = e.dataTransfer.files;
        handleImageUpload(input);
    }
});

async function handleImageUpload(input) {
    var file = input.files[0];
    if (!file) return;

    var card = input.closest('.question-card');
    var hiddenInput = card.querySelector('.question-image');
    var preview = card.querySelector('.image-preview');
    var img = preview.querySelector('img');
    var dropZone = card.querySelector('.drop-zone');

    var formData = new FormData();
    formData.append('file', file);

    dropZone.innerHTML = '<div class="spinner-border spinner-border-sm"></div> Загрузка...';

    try {
        var response = await fetch('/upload', {
            method: 'POST',
            credentials: 'include',
            body: formData
        });

        if (!response.ok) throw new Error('Upload failed');

        var result = await response.json();
        hiddenInput.value = result.url;
        img.src = result.url;
        preview.classList.remove('d-none');
        dropZone.classList.add('d-none');
    } catch (err) {
        dropZone.innerHTML = '<i class="bi bi-exclamation-triangle text-danger"></i> Ошибка загрузки';
        console.error(err);
    }
}

// Удаление изображения
document.addEventListener('click', function(e) {
    var btn = e.target.closest('.remove-image');
    if (btn) {
        var card = btn.closest('.question-card');
        card.querySelector('.question-image').value = '';
        card.querySelector('.image-preview').classList.add('d-none');
        card.querySelector('.drop-zone').classList.remove('d-none');
        card.querySelector('.drop-zone').innerHTML =
            '<i class="bi bi-image fs-3"></i><p class="mb-0 small">Перетащите файл сюда или кликните, чтобы выбрать</p>';
        card.querySelector('.question-image-input').value = '';
    }
});

// Сбор данных формы
document.getElementById('quizForm').addEventListener('submit', async function(e) {
    e.preventDefault();
    
    var questions = [];
    var questionCards = document.querySelectorAll('.question-card');
    
    for (var i = 0; i < questionCards.length; i++) {
        var card = questionCards[i];
        
        var number = parseInt(card.querySelector('.question-number').value);
        var text = card.querySelector('.question-text').value;
        var image_url = card.querySelector('.question-image').value;
        var task_type = card.querySelector('.task-type').value;
        
        var answerFields = card.querySelectorAll('.correct-answer');
        var correct_answers = [];
        
        for (var j = 0; j < answerFields.length; j++) {
            var answer = answerFields[j].value;
            if (answer) {
                correct_answers.push(answer);
            }
        }
        
        if (correct_answers.length === 0) {
            alert('У задания #' + number + ' нет правильных ответов!');
            return;
        }
        
        questions.push({
            number: number,
            text: text,
            image_url: image_url || null,
            file_url: file_url || null,
            answer_count: correct_answers.length,
            correct_answers: correct_answers,
            task_type: task_type
        });
    }
    
    if (questions.length === 0) {
        alert('Добавьте хотя бы одно задание!');
        return;
    }
    
    var data = {
        title: document.getElementById('title').value,
        description: document.getElementById('description').value,
        questions: questions
    };
    
    try {
        var response = await fetch('/quizzes/', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            credentials: 'include',
            body: JSON.stringify(data)
        });
        
        var result = await response.json();
        
        if (response.ok) {
            document.getElementById('message').innerHTML = 
                '<div class="alert alert-success">✅ Тест создан! <a href="/dashboard">Вернуться</a></div>';
            document.getElementById('quizForm').reset();
            document.getElementById('questionsContainer').innerHTML = '';
            questionCounter = 0;
        } else {
            document.getElementById('message').innerHTML = 
                '<div class="alert alert-danger">❌ ' + (result.detail || 'Ошибка') + '</div>';
        }
    } catch (error) {
        document.getElementById('message').innerHTML = 
            '<div class="alert alert-danger">❌ Ошибка соединения</div>';
        console.error('Error:', error);
    }
});

// Добавляем первое задание автоматически
document.addEventListener('DOMContentLoaded', function() {
    addQuestion();
});
