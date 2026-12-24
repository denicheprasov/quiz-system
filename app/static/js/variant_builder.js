document.getElementById('variantForm').addEventListener('submit', async function(e) {
    e.preventDefault();

    const data = {
        title: document.getElementById('title').value
    };

    document.getElementById('generateBtn').disabled = true;
    document.getElementById('progress').style.display = 'block';
    document.getElementById('result').style.display = 'none';

    try {
        const response = await fetch('/variants/generate', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            credentials: 'include',
            body: JSON.stringify(data)
        });

        const result = await response.json();

        document.getElementById('progress').style.display = 'none';
        document.getElementById('result').style.display = 'block';

        let html = '<div class="alert alert-success">';
        html += '<h5>✅ Вариант создан!</h5>';
        html += '<p><strong>Название:</strong> ' + result.title + '</p>';
        html += '<p><strong>Заданий:</strong> ' + result.variant_tasks.length + '</p>';
        html += '<p><strong>Статус:</strong> ' + (result.is_active ? 'Активен' : 'Неактивен') + '</p>';
        html += '<a href="/admin" class="btn btn-primary">Перейти в админ-панель</a>';
        html += '</div>';

        document.getElementById('result').innerHTML = html;

    } catch (error) {
        document.getElementById('progress').style.display = 'none';
        document.getElementById('result').style.display = 'block';
        document.getElementById('result').innerHTML =
            '<div class="alert alert-danger">❌ Ошибка генерации: ' + error.message + '</div>';
    } finally {
        document.getElementById('generateBtn').disabled = false;
    }
});
