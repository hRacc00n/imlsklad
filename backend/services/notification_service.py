from datetime import datetime
import json
import sys
import traceback

from db.database import get_db
from db.models import Notification
from routes.sse import sse_publisher


HUB_KEY_ALIASES = {
    'arrival': {'arrival', 'arrivals'},
    'arrivals': {'arrival', 'arrivals'},
    'receipt': {'receipt', 'arrival', 'arrivals'},
    'regions': {'regions', 'region'},
    'region': {'regions', 'region'},
    'spb': {'spb'},
    'invoices': {'invoices', 'invoice'},
    'invoice': {'invoices', 'invoice'},
    'air_traffic': {'air_traffic', 'airtraffic'},
    'airtraffic': {'air_traffic', 'airtraffic'},
    'tasks': {'tasks', 'personal_task', 'personal_tasks'},
    'personal_task': {'tasks', 'personal_task', 'personal_tasks'},
    'personal_tasks': {'tasks', 'personal_task', 'personal_tasks'},
    'gallery': {'gallery'},
}

HUB_LINK_MAP = {
    'arrival': '/hub/arrivals',
    'arrivals': '/hub/arrivals',
    'receipt': '/hub/arrivals',
    'regions': '/hub/regions',
    'region': '/hub/regions',
    'spb': '/hub/spb',
    'invoices': '/hub/invoices',
    'invoice': '/hub/invoices',
    'air_traffic': '/hub/airtraffic',
    'airtraffic': '/hub/airtraffic',
    'tasks': '/hub/tasks',
    'personal_task': '/hub/tasks',
    'personal_tasks': '/hub/tasks',
    'gallery': '/hub/gallery',
}


def _safe_log(message):
    """Безопасный вывод логов без падения на кодировке консоли (Windows/Gunicorn)."""
    try:
        print(message)
        if hasattr(sys.stdout, 'flush'):
            sys.stdout.flush()
    except Exception:
        try:
            ascii_msg = str(message).encode('ascii', errors='replace').decode('ascii')
            print(ascii_msg)
        except Exception:
            pass


def _norm(value):
    if value is None:
        return ''
    return str(value).strip()


def _norm_lower(value):
    return _norm(value).lower()


class NotificationService:

    @staticmethod
    def get_hub_link(hub_type):
        key = _norm_lower(hub_type)
        return HUB_LINK_MAP.get(key, f'/hub/{key}' if key else '/')

    @staticmethod
    def get_hub_aliases(hub_type):
        key = _norm_lower(hub_type)
        return HUB_KEY_ALIASES.get(key, {key})

    @staticmethod
    def find_hub_and_roles(hub_type, hubs, roles):
        """
        Находит хаб по ключу (с учётом алиасов receipt -> arrival/arrivals,
        air_traffic <-> airtraffic и т.д.) и все роли, у которых есть доступ к нему.

        Возвращает кортеж (hub, allowed_role_tokens, matched_role_names),
        где allowed_role_tokens содержит нормализованные role_key и name ролей.
        """
        aliases = NotificationService.get_hub_aliases(hub_type)

        hub = None
        for h in hubs or []:
            h_key = _norm_lower(h.get('key'))
            if h_key in aliases:
                hub = h
                break

        hub_id = hub.get('id') if hub else None
        hub_id_str = _norm(hub_id) if hub_id is not None else ''
        hub_key_norm = _norm_lower(hub.get('key')) if hub else ''

        allowed_role_tokens = set()
        matched_role_names = []

        for role in roles or []:
            role_key_norm = _norm_lower(role.get('role_key'))
            role_name_norm = _norm_lower(role.get('name'))

            raw_access = role.get('hub_access')
            has_access = False

            if isinstance(raw_access, list):
                for entry in raw_access:
                    if entry == '*':
                        has_access = True
                        break
                    if hub_id is not None and (entry == hub_id or _norm(entry) == hub_id_str):
                        has_access = True
                        break
                    entry_lower = _norm_lower(entry)
                    if entry_lower and (entry_lower in aliases or (hub_key_norm and entry_lower == hub_key_norm)):
                        has_access = True
                        break
            elif raw_access is None and role_key_norm == 'admin':
                # Если у роли admin вообще не задано поле hub_access, даём доступ
                has_access = True

            if has_access:
                if role_key_norm:
                    allowed_role_tokens.add(role_key_norm)
                if role_name_norm:
                    allowed_role_tokens.add(role_name_norm)
                matched_role_names.append(f"{role.get('name', '?')} ({role.get('role_key', '?')})")

        return hub, allowed_role_tokens, matched_role_names

    @staticmethod
    def user_has_role_access(user, allowed_role_tokens):
        if not user or not allowed_role_tokens:
            return False
        user_role = _norm_lower(user.get('role'))
        return bool(user_role and user_role in allowed_role_tokens)

    @staticmethod
    def send(user_name, notification_type, title, text, link=None, task_id=None):
        """Отправить уведомление конкретному пользователю (БД + SSE + Web Push)."""
        canonical_user = _norm(user_name)
        if not canonical_user:
            return None

        notification_dict = None
        unread_count = 0

        # 1. Сохраняем уведомление и сразу закрываем сессию БД до сетевых вызовов (SSE/Push)
        with get_db() as db:
            notification = Notification(
                user_id=canonical_user,
                type=notification_type,
                title=title,
                text=text,
                link=link,
                task_id=task_id,
                is_read=False,
                created_at=datetime.utcnow()
            )
            db.add(notification)
            db.commit()
            db.refresh(notification)

            notification_dict = notification.to_dict()
            unread_count = db.query(Notification).filter(
                Notification.user_id == canonical_user,
                Notification.is_read == False
            ).count()

        _safe_log(f"[Notification] OK saved for {canonical_user}: {title} (unread={unread_count})")

        # 2. Отправляем SSE события
        try:
            sse_publisher.publish('notification_created', {
                'user_name': canonical_user,
                'notification': notification_dict
            })
            sse_publisher.publish('notification_count_updated', {
                'user_name': canonical_user,
                'count': unread_count
            })
        except Exception as e:
            _safe_log(f"[Notification] SSE publish error for {canonical_user}: {e}")

        # 3. Отправляем Web Push-уведомление
        try:
            from services.push_service import send_push_to_user
            push_task_type = (
                'personal_task'
                if notification_type == 'personal_task'
                else ('news' if notification_type == 'news_created' else 'task')
            )
            send_push_to_user(
                user_name=canonical_user,
                title=title,
                body=text,
                url=link or '/',
                task_id=task_id,
                task_type=push_task_type,
            )
        except Exception as e:
            _safe_log(f"[Notification] Push error for {canonical_user}: {e}")

        return notification_dict

    @staticmethod
    def send_to_hub(hub_type, supplier, task_id, author=None):
        """Отправить уведомления всем пользователям, у чьей роли есть доступ к хабу."""
        from utils.file_loader import load_json

        _safe_log(
            f"[Notification] === START send_to_hub === "
            f"hub_type={hub_type}, supplier={supplier}, task_id={task_id}, author={author}"
        )

        try:
            users = load_json('users.json') or []
            roles = load_json('roles.json') or []
            hubs = load_json('hubs.json') or []

            hub, allowed_role_tokens, matched_role_names = NotificationService.find_hub_and_roles(
                hub_type, hubs, roles
            )

            if not hub and not allowed_role_tokens:
                _safe_log(
                    f"[Notification] Hub '{hub_type}' not found in hubs.json "
                    f"(available keys: {[h.get('key') for h in hubs]})"
                )
                return 0

            if not allowed_role_tokens:
                hub_label = hub.get('name') if hub else hub_type
                _safe_log(f"[Notification] No roles have hub_access to '{hub_label}' (hub_id={hub.get('id') if hub else None})")
                return 0

            hub_name = hub.get('name', hub_type) if hub else hub_type
            _safe_log(f"[Notification] Hub='{hub_name}', roles with access={matched_role_names}")

            hub_type_norm = _norm_lower(hub_type)
            supplier_label = _norm(supplier) or 'Неизвестно'
            if hub_type_norm in ('arrival', 'arrivals'):
                title = 'Новое поступление'
                text = f'Новое поступление от {supplier_label}'
            elif hub_type_norm == 'receipt':
                title = 'Новое оприходование'
                text = f'Новое оприходование от {supplier_label}'
            else:
                title = f'Новая задача в {hub_name}'
                text = f'Новая задача в {hub_name} от {supplier_label}'

            link = NotificationService.get_hub_link(hub_type)
            author_norm = _norm(author)
            sent_count = 0

            for user in users:
                user_name = _norm(user.get('name'))
                if not user_name:
                    continue

                if author_norm and user_name == author_norm:
                    _safe_log(f"[Notification] Skip author: {user_name}")
                    continue

                if not NotificationService.user_has_role_access(user, allowed_role_tokens):
                    continue

                settings = user.get('settings') or {}
                if settings.get('notifications_enabled') is False:
                    _safe_log(f"[Notification] Skip (notifications disabled): {user_name}")
                    continue

                NotificationService.send(
                    user_name=user_name,
                    notification_type='task_created',
                    title=title,
                    text=text,
                    link=link,
                    task_id=task_id
                )
                sent_count += 1

            _safe_log(f"[Notification] === END send_to_hub (sent={sent_count}) ===")
            return sent_count

        except Exception as e:
            _safe_log(f"[Notification] ERROR in send_to_hub: {e}\n{traceback.format_exc()}")
            return 0

    @staticmethod
    def send_comment_notification(task_id, author, task_type, comment_text):
        """Отправить уведомления о новом комментарии к задаче хаба."""
        from utils.file_loader import load_json
        from db.models import Order

        try:
            users = load_json('users.json') or []
            roles = load_json('roles.json') or []
            hubs = load_json('hubs.json') or []

            _, allowed_role_tokens, _ = NotificationService.find_hub_and_roles(
                task_type, hubs, roles
            )

            subscribers = set()
            with get_db() as db:
                task = db.query(Order).filter(Order.id == task_id).first()
                if not task:
                    _safe_log(f"[Notification] Task {task_id} not found for comment notification")
                    return 0
                if task.email_data:
                    try:
                        email_data = json.loads(task.email_data)
                        subscribers = {_norm(s) for s in email_data.get('comment_subscribers', []) if _norm(s)}
                    except Exception:
                        pass

            author_norm = _norm(author)
            link = NotificationService.get_hub_link(task_type)
            preview = f'{comment_text[:100]}{"..." if len(comment_text) > 100 else ""}'
            sent_count = 0

            for user in users:
                user_name = _norm(user.get('name'))
                if not user_name or user_name == author_norm:
                    continue

                has_access = NotificationService.user_has_role_access(user, allowed_role_tokens)
                is_subscriber = user_name in subscribers
                if not has_access and not is_subscriber:
                    continue

                settings = user.get('settings') or {}
                if settings.get('notifications_enabled') is False:
                    continue

                NotificationService.send(
                    user_name=user_name,
                    notification_type='comment_added',
                    title='Новый комментарий',
                    text=f'{author_norm} оставил комментарий: "{preview}"',
                    link=link,
                    task_id=task_id
                )
                sent_count += 1

            _safe_log(f"[Notification] Comment notifications sent: {sent_count}")
            return sent_count
        except Exception as e:
            _safe_log(f"[Notification] ERROR in send_comment_notification: {e}\n{traceback.format_exc()}")
            return 0

    @staticmethod
    def _resolve_user_identifiers(raw_items, users):
        """
        Преобразует список исполнителей (имена, логины, ID или dict с name/id)
        в множество канонических имён пользователей из users.json.
        """
        by_name = {}
        by_name_lower = {}
        by_login = {}
        by_id = {}

        for u in users or []:
            u_name = _norm(u.get('name'))
            if not u_name:
                continue
            by_name[u_name] = u_name
            by_name_lower[u_name.lower()] = u_name
            u_login = _norm_lower(u.get('login'))
            if u_login:
                by_login[u_login] = u_name
            if u.get('id') is not None:
                by_id[str(u.get('id'))] = u_name

        resolved = set()
        if isinstance(raw_items, (str, int, dict)):
            raw_items = [raw_items]

        for item in raw_items or []:
            if isinstance(item, dict):
                candidates = [item.get('name'), item.get('login'), item.get('id')]
            else:
                candidates = [item]

            for cand in candidates:
                if cand is None:
                    continue
                cand_str = _norm(cand)
                if not cand_str:
                    continue
                if cand_str in by_name:
                    resolved.add(by_name[cand_str])
                    break
                if cand_str.lower() in by_name_lower:
                    resolved.add(by_name_lower[cand_str.lower()])
                    break
                if cand_str.lower() in by_login:
                    resolved.add(by_login[cand_str.lower()])
                    break
                if cand_str in by_id:
                    resolved.add(by_id[cand_str])
                    break

        return resolved

    @staticmethod
    def send_personal_task_notification(
        task_id, title, author, assigned_to, action='created', comment_text=None, actor=None
    ):
        """
        Отправить уведомления о личной задаче:
        - created / assigned: уведомляются исполнители (кроме автора/актора)
        - completed / completed_by_items: уведомляется автор, если выполнил не автор
        - comment: уведомляются автор и все исполнители (кроме автора комментария)
        """
        from utils.file_loader import load_json

        _safe_log(
            f"[Notification] === START send_personal_task_notification === "
            f"task_id={task_id}, title={title}, author={author}, assigned_to={assigned_to}, "
            f"action={action}, actor={actor}"
        )

        try:
            users = load_json('users.json') or []
            author_resolved = NotificationService._resolve_user_identifiers([author], users)
            actor_resolved = NotificationService._resolve_user_identifiers([actor], users) if actor else set()
            assigned_resolved = NotificationService._resolve_user_identifiers(assigned_to, users)

            author_label = _norm(author)
            actor_label = _norm(actor) or author_label

            recipients = set()
            link = '/hub/tasks'

            if action in ('created', 'assigned'):
                recipients.update(assigned_resolved)
                exclude = actor_resolved if actor_resolved else author_resolved
                recipients.difference_update(exclude)

                notification_title = '📋 Новая личная задача'
                notification_text = f'{actor_label} назначил(а) задачу: "{title}"'

            elif action == 'completed':
                if author_resolved and author_resolved != actor_resolved:
                    recipients.update(author_resolved)
                notification_title = '✅ Задача выполнена'
                notification_text = f'{actor_label} выполнил(а) задачу: "{title}"'

            elif action == 'completed_by_items':
                if author_resolved and author_resolved != actor_resolved:
                    recipients.update(author_resolved)
                notification_title = '✅ Все подпункты выполнены'
                notification_text = f'{actor_label} выполнил(а) все подпункты в задаче "{title}"'

            elif action == 'comment':
                recipients.update(author_resolved)
                recipients.update(assigned_resolved)
                recipients.difference_update(actor_resolved)

                comment_preview = _norm(comment_text)
                if len(comment_preview) > 80:
                    comment_preview = comment_preview[:80] + '...'
                notification_title = '💬 Новый комментарий'
                notification_text = f'{actor_label} оставил(а) комментарий в задаче "{title}": "{comment_preview}"'
            else:
                notification_title = '📋 Обновление задачи'
                notification_text = f'Обновление в задаче "{title}"'

            if not recipients:
                _safe_log("[Notification] No recipients for personal task notification (task assigned only to self?)")
                return 0

            _safe_log(f"[Notification] Personal task recipients: {sorted(recipients)}")

            sent_count = 0
            for user in users:
                user_name = _norm(user.get('name'))
                if not user_name or user_name not in recipients:
                    continue

                settings = user.get('settings') or {}
                if settings.get('notifications_enabled') is False:
                    _safe_log(f"[Notification] Skip (notifications disabled): {user_name}")
                    continue

                NotificationService.send(
                    user_name=user_name,
                    notification_type='personal_task',
                    title=notification_title,
                    text=notification_text,
                    link=link,
                    task_id=task_id
                )
                sent_count += 1

            _safe_log(f"[Notification] === END send_personal_task_notification (sent={sent_count}) ===")
            return sent_count

        except Exception as e:
            _safe_log(f"[Notification] ERROR in send_personal_task_notification: {e}\n{traceback.format_exc()}")
            return 0

    @staticmethod
    def send_news_notification(news_id, title, content, author, event_date, show_from, show_to):
        """Отправить уведомления о создании новости всем пользователям (кроме автора)."""
        from utils.file_loader import load_json

        _safe_log(f"[Notification] === START send_news_notification === news_id={news_id}, title={title}, author={author}")

        try:
            users = load_json('users.json') or []
            author_norm = _norm(author)

            notification_title = '📰 Новая новость'
            notification_text = f'{author_norm} создал(а) новость: "{title}"'
            link = '/news'

            sent_count = 0
            for user in users:
                user_name = _norm(user.get('name'))
                if not user_name or user_name == author_norm:
                    continue

                settings = user.get('settings') or {}
                if settings.get('notifications_enabled') is False:
                    continue

                NotificationService.send(
                    user_name=user_name,
                    notification_type='news_created',
                    title=notification_title,
                    text=notification_text,
                    link=link,
                    task_id=news_id
                )
                sent_count += 1

            _safe_log(f"[Notification] === END send_news_notification (sent={sent_count}) ===")
            return sent_count

        except Exception as e:
            _safe_log(f"[Notification] ERROR in send_news_notification: {e}\n{traceback.format_exc()}")
            return 0
