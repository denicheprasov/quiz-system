// Общие помощники, подключаются на всех страницах (см. base.html).

// Картинки задания: image_url может содержать несколько URL через перевод строки.
function taskImagesHtml(imageUrl, style) {
    if (!imageUrl) return '';
    var css = style || 'display:block;margin:8px auto';
    return imageUrl.split('\n')
        .map(function(u) { return u.trim(); })
        .filter(function(u) { return u.length > 0; })
        .map(function(u) {
            return '<img src="' + u + '" class="img-fluid rounded question-image mb-2" style="' + css + '" loading="lazy">';
        })
        .join('');
}

// Подписи и цвета уровней сложности.
var DIFF_MAP = {easy: 'Изи', medium: 'База', hard: 'Хард', impossible: '💀 Легче умереть'};
var DIFF_COLOR = {easy: 'success', medium: 'warning text-dark', hard: 'danger', impossible: 'dark'};
