import base64
import json
import os
import uuid
from datetime import datetime

from flask import jsonify, request, send_from_directory

from db.database import get_db
from db.models import PersonalTask, PersonalTaskComment, TaskItem
from routes.sse import sse_publisher
from services.notification_service import NotificationService
from utils.security import (
    ALLOWED_DOCUMENT_EXTENSIONS,
    get_current_user,
    get_safe_extension,
    is_current_user_admin,
    login_required,
)

MAX_PERSONAL_FILE_BYTES = 20 * 1024 * 1024  # 20 МБ


def _is_task_participant(task, user_name):
    target = str(user_name or '').strip()
    if not target:
        return False
    if str(task.author or '').strip() == target:
        return True
    if task.assigned_to:
        try:
            assigned_list = json.loads(task.assigned_to)
            if any(str(item or '').strip() == target for item in assigned_list):
                return True
        except Exception:
            pass
    return False


def register_personal_tasks_routes(app):

    # ===== GET: Список личных задач (только автор + исполнители) =====
    @app.route('/api/personal-tasks', methods=['GET'])
    @login_required
    def get_personal_tasks():
        current_user = get_current_user()
        user_name = current_user['name']

        page = max(1, request.args.get('page', 1, type=int))
        per_page = min(100, max(1, request.args.get('per_page', 10, type=int)))
        status_param = str(request.args.get('status', '') or '').strip().lower()
        hide_completed = request.args.get('hide_completed', 'false').lower() == 'true'
        search = request.args.get('search', '')
        offset = (page - 1) * per_page
        filter_overdue = request.args.get('filter_overdue', 'false').lower() == 'true'
        priority_filter = str(request.args.get('priority', '') or '').strip().lower()
        assigned_to_me = request.args.get('assigned_to_me', 'false').lower() == 'true'
        only_mine = request.args.get('only_mine', 'false').lower() == 'true'

        if status_param not in ('active', 'completed', 'all'):
            status_param = 'active' if hide_completed else 'all'

        if priority_filter not in ('low', 'medium', 'high'):
            priority_filter = ''

        with get_db() as db:
            all_tasks = db.query(PersonalTask).all()
            participant_tasks = [t for t in all_tasks if _is_task_participant(t, user_name)]

            counts = {
                'all': len(participant_tasks),
                'active': 0,
                'completed': 0,
                'overdue': 0,
                'high_priority': 0,
                'assigned_to_me': 0,
            }

            filtered_tasks = []
            search_terms = search.strip().split() if search and search.strip() else []

            for task in participant_tasks:
                task_info = task.to_dict()
                is_completed = task.status == 'completed'
                is_overdue = (not is_completed) and bool(task_info.get('is_overdue', False))
                assigned_list = task_info.get('assigned_to') or []
                is_assigned_me = any(str(u or '').strip() == user_name for u in assigned_list)
                is_author_me = str(task.author or '').strip() == user_name

                if is_completed:
                    counts['completed'] += 1
                else:
                    counts['active'] += 1
                    if is_overdue:
                        counts['overdue'] += 1
                    if task.priority == 'high':
                        counts['high_priority'] += 1
                    if is_assigned_me:
                        counts['assigned_to_me'] += 1

                if status_param == 'active' and is_completed:
                    continue
                if status_param == 'completed' and not is_completed:
                    continue

                if filter_overdue and not is_overdue:
                    continue

                if priority_filter and task.priority != priority_filter:
                    continue

                if assigned_to_me and not is_assigned_me:
                    continue

                if only_mine and not is_author_me:
                    continue

                if search_terms:
                    text = f"{task.title or ''} {task.description or ''} {task.author or ''}".lower()
                    if not all(term.lower() in text for term in search_terms):
                        continue

                filtered_tasks.append(task)

            filtered_tasks.sort(key=lambda x: x.created_at, reverse=True)

            total_count = len(filtered_tasks)
            tasks = filtered_tasks[offset:offset + per_page]

            result = []
            for task in tasks:
                task_dict = task.to_dict()
                items = db.query(TaskItem).filter(TaskItem.task_id == task.id).all()
                task_dict['items_count'] = len(items)
                task_dict['completed_items_count'] = sum(1 for i in items if i.is_completed)
                task_dict['has_items'] = len(items) > 0

                comments_count = db.query(PersonalTaskComment).filter(
                    PersonalTaskComment.task_id == task.id,
                    PersonalTaskComment.is_deleted == False
                ).count()
                task_dict['comments_count'] = comments_count
                result.append(task_dict)

            return jsonify({
                'data': result,
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total': total_count,
                    'total_pages': (total_count + per_page - 1) // per_page,
                    'has_next': page * per_page < total_count,
                    'has_previous': page > 1
                },
                'counts': counts,
            }), 200

    # ===== GET: Статистика по личным задачам =====
    @app.route('/api/personal-tasks/stats', methods=['GET'])
    @login_required
    def get_personal_tasks_stats():
        current_user = get_current_user()
        user_name = current_user['name']

        with get_db() as db:
            all_tasks = db.query(PersonalTask).all()

            active_count = 0
            total_count = 0

            for task in all_tasks:
                if _is_task_participant(task, user_name):
                    total_count += 1
                    if task.status != 'completed':
                        active_count += 1

            response = jsonify({
                'active_count': active_count,
                'total_count': total_count
            })
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            return response, 200

    # ===== POST: Создать личную задачу =====
    @app.route('/api/personal-tasks', methods=['POST'])
    @login_required
    def create_personal_task():
        current_user = get_current_user()
        author = current_user['name']

        data = request.get_json(silent=True) or {}
        title = str(data.get('title') or '').strip()
        description = str(data.get('description') or '').strip()
        assigned_to = data.get('assigned_to', [])
        items = data.get('items', [])
        files = data.get('files', [])
        due_date = data.get('due_date')
        show_only_on_day = bool(data.get('show_only_on_day', False))
        priority = data.get('priority', 'medium')

        if not title:
            return jsonify({'success': False, 'message': 'Укажите заголовок задачи'}), 400

        if not isinstance(assigned_to, list):
            assigned_to = []
        assigned_to = [str(u).strip() for u in assigned_to if str(u or '').strip()]
        if not assigned_to:
            assigned_to = [author]

        saved_files = []
        if isinstance(files, list) and files:
            upload_dir = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                'data', 'uploads', 'personal_tasks'
            )
            os.makedirs(upload_dir, exist_ok=True)

            for file_data in files:
                try:
                    if not isinstance(file_data, dict) or not file_data.get('base64'):
                        continue

                    original_name = str(file_data.get('name') or 'file')
                    ext = get_safe_extension(original_name, ALLOWED_DOCUMENT_EXTENSIONS)
                    if not ext:
                        return jsonify({
                            'success': False,
                            'message': f'Недопустимый формат файла: {original_name}'
                        }), 400

                    base64_str = file_data['base64']
                    if ',' in base64_str:
                        _, data_str = base64_str.split(',', 1)
                    else:
                        data_str = base64_str

                    file_bytes = base64.b64decode(data_str)

                    if len(file_bytes) < 10:
                        continue
                    if len(file_bytes) > MAX_PERSONAL_FILE_BYTES:
                        return jsonify({
                            'success': False,
                            'message': f'Файл {original_name} превышает 20 МБ'
                        }), 400

                    filename = f"task_{uuid.uuid4().hex[:8]}_{datetime.now().strftime('%Y%m%d%H%M%S')}.{ext}"
                    filepath = os.path.join(upload_dir, filename)

                    with open(filepath, 'wb') as f:
                        f.write(file_bytes)

                    saved_files.append({
                        'name': original_name,
                        'path': f"/uploads/personal_tasks/{filename}",
                        'size': len(file_bytes)
                    })

                except Exception as e:
                    print(f"Ошибка сохранения файла: {e}")
                    continue

        with get_db() as db:
            due_date_parsed = None
            if due_date:
                try:
                    due_date_parsed = datetime.fromisoformat(due_date.replace('T', ' '))
                except Exception:
                    try:
                        due_date_parsed = datetime.strptime(due_date, '%Y-%m-%d %H:%M')
                    except Exception:
                        pass

            new_task = PersonalTask(
                title=title,
                description=description,
                author=author,
                assigned_to=json.dumps(assigned_to, ensure_ascii=False),
                status='active',
                files=json.dumps(saved_files, ensure_ascii=False) if saved_files else None,
                due_date=due_date_parsed,
                show_only_on_day=show_only_on_day,
                priority=priority,
                created_at=datetime.utcnow()
            )
            db.add(new_task)
            db.commit()
            db.refresh(new_task)

            valid_items = []
            for item_text in items:
                if isinstance(item_text, str) and item_text.strip():
                    task_item = TaskItem(
                        task_id=new_task.id,
                        text=item_text.strip(),
                        is_completed=False,
                        created_at=datetime.utcnow()
                    )
                    db.add(task_item)
                    valid_items.append(task_item)

            db.commit()

            task_dict = new_task.to_dict()
            task_dict['items_count'] = len(valid_items)
            task_dict['completed_items_count'] = 0
            task_dict['has_items'] = len(valid_items) > 0
            task_dict['comments_count'] = 0
            created_task_id = new_task.id

        # SSE и уведомления отправляем ПОСЛЕ закрытия сессии БД
        sse_publisher.publish('personal_task_created', {
            'task_id': created_task_id,
            'task': task_dict
        })

        sse_publisher.publish('hub_stats_updated', {
            'hub_type': 'tasks',
            'action': 'created'
        })

        try:
            NotificationService.send_personal_task_notification(
                task_id=created_task_id,
                title=title,
                author=author,
                assigned_to=assigned_to,
                action='created',
                actor=author
            )
        except Exception as e:
            print(f"[Notification] Ошибка отправки уведомлений: {e}")

        return jsonify({
            'success': True,
            'task': task_dict
        }), 201

    # ===== GET: Получить задачу по ID =====
    @app.route('/api/personal-tasks/<int:task_id>', methods=['GET'])
    @login_required
    def get_personal_task(task_id):
        current_user = get_current_user()
        with get_db() as db:
            task = db.query(PersonalTask).filter(PersonalTask.id == task_id).first()
            if not task:
                return jsonify({'error': 'Задача не найдена'}), 404

            if not _is_task_participant(task, current_user['name']) and not is_current_user_admin():
                return jsonify({'error': 'Нет доступа к этой задаче'}), 403

            task_dict = task.to_dict()

            items = db.query(TaskItem).filter(TaskItem.task_id == task_id).order_by(TaskItem.created_at.asc()).all()
            task_dict['items'] = [item.to_dict() for item in items]
            task_dict['items_count'] = len(items)
            task_dict['completed_items_count'] = sum(1 for i in items if i.is_completed)
            task_dict['has_items'] = len(items) > 0

            comments_count = db.query(PersonalTaskComment).filter(
                PersonalTaskComment.task_id == task_id,
                PersonalTaskComment.is_deleted == False
            ).count()
            task_dict['comments_count'] = comments_count

            return jsonify(task_dict), 200

    # ===== PUT: Обновить задачу (только автор или админ) =====
    @app.route('/api/personal-tasks/<int:task_id>', methods=['PUT'])
    @login_required
    def update_personal_task(task_id):
        current_user = get_current_user()
        author = current_user['name']

        data = request.get_json(silent=True) or {}
        title = data.get('title')
        description = data.get('description')
        assigned_to = data.get('assigned_to')
        files = data.get('files')
        items_payload = data.get('items')
        due_date = data.get('due_date')
        has_due_date_key = 'due_date' in data
        show_only_on_day = data.get('show_only_on_day')
        priority = data.get('priority')

        upload_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'uploads', 'personal_tasks')
        upload_dir_real = os.path.realpath(upload_dir)

        with get_db() as db:
            task = db.query(PersonalTask).filter(PersonalTask.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404

            if task.author != author and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Только автор или администратор может редактировать задачу'}), 403

            prev_assigned = set()
            if task.assigned_to:
                try:
                    prev_assigned = {str(u).strip() for u in json.loads(task.assigned_to) if str(u or '').strip()}
                except Exception:
                    pass

            newly_assigned = []

            if title is not None:
                cleaned_title = str(title).strip()
                if not cleaned_title:
                    return jsonify({'success': False, 'message': 'Укажите название задачи'}), 400
                task.title = cleaned_title

            if description is not None:
                task.description = str(description)

            if assigned_to is not None:
                cleaned_assigned = [str(u).strip() for u in (assigned_to if isinstance(assigned_to, list) else []) if str(u or '').strip()]
                if not cleaned_assigned:
                    cleaned_assigned = [task.author]
                newly_assigned = [u for u in cleaned_assigned if u not in prev_assigned]
                task.assigned_to = json.dumps(cleaned_assigned, ensure_ascii=False)

            if has_due_date_key:
                due_date_parsed = None
                if due_date:
                    try:
                        due_date_parsed = datetime.fromisoformat(str(due_date).replace('T', ' '))
                    except Exception:
                        try:
                            due_date_parsed = datetime.strptime(str(due_date), '%Y-%m-%d %H:%M')
                        except Exception:
                            return jsonify({'success': False, 'message': 'Неверный формат даты срока'}), 400
                task.due_date = due_date_parsed

            if show_only_on_day is not None:
                task.show_only_on_day = bool(show_only_on_day)

            if priority is not None:
                if priority not in ('low', 'medium', 'high'):
                    return jsonify({'success': False, 'message': 'Некорректный приоритет'}), 400
                task.priority = priority

            removed_file_paths = []
            if files is not None and isinstance(files, list):
                existing_files = []
                if task.files:
                    try:
                        existing_files = json.loads(task.files)
                    except Exception:
                        existing_files = []
                existing_by_path = {
                    f.get('path'): f
                    for f in existing_files
                    if isinstance(f, dict) and f.get('path')
                }

                final_files = []
                kept_paths = set()
                for file_entry in files:
                    if not isinstance(file_entry, dict):
                        continue
                    # Существующий сохраненный файл (доверяем только путям, уже привязанным к этой задаче)
                    if file_entry.get('path') and not file_entry.get('base64'):
                        entry_path = str(file_entry.get('path'))
                        if entry_path in existing_by_path:
                            final_files.append(existing_by_path[entry_path])
                            kept_paths.add(entry_path)
                        continue

                    # Новый загруженный файл в base64
                    if file_entry.get('base64') and file_entry.get('name'):
                        original_name = str(file_entry['name']).strip()
                        ext = get_safe_extension(original_name, ALLOWED_DOCUMENT_EXTENSIONS)
                        if not ext:
                            return jsonify({
                                'success': False,
                                'message': f'Недопустимый формат файла: {original_name}'
                            }), 400

                        base64_str = str(file_entry['base64'])
                        data_str = base64_str.split(',', 1)[1] if ',' in base64_str else base64_str
                        try:
                            file_bytes = base64.b64decode(data_str)
                        except Exception:
                            return jsonify({
                                'success': False,
                                'message': f'Не удалось прочитать файл: {original_name}'
                            }), 400

                        if len(file_bytes) < 10:
                            continue
                        if len(file_bytes) > MAX_PERSONAL_FILE_BYTES:
                            return jsonify({
                                'success': False,
                                'message': f'Файл {original_name} превышает 20 МБ'
                            }), 400

                        os.makedirs(upload_dir, exist_ok=True)
                        filename = f"task_{uuid.uuid4().hex[:8]}_{datetime.now().strftime('%Y%m%d%H%M%S')}.{ext}"
                        filepath = os.path.join(upload_dir, filename)
                        with open(filepath, 'wb') as f:
                            f.write(file_bytes)

                        final_files.append({
                            'name': original_name,
                            'path': f"/uploads/personal_tasks/{filename}",
                            'size': len(file_bytes)
                        })

                for old_path in existing_by_path:
                    if old_path not in kept_paths:
                        removed_file_paths.append(old_path)

                task.files = json.dumps(final_files, ensure_ascii=False) if final_files else None

            if items_payload is not None and isinstance(items_payload, list):
                existing_items = db.query(TaskItem).filter(TaskItem.task_id == task_id).all()
                existing_items_by_id = {item.id: item for item in existing_items}
                kept_item_ids = set()

                for raw_item in items_payload:
                    if isinstance(raw_item, str):
                        text_val = raw_item.strip()
                        if text_val:
                            db.add(TaskItem(
                                task_id=task_id,
                                text=text_val,
                                is_completed=False,
                                created_at=datetime.utcnow()
                            ))
                    elif isinstance(raw_item, dict):
                        text_val = str(raw_item.get('text') or '').strip()
                        if not text_val:
                            continue
                        raw_id = raw_item.get('id')
                        if raw_id is not None:
                            try:
                                item_id_int = int(raw_id)
                            except (TypeError, ValueError):
                                item_id_int = None
                            if item_id_int in existing_items_by_id:
                                existing_items_by_id[item_id_int].text = text_val
                                kept_item_ids.add(item_id_int)
                                continue
                        db.add(TaskItem(
                            task_id=task_id,
                            text=text_val,
                            is_completed=False,
                            created_at=datetime.utcnow()
                        ))

                for old_id, old_item in existing_items_by_id.items():
                    if old_id not in kept_item_ids:
                        db.delete(old_item)

                db.flush()
                updated_items = db.query(TaskItem).filter(TaskItem.task_id == task_id).all()
                if updated_items:
                    if all(i.is_completed for i in updated_items):
                        task.status = 'completed'
                    else:
                        task.status = 'active'

            task.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(task)

            task_title = task.title
            task_author = task.author
            task_dict = task.to_dict()
            items = db.query(TaskItem).filter(TaskItem.task_id == task_id).all()
            task_dict['items'] = [item.to_dict() for item in items]
            task_dict['items_count'] = len(items)
            task_dict['completed_items_count'] = sum(1 for i in items if i.is_completed)
            task_dict['has_items'] = len(items) > 0

        # Безопасно удаляем открепленные файлы с диска только внутри upload_dir
        for old_path in removed_file_paths:
            try:
                fname = os.path.basename(str(old_path))
                if not fname:
                    continue
                candidate = os.path.realpath(os.path.join(upload_dir, fname))
                if candidate.startswith(upload_dir_real + os.sep) and os.path.isfile(candidate):
                    os.remove(candidate)
            except Exception as e:
                print(f"[PersonalTasks] Ошибка удаления файла {old_path}: {e}")

        sse_publisher.publish('personal_task_updated', {
            'task_id': task_id,
            'task': task_dict
        })

        if newly_assigned:
            try:
                NotificationService.send_personal_task_notification(
                    task_id=task_id,
                    title=task_title,
                    author=task_author,
                    assigned_to=newly_assigned,
                    action='assigned',
                    actor=author
                )
            except Exception as e:
                print(f"[Notification] Ошибка отправки уведомлений при назначении: {e}")

        return jsonify({
            'success': True,
            'task': task_dict
        }), 200

    # ===== DELETE: Удалить задачу (только автор или админ) =====
    @app.route('/api/personal-tasks/<int:task_id>', methods=['DELETE'])
    @login_required
    def delete_personal_task(task_id):
        current_user = get_current_user()

        with get_db() as db:
            task = db.query(PersonalTask).filter(PersonalTask.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404

            if task.author != current_user['name'] and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Только автор может удалить задачу'}), 403

            # Удаляем прикреплённые файлы с диска
            if task.files:
                try:
                    task_files = json.loads(task.files)
                    upload_dir = os.path.join(
                        os.path.dirname(os.path.dirname(__file__)),
                        'data', 'uploads', 'personal_tasks'
                    )
                    for file_info in task_files:
                        file_path = file_info.get('path', '') if isinstance(file_info, dict) else ''
                        if file_path:
                            filename = os.path.basename(file_path)
                            full_path = os.path.join(upload_dir, filename)
                            if os.path.exists(full_path):
                                os.remove(full_path)
                except Exception as e:
                    print(f"[PersonalTask] Ошибка удаления файлов задачи {task_id}: {e}")

            db.query(TaskItem).filter(TaskItem.task_id == task_id).delete()
            db.query(PersonalTaskComment).filter(PersonalTaskComment.task_id == task_id).delete()

            db.delete(task)
            db.commit()

            sse_publisher.publish('personal_task_deleted', {
                'task_id': task_id
            })

            sse_publisher.publish('hub_stats_updated', {
                'hub_type': 'tasks',
                'action': 'deleted'
            })

            return jsonify({
                'success': True,
                'message': 'Задача удалена'
            }), 200

    # ===== POST: Добавить подпункт =====
    @app.route('/api/personal-tasks/<int:task_id>/items', methods=['POST'])
    @login_required
    def add_task_item(task_id):
        current_user = get_current_user()
        data = request.get_json(silent=True) or {}
        text = str(data.get('text') or '').strip()

        if not text:
            return jsonify({'success': False, 'message': 'Текст подпункта не может быть пустым'}), 400

        with get_db() as db:
            task = db.query(PersonalTask).filter(PersonalTask.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404

            if task.author != current_user['name'] and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Только автор может добавлять подпункты'}), 403

            new_item = TaskItem(
                task_id=task_id,
                text=text,
                is_completed=False,
                created_at=datetime.utcnow()
            )
            db.add(new_item)
            db.commit()
            db.refresh(new_item)

            task.updated_at = datetime.utcnow()
            db.commit()

            task_dict = task.to_dict()
            items = db.query(TaskItem).filter(TaskItem.task_id == task_id).all()
            task_dict['items'] = [item.to_dict() for item in items]
            task_dict['items_count'] = len(items)
            task_dict['completed_items_count'] = sum(1 for i in items if i.is_completed)
            task_dict['has_items'] = len(items) > 0

            sse_publisher.publish('personal_task_updated', {
                'task_id': task_id,
                'task': task_dict
            })

            sse_publisher.publish('hub_stats_updated', {
                'hub_type': 'tasks',
                'action': 'updated'
            })

            return jsonify({
                'success': True,
                'item': new_item.to_dict(),
                'task': task_dict
            }), 201

    # ===== PUT: Переключить статус подпункта =====
    @app.route('/api/personal-tasks/items/<int:item_id>', methods=['PUT'])
    @login_required
    def toggle_task_item(item_id):
        current_user = get_current_user()
        user_name = current_user['name']
        data = request.get_json(silent=True) or {}
        is_completed = bool(data.get('is_completed', False))

        with get_db() as db:
            item = db.query(TaskItem).filter(TaskItem.id == item_id).first()
            if not item:
                return jsonify({'success': False, 'message': 'Подпункт не найден'}), 404

            task = db.query(PersonalTask).filter(PersonalTask.id == item.task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404

            if not _is_task_participant(task, user_name) and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Нет прав на изменение этой задачи'}), 403

            item.is_completed = is_completed
            item.completed_by = user_name if is_completed else None
            item.updated_at = datetime.utcnow()
            task.updated_at = datetime.utcnow()
            db.commit()

            all_items = db.query(TaskItem).filter(TaskItem.task_id == task.id).all()
            all_completed = all(i.is_completed for i in all_items) if all_items else False

            stats_action = None
            notify_completed = False
            task_id_val = task.id
            task_title_val = task.title
            task_author_val = task.author

            if all_completed and all_items and task.status != 'completed':
                task.status = 'completed'
                task.completed_at = datetime.utcnow()
                db.commit()
                stats_action = 'completed'
                notify_completed = True
            elif not all_completed and task.status == 'completed':
                task.status = 'active'
                task.completed_at = None
                db.commit()
                stats_action = 'updated'

            task_dict = task.to_dict()
            items = db.query(TaskItem).filter(TaskItem.task_id == item.task_id).all()
            task_dict['items'] = [i.to_dict() for i in items]
            task_dict['items_count'] = len(items)
            task_dict['completed_items_count'] = sum(1 for i in items if i.is_completed)
            task_dict['has_items'] = len(items) > 0
            item_dict = item.to_dict()

        if stats_action:
            sse_publisher.publish('hub_stats_updated', {
                'hub_type': 'tasks',
                'action': stats_action
            })

        sse_publisher.publish('personal_task_updated', {
            'task_id': task_id_val,
            'task': task_dict
        })

        if notify_completed:
            try:
                NotificationService.send_personal_task_notification(
                    task_id=task_id_val,
                    title=task_title_val,
                    author=task_author_val,
                    assigned_to=[],
                    action='completed_by_items',
                    actor=user_name
                )
            except Exception as e:
                print(f"[Notification] Ошибка отправки уведомления: {e}")

        return jsonify({
            'success': True,
            'item': item_dict,
            'task': task_dict
        }), 200

    # ===== DELETE: Удалить подпункт (только автор или админ) =====
    @app.route('/api/personal-tasks/items/<int:item_id>', methods=['DELETE'])
    @login_required
    def delete_task_item(item_id):
        current_user = get_current_user()

        with get_db() as db:
            item = db.query(TaskItem).filter(TaskItem.id == item_id).first()
            if not item:
                return jsonify({'success': False, 'message': 'Подпункт не найден'}), 404

            task = db.query(PersonalTask).filter(PersonalTask.id == item.task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404

            if task.author != current_user['name'] and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Только автор может удалять подпункты'}), 403

            db.delete(item)
            task.updated_at = datetime.utcnow()
            db.commit()

            task_dict = task.to_dict()
            items = db.query(TaskItem).filter(TaskItem.task_id == task.id).all()
            task_dict['items'] = [i.to_dict() for i in items]
            task_dict['items_count'] = len(items)
            task_dict['completed_items_count'] = sum(1 for i in items if i.is_completed)
            task_dict['has_items'] = len(items) > 0

            sse_publisher.publish('personal_task_updated', {
                'task_id': task.id,
                'task': task_dict
            })

            return jsonify({
                'success': True,
                'task': task_dict
            }), 200

    # ===== GET: Комментарии к личной задаче =====
    @app.route('/api/personal-tasks/<int:task_id>/comments', methods=['GET'])
    @login_required
    def get_personal_task_comments(task_id):
        current_user = get_current_user()
        with get_db() as db:
            task = db.query(PersonalTask).filter(PersonalTask.id == task_id).first()
            if not task:
                return jsonify({'error': 'Задача не найдена'}), 404
            if not _is_task_participant(task, current_user['name']) and not is_current_user_admin():
                return jsonify({'error': 'Нет доступа'}), 403

            comments = db.query(PersonalTaskComment).filter(
                PersonalTaskComment.task_id == task_id,
                PersonalTaskComment.is_deleted == False
            ).order_by(PersonalTaskComment.created_at.asc()).all()

            return jsonify([comment.to_dict() for comment in comments]), 200

    # ===== POST: Добавить комментарий к личной задаче =====
    @app.route('/api/personal-tasks/<int:task_id>/comments', methods=['POST'])
    @login_required
    def create_personal_task_comment(task_id):
        current_user = get_current_user()
        author = current_user['name']
        data = request.get_json(silent=True) or {}
        text = str(data.get('text') or '').strip()

        if not text:
            return jsonify({'success': False, 'message': 'Текст комментария не может быть пустым'}), 400

        with get_db() as db:
            task = db.query(PersonalTask).filter(PersonalTask.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404
            if not _is_task_participant(task, author) and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Нет доступа к этой задаче'}), 403

            new_comment = PersonalTaskComment(
                task_id=task_id,
                author=author,
                text=text,
                created_at=datetime.utcnow()
            )
            db.add(new_comment)
            db.commit()
            db.refresh(new_comment)

            comment_dict = new_comment.to_dict()
            task_id_val = task.id
            task_title_val = task.title
            task_author_val = task.author
            assigned_list = []
            if task.assigned_to:
                try:
                    assigned_list = json.loads(task.assigned_to)
                except Exception:
                    pass

        try:
            NotificationService.send_personal_task_notification(
                task_id=task_id_val,
                title=task_title_val,
                author=task_author_val,
                assigned_to=assigned_list,
                action='comment',
                comment_text=text,
                actor=author
            )
        except Exception as e:
            print(f"[Notification] Ошибка отправки уведомления: {e}")

        return jsonify({
            'success': True,
            'comment': comment_dict
        }), 201

    # ===== PUT: Редактировать комментарий =====
    @app.route('/api/personal-tasks/comments/<int:comment_id>', methods=['PUT'])
    @login_required
    def update_personal_task_comment(comment_id):
        current_user = get_current_user()
        data = request.get_json(silent=True) or {}
        text = str(data.get('text') or '').strip()

        if not text:
            return jsonify({'success': False, 'message': 'Текст комментария не может быть пустым'}), 400

        with get_db() as db:
            comment = db.query(PersonalTaskComment).filter(PersonalTaskComment.id == comment_id).first()
            if not comment:
                return jsonify({'success': False, 'message': 'Комментарий не найден'}), 404

            if comment.author != current_user['name'] and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Нет прав на редактирование'}), 403

            comment.text = text
            comment.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(comment)

            return jsonify({
                'success': True,
                'comment': comment.to_dict()
            }), 200

    # ===== DELETE: Удалить комментарий (soft delete) =====
    @app.route('/api/personal-tasks/comments/<int:comment_id>', methods=['DELETE'])
    @login_required
    def delete_personal_task_comment(comment_id):
        current_user = get_current_user()

        with get_db() as db:
            comment = db.query(PersonalTaskComment).filter(PersonalTaskComment.id == comment_id).first()
            if not comment:
                return jsonify({'success': False, 'message': 'Комментарий не найден'}), 404

            if comment.author != current_user['name'] and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Нет прав на удаление'}), 403

            comment.is_deleted = True
            comment.updated_at = datetime.utcnow()
            db.commit()

            return jsonify({
                'success': True,
                'message': 'Комментарий удалён'
            }), 200

    # ===== PUT: Выполнить задачу (без подпунктов) =====
    @app.route('/api/personal-tasks/<int:task_id>/complete', methods=['PUT'])
    @login_required
    def complete_personal_task(task_id):
        current_user = get_current_user()
        user_name = current_user['name']

        with get_db() as db:
            task = db.query(PersonalTask).filter(PersonalTask.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404

            items = db.query(TaskItem).filter(TaskItem.task_id == task_id).all()
            if items:
                return jsonify({'success': False, 'message': 'У задачи есть подпункты. Отмечайте их по отдельности.'}), 400

            if not _is_task_participant(task, user_name) and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Нет прав на выполнение задачи'}), 403

            task.status = 'completed'
            task.completed_at = datetime.utcnow()
            task.completed_by = user_name
            task.updated_at = datetime.utcnow()
            db.commit()

            task_dict = task.to_dict()
            task_dict['items'] = [item.to_dict() for item in items]
            task_dict['items_count'] = len(items)
            task_dict['completed_items_count'] = sum(1 for i in items if i.is_completed)
            task_dict['has_items'] = len(items) > 0
            task_id_val = task.id
            task_title_val = task.title
            task_author_val = task.author

        sse_publisher.publish('personal_task_updated', {
            'task_id': task_id_val,
            'task': task_dict
        })

        sse_publisher.publish('hub_stats_updated', {
            'hub_type': 'tasks',
            'action': 'completed'
        })

        try:
            NotificationService.send_personal_task_notification(
                task_id=task_id_val,
                title=task_title_val,
                author=task_author_val,
                assigned_to=[],
                action='completed',
                actor=user_name
            )
        except Exception as e:
            print(f"[Notification] Ошибка отправки уведомления: {e}")

        return jsonify({
            'success': True,
            'task': task_dict
        }), 200

    # ===== GET: Раздача файлов личных задач =====
    @app.route('/uploads/personal_tasks/<filename>')
    @login_required
    def uploaded_personal_task(filename):
        upload_dir = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'data', 'uploads', 'personal_tasks'
        )
        return send_from_directory(upload_dir, filename)
