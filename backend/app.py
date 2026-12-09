import io
import os
import secrets
import sys
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

# Загружаем переменные окружения из backend/data/.env
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, 'data', '.env'))

from mail_parsers.scheduler import MailScheduler
from routes.auth import register_auth_routes
from routes.calendar import register_calendar_routes
from routes.shared_links import register_shared_links_routes
from routes.comments import register_comments_routes
from routes.complaints import register_complaints_routes
from routes.error_types import register_error_types_routes
from routes.gallery import register_gallery_routes
from routes.health import register_health_routes
from routes.notifications import register_notifications_routes
from routes.personal_tasks import register_personal_tasks_routes
from routes.push import register_push_routes
from routes.regional_contractors import register_regional_contractors_routes
from routes.roles import register_roles_routes
from routes.sse import register_sse_routes
from routes.statistics import register_statistics_routes
from routes.tasks import register_tasks_routes
from routes.users import register_users_routes
from services.user_service import migrate_plaintext_passwords
from utils.security import enforce_global_auth

# Переопределяем stdout ПОСЛЕ всех импортов
if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
if hasattr(sys.stderr, 'buffer'):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

ENVIRONMENT = os.getenv('ENVIRONMENT', 'local').lower()
IS_PRODUCTION = ENVIRONMENT == 'production'

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False
app.json.ensure_ascii = False

# Секретный ключ для подписи cookie-сессий
secret_key = os.getenv('SECRET_KEY')
if not secret_key:
    secret_key = secrets.token_hex(32)
    print('[SECURITY] ВНИМАНИЕ: SECRET_KEY не задан в data/.env — используется временный ключ')

app.config['SECRET_KEY'] = secret_key
app.config['SESSION_COOKIE_NAME'] = 'imlsklad_session'
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = IS_PRODUCTION
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=14)
app.config['MAX_CONTENT_LENGTH'] = 30 * 1024 * 1024  # 30 МБ

# Ограниченный CORS с поддержкой cookie
allowed_origins = ['https://imlsklad.ru', 'https://www.imlsklad.ru']
if not IS_PRODUCTION:
    allowed_origins.extend([
        'http://localhost:5173',
        'http://127.0.0.1:5173',
        'http://localhost:3000',
    ])

CORS(app, origins=allowed_origins, supports_credentials=True)

# Глобальная проверка авторизации для /api/* и /uploads/*
app.before_request(enforce_global_auth)


@app.after_request
def add_security_headers(response):
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    return response


@app.errorhandler(413)
def request_entity_too_large(e):
    return jsonify({
        'success': False,
        'message': 'Размер загружаемых данных превышает лимит 30 МБ'
    }), 413


# Однократный перевод старых открытых паролей в хэш
migrate_plaintext_passwords()

# Регистрация маршрутов
register_health_routes(app)
register_auth_routes(app)
register_users_routes(app)
register_roles_routes(app)
register_sse_routes(app)
register_tasks_routes(app)
register_error_types_routes(app)
register_complaints_routes(app)
register_statistics_routes(app)
register_comments_routes(app)
register_notifications_routes(app)
register_regional_contractors_routes(app)
register_push_routes(app)
register_gallery_routes(app)
register_personal_tasks_routes(app)
register_calendar_routes(app)
register_shared_links_routes(app)


@app.route('/uploads/<filename>')
def uploaded_file(filename):
    upload_dir = os.path.join(BASE_DIR, 'data', 'uploads')
    return send_from_directory(upload_dir, filename)


@app.route('/uploads/photos/<filename>')
def uploaded_photo(filename):
    upload_dir = os.path.join(BASE_DIR, 'data', 'uploads', 'photos')
    return send_from_directory(upload_dir, filename)


@app.route('/uploads/invoices/<filename>')
def uploaded_invoice(filename):
    upload_dir = os.path.join(BASE_DIR, 'data', 'uploads', 'invoices')
    return send_from_directory(upload_dir, filename)


@app.route('/uploads/airtraffic/<filename>')
def uploaded_airtraffic(filename):
    upload_dir = os.path.join(BASE_DIR, 'data', 'uploads', 'airtraffic')
    return send_from_directory(upload_dir, filename)


# Запуск планировщика почты (только один экземпляр на все процессы)
_scheduler_lock_file = None
mail_scheduler = None


def _start_mail_scheduler_once():
    global _scheduler_lock_file, mail_scheduler

    if os.getenv('ENABLE_MAIL_SCHEDULER', 'true').lower() == 'false':
        print('[SCHEDULER] Отключён через ENABLE_MAIL_SCHEDULER=false')
        return

    # Локально при debug=True не запускаем планировщик в родительском процессе reloader'а
    is_debug_reloader_parent = (
        __name__ == '__main__'
        and not IS_PRODUCTION
        and os.environ.get('WERKZEUG_RUN_MAIN') != 'true'
    )
    if is_debug_reloader_parent:
        return

    # На Linux (Gunicorn с несколькими воркерами) гарантируем запуск только в одном воркере
    try:
        import fcntl
        lock_path = os.path.join(BASE_DIR, 'data', '.mail_scheduler.lock')
        os.makedirs(os.path.dirname(lock_path), exist_ok=True)
        lock_file = open(lock_path, 'w')
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            lock_file.close()
            print('[SCHEDULER] Уже запущен в другом воркере, пропускаем')
            return
        _scheduler_lock_file = lock_file
    except ImportError:
        # Windows: защита от двойного запуска reloader уже сработала выше
        pass

    mail_scheduler = MailScheduler()
    mail_scheduler.start()


_start_mail_scheduler_once()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=not IS_PRODUCTION)