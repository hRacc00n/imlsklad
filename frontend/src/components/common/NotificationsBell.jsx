import { useState, useEffect, useRef, useCallback } from 'react';
import { Bell, Check } from 'lucide-react';
import { useModal } from '../../contexts/ModalContext';
import './NotificationsBell.css';

function NotificationsBell({ userName }) {
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifications, setNotifications] = useState([]);
  const [isOpen, setIsOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [settings, setSettings] = useState({ notifications_enabled: true });
  const settingsRef = useRef({ notifications_enabled: true });
  const isOpenRef = useRef(false);
  const dropdownRef = useRef(null);

  useEffect(() => {
    settingsRef.current = settings;
  }, [settings]);

  useEffect(() => {
    isOpenRef.current = isOpen;
  }, [isOpen]);

  const { openModal } = useModal();

  // Загрузка настроек пользователя + подписка на локальное обновление из SettingsPage
  useEffect(() => {
    const loadSettings = async () => {
      if (!userName) return;
      try {
        const response = await fetch(`/api/users/settings?user_name=${encodeURIComponent(userName)}`, {
          credentials: 'include',
        });
        if (!response.ok) return;
        const data = await response.json();
        if (data && typeof data === 'object' && !data.error) {
          setSettings(data);
        }
      } catch (err) {
        console.error('Ошибка загрузки настроек:', err);
      }
    };
    loadSettings();

    const handleSettingsUpdated = (event) => {
      if (event.detail && typeof event.detail === 'object') {
        setSettings((prev) => ({ ...prev, ...event.detail }));
      }
    };
    window.addEventListener('user-settings-updated', handleSettingsUpdated);
    return () => window.removeEventListener('user-settings-updated', handleSettingsUpdated);
  }, [userName]);

  const loadUnreadCount = useCallback(async () => {
    if (!userName) return;
    try {
      const response = await fetch(
        `/api/notifications/unread_count?user_name=${encodeURIComponent(userName)}`,
        { credentials: 'include', cache: 'no-store' }
      );
      if (!response.ok) return;
      const data = await response.json();
      setUnreadCount(data.count || 0);
    } catch (err) {
      console.error('Ошибка загрузки счётчика уведомлений:', err);
    }
  }, [userName]);

  const loadNotifications = useCallback(async () => {
    if (!userName) return;
    setLoading(true);
    try {
      const response = await fetch(
        `/api/notifications?user_name=${encodeURIComponent(userName)}&only_unread=true`,
        { credentials: 'include', cache: 'no-store' }
      );
      if (!response.ok) return;
      const data = await response.json();
      setNotifications(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Ошибка загрузки уведомлений:', err);
    } finally {
      setLoading(false);
    }
  }, [userName]);

  const markAsRead = async (notificationId) => {
    try {
      await fetch(`/api/notifications/${notificationId}/read`, {
        method: 'PUT',
        credentials: 'include',
      });
      setNotifications((prev) => prev.filter((n) => n.id !== notificationId));
      setUnreadCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      console.error('Ошибка отметки уведомления:', err);
    }
  };

  const markAllRead = async () => {
    try {
      await fetch(`/api/notifications/mark_all_read?user_name=${encodeURIComponent(userName)}`, {
        method: 'PUT',
        credentials: 'include',
      });
      setNotifications([]);
      setUnreadCount(0);
    } catch (err) {
      console.error('Ошибка отметки всех уведомлений:', err);
    }
  };

  const handleNotificationClick = (notification) => {
    if (!notification.is_read) {
      markAsRead(notification.id);
    }

    if (notification.task_id) {
      if (notification.type === 'personal_task') {
        fetch(`/api/personal-tasks/${notification.task_id}`, { credentials: 'include' })
          .then((r) => r.json())
          .then((task) => openModal(task, 'personal_task'))
          .catch((err) => console.error('Ошибка загрузки личной задачи:', err));
      } else if (notification.type === 'news_created') {
        fetch(`/api/calendar/news/${notification.task_id}`, { credentials: 'include' })
          .then((r) => r.json())
          .then((news) => openModal(news, 'news'))
          .catch((err) => console.error('Ошибка загрузки новости:', err));
      } else {
        fetch(`/api/tasks/${notification.task_id}`, { credentials: 'include' })
          .then((r) => r.json())
          .then((task) => openModal(task, task.type || 'arrival'))
          .catch((err) => console.error('Ошибка загрузки задачи:', err));
      }
    } else if (typeof notification.link === 'string' && notification.link.startsWith('/')) {
      window.location.href = notification.link;
    }

    setIsOpen(false);
  };

  const showToast = (notification) => {
    if (settingsRef.current?.notifications_enabled === false) return;

    const toast = document.createElement('div');
    toast.className = 'toast-notification';

    const content = document.createElement('div');
    content.className = 'toast-content';

    const titleEl = document.createElement('div');
    titleEl.className = 'toast-title';
    titleEl.textContent = notification.title || 'Уведомление';

    const textEl = document.createElement('div');
    textEl.className = 'toast-text';
    textEl.textContent = notification.text || '';

    const closeBtn = document.createElement('button');
    closeBtn.className = 'toast-close';
    closeBtn.type = 'button';
    closeBtn.textContent = '×';
    closeBtn.addEventListener('click', () => toast.remove());

    content.appendChild(titleEl);
    content.appendChild(textEl);
    toast.appendChild(content);
    toast.appendChild(closeBtn);
    document.body.appendChild(toast);

    setTimeout(() => {
      toast.classList.add('toast-hide');
      setTimeout(() => toast.remove(), 300);
    }, 5000);
  };

  useEffect(() => {
    const normalizedMe = (userName || '').trim();
    const isTargetUser = (targetName) => {
      if (!normalizedMe || !targetName) return false;
      return String(targetName).trim() === normalizedMe;
    };

    const handleSSEEvent = (event) => {
      const data = event.detail;
      if (!data) return;

      if (data.type === 'connected') {
        loadUnreadCount();
        if (isOpenRef.current) {
          loadNotifications();
        }
        return;
      }

      if (data.type === 'notification_count_updated' && isTargetUser(data.data?.user_name)) {
        setUnreadCount(data.data.count || 0);
        if (isOpenRef.current) {
          loadNotifications();
        }
      }

      if (data.type === 'notification_created' && isTargetUser(data.data?.user_name)) {
        const notif = data.data.notification;
        if (notif) {
          setNotifications((prev) => {
            if (prev.some((item) => item.id === notif.id)) return prev;
            return [notif, ...prev];
          });
          setUnreadCount((prev) => prev + 1);
          showToast(notif);
        }
      }
    };

    window.addEventListener('sse-message', handleSSEEvent);
    return () => window.removeEventListener('sse-message', handleSSEEvent);
  }, [userName, loadNotifications, loadUnreadCount]);

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    if (isOpen) {
      loadNotifications();
    }
  }, [isOpen, loadNotifications]);

  useEffect(() => {
    loadUnreadCount();
  }, [loadUnreadCount]);

  return (
    <div className="notifications-bell" ref={dropdownRef}>
      <button
        type="button"
        className={`bell-btn ${unreadCount > 0 ? 'has-unread' : ''}`}
        onClick={() => setIsOpen(!isOpen)}
        title="Уведомления"
        aria-label="Уведомления"
      >
        <Bell size={19} />
        {unreadCount > 0 && (
          <span className="bell-badge tabular-nums">{unreadCount > 99 ? '99+' : unreadCount}</span>
        )}
      </button>

      {isOpen && (
        <div className="notifications-dropdown">
          <div className="notifications-header">
            <span className="notifications-title">Уведомления</span>
            {unreadCount > 0 && (
              <button type="button" className="notifications-mark-all" onClick={markAllRead}>
                Прочитать все
              </button>
            )}
          </div>

          <div className="notifications-list">
            {loading ? (
              <div className="notifications-loading">Загрузка...</div>
            ) : notifications.length === 0 ? (
              <div className="notifications-empty">Нет непрочитанных уведомлений</div>
            ) : (
              notifications.map((notification) => (
                <div key={notification.id} className="notification-item unread">
                  <div
                    className="notification-content"
                    onClick={() => handleNotificationClick(notification)}
                  >
                    <div className="notification-title">{notification.title}</div>
                    <div className="notification-text">{notification.text}</div>
                    <div className="notification-time">{notification.time_ago}</div>
                  </div>
                  <div className="notification-actions">
                    <button
                      type="button"
                      className="notification-hide-btn"
                      onClick={(e) => {
                        e.stopPropagation();
                        markAsRead(notification.id);
                      }}
                      title="Отметить прочитанным"
                    >
                      <Check size={14} />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default NotificationsBell;
