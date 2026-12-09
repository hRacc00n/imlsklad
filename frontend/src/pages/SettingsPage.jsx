import { useState, useEffect } from 'react';
import {
  Settings,
  Bell,
  User,
  CalendarClock,
  Palmtree,
  Smartphone,
  Sun,
  Moon,
  Monitor,
  Palette,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { useTheme } from '../contexts/ThemeContext';
import { getRoleLabel } from '../utils/roleUtils';
import PWAInstallButton from '../components/common/PWAInstallButton';
import {
  isPushSupported,
  subscribeToPush,
  unsubscribeFromPush,
  requestNotificationPermission,
} from '../utils/pushNotifications';
import './SettingsPage.css';

function SettingsPage() {
  const { user } = useAuth();
  const { theme, setTheme } = useTheme();
  const [roles, setRoles] = useState([]);
  const [settings, setSettings] = useState({ notifications_enabled: true });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState('notifications');

  const [userDuties, setUserDuties] = useState([]);
  const [userVacations, setUserVacations] = useState([]);
  const [loadingDuties, setLoadingDuties] = useState(false);

  const [pushStatus, setPushStatus] = useState({
    supported: false,
    subscribed: false,
    loading: false,
  });

  useEffect(() => {
    const loadInitial = async () => {
      try {
        const [settingsRes, rolesRes] = await Promise.all([
          fetch(`/api/users/settings?user_name=${encodeURIComponent(user?.name || '')}`, {
            credentials: 'include',
          }),
          fetch('/api/roles', { credentials: 'include' }),
        ]);
        const settingsData = settingsRes.ok ? await settingsRes.json() : null;
        const rolesData = rolesRes.ok ? await rolesRes.json() : [];
        if (settingsData && !settingsData.error) {
          setSettings({ notifications_enabled: true, ...settingsData });
        }
        setRoles(Array.isArray(rolesData) ? rolesData : []);
      } catch (err) {
        console.error('Ошибка загрузки настроек:', err);
      } finally {
        setLoading(false);
      }
    };

    const loadUserDutiesAndVacations = async () => {
      if (!user?.name) return;
      setLoadingDuties(true);
      try {
        const usersResponse = await fetch('/api/users', { credentials: 'include' });
        const users = await usersResponse.json();
        const currentUser = Array.isArray(users) ? users.find((u) => u.name === user.name) : null;
        if (!currentUser) return;

        const userId = currentUser.id;
        const now = new Date();
        const [dutiesRes, vacationsRes] = await Promise.all([
          fetch('/api/calendar/duties/list', { credentials: 'include' }),
          fetch('/api/calendar/vacations/list', { credentials: 'include' }),
        ]);
        const allDuties = await dutiesRes.json();
        const allVacations = await vacationsRes.json();

        setUserDuties(
          (Array.isArray(allDuties) ? allDuties : []).filter(
            (d) => d.user_id === userId && new Date(d.date_end) >= now
          )
        );
        setUserVacations(
          (Array.isArray(allVacations) ? allVacations : []).filter(
            (v) => v.user_id === userId && new Date(v.date_end) >= now
          )
        );
      } catch (err) {
        console.error('Ошибка загрузки дежурств и отпусков:', err);
      } finally {
        setLoadingDuties(false);
      }
    };

    loadInitial();
    loadUserDutiesAndVacations();
  }, [user]);

  useEffect(() => {
    const checkPushStatus = async () => {
      const supported = isPushSupported();
      setPushStatus((prev) => ({ ...prev, supported }));
      if (supported) {
        try {
          const registration = await navigator.serviceWorker.ready;
          const subscription = await registration.pushManager.getSubscription();
          setPushStatus((prev) => ({ ...prev, subscribed: !!subscription }));
        } catch (err) {
          console.error('Ошибка проверки подписки:', err);
        }
      }
    };
    checkPushStatus();
  }, []);

  const saveSettings = async (overrideSettings = null, silent = false) => {
    const payloadSettings = overrideSettings || settings;
    setSaving(true);
    try {
      const res = await fetch('/api/users/settings', {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_name: user?.name, settings: payloadSettings }),
      });
      if (!res.ok) throw new Error('Failed to save settings');
      window.dispatchEvent(
        new CustomEvent('user-settings-updated', { detail: payloadSettings })
      );
      if (!silent) {
        alert('Настройки сохранены');
      }
    } catch {
      if (!silent) {
        alert('Ошибка сохранения настроек');
      }
    } finally {
      setSaving(false);
    }
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    return new Date(dateStr).toLocaleDateString('ru-RU', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const togglePush = async () => {
    if (!pushStatus.supported) {
      alert('Push-уведомления не поддерживаются в вашем браузере');
      return;
    }

    setPushStatus((prev) => ({ ...prev, loading: true }));
    try {
      if (pushStatus.subscribed) {
        const success = await unsubscribeFromPush(user?.name);
        if (success) {
          const nextSettings = { ...settings, push_enabled: false };
          setPushStatus((prev) => ({ ...prev, subscribed: false }));
          setSettings(nextSettings);
          await saveSettings(nextSettings, true);
          alert('Push-уведомления отключены');
        } else {
          alert('Ошибка отключения push-уведомлений');
        }
      } else {
        const permission = await requestNotificationPermission();
        if (permission === 'denied') {
          alert('Разрешение на уведомления отклонено. Включите его в настройках браузера.');
          return;
        }
        const subscription = await subscribeToPush(user?.name);
        if (subscription) {
          const nextSettings = { ...settings, push_enabled: true };
          setPushStatus((prev) => ({ ...prev, subscribed: true }));
          setSettings(nextSettings);
          await saveSettings(nextSettings, true);
          alert('Push-уведомления включены');
        } else {
          alert('Ошибка включения push-уведомлений');
        }
      }
    } catch (err) {
      console.error('Ошибка переключения push:', err);
      alert('Ошибка при переключении push-уведомлений');
    } finally {
      setPushStatus((prev) => ({ ...prev, loading: false }));
    }
  };

  if (loading) {
    return <div className="settings-loading">Загрузка настроек...</div>;
  }

  const roleLabel = getRoleLabel(user?.role, roles);

  return (
    <div className="settings-page">
      <div className="settings-layout">
        <aside className="settings-sidebar">
          <div className="settings-sidebar-header">
            <Settings size={18} />
            <span className="settings-sidebar-title">Настройки</span>
          </div>

          <nav className="settings-sidebar-nav">
            <button
              type="button"
              className={`settings-nav-link ${activeTab === 'notifications' ? 'active' : ''}`}
              onClick={() => setActiveTab('notifications')}
            >
              <Bell size={16} />
              <span>Уведомления</span>
            </button>
            <button
              type="button"
              className={`settings-nav-link ${activeTab === 'appearance' ? 'active' : ''}`}
              onClick={() => setActiveTab('appearance')}
            >
              <Palette size={16} />
              <span>Тема и PWA</span>
            </button>
            <button
              type="button"
              className={`settings-nav-link ${activeTab === 'profile' ? 'active' : ''}`}
              onClick={() => setActiveTab('profile')}
            >
              <User size={16} />
              <span>Профиль</span>
            </button>
          </nav>
        </aside>

        <main className="settings-content">
          {activeTab === 'notifications' && (
            <div className="settings-tab">
              <h2>Уведомления</h2>
              <p className="settings-tab-description">
                Настройте получение уведомлений о новых задачах в доступных хабах
              </p>

              <div className="settings-item">
                <div className="settings-item-info">
                  <span className="settings-item-label">
                    <Bell size={15} /> Уведомления в браузере
                  </span>
                  <span className="settings-item-description">
                    Всплывающие уведомления во время работы в системе
                  </span>
                </div>
                <label className="settings-toggle">
                  <input
                    type="checkbox"
                    checked={settings.notifications_enabled !== false}
                    onChange={(e) =>
                      setSettings({ ...settings, notifications_enabled: e.target.checked })
                    }
                  />
                  <span className="settings-toggle-slider" />
                </label>
              </div>

              <div className="settings-item">
                <div className="settings-item-info">
                  <span className="settings-item-label">
                    <Smartphone size={15} /> Push-уведомления
                  </span>
                  <span className="settings-item-description">
                    {pushStatus.supported
                      ? pushStatus.subscribed
                        ? 'Подписка активна'
                        : 'Получайте уведомления даже при закрытой вкладке'
                      : 'Браузер не поддерживает push-уведомления'}
                  </span>
                </div>
                <label className="settings-toggle">
                  <input
                    type="checkbox"
                    checked={pushStatus.subscribed}
                    onChange={togglePush}
                    disabled={!pushStatus.supported || pushStatus.loading}
                  />
                  <span className="settings-toggle-slider" />
                </label>
              </div>

              <button
                type="button"
                className="settings-save-btn"
                onClick={() => saveSettings()}
                disabled={saving}
              >
                {saving ? 'Сохранение...' : 'Сохранить настройки'}
              </button>
            </div>
          )}

          {activeTab === 'appearance' && (
            <div className="settings-tab">
              <h2>Тема оформления и приложение</h2>
              <p className="settings-tab-description">
                Выберите комфортную тему для дневных и ночных смен и установите IMLSKLAD на телефон
              </p>

              <div className="settings-theme-block">
                <div className="settings-item-label">Цветовая тема интерфейса</div>
                <div className="settings-theme-grid" role="radiogroup" aria-label="Тема интерфейса">
                  <button
                    type="button"
                    className={`settings-theme-option ${theme === 'light' ? 'active' : ''}`}
                    onClick={() => setTheme('light')}
                    aria-pressed={theme === 'light'}
                  >
                    <Sun size={18} />
                    <span className="settings-theme-name">Светлая</span>
                    <span className="settings-theme-hint">Дневной режим</span>
                  </button>
                  <button
                    type="button"
                    className={`settings-theme-option ${theme === 'dark' ? 'active' : ''}`}
                    onClick={() => setTheme('dark')}
                    aria-pressed={theme === 'dark'}
                  >
                    <Moon size={18} />
                    <span className="settings-theme-name">Тёмная</span>
                    <span className="settings-theme-hint">Для ночных смен</span>
                  </button>
                  <button
                    type="button"
                    className={`settings-theme-option ${theme === 'system' ? 'active' : ''}`}
                    onClick={() => setTheme('system')}
                    aria-pressed={theme === 'system'}
                  >
                    <Monitor size={18} />
                    <span className="settings-theme-name">Системная</span>
                    <span className="settings-theme-hint">Как на устройстве</span>
                  </button>
                </div>
              </div>

              <div className="settings-section">
                <h3 className="settings-section-title">
                  <Smartphone size={16} />
                  <span>Установка на телефон и компьютер</span>
                </h3>
                <PWAInstallButton variant="card" />
              </div>
            </div>
          )}

          {activeTab === 'profile' && (
            <div className="settings-tab">
              <h2>Профиль</h2>
              <p className="settings-tab-description">Учётные данные и график дежурств</p>

              <div className="settings-item">
                <div className="settings-item-info">
                  <span className="settings-item-label">Имя сотрудника</span>
                  <span className="settings-item-value">{user?.name}</span>
                </div>
              </div>
              <div className="settings-item">
                <div className="settings-item-info">
                  <span className="settings-item-label">Роль</span>
                  <span className="settings-role-pill">{roleLabel}</span>
                </div>
              </div>

              <div className="settings-section">
                <h3 className="settings-section-title">
                  <CalendarClock size={16} />
                  <span>Мои дежурства</span>
                </h3>
                {loadingDuties ? (
                  <p className="settings-section-loading">Загрузка...</p>
                ) : userDuties.length === 0 ? (
                  <p className="settings-section-empty">Нет запланированных дежурств</p>
                ) : (
                  <div className="settings-section-list">
                    {userDuties.map((duty) => (
                      <div key={duty.id} className="settings-section-item">
                        <span className="settings-section-item-date tabular-nums">
                          {formatDate(duty.date_start)} — {formatDate(duty.date_end)}
                        </span>
                        <span className="settings-section-item-status active-duty">Активно</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="settings-section">
                <h3 className="settings-section-title">
                  <Palmtree size={16} />
                  <span>Мои отпуска</span>
                </h3>
                {loadingDuties ? (
                  <p className="settings-section-loading">Загрузка...</p>
                ) : userVacations.length === 0 ? (
                  <p className="settings-section-empty">Нет запланированных отпусков</p>
                ) : (
                  <div className="settings-section-list">
                    {userVacations.map((vacation) => (
                      <div key={vacation.id} className="settings-section-item">
                        <span className="settings-section-item-date tabular-nums">
                          {formatDate(vacation.date_start)} — {formatDate(vacation.date_end)}
                        </span>
                        <span className="settings-section-item-status active-vacation">Активно</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

export default SettingsPage;
