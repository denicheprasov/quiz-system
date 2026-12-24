document.getElementById('registerForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const data = {
        username: document.getElementById('email').value,
        last_name: document.getElementById('lastName').value,
        first_name: document.getElementById('firstName').value,
        patronymic: document.getElementById('patronymic').value,
        email: document.getElementById('email').value,
        password: document.getElementById('password').value,
        is_teacher: false
    };
    
    try {
        const response = await fetch('/auth/register', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(data)
        });
        const result = await response.json();
        if (response.ok) {
            const next = new URLSearchParams(window.location.search).get('next');
            if (next) {
                window.location.href = '/login?next=' + encodeURIComponent(next);
            } else {
                window.location.href = '/login';
            }
        } else {
            document.getElementById('message').innerHTML = 
                `<div class="alert alert-danger">❌ ${result.detail}</div>`;
        }
    } catch (error) {
        document.getElementById('message').innerHTML = 
            '<div class="alert alert-danger">❌ Ошибка соединения</div>';
    }
});
