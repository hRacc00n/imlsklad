from flask import jsonify, request

from services.roles_service import (
    find_role_by_id,
    find_role_by_key,
    get_all_roles,
    save_roles,
)
from utils.file_loader import load_json
from utils.security import admin_required, login_required


def register_roles_routes(app):

    @app.route('/api/roles', methods=['GET'])
    @login_required
    def get_roles():
        """Получить все роли"""
        roles = get_all_roles()
        return jsonify(roles), 200

    @app.route('/api/roles', methods=['POST'])
    @admin_required
    def create_role():
        """Создать новую роль (только админ)"""
        data = request.get_json(silent=True) or {}
        name = str(data.get('name') or '').strip()
        role_key = str(data.get('role_key') or '').strip()

        if not name or not role_key:
            return jsonify({
                'success': False,
                'message': 'Укажите название и ключ роли'
            }), 400

        roles = get_all_roles()

        if find_role_by_key(role_key):
            return jsonify({
                'success': False,
                'message': 'Роль с таким ключом уже существует'
            }), 400

        for role in roles:
            if role.get('name') == name:
                return jsonify({
                    'success': False,
                    'message': 'Роль с таким именем уже существует'
                }), 400

        new_id = max([r['id'] for r in roles]) + 1 if roles else 1

        new_role = {
            'id': new_id,
            'name': name,
            'role_key': role_key,
            'hub_access': data.get('hub_access', [])
        }

        roles.append(new_role)
        save_roles(roles)

        return jsonify({
            'success': True,
            'role': new_role
        }), 201

    @app.route('/api/roles/<int:role_id>', methods=['PUT'])
    @admin_required
    def update_role(role_id):
        """Обновить роль (только админ)"""
        data = request.get_json(silent=True) or {}
        roles = get_all_roles()

        for i, role in enumerate(roles):
            if role['id'] == role_id:
                if 'name' in data and str(data['name']).strip():
                    new_name = str(data['name']).strip()
                    for other in roles:
                        if other['id'] != role_id and other.get('name') == new_name:
                            return jsonify({
                                'success': False,
                                'message': 'Роль с таким именем уже существует'
                            }), 400
                    roles[i]['name'] = new_name

                if 'role_key' in data and str(data['role_key']).strip():
                    new_key = str(data['role_key']).strip()
                    if role.get('role_key') == 'admin' and new_key != 'admin':
                        return jsonify({
                            'success': False,
                            'message': 'Нельзя изменить ключ роли Администратора'
                        }), 400
                    for other in roles:
                        if other['id'] != role_id and other.get('role_key') == new_key:
                            return jsonify({
                                'success': False,
                                'message': 'Роль с таким ключом уже существует'
                            }), 400
                    roles[i]['role_key'] = new_key

                if 'description' in data:
                    roles[i]['description'] = data['description']

                if 'hub_access' in data and isinstance(data['hub_access'], list):
                    roles[i]['hub_access'] = data['hub_access']

                save_roles(roles)

                return jsonify({
                    'success': True,
                    'role': roles[i]
                }), 200

        return jsonify({
            'success': False,
            'message': 'Роль не найдена'
        }), 404

    @app.route('/api/roles/<int:role_id>', methods=['DELETE'])
    @admin_required
    def delete_role(role_id):
        """Удалить роль (только админ)"""
        roles = get_all_roles()

        role_to_delete = find_role_by_id(role_id)
        if role_to_delete and role_to_delete.get('role_key') == 'admin':
            return jsonify({
                'success': False,
                'message': 'Нельзя удалить роль Администратора'
            }), 400

        for i, role in enumerate(roles):
            if role['id'] == role_id:
                deleted = roles.pop(i)
                save_roles(roles)
                return jsonify({
                    'success': True,
                    'message': f'Роль "{deleted["name"]}" удалена'
                }), 200

        return jsonify({
            'success': False,
            'message': 'Роль не найдена'
        }), 404

    @app.route('/api/hubs', methods=['GET'])
    @login_required
    def get_hubs():
        """Получить список всех хабов"""
        hubs = load_json('hubs.json')
        return jsonify(hubs), 200