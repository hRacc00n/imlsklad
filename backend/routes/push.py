import os
import traceback

from dotenv import load_dotenv
from flask import jsonify, request

from utils.file_loader import load_json, save_json
from utils.security import admin_required, get_current_user, login_required

PUSH_SUBSCRIPTIONS_FILE = 'push_subscriptions.json'


def get_subscriptions():
    """Загрузить все подписки"""
    try:
        data = load_json(PUSH_SUBSCRIPTIONS_FILE)
        if isinstance(data, dict):
            return data
        return {}
    except Exception:
        return {}


def save_subscriptions(subscriptions):
    """Сохранить подписки"""
    save_json(PUSH_SUBSCRIPTIONS_FILE, subscriptions)


def register_push_routes(app):

    @app.route('/api/push/subscribe', methods=['POST'])
    @login_required
    def subscribe_push():
        """Сохранить push-подписку текущего пользователя"""
        try:
            user_name = get_current_user()['name']
            data = request.get_json(silent=True) or {}
            subscription = data.get('subscription')

            if not isinstance(subscription, dict) or not subscription.get('endpoint'):
                return jsonify({'success': False, 'error': 'Недостаточно данных'}), 400

            subscriptions = get_subscriptions()

            if user_name in subscriptions:
                existing_endpoint = subscriptions[user_name].get('endpoint')
                new_endpoint = subscription.get('endpoint')

                if existing_endpoint == new_endpoint:
                    if subscriptions[user_name] != subscription:
                        subscriptions[user_name] = subscription
                        save_subscriptions(subscriptions)
                    return jsonify({'success': True, 'message': 'Подписка уже существует'}), 200

            subscriptions[user_name] = subscription
            save_subscriptions(subscriptions)

            print(f"[Push] ✅ Подписка сохранена для {user_name}")
            return jsonify({'success': True, 'message': 'Подписка сохранена'}), 200

        except Exception as e:
            print(f"[Push] ❌ Ошибка сохранения подписки: {e}")
            traceback.print_exc()
            return jsonify({'success': False, 'error': 'Ошибка сохранения подписки'}), 500

    @app.route('/api/push/unsubscribe', methods=['POST'])
    @login_required
    def unsubscribe_push():
        """Удалить push-подписку текущего пользователя"""
        try:
            user_name = get_current_user()['name']
            data = request.get_json(silent=True) or {}
            endpoint = data.get('endpoint')

            subscriptions = get_subscriptions()

            if user_name in subscriptions:
                if endpoint and subscriptions[user_name].get('endpoint') != endpoint:
                    return jsonify({'success': False, 'error': 'Подписка не найдена'}), 404

                del subscriptions[user_name]
                save_subscriptions(subscriptions)
                print(f"[Push] ✅ Подписка удалена для {user_name}")

            return jsonify({'success': True, 'message': 'Подписка удалена'}), 200

        except Exception as e:
            print(f"[Push] ❌ Ошибка удаления подписки: {e}")
            traceback.print_exc()
            return jsonify({'success': False, 'error': 'Ошибка удаления подписки'}), 500

    @app.route('/api/push/subscriptions', methods=['GET'])
    @admin_required
    def get_push_subscriptions():
        """Получить список всех подписок (только админ)"""
        try:
            subscriptions = get_subscriptions()
            return jsonify({
                'total': len(subscriptions),
                'users': list(subscriptions.keys())
            }), 200
        except Exception as e:
            print(f"[Push] Ошибка чтения подписок: {e}")
            return jsonify({'error': 'Ошибка получения подписок'}), 500

    @app.route('/api/push/vapid_public_key', methods=['GET'])
    @login_required
    def get_vapid_public_key():
        """Получить публичный VAPID ключ для фронтенда"""
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        load_dotenv(os.path.join(base_dir, 'data', '.env'))

        public_key = os.getenv('VAPID_PUBLIC_KEY')
        if not public_key:
            return jsonify({'error': 'VAPID_PUBLIC_KEY не настроен'}), 500

        return jsonify({'public_key': public_key}), 200