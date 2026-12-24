function loadTasks() {
    const container = document.getElementById('tasksList');
    container.innerHTML = '<div class="text-center"><div class="spinner-border" role="status"></div></div>';

    const number = document.getElementById('filterNumber').value;
    const difficulty = document.getElementById('filterDifficulty').value;
    const search = document.getElementById('searchInput').value.trim();

    let url = '/student/api/bank?limit=9999';
    if (number) url += '&task_number=' + number;
    if (difficulty) url += '&difficulty=' + difficulty;
    if (search) url += '&search=' + encodeURIComponent(search);

    fetch(url, {credentials: 'include'})
    .then(response => {
        if (!response.ok) throw new Error('Ошибка загрузки: ' + response.status);
        return response.json();
    })
    .then(tasks => {
        const filtered = tasks;

        if (filtered.length === 0) {
            container.innerHTML = '<div class="alert alert-info">📭 Заданий не найдено</div>';
            return;
        }

        const grouped = {};
        filtered.forEach(task => {
            if (!grouped[task.task_number]) grouped[task.task_number] = [];
            grouped[task.task_number].push(task);
        });

        const diffMap = {easy:'Изи',medium:'База',hard:'Хард',impossible:'💀 Легче умереть'};
        const diffColor = {easy:'success',medium:'warning text-dark',hard:'danger',impossible:'dark'};

        let html = '<div class="accordion" id="tasksAccordion">';
        const sortedNumbers = Object.keys(grouped).sort((a, b) => parseInt(a) - parseInt(b));

        sortedNumbers.forEach(num => {
            const tasksForNumber = grouped[num];
            html += '<div class="accordion-item">';
            html += '<h2 class="accordion-header">';
            html += '<button class="accordion-button collapsed" type="button" data-bs-toggle="collapse" data-bs-target="#collapse' + num + '">';
            html += (num == 19 ? 'Теория игр' : 'Задание №' + num) + ' (' + tasksForNumber.length + ' заданий)';
            html += '</button></h2>';
            html += '<div id="collapse' + num + '" class="accordion-collapse collapse" data-bs-parent="#tasksAccordion">';
            html += '<div class="accordion-body">';

            tasksForNumber.forEach(function(task) {
                html += '<div class="task-card">';
                html += '<div class="d-flex justify-content-between align-items-start mb-2">';
                html += '<span class="fw-bold">#' + task.order_in_file + ' (ID: ' + task.id + ')</span>';
                if (task.difficulty && task.difficulty !== 'base') {
                    html += '<span class="diff-badge badge bg-' + diffColor[task.difficulty] + '">' + diffMap[task.difficulty] + '</span>';
                }
                html += '</div>';
                html += '<p class="mb-2">' + task.text.replace(/\n/g, '<br>') + '</p>';
                html += taskImagesHtml(task.image_url);
                if (task.file_url) {
                    task.file_url.split('\n').forEach(function(url) {
                        html += '<p class="mb-1"><a href="' + url + '" class="btn btn-outline-primary btn-sm" target="_blank"><i class="bi bi-download"></i> Скачать файл</a></p>';
                    });
                }
                html += '</div>';
            });

            html += '</div></div></div>';
        });
        html += '</div>';
        container.innerHTML = html;
    })
    .catch(error => {
        container.innerHTML = '<div class="alert alert-danger">❌ Ошибка загрузки: ' + error.message + '</div>';
        console.error('Error:', error);
    });
}

document.addEventListener('DOMContentLoaded', loadTasks);
