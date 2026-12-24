async function saveProfile() {
    const formData = new FormData();
    formData.append('last_name', document.getElementById('lastName').value);
    formData.append('first_name', document.getElementById('firstName').value);
    formData.append('patronymic', document.getElementById('patronymic').value);

    const r = await fetch('/profile/update', {
        method: 'POST',
        credentials: 'include',
        body: formData
    });

    if (r.ok) {
        document.getElementById('message').innerHTML = '<div class="alert alert-success">✅ Сохранено</div>';
        setTimeout(() => location.reload(), 1000);
    } else {
        document.getElementById('message').innerHTML = '<div class="alert alert-danger">❌ Ошибка</div>';
    }
}
