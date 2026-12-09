from flask import jsonify, request

from services.user_service import get_all_users, save_users
from utils.security import (
    admin_required,
    get_current_user,
    hash_password,
    is_current_user_admin,
    login_required,
)


def register_users_routes(app):

    @app.route('/api/users', methods=['GET'])
    @login_required
    def get_users():
        """Получить список пользователей"""
        users = get_all_users()
        is_admin = is_current_user_admin()

        result = []
        for user in users:
            if is_admin:
                safe_user = {k: v for k, v in user.items() if k != 'password'}
            else:
                safe_user = {
                    'id': user.get('id'),
                    'name': user.get('name'),
                    'role': user.get('role', 'user'),
                }
            result.append(safe_user)

        return jsonify(result), 200

    @app.route('/api/users', methods=['POST'])
    @admin_required
    def create_user():
        """Создать нового пользователя (только админ)"""
        data = request.get_json(silent=True) or {}
        name = str(data.get('name') or '').strip()
        login_val = str(data.get('login') or '').strip()
        password_val = str(data.get('password') or '')
        role = str(data.get('role') or 'logist').strip()

        if not name or not login_val or not password_val:
            return jsonify({
                'success': False,
                'message': 'Заполните имя, логин и пароль'
            }), 400

        users = get_all_users()

        for user in users:
            if user.get('login') == login_val:
                return jsonify({
                    'success': False,
                    'message': 'Пользователь с таким логином уже существует'
                }), 400

        new_id = max([u['id'] for u in users]) + 1 if users else 1

        new_user = {
            'id': new_id,
            'name': name,
            'login': login_val,
            'password': hash_password(password_val),
            'role': role,
        }

        users.append(new_user)
        save_users(users)

        response_user = {k: v for k, v in new_user.items() if k != 'password'}

        return jsonify({
            'success': True,
            'user': response_user
        }), 201

    @app.route('/api/users/<int:user_id>', methods=['PUT'])
    @admin_required
    def update_user(user_id):
        """Обновить пользователя (только админ)"""
        data = request.get_json(silent=True) or {}
        users = get_all_users()

        for i, user in enumerate(users):
            if user['id'] == user_id:
                if 'name' in data and str(data['name']).strip():
                    users[i]['name'] = str(data['name']).strip()

                if 'login' in data and str(data['login']).strip():
                    new_login = str(data['login']).strip()
                    for other_user in users:
                        if other_user['id'] != user_id and other_user.get('login') == new_login:
                            return jsonify({
                                'success': False,
                                'message': 'Логин уже используется'
                            }), 400
                    users[i]['login'] = new_login

                if 'password' in data and data['password']:
                    users[i]['password'] = hash_password(str(data['password']))

                if 'role' in data and data['role']:
                    users[i]['role'] = str(data['role']).strip()

                save_users(users)

                from routes.sse import sse_publisher
                sse_publisher.publish('user_role_updated', {
                    'user_name': users[i]['name'],
                    'new_role': users[i]['role']
                })

                response_user = {k: v for k, v in users[i].items() if k != 'password'}

                return jsonify({
                    'success': True,
                    'user': response_user
                }), 200

        return jsonify({
            'success': False,
            'message': 'Пользователь не найден'
        }), 404

    @app.route('/api/users/<int:user_id>', methods=['DELETE'])
    @admin_required
    def delete_user(user_id):
        """Удалить пользователя (только админ)"""
        current_user = get_current_user()
        if current_user and current_user.get('id') == user_id:
            return jsonify({
                'success': False,
                'message': 'Нельзя удалить собственный аккаунт'
            }), 400

        users = get_all_users()

        for i, user in enumerate(users):
            if user['id'] == user_id:
                deleted_user = users.pop(i)
                save_users(users)

                return jsonify({
                    'success': True,
                    'message': f'Пользователь {deleted_user["name"]} удалён'
                }), 200

        return jsonify({
            'success': False,
            'message': 'Пользователь не найден'
        }), 404

    @app.route('/api/users/settings', methods=['GET'])
    @login_required
    def get_user_settings():
        """Получить настройки текущего пользователя"""
        current_user = get_current_user()
        requested_name = request.args.get('user_name', '')

        # Обычный пользователь может читать только свои настройки
        target_name = current_user['name']
        if is_current_user_admin() and requested_name:
            target_name = requested_name

        users = get_all_users()
        for user in users:
            if user.get('name') == target_name:
                settings = dict(user.get('settings', {}))
                if 'notifications_enabled' not in settings:
                    settings['notifications_enabled'] = True
                return jsonify(settings), 200

        return jsonify({'error': 'User not found'}), 404

    @app.route('/api/users/settings', methods=['PUT'])
    @login_required
    def save_user_settings():
        """Сохранить настройки текущего пользователя"""
        current_user = get_current_user()
        data = request.get_json(silent=True) or {}
        settings = data.get('settings', {})

        if not isinstance(settings, dict):
            return jsonify({'error': 'Invalid settings format'}), 400

        users = get_all_users()
        for i, user in enumerate(users):
            if user.get('id') == current_user['id']:
                users[i]['settings'] = settings
                save_users(users)
                return jsonify({'success': True}), 200

        return jsonify({'error': 'User not found'}), 404