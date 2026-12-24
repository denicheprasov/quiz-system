async function loadMembers() {
    const r = await fetch('/groups/' + GROUP_ID + '/members', {credentials: 'include'});
    if (!r.ok) { document.getElementById('membersList').innerHTML = '<div class="text-danger">Ошибка</div>'; return; }
    const members = await r.json();
    if (members.length === 0) {
        document.getElementById('membersList').innerHTML = '<div class="text-muted">Нет участников</div>';
        return;
    }
    document.getElementById('membersList').innerHTML = '<ul class="list-group">' +
        members.map(function(m) { return '<li class="list-group-item">' + (m.display_name || m.username) + '</li>'; }).join('') +
        '</ul>';
}

async function loadVariants() {
    const r = await fetch('/groups/' + GROUP_ID + '/api/variants', {credentials: 'include'});
    if (!r.ok) { document.getElementById('variantsList').innerHTML = '<div class="text-danger">Ошибка</div>'; return; }
    const variants = await r.json();
    if (variants.length === 0) {
        document.getElementById('variantsList').innerHTML = '<div class="text-muted">Варианты не выдавались</div>';
        return;
    }
    document.getElementById('variantsList').innerHTML = '<div class="list-group">' +
        variants.map(function(v) {
            return '<a href="/student/variant/' + v.variant_id + '" class="list-group-item list-group-item-action">' +
                '<strong>' + v.title + '</strong><br>' +
                '<small class="text-muted">Выдан ' + v.student_count + ' уч. — ' + new Date(v.assigned_at).toLocaleDateString() + '</small>' +
                '</a>';
        }).join('') +
        '</div>';
}

loadMembers();
loadVariants();
