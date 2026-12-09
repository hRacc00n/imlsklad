import os
import base64
import uuid
from flask import request, jsonify
from db.database import get_db
from db.models import Order, OrderHistory, Comment, OrderError, ErrorType
from utils.file_loader import load_json
import json
import glob
from datetime import datetime, timedelta, timezone
from routes.sse import sse_publisher
from sqlalchemy import or_, func
from services.notification_service import NotificationService
from services.sla_service import get_overdue_days, is_order_from_previous_days
from utils.security import (
    admin_required,
    check_rate_limit,
    get_current_user,
    is_current_user_admin,
    login_required,
)

ACTION_LABELS = {
    'created': 'Задача создана',
    'taken': 'Взята в работу',
    'reassigned': 'Переназначена',
    'declined': 'Возвращена в новые',
    'completed': 'Завершена',
    'updated': 'Отредактирована',
    'photos_added': 'Добавлены фото',
    'error_added': 'Отмечена ошибка',
}


def _record_order_history(db, order_id, action, user=None, old_status=None, new_status=None, comment=None):
    try:
        uid = 0
        if isinstance(user, dict) and user.get('id') is not None:
            try:
                uid = int(user.get('id'))
            except (TypeError, ValueError):
                uid = 0
        entry = OrderHistory(
            order_id=order_id,
            user_id=uid,
            action=action,
            old_status=old_status,
            new_status=new_status,
            comment=comment,
            created_at=datetime.utcnow(),
        )
        db.add(entry)
    except Exception as e:
        print(f"[History] Ошибка записи истории для задачи #{order_id}: {e}")


def register_tasks_routes(app):
    
    # ===== GET: Получить все задачи типа "arrival" =====
    @app.route('/api/tasks/arrivals', methods=['GET'])
    def get_arrivals():
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        hide_completed = request.args.get('hide_completed', 'false').lower() == 'true'
        search = request.args.get('search', '')
        offset = (page - 1) * per_page
        
        with get_db() as db:
            query = db.query(Order).filter(Order.type.in_(['arrival', 'receipt']))
            
            
            # Поиск по полям (регистронезависимый через Python)
            if search:
                search_terms = search.strip().split()
                all_tasks = query.order_by(Order.created_at.desc()).all()
                
                filtered_tasks = []
                for task in all_tasks:
                    text = f"{task.client or ''} {task.description or ''} {task.tracking or ''}".lower()
                    match = all(term.lower() in text for term in search_terms)
                    if match:
                        filtered_tasks.append(task)
                
                total_count = len(filtered_tasks)
                tasks = filtered_tasks[offset:offset + per_page]
            else:
                if hide_completed:
                    query = query.filter(Order.status != 'completed')
                total_count = query.count()
                tasks = query.order_by(Order.created_at.desc()).offset(offset).limit(per_page).all()
            
            # Формируем результат (как раньше)
            result = []
            for task in tasks:
                email_data = {}
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                    except:
                        pass
                
                status = task.status
                if status == 'Новая':
                    status = 'new'
                elif status == 'В работе':
                    status = 'in_progress'
                elif status == 'Завершена':
                    status = 'completed'
                
                result.append({
                    'id': task.id,
                    'author': email_data.get('author', 'Неизвестно'),
                    'created_at': (task.created_at + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') if task.created_at else '',
                    'supplier': email_data.get('supplier', task.client or 'Неизвестно'),
                    'comment': task.description or '',
                    'assigned_to': task.assigned_to,
                    'status': status,
                    'comments_count': db.query(Comment).filter(
                        Comment.task_id == task.id,
                        Comment.is_deleted == False
                    ).count(),
                    'photos': email_data.get('photos', []),
                    'type': task.type,  # <-- ДОБАВИТЬ для определения модалки
                    # Поля для оприходования
                    'giver': email_data.get('giver', ''),
                    'source': email_data.get('source', ''),
                })
            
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
    
    # ===== GET: Статистика по хабу =====
    @app.route('/api/tasks/arrivals/stats', methods=['GET'])
    def get_arrivals_stats():
        with get_db() as db:
            active_count = db.query(Order).filter(
                Order.type.in_(['arrival', 'receipt']),
                Order.status != 'completed'
            ).count()
            
            total_count = db.query(Order).filter(Order.type.in_(['arrival', 'receipt'])).count()
            
            response = jsonify({
                'active_count': active_count,
                'total_count': total_count
            })
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            response.headers['Pragma'] = 'no-cache'
            response.headers['Expires'] = '0'
            return response, 200

    # ===== GET: Актуальные задачи для пользователя =====
    @app.route('/api/tasks/active', methods=['GET'])
    @login_required
    def get_active_tasks():
        """Получить актуальные задачи для текущего пользователя"""
        current_user = get_current_user()
        user_name = current_user['name']
        page = max(1, request.args.get('page', 1, type=int))
        per_page = min(100, max(1, request.args.get('per_page', 10, type=int)))
        
        with get_db() as db:
            # 1. Получаем роль пользователя
            from utils.file_loader import load_json
            users = load_json('users.json')
            roles = load_json('roles.json')
            
            user_data = None
            for u in users:
                if u.get('name') == user_name:
                    user_data = u
                    break
            
            if not user_data:
                return jsonify({'error': 'User not found'}), 404
            
            role_key = str(user_data.get('role') or '').strip().lower()
            user_role_obj = None
            for r in roles:
                if (
                    str(r.get('role_key') or '').strip().lower() == role_key
                    or str(r.get('name') or '').strip().lower() == role_key
                ):
                    user_role_obj = r
                    break
            
            # 2. Получаем хабы, к которым у пользователя есть доступ
            hub_ids = []
            if user_role_obj and isinstance(user_role_obj.get('hub_access'), list):
                hub_ids = user_role_obj['hub_access']
            
            # 3. Запрос к БД: невыполненные задачи
            query = db.query(Order).filter(Order.status != 'completed')
            
            # Фильтр по хабам (если есть ограничения)
            if hub_ids:
                hubs = load_json('hubs.json') or []
                hub_id_strs = {str(x).strip().lower() for x in hub_ids}
                hub_keys = set()
                for hub in hubs:
                    h_id_str = str(hub.get('id', '')).strip().lower()
                    h_key = str(hub.get('key', '')).strip().lower()
                    if h_id_str in hub_id_strs or h_key in hub_id_strs:
                        if h_key in ('arrival', 'arrivals'):
                            hub_keys.update(['arrival', 'receipt'])
                        elif h_key in ('air_traffic', 'airtraffic'):
                            hub_keys.add('air_traffic')
                        elif h_key:
                            hub_keys.add(h_key)
                
                if hub_keys:
                    query = query.filter(Order.type.in_(list(hub_keys)))
            
            # 4. Добавляем задачи, которые пользователь взял в работу (даже если не в его роли)
            assigned_tasks = db.query(Order).filter(
                Order.status != 'completed',
                Order.assigned_to == user_name
            ).all()
            
            # 5. Объединяем и убираем дубликаты
            main_tasks = query.all()
            task_ids = set()
            result_tasks = []
            
            for task in main_tasks:
                if task.id not in task_ids:
                    task_ids.add(task.id)
                    result_tasks.append(task)
            
            for task in assigned_tasks:
                if task.id not in task_ids:
                    task_ids.add(task.id)
                    result_tasks.append(task)
            
            # 6. Сортируем по дате (новые сверху)
            result_tasks.sort(key=lambda x: x.created_at, reverse=True)
            
            # 7. Пагинация и сводка по всем актуальным задачам пользователя
            total_all = len(result_tasks)
            in_progress_count = sum(
                1 for t in result_tasks
                if t.status in ('in_progress', 'В работе')
            )
            overdue_count = sum(
                1 for t in result_tasks
                if is_order_from_previous_days(t)
            )

            only_overdue = request.args.get('only_overdue', 'false').lower() == 'true'
            if only_overdue:
                filtered_tasks = [t for t in result_tasks if is_order_from_previous_days(t)]
            else:
                filtered_tasks = result_tasks

            total = len(filtered_tasks)
            start = (page - 1) * per_page
            end = start + per_page
            paginated_tasks = filtered_tasks[start:end]
            
            # 8. Форматируем результат
            result = []
            for task in paginated_tasks:
                email_data = {}
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                    except:
                        pass
                
                status = task.status
                if status == 'Новая':
                    status = 'new'
                elif status == 'В работе':
                    status = 'in_progress'
                elif status == 'Завершена':
                    status = 'completed'
                
                overdue_days = get_overdue_days(task.created_at) if status != 'completed' else 0
                result.append({
                    'id': task.id,
                    'author': email_data.get('author', 'Неизвестно'),
                    'created_at': (task.created_at + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') if task.created_at else '',
                    'overdue_days': overdue_days,
                    'supplier': email_data.get('supplier', task.client or 'Неизвестно'),
                    'title': email_data.get('title', ''),
                    'city': email_data.get('city', ''),
                    'amount': email_data.get('amount', ''),
                    'initiator': email_data.get('initiator', ''),
                    'files': email_data.get('files', []),
                    'comment': task.description or '',
                    'assigned_to': task.assigned_to,
                    'status': status,
                    'comments_count': db.query(Comment).filter(
                        Comment.task_id == task.id,
                        Comment.is_deleted == False
                    ).count(),
                    'photos': email_data.get('photos', []),
                    'type': task.type,
                    # ===== ПОЛЯ ДЛЯ ОТГРУЗОК (РЕГИОНЫ И СПБ) =====
                    'order_number': email_data.get('order_number', ''),
                    'subdivision': email_data.get('subdivision', ''),
                    'contractor': email_data.get('contractor', ''),
                    'items': email_data.get('items', []),
                    'has_errors': db.query(OrderError).filter(OrderError.order_id == task.id).count() > 0 if task.type in ['regions', 'spb'] else False,
                    # ===== ПОЛЯ ДЛЯ AIRTRAFFIC =====
                    'awb_number': email_data.get('awb_number', ''),
                    'image': email_data.get('image', ''),
                    'file': email_data.get('file', {}),
                    # ===== ПОЛЯ ДЛЯ ОПРИХОДОВАНИЯ =====
                    'giver': email_data.get('giver', ''),
                    'source': email_data.get('source', ''),
                })
            
            response = jsonify({
                'data': result,
                'summary': {
                    'total': total_all,
                    'in_progress': in_progress_count,
                    'overdue': overdue_count
                },
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total': total,
                    'total_pages': max(1, (total + per_page - 1) // per_page),
                    'has_next': end < total,
                    'has_previous': page > 1
                }
            })
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            return response, 200

    # ===== POST: Создать задачу =====
    @app.route('/api/tasks/arrivals', methods=['POST'])
    @login_required
    def create_arrival():
        current_user = get_current_user()
        data = request.get_json(silent=True) or {}
        supplier = data.get('supplier')
        comment = data.get('comment')
        author = current_user['name']
        
        if not supplier:
            return jsonify({'success': False, 'message': 'Заполните поле "Кто привез"'}), 400
        
        with get_db() as db:
            new_task = Order(
                tracking=f"ARR-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                client=supplier,
                type='arrival',
                status='new',
                description=comment,
                assigned_to=None,
                created_at=datetime.utcnow(),
                email_data=json.dumps({
                    'author': author,
                    'supplier': supplier,
                    'comment': comment
                })
            )
            db.add(new_task)
            db.commit()
            db.refresh(new_task)

            _record_order_history(
                db,
                order_id=new_task.id,
                action='created',
                user=current_user,
                new_status='new',
                comment='Создано поступление',
            )
            db.commit()
            db.refresh(new_task)

            created_task_id = new_task.id
            task_payload = {
                'id': new_task.id,
                'author': author,
                'created_at': (new_task.created_at + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') if new_task.created_at else '',
                'supplier': supplier,
                'comment': comment,
                'photos': [],
                'assigned_to': None,
                'status': 'new',
                'comments_count': 0,
                'type': 'arrival'
            }

        # ===== УВЕДОМЛЕНИЯ И SSE ПОСЛЕ ЗАКРЫТИЯ СЕССИИ БД =====
        sse_publisher.publish('task_created', {
            'task_id': created_task_id,
            'type': 'arrival',
            'task': task_payload
        })

        sse_publisher.publish('hub_stats_updated', {
            'hub_type': 'arrival',
            'action': 'created'
        })

        try:
            NotificationService.send_to_hub(
                hub_type='arrival',
                supplier=supplier,
                task_id=created_task_id,
                author=author
            )
        except Exception as e:
            print(f"[Notification] Ошибка отправки уведомлений: {e}")

        return jsonify({
            'success': True,
            'task': task_payload
        }), 201
    
    # ===== PUT: Взять задачу в работу (УНИВЕРСАЛЬНЫЙ) =====
    @app.route('/api/tasks/<path:task_type>/<int:task_id>/take', methods=['PUT'])
    @login_required
    def take_task(task_type, task_id):
        current_user = get_current_user()
        user_name = current_user['name']
        
        with get_db() as db:
            task = db.query(Order).filter(Order.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404
            
            if task.status != 'new':
                return jsonify({'success': False, 'message': 'Задача уже в работе'}), 400
            
            prev_status = task.status
            task.status = 'in_progress'
            task.assigned_to = user_name
            task.updated_at = datetime.utcnow()
            _record_order_history(
                db,
                order_id=task.id,
                action='taken',
                user=current_user,
                old_status=prev_status,
                new_status='in_progress',
                comment=f'{user_name} взял(а) задачу в работу',
            )
            db.commit()
            
            sse_publisher.publish('task_updated', {
                'task_id': task.id,
                'type': task_type,
                'action': 'taken',
                'assigned_to': user_name
            })
            
            return jsonify({'success': True, 'task': {
                'id': task.id,
                'status': task.status,
                'assigned_to': task.assigned_to
            }}), 200
    
    # ===== PUT: Выполнить задачу (УНИВЕРСАЛЬНЫЙ) =====
    @app.route('/api/tasks/<path:task_type>/<int:task_id>/complete', methods=['PUT'])
    @login_required
    def complete_task(task_type, task_id):
        current_user = get_current_user()
        user_name = current_user['name']
        
        with get_db() as db:
            task = db.query(Order).filter(Order.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404
            
            if task.status != 'in_progress':
                return jsonify({'success': False, 'message': 'Задача не в работе'}), 400
            
            if task.assigned_to != user_name and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Завершить задачу может только её исполнитель'}), 403
            
            prev_status = task.status
            task.status = 'completed'
            task.completed_at = datetime.utcnow()
            task.completed_by = user_name
            task.updated_at = datetime.utcnow()
            _record_order_history(
                db,
                order_id=task.id,
                action='completed',
                user=current_user,
                old_status=prev_status,
                new_status='completed',
                comment=f'{user_name} завершил(а) задачу',
            )
            db.commit()
            db.refresh(task)
            
            sse_publisher.publish('task_updated', {
                'task_id': task.id,
                'type': task_type,
                'action': 'completed'
            })

            import time
            time.sleep(0.1)
            
            sse_publisher.publish('hub_stats_updated', {
                'hub_type': task_type,
                'action': 'completed'
            })
            
            return jsonify({'success': True, 'task': {
                'id': task.id,
                'status': task.status,
                'completed_at': task.completed_at.strftime('%Y-%m-%d %H:%M') if task.completed_at else None,
                'completed_by': task.completed_by
            }}), 200
    
    # ===== PUT: Отказаться от задачи (УНИВЕРСАЛЬНЫЙ) =====
    @app.route('/api/tasks/<path:task_type>/<int:task_id>/decline', methods=['PUT'])
    @login_required
    def decline_task(task_type, task_id):
        current_user = get_current_user()
        user_name = current_user['name']
        with get_db() as db:
            task = db.query(Order).filter(Order.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404
            
            if task.status != 'in_progress':
                return jsonify({'success': False, 'message': 'Задача не в работе'}), 400
            
            if task.assigned_to != user_name and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Отказаться от задачи может только её исполнитель'}), 403
            
            prev_status = task.status
            task.status = 'new'
            task.assigned_to = None
            task.updated_at = datetime.utcnow()
            _record_order_history(
                db,
                order_id=task.id,
                action='declined',
                user=current_user,
                old_status=prev_status,
                new_status='new',
                comment=f'{user_name} отказался(ась) от задачи',
            )
            db.commit()
            db.refresh(task)
            
            sse_publisher.publish('task_updated', {
                'task_id': task.id,
                'type': task_type,
                'action': 'declined'
            })

            import time
            time.sleep(0.1)
            
            sse_publisher.publish('hub_stats_updated', {
                'hub_type': task_type,
                'action': 'declined'
            })
            
            return jsonify({'success': True, 'task': {
                'id': task.id,
                'status': task.status,
                'assigned_to': None
            }}), 200
    
    # ===== PUT: Переназначить задачу (УНИВЕРСАЛЬНЫЙ) =====
    @app.route('/api/tasks/<path:task_type>/<int:task_id>/reassign', methods=['PUT'])
    @login_required
    def reassign_task(task_type, task_id):
        current_user = get_current_user()
        user_name = current_user['name']
        
        with get_db() as db:
            task = db.query(Order).filter(Order.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404
            
            if task.status != 'in_progress':
                return jsonify({'success': False, 'message': 'Задача не в работе'}), 400
            
            if task.assigned_to == user_name:
                return jsonify({'success': False, 'message': 'Задача уже назначена на вас'}), 400
            
            prev_assignee = task.assigned_to or 'другого сотрудника'
            task.assigned_to = user_name
            task.updated_at = datetime.utcnow()
            _record_order_history(
                db,
                order_id=task.id,
                action='reassigned',
                user=current_user,
                old_status='in_progress',
                new_status='in_progress',
                comment=f'{user_name} забрал(а) задачу у {prev_assignee}',
            )
            db.commit()
            
            sse_publisher.publish('task_updated', {
                'task_id': task.id,
                'type': task_type,
                'action': 'reassigned',
                'assigned_to': user_name
            })
            
            return jsonify({'success': True, 'task': {
                'id': task.id,
                'status': task.status,
                'assigned_to': task.assigned_to
            }}), 200
    
    # ===== POST: Загрузить фото =====
    @app.route('/api/tasks/<int:task_id>/photos', methods=['POST'])
    def upload_photos(task_id):
        try:
            data = request.get_json()
            photos = data.get('photos', [])
            
            if not photos:
                return jsonify({'success': False, 'message': 'Нет фото для загрузки'}), 400
            
            saved_photos = []
            upload_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'uploads', 'photos')
            os.makedirs(upload_dir, exist_ok=True)
            
            for idx, photo_base64 in enumerate(photos):
                try:
                    if not photo_base64:
                        continue
                        
                    if ',' in photo_base64:
                        _, data_str = photo_base64.split(',', 1)
                    else:
                        data_str = photo_base64
                    
                    image_data = base64.b64decode(data_str)
                    
                    if len(image_data) < 100:
                        continue
                    
                    filename = f"task_{task_id}_{uuid.uuid4().hex[:8]}.jpg"
                    filepath = os.path.join(upload_dir, filename)
                    
                    with open(filepath, 'wb') as f:
                        f.write(image_data)
                    
                    saved_photos.append(f"/uploads/photos/{filename}")
                    
                except Exception as e:
                    print(f"Ошибка обработки фото {idx}: {e}")
                    continue
            
            if not saved_photos:
                return jsonify({'success': False, 'message': 'Не удалось сохранить фото'}), 500
            
            with get_db() as db:
                task = db.query(Order).filter(Order.id == task_id).first()
                if not task:
                    return jsonify({'success': False, 'message': 'Задача не найдена'}), 404
                
                email_data = {}
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                    except:
                        pass
                
                if 'photos' not in email_data:
                    email_data['photos'] = []
                
                email_data['photos'].extend(saved_photos)
                task.email_data = json.dumps(email_data, ensure_ascii=False)
                current_user = get_current_user()
                actor_name = current_user['name'] if current_user else 'Пользователь'
                _record_order_history(
                    db,
                    order_id=task.id,
                    action='photos_added',
                    user=current_user,
                    comment=f'{actor_name} добавил(а) фото ({len(saved_photos)})',
                )
                db.commit()

                sse_publisher.publish('task_updated', {
                    'task_id': task_id,
                    'type': task.type or 'arrival',
                    'action': 'photos_uploaded',
                    'photos': saved_photos
                })
                
                return jsonify({
                    'success': True,
                    'photos': saved_photos
                }), 200
                
        except Exception as e:
            print(f"Ошибка в upload_photos: {e}")
            return jsonify({'success': False, 'message': str(e)}), 500
    
    # ===== PUT: Обновить задачу =====
    @app.route('/api/tasks/<int:task_id>', methods=['PUT'])
    def update_task(task_id):
        try:
            data = request.get_json()
            supplier = data.get('supplier')
            comment = data.get('comment')
            photos = data.get('photos', [])
            
            if not supplier:
                return jsonify({'success': False, 'message': 'Заполните поле "Кто привез"'}), 400
            
            current_user = get_current_user()
            with get_db() as db:
                task = db.query(Order).filter(Order.id == task_id).first()
                if not task:
                    return jsonify({'success': False, 'message': 'Задача не найдена'}), 404

                existing_data = {}
                if task.email_data:
                    try:
                        existing_data = json.loads(task.email_data)
                    except Exception:
                        pass
                task_author = existing_data.get('author', '')
                if not is_current_user_admin() and task_author not in (current_user['name'], current_user.get('login')):
                    return jsonify({'success': False, 'message': 'Нет прав на редактирование задачи'}), 403
                
                # Обновляем поля
                if supplier:
                    task.client = supplier
                if comment is not None:
                    task.description = comment
                
                # Обновляем email_data
                email_data = {}
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                    except:
                        pass
                
                if supplier:
                    email_data['supplier'] = supplier
                if comment is not None:
                    email_data['comment'] = comment
                
                # Фото: если переданы, заменяем (фронтенд уже объединил старые и новые)
                if 'photos' in data and isinstance(data['photos'], list):
                    email_data['photos'] = data['photos']
                
                task.email_data = json.dumps(email_data, ensure_ascii=False)
                task.updated_at = datetime.utcnow()
                _record_order_history(
                    db,
                    order_id=task.id,
                    action='updated',
                    user=current_user,
                    comment=f"{current_user['name']} отредактировал(а) задачу",
                )
                db.commit()
                
                return jsonify({
                    'success': True,
                    'task': {
                        'id': task.id,
                        'supplier': task.client,
                        'comment': task.description,
                        'photos': email_data.get('photos', []),
                        'assigned_to': task.assigned_to,
                        'status': task.status,
                    }
                }), 200
                
        except Exception as e:
            print(f"Ошибка обновления задачи: {e}")
            return jsonify({'success': False, 'message': str(e)}), 500
    
    # ===== DELETE: Удалить задачу =====
    @app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
    def delete_task(task_id):
        try:
            with get_db() as db:
                task = db.query(Order).filter(Order.id == task_id).first()
                if not task:
                    return jsonify({'success': False, 'message': 'Задача не найдена'}), 404
                
                email_data = {}
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                    except Exception:
                        pass

                current_user = get_current_user()
                task_author = email_data.get('author', '')
                if not is_current_user_admin() and task_author not in (current_user['name'], current_user.get('login')):
                    return jsonify({'success': False, 'message': 'Нет прав на удаление задачи'}), 403
                
                photos = email_data.get('photos', [])
                
                if photos:
                    upload_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'uploads', 'photos')
                    deleted_count = 0
                    for photo_path in photos:
                        try:
                            filename = os.path.basename(photo_path)
                            filepath = os.path.join(upload_dir, filename)
                            if os.path.exists(filepath):
                                os.remove(filepath)
                                deleted_count += 1
                        except Exception as e:
                            print(f"Ошибка удаления файла {photo_path}: {e}")
                
                task_type = task.type or 'arrival'
                hub_type = 'arrival' if task_type == 'receipt' else task_type

                db.query(OrderHistory).filter(OrderHistory.order_id == task_id).delete()
                db.query(Comment).filter(Comment.task_id == task_id).delete()
                db.query(OrderError).filter(OrderError.order_id == task_id).delete()
                db.delete(task)
                db.commit()

                sse_publisher.publish('task_deleted', {
                    'task_id': task_id,
                    'type': task_type
                })

                sse_publisher.publish('hub_stats_updated', {
                    'hub_type': hub_type,
                    'action': 'deleted'
                })
                
                return jsonify({
                    'success': True, 
                    'message': 'Задача удалена',
                    'deleted_photos': len(photos)
                }), 200
                
        except Exception as e:
            print(f"Ошибка удаления задачи: {e}")  
            return jsonify({'success': False, 'message': str(e)}), 500

    # ===== GET: История действий (аудит-лог) задачи =====
    @app.route('/api/tasks/<int:task_id>/history', methods=['GET'])
    @login_required
    def get_task_history(task_id):
        with get_db() as db:
            task = db.query(Order).filter(Order.id == task_id).first()
            if not task:
                return jsonify({'error': 'Task not found'}), 404

            email_data = {}
            if task.email_data:
                try:
                    email_data = json.loads(task.email_data)
                except Exception:
                    pass

            users = load_json('users.json') or []
            user_name_by_id = {}
            for u in users:
                try:
                    user_name_by_id[int(u.get('id'))] = u.get('name') or u.get('login') or ''
                except (TypeError, ValueError):
                    pass

            rows = (
                db.query(OrderHistory)
                .filter(OrderHistory.order_id == task_id)
                .order_by(OrderHistory.created_at.asc(), OrderHistory.id.asc())
                .all()
            )

            local_tz = timedelta(hours=3)
            events = []
            has_created = False
            has_completed = False

            for row in rows:
                action = row.action or 'updated'
                if action == 'created':
                    has_created = True
                if action == 'completed':
                    has_completed = True

                resolved_user = user_name_by_id.get(row.user_id)
                if not resolved_user and action == 'created':
                    resolved_user = email_data.get('author') or 'Система'
                elif not resolved_user:
                    resolved_user = 'Система'

                events.append({
                    'id': row.id,
                    'action': action,
                    'action_label': ACTION_LABELS.get(action, action),
                    'user_name': resolved_user,
                    'old_status': row.old_status,
                    'new_status': row.new_status,
                    'comment': row.comment or ACTION_LABELS.get(action, ''),
                    'created_at': (row.created_at + local_tz).strftime('%Y-%m-%d %H:%M') if row.created_at else '',
                })

            # Для задач, созданных до включения аудита, аккуратно восстанавливаем базовые вехи
            if not has_created and task.created_at:
                events.insert(0, {
                    'id': f'synth-created-{task.id}',
                    'action': 'created',
                    'action_label': ACTION_LABELS['created'],
                    'user_name': email_data.get('author') or 'Система',
                    'old_status': None,
                    'new_status': 'new',
                    'comment': 'Задача создана',
                    'created_at': (task.created_at + local_tz).strftime('%Y-%m-%d %H:%M'),
                })

            if not has_completed and task.status in ('completed', 'Завершена') and task.completed_at:
                events.append({
                    'id': f'synth-completed-{task.id}',
                    'action': 'completed',
                    'action_label': ACTION_LABELS['completed'],
                    'user_name': task.completed_by or task.assigned_to or 'Система',
                    'old_status': 'in_progress',
                    'new_status': 'completed',
                    'comment': f'{task.completed_by or task.assigned_to or "Сотрудник"} завершил(а) задачу',
                    'created_at': (task.completed_at + local_tz).strftime('%Y-%m-%d %H:%M'),
                })

            response = jsonify({'history': events})
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            return response, 200

    # ===== GET: Получить задачу по ID =====
    @app.route('/api/tasks/<int:task_id>', methods=['GET'])
    def get_task_by_id(task_id):
        with get_db() as db:
            task = db.query(Order).filter(Order.id == task_id).first()
            if not task:
                return jsonify({'error': 'Task not found'}), 404
            
            email_data = {}
            if task.email_data:
                try:
                    email_data = json.loads(task.email_data)
                except:
                    pass
            
            status = task.status
            if status == 'Новая':
                status = 'new'
            elif status == 'В работе':
                status = 'in_progress'
            elif status == 'Завершена':
                status = 'completed'
            
            # Базовые поля для всех типов
            result = {
                'id': task.id,
                'author': email_data.get('author', 'Неизвестно'),
                'created_at': (task.created_at + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') if task.created_at else '',
                'supplier': email_data.get('supplier', task.client or 'Неизвестно'),
                'comment': task.description or '',
                'assigned_to': task.assigned_to,
                'status': status,
                'photos': email_data.get('photos', []),
                'type': task.type,
                'comments_count': db.query(Comment).filter(
                    Comment.task_id == task.id,
                    Comment.is_deleted == False
                ).count(),
            }
            
            # Добавляем поля для счетов
            if task.type == 'invoices':
                result['title'] = email_data.get('title', '')
                result['city'] = email_data.get('city', '')
                result['amount'] = email_data.get('amount', '')
                result['initiator'] = email_data.get('initiator', '')
                result['files'] = email_data.get('files', [])
            
            # Добавляем поля для отгрузок (регионы и СПб)
            if task.type in ['regions', 'spb']:
                result['order_number'] = email_data.get('order_number', '')
                result['subdivision'] = email_data.get('subdivision', '')
                result['contractor'] = email_data.get('contractor', '')
                result['initiator'] = email_data.get('initiator', '')
                result['items'] = email_data.get('items', [])
                # Проверяем наличие ошибок
                result['has_errors'] = db.query(OrderError).filter(OrderError.order_id == task.id).count() > 0

            # Добавляем поля для AirTraffic
            if task.type == 'air_traffic':
                result['awb_number'] = email_data.get('awb_number', '')
                result['city'] = email_data.get('city', '')
                result['image'] = email_data.get('image', '')
                result['file'] = email_data.get('file', {})

            # Добавляем поля для оприходования
            if task.type == 'receipt':
                result['giver'] = email_data.get('giver', '')
                result['source'] = email_data.get('source', '')
            
            return jsonify(result), 200

    # ===== GET: Получить все задачи типа "invoices" =====
    @app.route('/api/tasks/invoices', methods=['GET'])
    def get_invoices():
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        hide_completed = request.args.get('hide_completed', 'false').lower() == 'true'
        search = request.args.get('search', '')
        offset = (page - 1) * per_page
        
        with get_db() as db:
            query = db.query(Order).filter(Order.type == 'invoices')
            
            # Поиск по полям (контрагент, номер счета, комментарий)
            if search:
                search_terms = search.strip().split()
                all_tasks = query.order_by(Order.created_at.desc()).all()
                
                filtered_tasks = []
                for task in all_tasks:
                    # Получаем email_data
                    email_data = {}
                    if task.email_data:
                        try:
                            email_data = json.loads(task.email_data)
                        except:
                            pass
                    
                    # Собираем текст для поиска
                    text = f"{email_data.get('supplier', '')} {email_data.get('title', '')} {task.description or ''}".lower()
                    match = all(term.lower() in text for term in search_terms)
                    if match:
                        filtered_tasks.append(task)
                
                total_count = len(filtered_tasks)
                tasks = filtered_tasks[offset:offset + per_page]
            else:
                if hide_completed:
                    query = query.filter(Order.status != 'completed')
                total_count = query.count()
                tasks = query.order_by(Order.created_at.desc()).offset(offset).limit(per_page).all()
            
            # Формируем результат
            result = []
            for task in tasks:
                email_data = {}
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                    except:
                        pass
                
                status = task.status
                if status == 'Новая':
                    status = 'new'
                elif status == 'В работе':
                    status = 'in_progress'
                elif status == 'Завершена':
                    status = 'completed'
                
                result.append({
                    'id': task.id,
                    'title': email_data.get('title', 'Счет'),
                    'supplier': email_data.get('supplier', 'Неизвестно'),
                    'city': email_data.get('city', ''),
                    'amount': email_data.get('amount', ''),
                    'initiator': email_data.get('initiator', ''),
                    'comment': task.description or email_data.get('comment', ''),
                    'files': email_data.get('files', []),
                    'assigned_to': task.assigned_to,
                    'status': status,
                    'created_at': (task.created_at + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') if task.created_at else '',
                    'comments_count': db.query(Comment).filter(
                        Comment.task_id == task.id,
                        Comment.is_deleted == False
                    ).count(),
                    'type': task.type,
                })
            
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

    # ===== GET: Статистика по хабу "Счета" =====
    @app.route('/api/tasks/invoices/stats', methods=['GET'])
    def get_invoices_stats():
        with get_db() as db:
            active_count = db.query(Order).filter(
                Order.type == 'invoices',
                Order.status != 'completed'
            ).count()
            
            total_count = db.query(Order).filter(Order.type == 'invoices').count()
            
            response = jsonify({
                'active_count': active_count,
                'total_count': total_count
            })
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            return response, 200

    # ===== GET: Получить все задачи типа "regions" =====
    @app.route('/api/tasks/regions', methods=['GET'])
    def get_regions():
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        hide_completed = request.args.get('hide_completed', 'false').lower() == 'true'
        search = request.args.get('search', '')
        offset = (page - 1) * per_page
        
        with get_db() as db:
            query = db.query(Order).filter(Order.type == 'regions')
            
            # Поиск по полям (контрагент, номер заказа, комментарий)
            if search:
                search_terms = search.strip().split()
                all_tasks = query.order_by(Order.created_at.desc()).all()
                
                filtered_tasks = []
                for task in all_tasks:
                    email_data = {}
                    if task.email_data:
                        try:
                            email_data = json.loads(task.email_data)
                        except:
                            pass
                    
                    text = f"{email_data.get('contractor', '')} {email_data.get('order_number', '')} {task.description or ''}".lower()
                    match = all(term.lower() in text for term in search_terms)
                    if match:
                        filtered_tasks.append(task)
                
                total_count = len(filtered_tasks)
                tasks = filtered_tasks[offset:offset + per_page]
            else:
                if hide_completed:
                    query = query.filter(Order.status != 'completed')
                total_count = query.count()
                tasks = query.order_by(Order.created_at.desc()).offset(offset).limit(per_page).all()
            
            result = []
            for task in tasks:
                email_data = {}
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                    except:
                        pass
                
                status = task.status
                if status == 'Новая':
                    status = 'new'
                elif status == 'В работе':
                    status = 'in_progress'
                elif status == 'Завершена':
                    status = 'completed'
                
                # Формируем данные для ответа
                order_number = email_data.get('order_number', '')
                title = order_number if order_number else 'Без номера'
                
                # Проверяем наличие ошибок
                has_errors = db.query(OrderError).filter(OrderError.order_id == task.id).count() > 0
                
                result.append({
                    'id': task.id,
                    'title': title,
                    'order_number': order_number,
                    'subdivision': email_data.get('subdivision', ''),
                    'contractor': email_data.get('contractor', 'Неизвестно'),
                    'initiator': email_data.get('initiator', ''),
                    'comment': task.description or email_data.get('comment', ''),
                    'items': email_data.get('items', []),
                    'assigned_to': task.assigned_to,
                    'status': status,
                    'created_at': (task.created_at + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') if task.created_at else '',
                    'comments_count': db.query(Comment).filter(
                        Comment.task_id == task.id,
                        Comment.is_deleted == False
                    ).count(),
                    'type': task.type,
                    'has_errors': has_errors,
                })
            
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

    # ===== GET: Статистика по хабу "Регионы" =====
    @app.route('/api/tasks/regions/stats', methods=['GET'])
    def get_regions_stats():
        with get_db() as db:
            active_count = db.query(Order).filter(
                Order.type == 'regions',
                Order.status != 'completed'
            ).count()
            
            total_count = db.query(Order).filter(Order.type == 'regions').count()
            
            response = jsonify({
                'active_count': active_count,
                'total_count': total_count
            })
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            return response, 200

    # ===== GET: Получить все задачи типа "spb" =====
    @app.route('/api/tasks/spb', methods=['GET'])
    def get_spb():
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        hide_completed = request.args.get('hide_completed', 'false').lower() == 'true'
        search = request.args.get('search', '')
        offset = (page - 1) * per_page
        
        with get_db() as db:
            query = db.query(Order).filter(Order.type == 'spb')
            
            if search:
                search_terms = search.strip().split()
                all_tasks = query.order_by(Order.created_at.desc()).all()
                
                filtered_tasks = []
                for task in all_tasks:
                    email_data = {}
                    if task.email_data:
                        try:
                            email_data = json.loads(task.email_data)
                        except:
                            pass
                    
                    text = f"{email_data.get('contractor', '')} {email_data.get('order_number', '')} {task.description or ''}".lower()
                    match = all(term.lower() in text for term in search_terms)
                    if match:
                        filtered_tasks.append(task)
                
                total_count = len(filtered_tasks)
                tasks = filtered_tasks[offset:offset + per_page]
            else:
                if hide_completed:
                    query = query.filter(Order.status != 'completed')
                total_count = query.count()
                tasks = query.order_by(Order.created_at.desc()).offset(offset).limit(per_page).all()
            
            result = []
            for task in tasks:
                email_data = {}
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                    except:
                        pass
                
                status = task.status
                if status == 'Новая':
                    status = 'new'
                elif status == 'В работе':
                    status = 'in_progress'
                elif status == 'Завершена':
                    status = 'completed'
                
                order_number = email_data.get('order_number', '')
                title = order_number if order_number else 'Без номера'
                
                # Проверяем наличие ошибок
                has_errors = db.query(OrderError).filter(OrderError.order_id == task.id).count() > 0
                
                result.append({
                    'id': task.id,
                    'title': title,
                    'order_number': order_number,
                    'subdivision': email_data.get('subdivision', ''),
                    'contractor': email_data.get('contractor', 'Неизвестно'),
                    'initiator': email_data.get('initiator', ''),
                    'comment': task.description or email_data.get('comment', ''),
                    'items': email_data.get('items', []),
                    'assigned_to': task.assigned_to,
                    'status': status,
                    'created_at': (task.created_at + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') if task.created_at else '',
                    'comments_count': db.query(Comment).filter(
                        Comment.task_id == task.id,
                        Comment.is_deleted == False
                    ).count(),
                    'type': task.type,
                    'has_errors': has_errors,
                })
            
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

    # ===== GET: Статистика по хабу "СПб" =====
    @app.route('/api/tasks/spb/stats', methods=['GET'])
    def get_spb_stats():
        with get_db() as db:
            active_count = db.query(Order).filter(
                Order.type == 'spb',
                Order.status != 'completed'
            ).count()
            
            total_count = db.query(Order).filter(Order.type == 'spb').count()
            
            response = jsonify({
                'active_count': active_count,
                'total_count': total_count
            })
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            return response, 200

    # ===== GET: Получить все задачи типа "air_traffic" =====
    @app.route('/api/tasks/air_traffic', methods=['GET'])
    def get_air_traffic():
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        hide_completed = request.args.get('hide_completed', 'false').lower() == 'true'
        search = request.args.get('search', '')
        offset = (page - 1) * per_page
        
        with get_db() as db:
            query = db.query(Order).filter(Order.type == 'air_traffic')
            
            # Поиск по полям (AWB номер, город)
            if search:
                search_terms = search.strip().split()
                all_tasks = query.order_by(Order.created_at.desc()).all()
                
                filtered_tasks = []
                for task in all_tasks:
                    email_data = {}
                    if task.email_data:
                        try:
                            email_data = json.loads(task.email_data)
                        except:
                            pass
                    
                    text = f"{email_data.get('awb_number', '')} {email_data.get('city', '')}".lower()
                    match = all(term.lower() in text for term in search_terms)
                    if match:
                        filtered_tasks.append(task)
                
                total_count = len(filtered_tasks)
                tasks = filtered_tasks[offset:offset + per_page]
            else:
                if hide_completed:
                    query = query.filter(Order.status != 'completed')
                total_count = query.count()
                tasks = query.order_by(Order.created_at.desc()).offset(offset).limit(per_page).all()
            
            result = []
            for task in tasks:
                email_data = {}
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                    except:
                        pass
                
                status = task.status
                if status == 'Новая':
                    status = 'new'
                elif status == 'В работе':
                    status = 'in_progress'
                elif status == 'Завершена':
                    status = 'completed'
                
                awb_number = email_data.get('awb_number', '')
                title = awb_number if awb_number else 'Без номера'
                
                result.append({
                    'id': task.id,
                    'title': title,
                    'awb_number': awb_number,
                    'city': email_data.get('city', 'Не указан'),
                    'image': email_data.get('image', ''),
                    'file': email_data.get('file', {}),
                    'comment': task.description or '',
                    'assigned_to': task.assigned_to,
                    'status': status,
                    'created_at': (task.created_at + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') if task.created_at else '',
                    'comments_count': db.query(Comment).filter(
                        Comment.task_id == task.id,
                        Comment.is_deleted == False
                    ).count(),
                    'type': task.type,
                })
            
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

    # ===== GET: Статистика по хабу "ЭйрТрафик" =====
    @app.route('/api/tasks/air_traffic/stats', methods=['GET'])
    def get_air_traffic_stats():
        with get_db() as db:
            active_count = db.query(Order).filter(
                Order.type == 'air_traffic',
                Order.status != 'completed'
            ).count()
            
            total_count = db.query(Order).filter(Order.type == 'air_traffic').count()
            
            response = jsonify({
                'active_count': active_count,
                'total_count': total_count
            })
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            return response, 200

    # ===== POST: Создать задачу "Оприходование" (ПУБЛИЧНЫЙ) =====
    @app.route('/api/tasks/receipt', methods=['POST'])
    def create_receipt():
        if not check_rate_limit('receipt', limit=15, window_seconds=600):
            return jsonify({'success': False, 'message': 'Слишком много заявок. Попробуйте позже.'}), 429

        data = request.get_json(silent=True) or {}
        giver = str(data.get('giver') or '').strip()[:150]
        source = str(data.get('source') or '').strip()[:250]
        comment = str(data.get('comment') or '').strip()[:2000]
        photos = data.get('photos', [])
        author = 'Инженер'

        if isinstance(photos, list) and len(photos) > 10:
            return jsonify({'success': False, 'message': 'Максимум 10 фотографий в одной заявке'}), 400
        
        if not giver:
            return jsonify({'success': False, 'message': 'Заполните поле "Кто сдает"'}), 400
        
        if not source:
            return jsonify({'success': False, 'message': 'Заполните поле "Откуда"'}), 400
        
        if not photos or len(photos) == 0:
            return jsonify({'success': False, 'message': 'Прикрепите хотя бы одну фотографию'}), 400
        
        with get_db() as db:
            # Создаём задачу
            new_task = Order(
                tracking=f"RCP-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                client=giver,
                type='receipt',
                status='new',
                description=comment,
                assigned_to=None,
                created_at=datetime.utcnow(),
                email_data=json.dumps({
                    'author': author,
                    'giver': giver,
                    'source': source,
                    'comment': comment,
                    'photos': []
                }, ensure_ascii=False)
            )
            db.add(new_task)
            db.commit()
            db.refresh(new_task)
            
            # Сохраняем фотографии
            saved_photos = []
            upload_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'uploads', 'photos')
            os.makedirs(upload_dir, exist_ok=True)
            
            for idx, photo_base64 in enumerate(photos):
                try:
                    if not photo_base64:
                        continue
                    
                    if ',' in photo_base64:
                        _, data_str = photo_base64.split(',', 1)
                    else:
                        data_str = photo_base64
                    
                    image_data = base64.b64decode(data_str)
                    
                    if len(image_data) < 100:
                        continue
                    
                    filename = f"task_{new_task.id}_{uuid.uuid4().hex[:8]}.jpg"
                    filepath = os.path.join(upload_dir, filename)
                    
                    with open(filepath, 'wb') as f:
                        f.write(image_data)
                    
                    saved_photos.append(f"/uploads/photos/{filename}")
                except Exception as e:
                    print(f"Ошибка обработки фото {idx}: {e}")
                    continue
            
            # Обновляем email_data с фотографиями
            email_data = json.loads(new_task.email_data)
            email_data['photos'] = saved_photos
            new_task.email_data = json.dumps(email_data, ensure_ascii=False)
            db.commit()
            
            # История
            history = OrderHistory(
                order_id=new_task.id,
                user_id=0,
                action='created',
                new_status='new',
                comment='Задача оприходования создана через публичную форму'
            )
            db.add(history)
            db.commit()
            db.refresh(new_task)

            created_task_id = new_task.id
            created_at_str = (new_task.created_at + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') if new_task.created_at else ''

        # ===== УВЕДОМЛЕНИЯ И SSE ПОСЛЕ ЗАКРЫТИЯ СЕССИИ БД =====
        sse_publisher.publish('task_created', {
            'task_id': created_task_id,
            'type': 'receipt',
            'task': {
                'id': created_task_id,
                'author': author,
                'created_at': created_at_str,
                'giver': giver,
                'source': source,
                'comment': comment,
                'photos': saved_photos,
                'assigned_to': None,
                'status': 'new',
                'comments_count': 0,
                'type': 'receipt'
            }
        })

        sse_publisher.publish('hub_stats_updated', {
            'hub_type': 'receipt',
            'action': 'created'
        })

        try:
            NotificationService.send_to_hub(
                hub_type='receipt',
                supplier=giver,
                task_id=created_task_id,
                author=None  # Уведомляем всех с доступом к хабу (публичная форма)
            )
        except Exception as e:
            print(f"[Notification] Ошибка отправки уведомлений: {e}")

        return jsonify({
            'success': True,
            'task': {
                'id': created_task_id,
                'giver': giver,
                'source': source,
                'comment': comment,
                'photos': saved_photos,
                'status': 'new',
                'type': 'receipt'
            }
        }), 201

    # ===== GET: Список ошибок задачи =====
    @app.route('/api/orders/<int:order_id>/errors', methods=['GET'])
    def get_order_errors(order_id):
        with get_db() as db:
            errors = db.query(OrderError).filter(
                OrderError.order_id == order_id
            ).order_by(OrderError.created_at.desc()).all()
            
            result = []
            for error in errors:
                error_dict = error.to_dict()
                # Добавляем название типа ошибки
                error_type = db.query(ErrorType).filter(ErrorType.id == error.error_type_id).first()
                if error_type:
                    error_dict['error_type_name'] = error_type.name
                result.append(error_dict)
            
            return jsonify(result), 200

    # ===== POST: Добавить ошибку в задачу (только админ) =====
    @app.route('/api/orders/<int:order_id>/errors', methods=['POST'])
    @admin_required
    def create_order_error(order_id):
        current_user = get_current_user()
        data = request.get_json(silent=True) or {}
        error_type_id = data.get('error_type_id')
        description = str(data.get('description') or '').strip()
        author = current_user['name']
        
        if not error_type_id:
            return jsonify({'success': False, 'message': 'Укажите тип ошибки'}), 400
        
        with get_db() as db:
            order = db.query(Order).filter(Order.id == order_id).first()
            if not order:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404
            
            error_type = db.query(ErrorType).filter(ErrorType.id == error_type_id).first()
            if not error_type:
                return jsonify({'success': False, 'message': 'Тип ошибки не найден'}), 404
            
            new_error = OrderError(
                order_id=order_id,
                error_type_id=error_type_id,
                description=description,
                author=author,
                created_at=datetime.utcnow()
            )
            db.add(new_error)
            db.commit()
            db.refresh(new_error)
            
            error_dict = new_error.to_dict()
            error_dict['error_type_name'] = error_type.name
            
            sse_publisher.publish('order_error_created', {
                'order_id': order_id,
                'error': error_dict
            })
            
            return jsonify({
                'success': True,
                'error': error_dict
            }), 201

    # ===== DELETE: Удалить ошибку (только админ) =====
    @app.route('/api/orders/errors/<int:error_id>', methods=['DELETE'])
    @admin_required
    def delete_order_error(error_id):
        with get_db() as db:
            error = db.query(OrderError).filter(OrderError.id == error_id).first()
            if not error:
                return jsonify({'success': False, 'message': 'Ошибка не найдена'}), 404
            
            order_id = error.order_id
            db.delete(error)
            db.commit()
            
            sse_publisher.publish('order_error_deleted', {
                'order_id': order_id,
                'error_id': error_id
            })
            
            return jsonify({
                'success': True,
                'message': 'Ошибка удалена'
            }), 200
