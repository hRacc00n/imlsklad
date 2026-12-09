import json
import os
import traceback

from dotenv import load_dotenv
from pywebpush import WebPushException, webpush

from services.notification_service import NotificationService, _norm, _safe_log

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, 'data', '.env')
load_dotenv(ENV_PATH)


def _get_vapid_config():
    private_key = os.getenv('VAPID_PRIVATE_KEY')
    public_key = os.getenv('VAPID_PUBLIC_KEY')
    claim_email = os.getenv('VAPID_CLAIM_EMAIL') or 'admin@imlsklad.ru'
    if not private_key or not public_key:
        load_dotenv(ENV_PATH)
        private_key = os.getenv('VAPID_PRIVATE_KEY')
        public_key = os.getenv('VAPID_PUBLIC_KEY')
        claim_email = os.getenv('VAPID_CLAIM_EMAIL') or 'admin@imlsklad.ru'
    return private_key, public_key, claim_email


def send_push_notification(subscription_info, title, body, url='/', task_id=None, task_type='task'):
    """Отправить push-уведомление одному получателю."""
    try:
        vapid_private_key, vapid_public_key, vapid_claim_email = _get_vapid_config()
        if not vapid_private_key or not vapid_public_key:
            _safe_log("[Push] VAPID keys are not configured")
            return False

        data = {
            'title': title,
            'body': body,
            'url': url,
            'task_id': task_id,
            'task_type': task_type,
            'icon': '/favicon.svg',
            'badge': '/favicon.svg',
        }

        webpush(
            subscription_info=subscription_info,
            data=json.dumps(data, ensure_ascii=False),
            vapid_private_key=vapid_private_key,
            vapid_claims={
                'sub': f'mailto:{vapid_claim_email}',
            },
            content_encoding='aesgcm',
            ttl=86400,
        )

        _safe_log(f"[Push] Sent notification: {title}")
        return True

    except WebPushException as e:
        _safe_log(f"[Push] WebPushException: {e}")
        if e.response and e.response.status_code in (404, 410):
            _safe_log(f"[Push] Subscription expired (status={e.response.status_code})")
            return 'expired'
        return False
    except Exception as e:
        _safe_log(f"[Push] Error: {e}\n{traceback.format_exc()}")
        return False


def send_push_to_user(user_name, title, body, url='/', task_id=None, task_type='task'):
    """Отправить push-уведомление пользователю с учётом его настроек."""
    from utils.file_loader import load_json, save_json

    try:
        target_norm = _norm(user_name)
        if not target_norm:
            return False

        # Проверяем настройки пользователя (push_enabled / notifications_enabled)
        users = load_json('users.json') or []
        for u in users:
            if _norm(u.get('name')) == target_norm:
                settings = u.get('settings') or {}
                if settings.get('notifications_enabled') is False or settings.get('push_enabled') is False:
                    _safe_log(f"[Push] Skip (disabled in settings) for {target_norm}")
                    return False
                break

        subscriptions = load_json('push_subscriptions.json')
        if not isinstance(subscriptions, dict) or not subscriptions:
            _safe_log(f"[Push] No subscriptions stored (target={target_norm})")
            return False

        sub_key = None
        if target_norm in subscriptions:
            sub_key = target_norm
        else:
            for k in subscriptions.keys():
                if _norm(k) == target_norm:
                    sub_key = k
                    break

        if not sub_key:
            _safe_log(f"[Push] No push subscription for {target_norm}")
            return False

        subscription_info = subscriptions[sub_key]
        if not isinstance(subscription_info, dict) or not subscription_info.get('endpoint'):
            _safe_log(f"[Push] Missing endpoint for {target_norm}")
            return False

        keys = subscription_info.get('keys') or {}
        if not keys.get('p256dh') or not keys.get('auth'):
            _safe_log(f"[Push] Missing push keys for {target_norm}")
            return False

        subscription = {
            'endpoint': subscription_info['endpoint'],
            'keys': {
                'p256dh': keys['p256dh'],
                'auth': keys['auth'],
            }
        }

        result = send_push_notification(
            subscription, title, body, url=url, task_id=task_id, task_type=task_type
        )

        if result == 'expired':
            subscriptions.pop(sub_key, None)
            save_json('push_subscriptions.json', subscriptions)
            _safe_log(f"[Push] Removed expired subscription for {target_norm}")
            return False

        return result

    except Exception as e:
        _safe_log(f"[Push] Error sending to {user_name}: {e}\n{traceback.format_exc()}")
        return False


def send_push_to_hub(hub_type, supplier, task_id, title, text, author=None):
    """Отправить push-уведомления всем пользователям с доступом к хабу."""
    from utils.file_loader import load_json

    try:
        users = load_json('users.json') or []
        roles = load_json('roles.json') or []
        hubs = load_json('hubs.json') or []

        _, allowed_role_tokens, _ = NotificationService.find_hub_and_roles(
            hub_type, hubs, roles
        )
        if not allowed_role_tokens:
            _safe_log(f"[Push] No roles have access to hub '{hub_type}'")
            return 0

        url = NotificationService.get_hub_link(hub_type)
        author_norm = _norm(author)
        sent_count = 0

        for user in users:
            user_name = _norm(user.get('name'))
            if not user_name or (author_norm and user_name == author_norm):
                continue

            if not NotificationService.user_has_role_access(user, allowed_role_tokens):
                continue

            settings = user.get('settings') or {}
            if settings.get('notifications_enabled') is False or settings.get('push_enabled') is False:
                continue

            if send_push_to_user(user_name, title, text, url=url, task_id=task_id, task_type='task'):
                sent_count += 1

        _safe_log(f"[Push] Hub push sent count: {sent_count}")
        return sent_count

    except Exception as e:
        _safe_log(f"[Push] Error in send_push_to_hub: {e}\n{traceback.format_exc()}")
        return 0
