document.getElementById('loginForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const email = document.getElementById('email').value;
    const password = document.getElementById('password').value;
    
    try {
        const response = await fetch('/auth/login', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({username: email, password: password})
        });
        
        const result = await response.json();
        
        if (response.ok) {
            const params = new URLSearchParams(window.location.search);
            window.location.href = params.get('next') || '/dashboard';
        } else {
            document.getElementById('message').innerHTML = 
                '<div class="alert alert-danger">❌ ' + (result.detail || 'Ошибка входа') + '</div>';
        }
    } catch (error) {
        document.getElementById('message').innerHTML = 
            '<div class="alert alert-danger">❌ Ошибка соединения</div>';
        console.error('Error:', error);
    }
});
