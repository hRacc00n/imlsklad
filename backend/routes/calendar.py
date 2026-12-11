import json
from flask import request, jsonify
from datetime import datetime, timedelta
from db.database import get_db
from db.models import PersonalTask, TaskItem, Duty, Vacation, News
from utils.file_loader import load_json
from routes.sse import sse_publisher
from utils.security import admin_required, get_current_user, is_current_user_admin, login_required

def register_calendar_routes(app):
    
    # ===== GET: Получить события за месяц =====
    
    def _build_calendar_events(year, month, user_name):
        """Собирает все события и точки календаря за указанный месяц для пользователя."""
        start_date = datetime(year, month, 1, 0, 0, 0)
        if month == 12:
            end_date = datetime(year + 1, 1, 1, 0, 0, 0)
        else:
            end_date = datetime(year, month + 1, 1, 0, 0, 0)

        events = []

        with get_db() as db:
            # ===== 1. Личные задачи =====
            tasks = db.query(PersonalTask).filter(
                PersonalTask.due_date.isnot(None)
            ).all()

            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

            for task in tasks:
                is_author = task.author == user_name
                is_assigned = False
                if task.assigned_to:
                    try:
                        assigned_list = json.loads(task.assigned_to)
                        if user_name in assigned_list:
                            is_assigned = True
                    except Exception:
                        pass

                if not is_author and not is_assigned:
                    continue

                due_date_normalized = task.due_date.replace(hour=0, minute=0, second=0, microsecond=0)

                items = db.query(TaskItem).filter(TaskItem.task_id == task.id).all()
                items_count = len(items)
                completed_items_count = sum(1 for item in items if item.is_completed)

                # Точки в календаре (всегда только в день дедлайна)
                if start_date <= due_date_normalized < end_date:
                    events.append({
                        'id': task.id,
                        'type': 'task_dot',
                        'title': task.title,
                        'date': due_date_normalized.isoformat(),
                        'is_overdue': due_date_normalized < today,
                        'is_completed': task.status == 'completed',
                        'priority': task.priority,
                        'show_only_on_day': task.show_only_on_day,
                        'author': task.author,
                        '_is_dot': True,
                    })

                # Список событий
                if task.show_only_on_day:
                    if start_date <= due_date_normalized < end_date:
                        events.append({
                            'id': task.id,
                            'type': 'task',
                            'title': task.title,
                            'description': task.description or '',
                            'date': due_date_normalized.isoformat(),
                            'is_overdue': due_date_normalized < today,
                            'is_completed': task.status == 'completed',
                            'priority': task.priority,
                            'show_only_on_day': True,
                            'days_left': (due_date_normalized - today).days if due_date_normalized >= today else 0,
                            'author': task.author,
                            'items_count': items_count,
                            'completed_items_count': completed_items_count,
                            '_is_event': True,
                        })
                else:
                    is_completed = task.status == 'completed'

                    if is_completed:
                        if start_date <= due_date_normalized < end_date:
                            days_left = (due_date_normalized - today).days
                            events.append({
                                'id': task.id,
                                'type': 'task',
                                'title': task.title,
                                'description': task.description or '',
                                'date': due_date_normalized.isoformat(),
                                'is_overdue': due_date_normalized < today,
                                'is_completed': True,
                                'priority': task.priority,
                                'show_only_on_day': False,
                                'days_left': days_left if days_left >= 0 else 0,
                                'author': task.author,
                                'items_count': items_count,
                                'completed_items_count': completed_items_count,
                                '_is_event': True,
                            })
                    else:
                        is_overdue = due_date_normalized < today

                        if is_overdue:
                            if start_date <= today < end_date:
                                days_overdue = (today - due_date_normalized).days
                                events.append({
                                    'id': task.id,
                                    'type': 'task',
                                    'title': task.title,
                                    'description': task.description or '',
                                    'date': today.isoformat(),
                                    'is_overdue': True,
                                    'is_completed': False,
                                    'priority': task.priority,
                                    'show_only_on_day': False,
                                    'days_left': -days_overdue,
                                    'author': task.author,
                                    'items_count': items_count,
                                    'completed_items_count': completed_items_count,
                                    '_is_event': True,
                                })
                        else:
                            created_day = (
                                task.created_at.replace(hour=0, minute=0, second=0, microsecond=0)
                                if task.created_at else today
                            )
                            current_date = max(today, created_day, start_date)

                            while current_date < end_date and current_date <= due_date_normalized:
                                days_left = (due_date_normalized - current_date).days
                                events.append({
                                    'id': task.id,
                                    'type': 'task',
                                    'title': task.title,
                                    'description': task.description or '',
                                    'date': current_date.isoformat(),
                                    'is_overdue': False,
                                    'is_completed': False,
                                    'priority': task.priority,
                                    'show_only_on_day': False,
                                    'days_left': days_left if days_left >= 0 else 0,
                                    'author': task.author,
                                    'items_count': items_count,
                                    'completed_items_count': completed_items_count,
                                    '_is_event': True,
                                })
                                current_date += timedelta(days=1)

            # ===== 2. Дежурства =====
            duties = db.query(Duty).filter(
                Duty.date_start < end_date,
                Duty.date_end >= start_date
            ).all()

            for duty in duties:
                start_normalized = duty.date_start.replace(hour=0, minute=0, second=0, microsecond=0)
                end_normalized = duty.date_end.replace(hour=0, minute=0, second=0, microsecond=0)

                current_date = max(start_normalized, start_date)
                while current_date < end_date and current_date <= end_normalized:
                    events.append({
                        'id': duty.id,
                        'type': 'duty_dot',
                        'user_id': duty.user_id,
                        'date': current_date.isoformat(),
                        'date_end': end_normalized.isoformat(),
                        '_is_dot': True,
                    })
                    events.append({
                        'id': duty.id,
                        'type': 'duty',
                        'user_id': duty.user_id,
                        'date': current_date.isoformat(),
                        'date_end': end_normalized.isoformat(),
                        '_is_event': True,
                    })
                    current_date += timedelta(days=1)

            # ===== 3. Отпуска =====
            vacations = db.query(Vacation).filter(
                Vacation.date_start < end_date,
                Vacation.date_end >= start_date
            ).all()

            for vacation in vacations:
                start_normalized = vacation.date_start.replace(hour=0, minute=0, second=0, microsecond=0)
                end_normalized = vacation.date_end.replace(hour=0, minute=0, second=0, microsecond=0)

                current_date = max(start_normalized, start_date)
                while current_date < end_date and current_date <= end_normalized:
                    events.append({
                        'id': vacation.id,
                        'type': 'vacation_dot',
                        'user_id': vacation.user_id,
                        'date': current_date.isoformat(),
                        'date_end': end_normalized.isoformat(),
                        '_is_dot': True,
                    })
                    events.append({
                        'id': vacation.id,
                        'type': 'vacation',
                        'user_id': vacation.user_id,
                        'date': current_date.isoformat(),
                        'date_end': end_normalized.isoformat(),
                        '_is_event': True,
                    })
                    current_date += timedelta(days=1)

            # ===== 4. Новости =====
            news = db.query(News).filter(
                News.is_hidden == False,
                News.show_from <= end_date,
                News.show_to >= start_date
            ).all()

            for item in news:
                event_date_normalized = item.event_date.replace(hour=0, minute=0, second=0, microsecond=0)
                show_from_normalized = item.show_from.replace(hour=0, minute=0, second=0, microsecond=0)
                show_to_normalized = item.show_to.replace(hour=0, minute=0, second=0, microsecond=0)

                if start_date <= event_date_normalized < end_date:
                    events.append({
                        'id': item.id,
                        'type': 'news_dot',
                        'title': item.title,
                        'content': item.content,
                        'author': item.author,
                        'date': event_date_normalized.isoformat(),
                        '_is_dot': True,
                    })

                current_date = max(show_from_normalized, start_date)
                while current_date < end_date and current_date <= show_to_normalized:
                    days_left = (event_date_normalized - current_date).days
                    events.append({
                        'id': item.id,
                        'type': 'news',
                        'title': item.title,
                        'content': item.content,
                        'author': item.author,
                        'date': current_date.isoformat(),
                        'days_left': days_left if days_left >= 0 else 0,
                        '_is_event': True,
                    })
                    current_date += timedelta(days=1)

        users = load_json('users.json')
        user_map = {u.get('id'): u.get('name', 'Неизвестно') for u in users}

        for event in events:
            if event.get('user_id'):
                event['user_name'] = user_map.get(event['user_id'], 'Неизвестно')

        return events

    # ===== GET: Получить события за месяц =====
    @app.route('/api/calendar/events', methods=['GET'])
    @login_required
    def get_calendar_events():
        year = request.args.get('year', type=int)
        month = request.args.get('month', type=int)
        current_user = get_current_user()
        user_name = current_user['name']

        if not year or not month:
            return jsonify({'error': 'year and month required'}), 400

        events = _build_calendar_events(year, month, user_name)
        return jsonify({
            'events': events,
            'count': len(events)
        }), 200

    # ===== GET: Получить события на конкретную дату =====
    @app.route('/api/calendar/events/day', methods=['GET'])
    @login_required
    def get_calendar_events_day():
        date_str = request.args.get('date', '')
        current_user = get_current_user()
        user_name = current_user['name']

        if not date_str:
            return jsonify({'error': 'date required'}), 400

        try:
            target_date = datetime.fromisoformat(date_str)
        except Exception:
            return jsonify({'error': 'Invalid date format'}), 400

        events = _build_calendar_events(target_date.year, target_date.month, user_name)
        day_prefix = target_date.strftime('%Y-%m-%d')
        filtered_events = [
            event for event in events
            if event.get('date', '')[:10] == day_prefix
        ]

        return jsonify({
            'events': filtered_events,
            'count': len(filtered_events),
            'date': day_prefix
        }), 200
    
    # ===== POST: Создать дежурство (только админ) =====
    @app.route('/api/calendar/duties', methods=['POST'])
    @admin_required
    def create_duty():
        data = request.get_json(silent=True) or {}
        user_id = data.get('user_id')
        date_start = data.get('date_start')
        date_end = data.get('date_end')
        
        if not user_id or not date_start or not date_end:
            return jsonify({'success': False, 'message': 'Не все поля заполнены'}), 400
        
        try:
            date_start_parsed = datetime.fromisoformat(date_start.replace('T', ' '))
            date_start_parsed = date_start_parsed.replace(hour=0, minute=0, second=0, microsecond=0)
            
            date_end_parsed = datetime.fromisoformat(date_end.replace('T', ' '))
            date_end_parsed = date_end_parsed.replace(hour=0, minute=0, second=0, microsecond=0)
        except Exception:
            return jsonify({'success': False, 'message': 'Неверный формат даты'}), 400
        
        with get_db() as db:
            new_duty = Duty(
                user_id=user_id,
                date_start=date_start_parsed,
                date_end=date_end_parsed,
                created_at=datetime.utcnow()
            )
            db.add(new_duty)
            db.commit()
            db.refresh(new_duty)
            
            return jsonify({
                'success': True,
                'duty': new_duty.to_dict()
            }), 201
    
    # ===== DELETE: Удалить дежурство (только админ) =====
    @app.route('/api/calendar/duties/<int:duty_id>', methods=['DELETE'])
    @admin_required
    def delete_duty(duty_id):
        with get_db() as db:
            duty = db.query(Duty).filter(Duty.id == duty_id).first()
            if not duty:
                return jsonify({'success': False, 'message': 'Дежурство не найдено'}), 404
            
            db.delete(duty)
            db.commit()
            
            return jsonify({'success': True, 'message': 'Дежурство удалено'}), 200
    
    # ===== POST: Создать отпуск (только админ) =====
    @app.route('/api/calendar/vacations', methods=['POST'])
    @admin_required
    def create_vacation():
        data = request.get_json(silent=True) or {}
        user_id = data.get('user_id')
        date_start = data.get('date_start')
        date_end = data.get('date_end')
        
        if not user_id or not date_start or not date_end:
            return jsonify({'success': False, 'message': 'Не все поля заполнены'}), 400
        
        try:
            date_start_parsed = datetime.fromisoformat(date_start.replace('T', ' '))
            date_start_parsed = date_start_parsed.replace(hour=0, minute=0, second=0, microsecond=0)
            
            date_end_parsed = datetime.fromisoformat(date_end.replace('T', ' '))
            date_end_parsed = date_end_parsed.replace(hour=0, minute=0, second=0, microsecond=0)
        except Exception:
            return jsonify({'success': False, 'message': 'Неверный формат даты'}), 400
        
        with get_db() as db:
            new_vacation = Vacation(
                user_id=user_id,
                date_start=date_start_parsed,
                date_end=date_end_parsed,
                created_at=datetime.utcnow()
            )
            db.add(new_vacation)
            db.commit()
            db.refresh(new_vacation)
            
            return jsonify({
                'success': True,
                'vacation': new_vacation.to_dict()
            }), 201
    
    # ===== DELETE: Удалить отпуск (только админ) =====
    @app.route('/api/calendar/vacations/<int:vacation_id>', methods=['DELETE'])
    @admin_required
    def delete_vacation(vacation_id):
        with get_db() as db:
            vacation = db.query(Vacation).filter(Vacation.id == vacation_id).first()
            if not vacation:
                return jsonify({'success': False, 'message': 'Отпуск не найден'}), 404
            
            db.delete(vacation)
            db.commit()
            
            return jsonify({'success': True, 'message': 'Отпуск удалён'}), 200
    
    # ===== GET: Получить всех пользователей для админки =====
    @app.route('/api/calendar/users', methods=['GET'])
    def get_calendar_users():
        users = load_json('users.json')
        result = []
        for u in users:
            result.append({
                'id': u.get('id'),
                'name': u.get('name'),
                'role': u.get('role')
            })
        return jsonify(result), 200

    # ===== GET: Список всех дежурств =====
    @app.route('/api/calendar/duties/list', methods=['GET'])
    def get_duties_list():
        with get_db() as db:
            duties = db.query(Duty).all()
            return jsonify([d.to_dict() for d in duties]), 200
    
    # ===== GET: Список всех отпусков =====
    @app.route('/api/calendar/vacations/list', methods=['GET'])
    def get_vacations_list():
        with get_db() as db:
            vacations = db.query(Vacation).all()
            return jsonify([v.to_dict() for v in vacations]), 200

    # ===== НОВОСТИ: GET список новостей =====
    @app.route('/api/calendar/news', methods=['GET'])
    def get_news():
        with get_db() as db:
            all_news = db.query(News).order_by(News.event_date.desc()).all()
            return jsonify([n.to_dict() for n in all_news]), 200
    
    # ===== НОВОСТИ: GET получить одну новость =====
    @app.route('/api/calendar/news/<int:news_id>', methods=['GET'])
    def get_news_item(news_id):
        with get_db() as db:
            news = db.query(News).filter(News.id == news_id).first()
            if not news:
                return jsonify({'error': 'Новость не найдена'}), 404
            return jsonify(news.to_dict()), 200
    
    # ===== НОВОСТИ: POST создать новость =====
    @app.route('/api/calendar/news', methods=['POST'])
    @login_required
    def create_news():
        current_user = get_current_user()
        data = request.get_json(silent=True) or {}
        title = str(data.get('title') or '').strip()
        content = str(data.get('content') or '').strip()
        author = current_user['name']
        event_date = data.get('event_date')
        show_from = data.get('show_from')
        show_to = data.get('show_to')
        
        if not title:
            return jsonify({'success': False, 'message': 'Укажите заголовок новости'}), 400
        
        if not content:
            return jsonify({'success': False, 'message': 'Укажите текст новости'}), 400
        
        if not author:
            return jsonify({'success': False, 'message': 'Автор не указан'}), 400
        
        if not event_date:
            return jsonify({'success': False, 'message': 'Укажите дату события'}), 400
        
        if not show_from or not show_to:
            return jsonify({'success': False, 'message': 'Укажите период показа'}), 400
        
        try:
            event_date_parsed = datetime.fromisoformat(event_date.replace('T', ' '))
            show_from_parsed = datetime.fromisoformat(show_from.replace('T', ' '))
            show_to_parsed = datetime.fromisoformat(show_to.replace('T', ' '))
        except:
            return jsonify({'success': False, 'message': 'Неверный формат даты'}), 400
        
        with get_db() as db:
            new_news = News(
                title=title,
                content=content,
                author=author,
                event_date=event_date_parsed,
                show_from=show_from_parsed,
                show_to=show_to_parsed,
                is_hidden=False,
                created_at=datetime.utcnow()
            )
            db.add(new_news)
            db.commit()
            db.refresh(new_news)
            news_id = new_news.id
            news_dict = new_news.to_dict()

        # Отправляем SSE событие и уведомления ПОСЛЕ закрытия сессии БД
        sse_publisher.publish('news_created', {
            'news_id': news_id,
            'news': news_dict
        })

        try:
            from services.notification_service import NotificationService
            NotificationService.send_news_notification(
                news_id=news_id,
                title=title,
                content=content,
                author=author,
                event_date=event_date_parsed,
                show_from=show_from_parsed,
                show_to=show_to_parsed
            )
        except Exception as e:
            print(f"[News] Ошибка отправки уведомлений: {e}")

        return jsonify({
            'success': True,
            'news': news_dict
        }), 201

    # ===== НОВОСТИ: PUT обновить новость (только автор или админ) =====
    @app.route('/api/calendar/news/<int:news_id>', methods=['PUT'])
    @login_required
    def update_news(news_id):
        current_user = get_current_user()
        data = request.get_json(silent=True) or {}

        title = data.get('title')
        content = data.get('content')
        event_date = data.get('event_date')
        show_from = data.get('show_from')
        show_to = data.get('show_to')

        with get_db() as db:
            news = db.query(News).filter(News.id == news_id).first()
            if not news:
                return jsonify({'success': False, 'message': 'Новость не найдена'}), 404

            if news.author != current_user['name'] and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Нет прав на редактирование'}), 403

            if title is not None:
                cleaned_title = str(title).strip()
                if not cleaned_title:
                    return jsonify({'success': False, 'message': 'Укажите заголовок новости'}), 400
                news.title = cleaned_title

            if content is not None:
                cleaned_content = str(content).strip()
                if not cleaned_content:
                    return jsonify({'success': False, 'message': 'Укажите текст новости'}), 400
                news.content = cleaned_content

            parsed_event_date = news.event_date
            parsed_show_from = news.show_from
            parsed_show_to = news.show_to

            try:
                if event_date is not None:
                    parsed_event_date = datetime.fromisoformat(str(event_date).replace('T', ' '))
                if show_from is not None:
                    parsed_show_from = datetime.fromisoformat(str(show_from).replace('T', ' '))
                if show_to is not None:
                    parsed_show_to = datetime.fromisoformat(str(show_to).replace('T', ' '))
            except Exception:
                return jsonify({'success': False, 'message': 'Неверный формат даты'}), 400

            if parsed_show_from and parsed_show_to and parsed_show_from > parsed_show_to:
                return jsonify({'success': False, 'message': 'Дата начала показа не может быть позже даты окончания'}), 400

            news.event_date = parsed_event_date
            news.show_from = parsed_show_from
            news.show_to = parsed_show_to
            news.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(news)
            news_dict = news.to_dict()

        sse_publisher.publish('news_updated', {
            'news_id': news_id,
            'news': news_dict
        })

        return jsonify({
            'success': True,
            'news': news_dict
        }), 200
    
    # ===== НОВОСТИ: PUT скрыть/показать новость (только админ) =====
    @app.route('/api/calendar/news/<int:news_id>/hide', methods=['PUT'])
    @admin_required
    def hide_news(news_id):
        data = request.get_json(silent=True) or {}
        is_hidden = bool(data.get('is_hidden', False))
        
        with get_db() as db:
            news = db.query(News).filter(News.id == news_id).first()
            if not news:
                return jsonify({'success': False, 'message': 'Новость не найдена'}), 404
            
            news.is_hidden = is_hidden
            news.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(news)
            sse_publisher.publish('news_hidden', {
                'news_id': news.id,
                'is_hidden': news.is_hidden,
                'news': news.to_dict()
            })
            
            return jsonify({
                'success': True,
                'news': news.to_dict()
            }), 200
    
    # ===== НОВОСТИ: DELETE удалить новость (только автор или админ) =====
    @app.route('/api/calendar/news/<int:news_id>', methods=['DELETE'])
    @login_required
    def delete_news(news_id):
        current_user = get_current_user()
        
        with get_db() as db:
            news = db.query(News).filter(News.id == news_id).first()
            if not news:
                return jsonify({'success': False, 'message': 'Новость не найдена'}), 404
            
            if news.author != current_user['name'] and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Нет прав на удаление'}), 403
            
            db.delete(news)
            db.commit()
            sse_publisher.publish('news_deleted', {
                'news_id': news_id
            })
            
            return jsonify({
                'success': True,
                'message': 'Новость удалена'
            }), 200
