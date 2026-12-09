from datetime import datetime

from flask import jsonify, request

from db.database import get_db
from db.models import Complaint, ComplaintCategory
from routes.sse import sse_publisher
from utils.file_loader import load_json
from utils.security import admin_required, check_rate_limit, is_current_user_admin


def register_complaints_routes(app):

    # ===== СПРАВОЧНИК КАТЕГОРИЙ =====

    @app.route('/api/complaint-categories', methods=['GET'])
    def get_complaint_categories():
        include_inactive = request.args.get('include_inactive', 'false').lower() == 'true'
        if include_inactive and not is_current_user_admin():
            return jsonify({'success': False, 'message': 'Доступ только для администратора'}), 403

        with get_db() as db:
            query = db.query(ComplaintCategory)
            if not include_inactive:
                query = query.filter(ComplaintCategory.is_active == True)

            categories = query.order_by(ComplaintCategory.name.asc()).all()
            return jsonify([c.to_dict() for c in categories]), 200

    @app.route('/api/complaint-categories', methods=['POST'])
    @admin_required
    def create_complaint_category():
        data = request.get_json(silent=True) or {}
        name = str(data.get('name') or '').strip()

        if not name:
            return jsonify({'success': False, 'message': 'Укажите название категории'}), 400

        with get_db() as db:
            existing = db.query(ComplaintCategory).filter(ComplaintCategory.name == name).first()
            if existing:
                return jsonify({'success': False, 'message': 'Такая категория уже существует'}), 400

            new_category = ComplaintCategory(
                name=name,
                is_active=True,
                created_at=datetime.utcnow()
            )
            db.add(new_category)
            db.commit()
            db.refresh(new_category)

            return jsonify({
                'success': True,
                'category': new_category.to_dict()
            }), 201

    @app.route('/api/complaint-categories/<int:category_id>', methods=['PUT'])
    @admin_required
    def update_complaint_category(category_id):
        data = request.get_json(silent=True) or {}
        name = str(data.get('name') or '').strip()
        is_active = data.get('is_active')

        with get_db() as db:
            category = db.query(ComplaintCategory).filter(ComplaintCategory.id == category_id).first()
            if not category:
                return jsonify({'success': False, 'message': 'Категория не найдена'}), 404

            if name:
                existing = db.query(ComplaintCategory).filter(
                    ComplaintCategory.name == name,
                    ComplaintCategory.id != category_id
                ).first()
                if existing:
                    return jsonify({'success': False, 'message': 'Такая категория уже существует'}), 400
                category.name = name

            if is_active is not None:
                category.is_active = bool(is_active)

            category.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(category)

            return jsonify({
                'success': True,
                'category': category.to_dict()
            }), 200

    @app.route('/api/complaint-categories/<int:category_id>', methods=['DELETE'])
    @admin_required
    def delete_complaint_category(category_id):
        with get_db() as db:
            category = db.query(ComplaintCategory).filter(ComplaintCategory.id == category_id).first()
            if not category:
                return jsonify({'success': False, 'message': 'Категория не найдена'}), 404

            category.is_active = False
            category.updated_at = datetime.utcnow()
            db.commit()

            return jsonify({
                'success': True,
                'message': 'Категория деактивирована'
            }), 200

    # ===== ЖАЛОБЫ =====

    @app.route('/api/complaints', methods=['POST'])
    def create_complaint():
        """Создать жалобу (публичный маршрут с защитой от спама)"""
        if not check_rate_limit('complaints', limit=10, window_seconds=600):
            return jsonify({
                'success': False,
                'message': 'Слишком много обращений. Попробуйте позже.'
            }), 429

        data = request.get_json(silent=True) or {}
        name = str(data.get('name') or '').strip()
        category_id = data.get('category_id')
        text = str(data.get('text') or '').strip()

        if not name:
            return jsonify({'success': False, 'message': 'Укажите имя'}), 400
        if len(name) > 100:
            return jsonify({'success': False, 'message': 'Имя слишком длинное (макс. 100 символов)'}), 400
        if not category_id:
            return jsonify({'success': False, 'message': 'Выберите категорию'}), 400
        if not text:
            return jsonify({'success': False, 'message': 'Введите текст жалобы'}), 400
        if len(text) > 5000:
            return jsonify({'success': False, 'message': 'Текст жалобы слишком длинный (макс. 5000 символов)'}), 400

        with get_db() as db:
            category = db.query(ComplaintCategory).filter(
                ComplaintCategory.id == category_id,
                ComplaintCategory.is_active == True
            ).first()
            if not category:
                return jsonify({'success': False, 'message': 'Категория не найдена'}), 404

            new_complaint = Complaint(
                name=name,
                category_id=category_id,
                text=text,
                status='new',
                created_at=datetime.utcnow()
            )
            db.add(new_complaint)
            db.commit()
            db.refresh(new_complaint)

            complaint_dict = new_complaint.to_dict()
            complaint_dict['category_name'] = category.name
            complaint_id = new_complaint.id

        try:
            users = load_json('users.json') or []
            from services.notification_service import NotificationService
            for u in users:
                if str(u.get('role') or '').strip().lower() == 'admin':
                    settings = u.get('settings') or {}
                    if settings.get('notifications_enabled') is not False:
                        NotificationService.send(
                            user_name=u['name'],
                            notification_type='complaint_created',
                            title='😞 Новая жалоба',
                            text=f'{name}: {text[:50]}...',
                            link='/admin/complaints',
                            task_id=complaint_id
                        )
        except Exception as e:
            print(f"[Complaint] Ошибка отправки уведомлений: {e}")

        sse_publisher.publish('complaint_created', {
            'complaint': complaint_dict
        })

        return jsonify({
            'success': True,
            'complaint': complaint_dict
        }), 201

    @app.route('/api/complaints', methods=['GET'])
    @admin_required
    def get_complaints():
        status_filter = request.args.get('status', '')
        page = max(1, request.args.get('page', 1, type=int))
        per_page = min(100, max(1, request.args.get('per_page', 20, type=int)))
        offset = (page - 1) * per_page

        with get_db() as db:
            query = db.query(Complaint)

            if status_filter:
                query = query.filter(Complaint.status == status_filter)

            total_count = query.count()
            complaints = query.order_by(Complaint.created_at.desc()).offset(offset).limit(per_page).all()

            result = []
            for complaint in complaints:
                complaint_dict = complaint.to_dict()
                category = db.query(ComplaintCategory).filter(
                    ComplaintCategory.id == complaint.category_id
                ).first()
                if category:
                    complaint_dict['category_name'] = category.name
                result.append(complaint_dict)

            return jsonify({
                'data': result,
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total': total_count,
                    'total_pages': (total_count + per_page - 1) // per_page,
                    'has_next': page * per_page < total_count,
                    'has_previous': page > 1
                }
            }), 200

    @app.route('/api/complaints/<int:complaint_id>', methods=['GET'])
    @admin_required
    def get_complaint(complaint_id):
        with get_db() as db:
            complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
            if not complaint:
                return jsonify({'error': 'Жалоба не найдена'}), 404

            complaint_dict = complaint.to_dict()
            category = db.query(ComplaintCategory).filter(
                ComplaintCategory.id == complaint.category_id
            ).first()
            if category:
                complaint_dict['category_name'] = category.name

            return jsonify(complaint_dict), 200

    @app.route('/api/complaints/<int:complaint_id>/status', methods=['PUT'])
    @admin_required
    def update_complaint_status(complaint_id):
        data = request.get_json(silent=True) or {}
        status = str(data.get('status') or '')

        if status not in ['new', 'confirmed', 'rejected', 'archived']:
            return jsonify({'success': False, 'message': 'Неверный статус'}), 400

        with get_db() as db:
            complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
            if not complaint:
                return jsonify({'success': False, 'message': 'Жалоба не найдена'}), 404

            complaint.status = status
            complaint.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(complaint)

            complaint_dict = complaint.to_dict()
            category = db.query(ComplaintCategory).filter(
                ComplaintCategory.id == complaint.category_id
            ).first()
            if category:
                complaint_dict['category_name'] = category.name

            sse_publisher.publish('complaint_updated', {
                'complaint': complaint_dict
            })

            return jsonify({
                'success': True,
                'complaint': complaint_dict
            }), 200
