import os
import secrets
from datetime import datetime, timedelta

from flask import jsonify, request, send_from_directory

from db.database import engine, get_db
from db.models import SharedLink
from utils.security import (
    admin_required,
    check_rate_limit,
    get_current_user,
    login_required,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AIRTRAFFIC_DIR = os.path.realpath(os.path.join(BASE_DIR, 'data', 'uploads', 'airtraffic'))


def _resolve_airtraffic_filename(file_path: str):
    """
    Проверяет, что путь относится строго к /uploads/airtraffic/
    и файл реально существует внутри этой папки.
    Возвращает безопасное имя файла или None.
    """
    if not file_path or not isinstance(file_path, str):
        return None

    clean_path = file_path.strip()
    if not clean_path.startswith('/uploads/airtraffic/'):
        return None

    filename = os.path.basename(clean_path)
    if not filename or filename in ('.', '..') or '/' in filename or '\\' in filename:
        return None

    full_path = os.path.realpath(os.path.join(AIRTRAFFIC_DIR, filename))
    if not full_path.startswith(AIRTRAFFIC_DIR + os.sep):
        return None

    if not os.path.isfile(full_path):
        return None

    return filename


def register_shared_links_routes(app):
    # Гарантируем, что таблица shared_links существует
    SharedLink.__table__.create(bind=engine, checkfirst=True)

    @app.route('/api/shared-links', methods=['POST'])
    @login_required
    def create_shared_link():
        """Создать (или вернуть существующую) короткую ссылку для файла ЭйрТрафик"""
        current_user = get_current_user()
        data = request.get_json(silent=True) or {}

        file_path = str(data.get('file_path') or '').strip()
        original_name = str(data.get('original_name') or '').strip()
        task_id = data.get('task_id')
        expires_days = data.get('expires_days')

        filename = _resolve_airtraffic_filename(file_path)
        if not filename:
            return jsonify({
                'success': False,
                'message': 'Файл не найден или недоступен для публичной ссылки'
            }), 400

        normalized_path = f'/uploads/airtraffic/{filename}'
        if not original_name:
            original_name = filename

        now = datetime.utcnow()

        with get_db() as db:
            # Если уже есть активная ссылка на этот файл — возвращаем её
            existing = db.query(SharedLink).filter(
                SharedLink.file_path == normalized_path,
                SharedLink.is_active == True
            ).first()

            if existing and (existing.expires_at is None or existing.expires_at > now):
                return jsonify({
                    'success': True,
                    'token': existing.token,
                    'url': f'/api/s/{existing.token}',
                    'link': existing.to_dict()
                }), 200

            expires_at = None
            if isinstance(expires_days, int) and expires_days > 0:
                expires_at = now + timedelta(days=expires_days)

            # Генерируем уникальный короткий токен
            token = secrets.token_urlsafe(8)
            while db.query(SharedLink).filter(SharedLink.token == token).first():
                token = secrets.token_urlsafe(8)

            new_link = SharedLink(
                token=token,
                file_path=normalized_path,
                original_name=original_name[:255],
                task_id=task_id,
                created_by=current_user['name'],
                is_active=True,
                views_count=0,
                expires_at=expires_at,
                created_at=now
            )
            db.add(new_link)
            db.commit()
            db.refresh(new_link)

            return jsonify({
                'success': True,
                'token': new_link.token,
                'url': f'/api/s/{new_link.token}',
                'link': new_link.to_dict()
            }), 201

    @app.route('/api/s/<token>', methods=['GET'])
    @app.route('/s/<token>', methods=['GET'])
    def open_shared_link(token):
        """Публичное открытие файла по короткой ссылке без раскрытия реального пути"""
        if not check_rate_limit('shared_link', limit=60, window_seconds=60):
            return jsonify({'error': 'Слишком много запросов'}), 429

        clean_token = str(token or '').strip()
        if not clean_token or len(clean_token) > 32:
            return jsonify({'error': 'Ссылка не найдена'}), 404

        now = datetime.utcnow()
        force_download = request.args.get('download', '0') == '1'

        with get_db() as db:
            link = db.query(SharedLink).filter(
                SharedLink.token == clean_token,
                SharedLink.is_active == True
            ).first()

            if not link:
                return jsonify({'error': 'Ссылка не найдена или отключена'}), 404

            if link.expires_at and link.expires_at <= now:
                return jsonify({'error': 'Срок действия ссылки истёк'}), 410

            filename = _resolve_airtraffic_filename(link.file_path)
            if not filename:
                return jsonify({'error': 'Файл не найден на сервере'}), 404

            link.views_count = (link.views_count or 0) + 1
            db.commit()

            download_name = link.original_name or filename

        response = send_from_directory(
            AIRTRAFFIC_DIR,
            filename,
            as_attachment=force_download,
            download_name=download_name
        )
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Cache-Control'] = 'private, max-age=300'
        return response

    @app.route('/api/shared-links/<token>', methods=['DELETE'])
    @admin_required
    def revoke_shared_link(token):
        """Отключить короткую ссылку (только админ)"""
        with get_db() as db:
            link = db.query(SharedLink).filter(SharedLink.token == token).first()
            if not link:
                return jsonify({'success': False, 'message': 'Ссылка не найдена'}), 404

            link.is_active = False
            db.commit()
            return jsonify({'success': True, 'message': 'Ссылка отключена'}), 200