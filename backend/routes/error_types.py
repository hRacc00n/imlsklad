from datetime import datetime

from flask import jsonify, request

from db.database import get_db
from db.models import ErrorType
from utils.security import admin_required, is_current_user_admin, login_required


def register_error_types_routes(app):

    @app.route('/api/error-types', methods=['GET'])
    @login_required
    def get_error_types():
        include_inactive = request.args.get('include_inactive', 'false').lower() == 'true'
        if include_inactive and not is_current_user_admin():
            return jsonify({'success': False, 'message': 'Доступ только для администратора'}), 403

        with get_db() as db:
            query = db.query(ErrorType)
            if not include_inactive:
                query = query.filter(ErrorType.is_active == True)

            types = query.order_by(ErrorType.name.asc()).all()
            return jsonify([t.to_dict() for t in types]), 200

    @app.route('/api/error-types', methods=['POST'])
    @admin_required
    def create_error_type():
        data = request.get_json(silent=True) or {}
        name = str(data.get('name') or '').strip()

        if not name:
            return jsonify({'success': False, 'message': 'Укажите название типа ошибки'}), 400

        with get_db() as db:
            existing = db.query(ErrorType).filter(ErrorType.name == name).first()
            if existing:
                return jsonify({'success': False, 'message': 'Такой тип ошибки уже существует'}), 400

            new_type = ErrorType(
                name=name,
                is_active=True,
                created_at=datetime.utcnow()
            )
            db.add(new_type)
            db.commit()
            db.refresh(new_type)

            return jsonify({
                'success': True,
                'error_type': new_type.to_dict()
            }), 201

    @app.route('/api/error-types/<int:type_id>', methods=['PUT'])
    @admin_required
    def update_error_type(type_id):
        data = request.get_json(silent=True) or {}
        name = str(data.get('name') or '').strip()
        is_active = data.get('is_active')

        with get_db() as db:
            error_type = db.query(ErrorType).filter(ErrorType.id == type_id).first()
            if not error_type:
                return jsonify({'success': False, 'message': 'Тип ошибки не найден'}), 404

            if name:
                existing = db.query(ErrorType).filter(
                    ErrorType.name == name,
                    ErrorType.id != type_id
                ).first()
                if existing:
                    return jsonify({'success': False, 'message': 'Такой тип ошибки уже существует'}), 400
                error_type.name = name

            if is_active is not None:
                error_type.is_active = bool(is_active)

            error_type.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(error_type)

            return jsonify({
                'success': True,
                'error_type': error_type.to_dict()
            }), 200

    @app.route('/api/error-types/<int:type_id>', methods=['DELETE'])
    @admin_required
    def delete_error_type(type_id):
        with get_db() as db:
            error_type = db.query(ErrorType).filter(ErrorType.id == type_id).first()
            if not error_type:
                return jsonify({'success': False, 'message': 'Тип ошибки не найден'}), 404

            error_type.is_active = False
            error_type.updated_at = datetime.utcnow()
            db.commit()

            return jsonify({
                'success': True,
                'message': 'Тип ошибки деактивирован'
            }), 200