from flask import jsonify, request

from services.user_service import find_user_by_login_and_password
from utils.security import (
    check_rate_limit,
    clear_session,
    get_current_user,
    set_session_user,
)


def _public_user_payload(user):
    return {
        'id': user['id'],
        'name': user['name'],
        'login': user['login'],
        'role': user.get('role', 'user'),
    }


def register_auth_routes(app):
    @app.route('/api/login', methods=['POST'])
    def login():
        """Авторизация пользователя и выдача защищённой cookie-сессии"""
        if not check_rate_limit('login', limit=15, window_seconds=300):
            return jsonify({
                'success': False,
                'message': 'Слишком много попыток входа. Попробуйте через 5 минут.'
            }), 429

        data = request.get_json(silent=True) or {}
        login_val = str(data.get('login') or '').strip()
        password_val = str(data.get('password') or '')

        user = find_user_by_login_and_password(login_val, password_val)

        if user:
            set_session_user(user)
            return jsonify({
                'success': True,
                'user': _public_user_payload(user)
            }), 200

        return jsonify({
            'success': False,
            'message': 'Неверный логин или пароль'
        }), 401

    @app.route('/api/auth/me', methods=['GET'])
    def auth_me():
        """Проверка текущей сессии пользователя"""
        user = get_current_user()
        if not user:
            return jsonify({
                'authenticated': False,
                'user': None
            }), 200

        return jsonify({
            'authenticated': True,
            'user': _public_user_payload(user)
        }), 200

    @app.route('/api/logout', methods=['POST'])
    def logout():
        """Выход из аккаунта и очистка сессии"""
        clear_session()
        return jsonify({'success': True}), 200