import json
from datetime import datetime

from flask import jsonify, request

from db.database import get_db
from db.models import Comment, Order
from routes.sse import sse_publisher
from services.notification_service import NotificationService
from utils.file_loader import load_json
from utils.security import get_current_user, is_current_user_admin, login_required


def register_comments_routes(app):

    @app.route('/api/tasks/<int:task_id>/comments', methods=['GET'])
    @login_required
    def get_comments(task_id):
        with get_db() as db:
            comments = db.query(Comment).filter(
                Comment.task_id == task_id
            ).order_by(Comment.created_at.asc()).all()

            return jsonify([c.to_dict() for c in comments]), 200

    @app.route('/api/tasks/<int:task_id>/comments', methods=['POST'])
    @login_required
    def create_comment(task_id):
        current_user = get_current_user()
        author = current_user['name']
        data = request.get_json(silent=True) or {}
        text = str(data.get('text') or '').strip()

        if not text:
            return jsonify({'success': False, 'message': 'Введите текст комментария'}), 400

        with get_db() as db:
            task = db.query(Order).filter(Order.id == task_id).first()
            if not task:
                return jsonify({'success': False, 'message': 'Задача не найдена'}), 404

            comment = Comment(
                task_id=task_id,
                author=author,
                text=text
            )
            db.add(comment)
            db.commit()
            db.refresh(comment)

            email_data = {}
            if task.email_data:
                try:
                    email_data = json.loads(task.email_data)
                except Exception:
                    pass

            if 'comment_subscribers' not in email_data:
                email_data['comment_subscribers'] = []

            if author not in email_data['comment_subscribers']:
                email_data['comment_subscribers'].append(author)
                task.email_data = json.dumps(email_data, ensure_ascii=False)
                db.commit()

            hub_type = task.type
            subscribers = {str(s).strip() for s in email_data.get('comment_subscribers', []) if str(s).strip()}
            comment_dict = comment.to_dict()

        # Уведомления и SSE отправляем ПОСЛЕ закрытия сессии БД
        try:
            users = load_json('users.json') or []
            roles = load_json('roles.json') or []
            hubs = load_json('hubs.json') or []

            _, allowed_role_tokens, _ = NotificationService.find_hub_and_roles(
                hub_type, hubs, roles
            )
            link = NotificationService.get_hub_link(hub_type)
            author_norm = str(author).strip()

            for user in users:
                user_name = str(user.get('name') or '').strip()
                if not user_name or user_name == author_norm:
                    continue

                has_access = NotificationService.user_has_role_access(user, allowed_role_tokens)
                is_subscriber = user_name in subscribers

                if has_access or is_subscriber:
                    settings = user.get('settings') or {}
                    if settings.get('notifications_enabled') is not False:
                        NotificationService.send(
                            user_name=user_name,
                            notification_type='comment_added',
                            title='Новый комментарий',
                            text=f'{author_norm} оставил комментарий: "{text[:100]}{"..." if len(text) > 100 else ""}"',
                            link=link,
                            task_id=task_id
                        )
        except Exception as e:
            print(f"[Notification] Ошибка отправки уведомлений о комментарии: {e}")

        sse_publisher.publish('comment_created', {
            'task_id': task_id,
            'comment': comment_dict
        })

        sse_publisher.publish('comment_count_updated', {
            'task_id': task_id,
            'action': 'created'
        })

        return jsonify({
            'success': True,
            'comment': comment_dict
        }), 201

    @app.route('/api/comments/<int:comment_id>', methods=['PUT'])
    @login_required
    def update_comment(comment_id):
        current_user = get_current_user()
        data = request.get_json(silent=True) or {}
        text = str(data.get('text') or '').strip()

        if not text:
            return jsonify({'success': False, 'message': 'Текст комментария обязателен'}), 400

        with get_db() as db:
            comment = db.query(Comment).filter(Comment.id == comment_id).first()
            if not comment:
                return jsonify({'success': False, 'message': 'Комментарий не найден'}), 404

            if comment.author != current_user['name'] and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Нет прав на редактирование'}), 403

            comment.text = text
            comment.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(comment)

            sse_publisher.publish('comment_updated', {
                'comment_id': comment_id,
                'comment': comment.to_dict()
            })

            return jsonify({
                'success': True,
                'comment': comment.to_dict()
            }), 200

    @app.route('/api/comments/<int:comment_id>', methods=['DELETE'])
    @login_required
    def delete_comment(comment_id):
        current_user = get_current_user()

        with get_db() as db:
            comment = db.query(Comment).filter(Comment.id == comment_id).first()
            if not comment:
                return jsonify({'success': False, 'message': 'Комментарий не найден'}), 404

            if comment.author != current_user['name'] and not is_current_user_admin():
                return jsonify({'success': False, 'message': 'Нет прав на удаление'}), 403

            comment.is_deleted = True
            comment.updated_at = datetime.utcnow()
            db.commit()

            sse_publisher.publish('comment_deleted', {
                'comment_id': comment_id,
                'task_id': comment.task_id
            })

            sse_publisher.publish('comment_count_updated', {
                'task_id': comment.task_id,
                'action': 'deleted'
            })

            return jsonify({
                'success': True,
                'message': 'Комментарий удалён'
            }), 200
