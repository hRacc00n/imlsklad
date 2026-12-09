import { useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Menu, Package, Sun, Moon } from 'lucide-react';
import { getRoleLabel } from '../utils/roleUtils';
import NotificationsBell from './common/NotificationsBell';
import { useAppContext } from '../contexts/AppContext';
import { useAuth } from '../contexts/AuthContext';
import { useTheme } from '../contexts/ThemeContext';
import './Header.css';

const ROUTE_TITLES = [
  { match: (p) => p === '/', title: 'Обзор смены', subtitle: 'Операционная сводка и хабы' },
  { match: (p) => p.startsWith('/hub/arrivals'), title: 'Поступления', subtitle: 'Приёмка и входные поставки' },
  { match: (p) => p.startsWith('/hub/regions'), title: 'Регионы', subtitle: 'Региональные отгрузки' },
  { match: (p) => p.startsWith('/hub/spb'), title: 'СПб', subtitle: 'Доставка по Санкт-Петербургу' },
  { match: (p) => p.startsWith('/hub/invoices'), title: 'Счета', subtitle: 'Сверка и обработка счетов' },
  { match: (p) => p.startsWith('/hub/airtraffic'), title: 'ЭйрТрафик', subtitle: 'Авианакладные и вылеты' },
  { match: (p) => p.startsWith('/hub/tasks'), title: 'Личные задачи', subtitle: 'Контроль поручений и чек-листов' },
  { match: (p) => p.startsWith('/hub/gallery'), title: 'Галерея отгрузок', subtitle: 'Фотоотчёты по городам' },
  { match: (p) => p.startsWith('/news'), title: 'Новости', subtitle: 'Объявления и регламенты' },
  { match: (p) => p.startsWith('/settings'), title: 'Настройки', subtitle: 'Уведомления и профиль' },
  { match: (p) => p.startsWith('/admin'), title: 'Админ-панель', subtitle: 'Управление системой и правами' },
];

function Header({ user, roles = [], onOpenMenu }) {
  const { sse } = useAppContext();
  const { updateUserRole } = useAuth();
  const { resolvedTheme, toggleTheme } = useTheme();
  const location = useLocation();

  useEffect(() => {
    const handleSSEEvent = (event) => {
      const data = event.detail;
      if (data?.type === 'user_role_updated') {
        const { user_name, new_role } = data.data || {};
        if (user?.name === user_name && new_role) {
          updateUserRole(new_role);
          window.dispatchEvent(
            new CustomEvent('user-role-updated', {
              detail: { user_name, new_role },
            })
          );
        }
      }
    };

    window.addEventListener('sse-message', handleSSEEvent);
    return () => window.removeEventListener('sse-message', handleSSEEvent);
  }, [user, updateUserRole]);

  const getStatusInfo = () => {
    switch (sse?.status) {
      case 'connected':
        return { label: 'Онлайн', className: 'sse-online' };
      case 'connecting':
        return { label: 'Подключение', className: 'sse-connecting' };
      case 'error':
        return { label: 'Ошибка связи', className: 'sse-error' };
      default:
        return { label: 'Офлайн', className: 'sse-offline' };
    }
  };

  const statusInfo = getStatusInfo();
  const roleLabel = getRoleLabel(user?.role, roles);
  const currentRoute =
    ROUTE_TITLES.find((r) => r.match(location.pathname)) || ROUTE_TITLES[0];

  return (
    <header className="header">
      <div className="header-container">
        <div className="header-left">
          <Link to="/" className="header-mobile-brand">
            <span className="header-mobile-logo">
              <Package size={17} strokeWidth={2.3} />
            </span>
            <span className="header-mobile-name">IMLSKLAD</span>
          </Link>

          <div className="header-route-meta">
            <h1 className="header-route-title">{currentRoute.title}</h1>
            <span className="header-route-subtitle">{currentRoute.subtitle}</span>
          </div>
        </div>

        <div className="header-right">
          <div className="sse-indicator" title={`Статус канала: ${statusInfo.label}`}>
            <span className={`sse-dot ${statusInfo.className}`} />
            <span className="sse-label">{statusInfo.label}</span>
          </div>

          <button
            type="button"
            className="header-theme-btn"
            onClick={toggleTheme}
            title={resolvedTheme === 'dark' ? 'Включить светлую тему' : 'Включить тёмную тему'}
            aria-label={resolvedTheme === 'dark' ? 'Включить светлую тему' : 'Включить тёмную тему'}
          >
            {resolvedTheme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}
          </button>

          <NotificationsBell userName={user?.name} />

          <Link to="/settings" className="header-user-chip">
            <span className="header-user-name">{user?.name}</span>
            <span className="header-user-role">{roleLabel}</span>
          </Link>

          <button
            type="button"
            className="header-menu-btn"
            onClick={onOpenMenu}
            aria-label="Открыть меню"
          >
            <Menu size={20} />
          </button>
        </div>
      </div>
    </header>
  );
}

export default Header;
