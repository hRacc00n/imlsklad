import html
import hmac
import os
import time
from collections import defaultdict
from functools import wraps
from threading import Lock

from flask import g, jsonify, request, session, Response
from werkzeug.security import check_password_hash, generate_password_hash

from utils.file_loader import load_json

# Белый список расширений для загружаемых файлов
ALLOWED_IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'png', 'gif', 'webp'}
ALLOWED_DOCUMENT_EXTENSIONS = {
    'jpg', 'jpeg', 'png', 'gif', 'webp',
    'pdf', 'doc', 'docx', 'xls', 'xlsx', 'txt', 'csv'
}

# Маршруты, доступные без авторизации: (HTTP-метод, точный путь)
PUBLIC_EXACT_ROUTES = {
    ('GET', '/api/health'),
    ('POST', '/api/login'),
    ('POST', '/api/logout'),
    ('GET', '/api/auth/me'),
    ('GET', '/api/complaint-categories'),
    ('POST', '/api/complaints'),
    ('POST', '/api/tasks/receipt'),
}

# Публичные префиксы (для будущих коротких скрытых ссылок ЭйрТрафик)
PUBLIC_GET_PREFIXES = (
    '/s/',
    '/api/s/',
)

# Простой потокобезопасный ограничитель частоты запросов (rate limiter)
_rate_limit_lock = Lock()
_rate_limit_hits = defaultdict(list)


def hash_password(password: str) -> str:
    """Хэшировать пароль перед сохранением в users.json"""
    return generate_password_hash(password)


def is_password_hashed(stored_password: str) -> bool:
    """Проверить, хранится ли пароль уже в виде хэша"""
    if not isinstance(stored_password, str):
        return False
    return stored_password.startswith(('scrypt:', 'pbkdf2:'))


def verify_password(stored_password: str, plain_password: str) -> bool:
    """
    Проверить пароль.
    Поддерживает и новые хэши, и старые открытые пароли (для мягкой миграции).
    """
    if not stored_password or not plain_password:
        return False

    if is_password_hashed(stored_password):
        return check_password_hash(stored_password, plain_password)

    # Старый незахэшированный пароль — безопасное сравнение
    return hmac.compare_digest(str(stored_password), str(plain_password))


def get_client_ip() -> str:
    """Получить реальный IP клиента с учётом прокси Nginx"""
    forwarded = request.headers.get('X-Forwarded-For', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.remote_addr or 'unknown'


def check_rate_limit(bucket: str, limit: int, window_seconds: int) -> bool:
    """
    Возвращает True, если запрос разрешён, и False, если лимит превышен.
    """
    now = time.time()
    key = f'{bucket}:{get_client_ip()}'

    with _rate_limit_lock:
        timestamps = [t for t in _rate_limit_hits[key] if now - t < window_seconds]
        if len(timestamps) >= limit:
            _rate_limit_hits[key] = timestamps
            return False
        timestamps.append(now)
        _rate_limit_hits[key] = timestamps
        return True


def is_allowed_file(filename: str, allowed_extensions=None) -> bool:
    """Проверить, что расширение файла входит в белый список"""
    if not filename or '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    allowed = allowed_extensions if allowed_extensions is not None else ALLOWED_DOCUMENT_EXTENSIONS
    return ext in allowed


def get_safe_extension(filename: str, allowed_extensions=None, default: str = '') -> str:
    """Вернуть безопасное расширение в нижнем регистре или default"""
    if not filename or '.' not in filename:
        return default
    ext = filename.rsplit('.', 1)[1].lower()
    allowed = allowed_extensions if allowed_extensions is not None else ALLOWED_DOCUMENT_EXTENSIONS
    return ext if ext in allowed else default


def set_session_user(user: dict) -> None:
    """Записать авторизованного пользователя в защищённую сессию Flask"""
    session.clear()
    session.permanent = True
    session['user_id'] = user['id']
    session['login'] = user.get('login', '')


def clear_session() -> None:
    """Очистить сессию пользователя"""
    session.clear()


def get_current_user():
    """
    Возвращает актуальные данные текущего авторизованного пользователя (без пароля)
    или None, если пользователь не вошёл / был удалён.
    """
    if hasattr(g, '_current_user_loaded'):
        return g._current_user

    user_id = session.get('user_id')
    if user_id is None:
        g._current_user = None
        g._current_user_loaded = True
        return None

    users = load_json('users.json')
    found_user = None
    for u in users:
        if u.get('id') == user_id:
            found_user = {k: v for k, v in u.items() if k != 'password'}
            break

    if found_user is None:
        # Пользователь был удалён — сбрасываем сессию
        session.clear()

    g._current_user = found_user
    g._current_user_loaded = True
    return found_user


def is_current_user_admin() -> bool:
    """Проверить, является ли текущий пользователь администратором"""
    user = get_current_user()
    return bool(user and user.get('role') == 'admin')


def _wants_html_response():
    """Определяет, открыт ли URL напрямую в браузере (а не через axios/fetch)."""
    if request.method != 'GET':
        return False
    if request.headers.get('Sec-Fetch-Dest') == 'document':
        return True
    accept = request.headers.get('Accept', '')
    return 'text/html' in accept and 'application/json' not in accept


def _auth_error_response(message, status_code=401):
    """Возвращает HTML-страницу при открытии в браузере и JSON для API-запросов."""
    if not _wants_html_response():
        return jsonify({'success': False, 'message': message}), status_code

    title = 'Требуется авторизация' if status_code == 401 else 'Доступ запрещён'
    subtitle = (
        'Для просмотра этой страницы или файла необходимо войти в систему IMLSKLAD.'
        if status_code == 401
        else 'У вашей учётной записи недостаточно прав для доступа к этому разделу.'
    )

    page = """<!DOCTYPE html>
        <html lang="ru">
        <head>
        <meta charset="UTF-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <title>__CODE__ — __TITLE__ | IMLSKLAD</title>
        <style>
            * { box-sizing: border-box; margin: 0; padding: 0; }
            body {
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 20px;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: #f1f5f9;
            color: #0f172a;
            }
            .card {
            width: 100%;
            max-width: 440px;
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 16px;
            padding: 36px 28px;
            text-align: center;
            box-shadow: 0 10px 30px rgba(15, 23, 42, 0.08);
            }
            .icon {
            width: 56px;
            height: 56px;
            margin: 0 auto 18px;
            border-radius: 14px;
            background: #eff6ff;
            color: #2563eb;
            display: flex;
            align-items: center;
            justify-content: center;
            }
            .code {
            display: inline-block;
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 0.06em;
            color: #64748b;
            margin-bottom: 8px;
            text-transform: uppercase;
            }
            h1 {
            font-size: 22px;
            font-weight: 700;
            margin-bottom: 10px;
            color: #0f172a;
            }
            p {
            font-size: 14px;
            line-height: 1.55;
            color: #475569;
            margin-bottom: 24px;
            }
            .btn {
            display: inline-block;
            width: 100%;
            padding: 12px 18px;
            border-radius: 10px;
            background: #2563eb;
            color: #ffffff;
            font-size: 15px;
            font-weight: 600;
            text-decoration: none;
            transition: background 0.15s ease;
            }
            .btn:hover { background: #1d4ed8; }
            .brand {
            margin-top: 20px;
            font-size: 12px;
            color: #94a3b8;
            font-weight: 600;
            letter-spacing: 0.04em;
            }
        </style>
        </head>
        <body>
        <main class="card">
            <div class="icon" aria-hidden="true">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
                <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
            </svg>
            </div>
            <div class="code">Ошибка __CODE__</div>
            <h1>__TITLE__</h1>
            <p>__SUBTITLE__</p>
            <a href="/" class="btn">Войти в систему</a>
            <div class="brand">IMLSKLAD</div>
        </main>
        </body>
        </html>"""

    rendered = (
        page
        .replace('__CODE__', str(status_code))
        .replace('__TITLE__', html.escape(title))
        .replace('__SUBTITLE__', html.escape(subtitle))
    )
    return Response(rendered, status=status_code, mimetype='text/html')

def login_required(fn):
    """Декоратор: доступ только авторизованным пользователям"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if get_current_user() is None:
            return _auth_error_response('Требуется авторизация', 401)
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    """Декоратор: доступ только администраторам"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if user is None:
            return _auth_error_response('Требуется авторизация', 401)
        if user.get('role') != 'admin':
            return _auth_error_response('Недостаточно прав (требуется администратор)', 403)
        return fn(*args, **kwargs)
    return wrapper


def is_public_request() -> bool:
    """Определить, относится ли текущий запрос к белому списку публичных маршрутов"""
    if request.method == 'OPTIONS':
        return True

    path = request.path
    method = request.method

    if (method, path) in PUBLIC_EXACT_ROUTES:
        # Запрос неактивных категорий жалоб разрешён только админу
        if path == '/api/complaint-categories' and request.args.get('include_inactive') == 'true':
            return False
        return True

    if method == 'GET' and any(path.startswith(prefix) for prefix in PUBLIC_GET_PREFIXES):
        return True

    return False

def is_public_request() -> bool:
    """Определить, относится ли текущий запрос к белому списку публичных маршрутов"""
    if request.method == 'OPTIONS':
        return True

    path = request.path
    method = request.method

    if (method, path) in PUBLIC_EXACT_ROUTES:
        # Запрос неактивных категорий жалоб разрешён только админу
        if path == '/api/complaint-categories' and request.args.get('include_inactive') == 'true':
            return False
        return True

    if method == 'GET' and any(path.startswith(prefix) for prefix in PUBLIC_GET_PREFIXES):
        return True

    return False


def enforce_global_auth():
    """
    Глобальная защита: закрывает все маршруты /api/* и /uploads/*,
    если они не входят в белый список публичных маршрутов.
    """
    path = request.path
    if not (path.startswith('/api/') or path.startswith('/uploads/')):
        return None

    if is_public_request():
        return None

    if get_current_user() is None:
        return _auth_error_response('Требуется авторизация', 401)

    return None