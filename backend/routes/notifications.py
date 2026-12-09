from flask import jsonify, request

from db.database import get_db
from db.models import Notification
from routes.sse import sse_publisher
from utils.security import get_current_user, login_required


def register_notifications_routes(app):

    @app.route('/api/notifications', methods=['GET'])
    @login_required
    def get_notifications():
        user_name = get_current_user()['name']
        limit = min(100, max(1, request.args.get('limit', 20, type=int)))
        only_unread = request.args.get('only_unread', 'false').lower() == 'true'

        with get_db() as db:
            query = db.query(Notification).filter(Notification.user_id == user_name)

            if only_unread:
                query = query.filter(Notification.is_read == False)

            notifications = query.order_by(Notification.created_at.desc()).limit(limit).all()
            return jsonify([n.to_dict() for n in notifications]), 200

    @app.route('/api/notifications/unread_count', methods=['GET'])
    @login_required
    def get_unread_count():
        user_name = get_current_user()['name']

        with get_db() as db:
            count = db.query(Notification).filter(
                Notification.user_id == user_name,
                Notification.is_read == False
            ).count()

            return jsonify({'count': count}), 200

    @app.route('/api/notifications/<int:notification_id>/read', methods=['PUT'])
    @login_required
    def mark_as_read(notification_id):
        user_name = get_current_user()['name']

        with get_db() as db:
            notification = db.query(Notification).filter(
                Notification.id == notification_id,
                Notification.user_id == user_name
            ).first()
            if not notification:
                return jsonify({'error': 'Notification not found'}), 404

            notification.is_read = True
            db.commit()

            count = db.query(Notification).filter(
                Notification.user_id == user_name,
                Notification.is_read == False
            ).count()

            sse_publisher.publish('notification_count_updated', {
                'user_name': user_name,
                'count': count
            })

            return jsonify({'success': True}), 200

    @app.route('/api/notifications/mark_all_read', methods=['PUT'])
    @login_required
    def mark_all_read():
        user_name = get_current_user()['name']

        with get_db() as db:
            db.query(Notification).filter(
                Notification.user_id == user_name,
                Notification.is_read == False
            ).update({'is_read': True})
            db.commit()

            sse_publisher.publish('notification_count_updated', {
                'user_name': user_name,
                'count': 0
            })

            return jsonify({'success': True}), 200