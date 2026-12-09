"""
Сервис контроля SLA и ежедневного напоминания (1 раз в день)
о незакрытых задачах, оставшихся с прошлых дней.
"""
import json
import os
from datetime import datetime, timedelta

from db.database import get_db
from db.models import Order
from services.notification_service import NotificationService, _safe_log
from utils.file_loader import load_json

MSK_OFFSET = timedelta(hours=3)
STATE_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'data',
    'sla_reminder_state.json',
)

HUB_TITLES = {
    'arrival': 'Поступления',
    'receipt': 'Поступления',
    'regions': 'Регионы',
    'spb': 'СПб',
    'invoices': 'Счета',
    'air_traffic': 'ЭйрТрафик',
}


def get_msk_now(now_utc=None):
    return (now_utc or datetime.utcnow()) + MSK_OFFSET


def get_overdue_days(created_at_utc, now_utc=None):
    """
    Возвращает количество календарных дней (по МСК), прошедших с даты создания задачи.
    0 — создана сегодня, 1 — вчера, 2+ — более 1 дня назад.
    """
    if not created_at_utc:
        return 0
    now_msk = get_msk_now(now_utc)
    created_msk = created_at_utc + MSK_OFFSET
    diff_days = (now_msk.date() - created_msk.date()).days
    return max(0, diff_days)


def is_order_from_previous_days(order, now_utc=None):
    if not order or order.status in ('completed', 'Завершена'):
        return False
    return get_overdue_days(order.created_at, now_utc=now_utc) >= 1


def _load_state():
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(state):
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as e:
        _safe_log(f"[SLA] Failed to save reminder state: {e}")


def _get_allowed_order_types_for_user(user_data, roles, hubs):
    """
    Возвращает множество допустимых Order.type для роли пользователя
    (или None, если ограничений по hub_access нет — доступны все хабы).
    Логика полностью соответствует /api/tasks/active.
    """
    role_key = str(user_data.get('role') or '').strip().lower()
    user_role_obj = None
    for r in roles or []:
        if (
            str(r.get('role_key') or '').strip().lower() == role_key
            or str(r.get('name') or '').strip().lower() == role_key
        ):
            user_role_obj = r
            break

    hub_ids = []
    if user_role_obj and isinstance(user_role_obj.get('hub_access'), list):
        hub_ids = user_role_obj['hub_access']

    if not hub_ids:
        return None

    hub_id_strs = {str(x).strip().lower() for x in hub_ids}
    if '*' in hub_id_strs:
        return None

    allowed_types = set()
    for hub in hubs or []:
        h_id_str = str(hub.get('id', '')).strip().lower()
        h_key = str(hub.get('key', '')).strip().lower()
        if h_id_str in hub_id_strs or h_key in hub_id_strs:
            if h_key in ('arrival', 'arrivals'):
                allowed_types.update(['arrival', 'receipt'])
            elif h_key in ('air_traffic', 'airtraffic'):
                allowed_types.add('air_traffic')
            elif h_key:
                allowed_types.add(h_key)

    return allowed_types if allowed_types else None


def run_daily_overdue_reminder(force=False):
    """
    Отправляет ОДНО ежедневное напоминание (в 09:00 МСК или позже при первом запуске дня)
    каждому пользователю, у которого в «Актуальных задачах» остались незакрытые задачи с прошлых дней.
    """
    now_utc = datetime.utcnow()
    now_msk = get_msk_now(now_utc)
    today_str = now_msk.strftime('%Y-%m-%d')

    reminder_hour = int(os.getenv('SLA_REMINDER_HOUR', '9'))

    if not force:
        if now_msk.hour < reminder_hour:
            return 0
        state = _load_state()
        if state.get('last_sent_date') == today_str:
            return 0

    _safe_log(f"[SLA] Running daily overdue reminder check for {today_str} ({now_msk.strftime('%H:%M')} MSK)")

    try:
        users = load_json('users.json') or []
        roles = load_json('roles.json') or []
        hubs = load_json('hubs.json') or []

        with get_db() as db:
            open_orders = db.query(Order).filter(
                Order.status != 'completed',
                Order.status != 'Завершена',
            ).all()

            overdue_orders = [
                o for o in open_orders
                if is_order_from_previous_days(o, now_utc=now_utc)
            ]

        if not overdue_orders:
            _save_state({
                'last_sent_date': today_str,
                'sent_at': now_msk.strftime('%Y-%m-%d %H:%M:%S'),
                'notified_users': 0,
                'overdue_orders': 0,
            })
            _safe_log("[SLA] No overdue orders from previous days found")
            return 0

        sent_count = 0
        for user_data in users:
            user_name = str(user_data.get('name') or '').strip()
            if not user_name:
                continue

            settings = user_data.get('settings') or {}
            if settings.get('notifications_enabled') is False:
                continue

            allowed_types = _get_allowed_order_types_for_user(user_data, roles, hubs)
            user_overdue = [
                o for o in overdue_orders
                if (
                    allowed_types is None
                    or o.type in allowed_types
                    or str(o.assigned_to or '').strip() == user_name
                )
            ]

            if not user_overdue:
                continue

            hub_counts = {}
            for o in user_overdue:
                label = HUB_TITLES.get(o.type, o.type or 'Задачи')
                hub_counts[label] = hub_counts.get(label, 0) + 1

            breakdown = ', '.join(f"{name}: {cnt}" for name, cnt in hub_counts.items())
            total_overdue = len(user_overdue)

            NotificationService.send(
                user_name=user_name,
                notification_type='sla_overdue',
                title=f'⏰ Задачи с прошлых дней ({total_overdue})',
                text=f'Остались незакрытыми: {breakdown}. Откройте «Актуальные задачи» на главной.',
                link='/',
                task_id=None,
            )
            sent_count += 1

        _save_state({
            'last_sent_date': today_str,
            'sent_at': now_msk.strftime('%Y-%m-%d %H:%M:%S'),
            'notified_users': sent_count,
            'overdue_orders': len(overdue_orders),
        })
        _safe_log(f"[SLA] Daily overdue reminder sent to {sent_count} user(s) ({len(overdue_orders)} overdue orders)")
        return sent_count

    except Exception as e:
        _safe_log(f"[SLA] Error running daily overdue reminder: {e}")
        return 0
