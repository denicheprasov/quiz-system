async function generateVariant() {
    document.querySelector('.btn-success').disabled = true;
    document.querySelector('.btn-success').innerHTML = '⏳ Генерация...';

    const response = await fetch('/student/api/generate-variant', {
        method: 'POST',
        credentials: 'include',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({})
    });

    document.querySelector('.btn-success').disabled = false;
    document.querySelector('.btn-success').innerHTML = '🎲 Сгенерировать вариант';

    if (!response.ok) {
        alert('Ошибка генерации варианта');
        return;
    }

    const result = await response.json();
    document.getElementById('result').style.display = 'block';
    document.getElementById('takeLink').href = '/student/variant/' + result.id;
}
