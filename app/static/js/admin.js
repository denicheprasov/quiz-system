// Функция загрузки статистики


// Функция загрузки вариантов
function loadVariants() {
    var container = document.getElementById('variantsList');
    container.innerHTML = '<div class="text-center"><div class="spinner-border" role="status"></div></div>';
    
    fetch('/variants/', {credentials: 'include'})
    .then(function(response) {
        if (!response.ok) throw new Error('Ошибка загрузки вариантов');
        return response.json();
    })
    .then(function(variants) {
        if (variants.length === 0) {
            container.innerHTML = '<div class="alert alert-info">📭 Нет созданных вариантов</div>';
            return;
        }
        
        var html = '<div class="row">';
        for (var i = 0; i < variants.length; i++) {
            var v = variants[i];
            var tasksCount = v.variant_tasks ? v.variant_tasks.length : 0;
            
            html += '<div class="col-md-4 mb-3">';
            html += '<div class="card h-100">';
            html += '<div class="card-body d-flex flex-column">';
            html += '<h5 class="card-title">' + v.title + '</h5>';
            html += '<p class="card-text flex-grow-1">' + (v.description || 'Описание отсутствует') + '</p>';
            html += '<p class="text-muted small mb-1">Создал: ' + (v.created_by_name || 'Неизвестно') + '</p>';
            html += '<p class="text-muted small mb-2">Заданий: ' + tasksCount + '</p>';
            html += '<p class="small mb-2">' + 
                (v.assigned_students && v.assigned_students.length > 0
                    ? '<span class="text-success">✅ Выдан: ' + v.assigned_students.join(', ') + '</span>'
                    : '<span class="text-secondary">⏳ Не выдан</span>') +
                '</p>';
            html += '<div class="d-flex align-items-center gap-2 mt-auto">';
            html += '<span class="badge ' + (v.is_active ? 'bg-success' : 'bg-secondary') + '" style="font-size:0.75rem">' + 
                    (v.is_active ? 'Активен' : 'Неактивен') + '</span>';
            html += '<div class="btn-group flex-fill" role="group">';
            html += '<button class="btn btn-outline-info btn-sm" onclick="viewVariant(' + v.id + ')">👁️</button>';
            html += '<a class="btn btn-outline-secondary btn-sm" href="/variants/' + v.id + '/pdf" title="Скачать PDF">📄</a>';
            html += '<button class="btn btn-outline-danger btn-sm" onclick="deleteVariant(' + v.id + ')">🗑️</button>';
            html += '</div>';
            html += '</div>';
            html += '</div>';
            html += '</div>';
            html += '</div>';
        }
        html += '</div>';
        container.innerHTML = html;
    })
    .catch(function(error) {
        container.innerHTML = '<div class="alert alert-danger">❌ Ошибка загрузки вариантов: ' + error.message + '</div>';
        console.error('Error:', error);
    });
}

// Функция загрузки пользователей
function loadStudents() {
    var container = document.getElementById('studentsList');
    container.innerHTML = '<div class="text-center"><div class="spinner-border" role="status"></div></div>';
    
    fetch('/users', {credentials: 'include'})
    .then(function(response) {
        if (!response.ok) throw new Error('Ошибка загрузки пользователей');
        return response.json();
    })
    .then(function(users) {
        if (users.length === 0) {
            container.innerHTML = '<div class="alert alert-info">👤 Нет зарегистрированных пользователей</div>';
            return;
        }
        
        var html = '<div class="table-responsive"><table class="table table-striped">';
        html += '<thead><tr><th>#</th><th>ФИО</th><th>Email</th><th>Роль</th><th>Дата</th><th></th></tr></thead>';
        html += '<tbody>';
        
        for (var i = 0; i < users.length; i++) {
            var u = users[i];
            html += '<tr>';
            html += '<td>' + u.id + '</td>';
            html += '<td>' + (u.display_name || u.username) + '</td>';
            html += '<td>' + u.email + '</td>';
            html += '<td>' + (u.is_teacher ? '<span class="badge bg-primary">Учитель</span>' : '<span class="badge bg-secondary">Ученик</span>') + '</td>';
            html += '<td>' + new Date(u.created_at).toLocaleDateString() + '</td>';
            html += '<td><button class="btn btn-danger btn-sm" onclick="deleteUser(' + u.id + ')">🗑️</button></td>';
            html += '</tr>';
        }
        
        html += '</tbody></table></div>';
        container.innerHTML = html;
    })
    .catch(function(error) {
        container.innerHTML = '<div class="alert alert-danger">❌ Ошибка загрузки пользователей: ' + error.message + '</div>';
        console.error('Error:', error);
    });
}

function deleteUser(userId) {
    if (!confirm('Удалить пользователя? Все его данные будут безвозвратно удалены.')) return;
    
    fetch('/users/' + userId, {
        method: 'DELETE',
        credentials: 'include'
    })
    .then(function(response) {
        if (!response.ok) throw new Error('Ошибка удаления');
        return response.json();
    })
    .then(function() {
        loadStudents();
    })
    .catch(function(error) {
        alert('Ошибка: ' + error.message);
    });
}

// Просмотр/редактирование варианта
var variantModal = null;

function viewVariant(variantId) {
    if (!variantModal) {
        variantModal = new bootstrap.Modal(document.getElementById('resultsModal'));
    }
    variantModal.show();
    renderVariantModal(variantId);
}

function renderVariantModal(variantId) {
    var container = document.getElementById('resultsContent');
    container.innerHTML = '<div class="text-center"><div class="spinner-border" role="status"></div></div>';

    fetch('/variants/' + variantId, {credentials: 'include'})
    .then(function(response) {
        if (!response.ok) throw new Error('Ошибка загрузки');
        return response.json();
    })
    .then(function(variant) {
        var html = '<div class="d-flex justify-content-between align-items-start gap-2">';
        html += '<h5 class="mb-1">' + variant.title + '</h5>';
        html += '<a class="btn btn-outline-secondary btn-sm text-nowrap" href="/variants/' + variant.id + '/pdf" title="Скачать PDF">📄 PDF</a>';
        html += '</div>';
        if (variant.description) html += '<p class="text-muted">' + variant.description + '</p>';
        html += '<div class="mb-3"><label class="form-label small text-muted mb-1">Кому выдать:</label>';
        html += '<div class="d-flex gap-2 mb-1"><button type="button" class="btn btn-outline-secondary btn-sm" onclick="toggleAllStudents(true)">Выбрать всех</button>';
        html += '<button type="button" class="btn btn-outline-secondary btn-sm" onclick="toggleAllStudents(false)">Снять всех</button></div>';
        html += '<div id="assignStudentList" class="border rounded p-2" style="max-height:180px;overflow-y:auto"></div>';
        html += '<div class="mt-1"><label class="small text-muted">Дедлайн (опционально):</label>';
        html += '<input type="date" id="assignDueDate" class="form-control form-control-sm"></div>';
        html += '<button class="btn btn-primary btn-sm mt-1" onclick="assignVariant(' + variant.id + ')">📤 Выдать</button></div>';
        html += '<hr><div class="accordion" id="variantAccordion">';

        if (variant.variant_tasks && variant.variant_tasks.length > 0) {
            variant.variant_tasks.forEach(function(vt) {
                var task = vt.task;
                html += '<div class="accordion-item">';
                html += '<h2 class="accordion-header"><button class="accordion-button collapsed" type="button" data-bs-toggle="collapse" data-bs-target="#vt' + vt.id + '">';
                html += 'Задание ' + vt.order_number;
                if (task) html += ' — ' + task.text.substring(0, 80) + '...';
                html += '</button></h2>';
                html += '<div id="vt' + vt.id + '" class="accordion-collapse collapse" data-bs-parent="#variantAccordion">';
                html += '<div class="accordion-body">';
                if (task) {
                    html += '<p>' + task.text.replace(/\n/g, '<br>') + '</p>';
                    html += taskImagesHtml(task.image_url);
                    if (task.file_url) html += '<p class="mt-2"><a href="' + task.file_url + '" class="btn btn-outline-primary btn-sm" target="_blank"><i class="bi bi-download"></i> Скачать файл</a></p>';
                    html += '<p><strong>Ответ:</strong> ' + task.correct_answer + '</p>';
                    html += '<button class="btn btn-outline-danger btn-sm mt-2" onclick="removeVariantTask(' + variant.id + ', ' + vt.task_bank_id + ')">🗑 Удалить из варианта</button>';
                } else {
                    html += '<p class="text-muted">Задание не найдено в банке</p>';
                    html += '<button class="btn btn-outline-danger btn-sm mt-2" onclick="removeVariantTask(' + variant.id + ', ' + vt.task_bank_id + ')">🗑 Удалить из варианта</button>';
                }
                html += '</div></div></div>';
            });
        } else {
            html += '<p class="text-muted">В варианте нет заданий</p>';
        }

        html += '</div>';
        container.innerHTML = html;

        fetch('/users', {credentials: 'include'})
        .then(function(r) { return r.json(); })
        .then(function(users) {
            var box = document.getElementById('assignStudentList');
            var students = users.filter(function(u) { return !u.is_teacher; });
            if (students.length === 0) {
                box.innerHTML = '<div class="text-muted small">Нет зарегистрированных учеников</div>';
                return;
            }
            var html = '';
            students.forEach(function(u) {
                html += '<div class="form-check">';
                html += '<input class="form-check-input assign-student-checkbox" type="checkbox" value="' + u.id + '" id="stu' + u.id + '">';
                html += '<label class="form-check-label" for="stu' + u.id + '">' + (u.display_name || u.username) + '</label>';
                html += '</div>';
            });
            box.innerHTML = html;
        });
    })
    .catch(function(error) {
        container.innerHTML = '<div class="alert alert-danger">❌ ' + error.message + '</div>';
    });
}

// Удаление задания из варианта
function removeVariantTask(variantId, taskId) {
    if (!confirm('Убрать это задание из варианта?')) return;

    fetch('/variants/' + variantId + '/tasks/' + taskId, {
        method: 'DELETE',
        credentials: 'include'
    })
    .then(function(r) {
        if (!r.ok) { return r.json().then(function(d) { throw new Error(d.detail || 'Ошибка'); }); }
        return r.json();
    })
    .then(function() {
        renderVariantModal(variantId);
        loadVariants();
    })
    .catch(function(e) { alert('Ошибка: ' + e.message); });
}

// Удаление варианта
function deleteVariant(variantId) {
    if (!confirm('Вы уверены, что хотите удалить этот вариант?')) {
        return;
    }
    
    fetch('/variants/' + variantId, {
        method: 'DELETE',
        credentials: 'include'
    })
    .then(function(response) {
        if (!response.ok) throw new Error('Ошибка удаления');
        return response.json();
    })
    .then(function(data) {
        loadVariants();
    })
    .catch(function(error) {
        alert('Ошибка удаления варианта: ' + error.message);
        console.error('Error:', error);
    });
}

// Загрузка групп
function loadGroups() {
    var container = document.getElementById('groupsList');
    container.innerHTML = '<div class="text-center"><div class="spinner-border" role="status"></div></div>';
    
    fetch('/groups/api/list', {credentials: 'include'})
    .then(function(response) {
        if (!response.ok) throw new Error('Ошибка загрузки групп');
        return response.json();
    })
    .then(function(groups) {
        if (groups.length === 0) {
            container.innerHTML = '<div class="alert alert-info">📭 Нет созданных групп</div>';
            return;
        }
        
        var html = '<div class="list-group">';
        for (var i = 0; i < groups.length; i++) {
            var g = groups[i];
            var link = window.location.origin + '/groups/join/' + g.invite_code;
            html += '<div class="list-group-item">';
            html += '<div class="d-flex justify-content-between"><div><strong>' + g.name + '</strong><br><small>Участников: ' + g.member_count + '</small></div>';
            html += '<div><button class="btn btn-sm btn-outline-info" onclick="navigator.clipboard.writeText(\'' + link + '\').then(function(){alert(\'Ссылка скопирована\');})">📋 Копировать ссылку</button>';
            html += ' <button class="btn btn-sm btn-outline-danger" onclick="deleteAdminGroup(' + g.id + ')">🗑</button></div></div>';
            html += '<div class="mt-1"><small class="text-muted">Ссылка: <code>' + link + '</code></small></div>';
            html += '</div>';
        }
        html += '</div>';
        container.innerHTML = html;
    })
    .catch(function(error) {
        container.innerHTML = '<div class="alert alert-danger">❌ Ошибка загрузки групп: ' + error.message + '</div>';
    });
}

function deleteAdminGroup(id) {
    if (!confirm('Удалить группу?')) return;
    fetch('/groups/' + id, {method: 'DELETE', credentials: 'include'})
    .then(function(r) { if (r.ok) loadGroups(); else alert('Ошибка'); });
}

function toggleAllStudents(checked) {
    Array.prototype.forEach.call(
        document.querySelectorAll('.assign-student-checkbox'),
        function(cb) { cb.checked = checked; }
    );
}

function assignVariant(variantId) {
    var checked = document.querySelectorAll('.assign-student-checkbox:checked');
    var studentIds = Array.prototype.slice.call(checked).map(function(cb) { return Number(cb.value); });
    if (studentIds.length === 0) { alert('Выберите хотя бы одного ученика'); return; }
    if (!confirm('Выдать вариант выбранным ученикам (' + studentIds.length + ')?')) return;

    var dueDate = document.getElementById('assignDueDate').value;
    fetch('/variants/' + variantId + '/assign-students', {
        method: 'POST',
        credentials: 'include',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({student_ids: studentIds, due_date: dueDate || null})
    })
    .then(function(r) {
        if (!r.ok) { return r.json().then(function(d) {
            var msg = Array.isArray(d.detail) ? 'Некорректные данные' : (d.detail || 'Ошибка');
            throw new Error(msg);
        }); }
        return r.json();
    })
    .then(function(data) {
        alert('Выдано ученикам: ' + data.assigned + (data.skipped ? ', уже было: ' + data.skipped : ''));
        renderVariantModal(variantId);
        loadVariants();
    })
    .catch(function(e) { alert('Ошибка: ' + e.message); });
}

function createAdminGroup(e) {
    e.preventDefault();
    var name = document.getElementById('groupNameInput').value;
    if (!name) return;

    var formData = new FormData();
    formData.append('name', name);

    fetch('/groups', {method: 'POST', credentials: 'include', body: formData})
    .then(function(r) {
        if (r.ok) { document.getElementById('groupNameInput').value = ''; loadGroups(); }
        else { alert('Ошибка создания группы'); }
    });
}

// Загружаем все данные
document.addEventListener('DOMContentLoaded', function() {
    loadVariants();
    loadStudents();
    loadGroups();
});
