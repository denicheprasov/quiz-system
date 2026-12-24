async function createVariant(e) {
    e.preventDefault();
    const title = document.getElementById('title').value;
    const formData = new FormData();
    formData.append('title', title);

    const r = await fetch('/variants/new', {
        method: 'POST',
        credentials: 'include',
        body: formData
    });

    if (r.ok) {
        const data = await r.json();
        document.getElementById('result').innerHTML =
            '<div class="alert alert-success">✅ Вариант «' + data.title + '» создан! ' +
            '<a href="/bank" class="alert-link">Перейти в банк</a>, чтобы добавить задания.</div>';
        document.getElementById('title').value = '';
    } else {
        document.getElementById('result').innerHTML = '<div class="alert alert-danger">❌ Ошибка создания</div>';
    }
}
