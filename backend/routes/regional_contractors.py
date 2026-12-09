from flask import jsonify, request

from utils.file_loader import load_json, save_json
from utils.security import admin_required, login_required


def register_regional_contractors_routes(app):

    @app.route('/api/regional-contractors', methods=['GET'])
    @login_required
    def get_regional_contractors():
        """Получить список региональных контрагентов"""
        try:
            data = load_json('regional_contractors.json')
            if isinstance(data, dict) and 'contractors' in data:
                return jsonify(data['contractors']), 200
            return jsonify([]), 200
        except Exception as e:
            print(f"[Contractors] Ошибка чтения: {e}")
            return jsonify({'error': 'Ошибка загрузки списка контрагентов'}), 500

    @app.route('/api/regional-contractors', methods=['POST'])
    @admin_required
    def add_regional_contractor():
        """Добавить контрагента в список (только админ)"""
        try:
            data = request.get_json(silent=True) or {}
            contractor = str(data.get('contractor') or '').strip()

            if not contractor:
                return jsonify({'error': 'Название контрагента обязательно'}), 400

            file_data = load_json('regional_contractors.json')
            if not isinstance(file_data, dict):
                file_data = {}
            contractors = list(file_data.get('contractors', []))

            if contractor in contractors:
                return jsonify({'error': 'Контрагент уже есть в списке'}), 400

            contractors.append(contractor)
            file_data['contractors'] = contractors
            save_json('regional_contractors.json', file_data)

            return jsonify({'success': True, 'contractors': contractors}), 201
        except Exception as e:
            print(f"[Contractors] Ошибка добавления: {e}")
            return jsonify({'error': 'Ошибка сохранения контрагента'}), 500

    @app.route('/api/regional-contractors/<int:index>', methods=['DELETE'])
    @admin_required
    def delete_regional_contractor(index):
        """Удалить контрагента из списка по индексу (только админ)"""
        try:
            file_data = load_json('regional_contractors.json')
            if not isinstance(file_data, dict) or 'contractors' not in file_data:
                return jsonify({'error': 'Список пуст'}), 400

            contractors = file_data['contractors']

            if index < 0 or index >= len(contractors):
                return jsonify({'error': 'Индекс вне диапазона'}), 400

            deleted = contractors.pop(index)
            file_data['contractors'] = contractors
            save_json('regional_contractors.json', file_data)

            return jsonify({'success': True, 'deleted': deleted, 'contractors': contractors}), 200
        except Exception as e:
            print(f"[Contractors] Ошибка удаления: {e}")
            return jsonify({'error': 'Ошибка удаления контрагента'}), 500

    @app.route('/api/regional-contractors/<int:index>', methods=['PUT'])
    @admin_required
    def update_regional_contractor(index):
        """Обновить контрагента в списке по индексу (только админ)"""
        try:
            data = request.get_json(silent=True) or {}
            new_name = str(data.get('contractor') or '').strip()

            if not new_name:
                return jsonify({'error': 'Название контрагента обязательно'}), 400

            file_data = load_json('regional_contractors.json')
            if not isinstance(file_data, dict) or 'contractors' not in file_data:
                return jsonify({'error': 'Список пуст'}), 400

            contractors = file_data['contractors']

            if index < 0 or index >= len(contractors):
                return jsonify({'error': 'Индекс вне диапазона'}), 400

            if new_name in contractors and contractors[index] != new_name:
                return jsonify({'error': 'Контрагент с таким именем уже есть'}), 400

            old_name = contractors[index]
            contractors[index] = new_name
            file_data['contractors'] = contractors
            save_json('regional_contractors.json', file_data)

            return jsonify({
                'success': True,
                'old_name': old_name,
                'new_name': new_name,
                'contractors': contractors
            }), 200
        except Exception as e:
            print(f"[Contractors] Ошибка обновления: {e}")
            return jsonify({'error': 'Ошибка обновления контрагента'}), 500