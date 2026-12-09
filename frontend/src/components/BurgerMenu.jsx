import { useEffect } from 'react';
import { NavLink } from 'react-router-dom';
import {
  X,
  LayoutDashboard,
  Newspaper,
  Images,
  Settings,
  ShieldCheck,
  Package,
  Globe,
  Building2,
  Receipt,
  Plane,
  CheckSquare,
  LogOut,
} from 'lucide-react';
import { getRoleLabel } from '../utils/roleUtils';
import './BurgerMenu.css';

const DRAWER_HUBS = [
  { key: 'arrivals', label: 'Поступления', route: '/hub/arrivals', icon: Package, tone: 'emerald' },
  { key: 'regions', label: 'Регионы', route: '/hub/regions', icon: Globe, tone: 'blue' },
  { key: 'spb', label: 'СПб', route: '/hub/spb', icon: Building2, tone: 'indigo' },
  { key: 'invoices', label: 'Счета', route: '/hub/invoices', icon: Receipt, tone: 'amber' },
  { key: 'air_traffic', label: 'ЭйрТрафик', route: '/hub/airtraffic', icon: Plane, tone: 'sky' },
  { key: 'tasks', label: 'Задачи', route: '/hub/tasks', icon: CheckSquare, tone: 'slate' },
];

function BurgerMenu({ user, onLogout, isOpen, onClose, roles = [], hubCounts = {} }) {
  useEffect(() => {
    if (!isOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const roleLabel = getRoleLabel(user?.role, roles);
  const initials = (user?.name || 'IM')
    .split(' ')
    .map((p) => p[0])
    .filter(Boolean)
    .slice(0, 2)
    .join('')
    .toUpperCase();

  return (
    <div className="burger-overlay" onClick={onClose} role="dialog" aria-modal="true" aria-label="Меню навигации">
      <div className="burger-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="burger-drawer-header">
          <div className="burger-user-block">
            <div className="burger-avatar">{initials}</div>
            <div className="burger-user-meta">
              <span className="burger-user-name">{user?.name}</span>
              <span className="burger-role-badge">{roleLabel}</span>
            </div>
          </div>
          <button type="button" className="burger-close-btn" onClick={onClose} aria-label="Закрыть меню">
            <X size={20} />
          </button>
        </div>

        <div className="burger-scroll">
          <div className="burger-section-label">Разделы</div>
          <nav className="burger-nav">
            <NavLink to="/" end className={({ isActive }) => `burger-link ${isActive ? 'active' : ''}`} onClick={onClose}>
              <LayoutDashboard size={18} />
              <span>Главная</span>
            </NavLink>
            <NavLink to="/news" className={({ isActive }) => `burger-link ${isActive ? 'active' : ''}`} onClick={onClose}>
              <Newspaper size={18} />
              <span>Новости</span>
            </NavLink>
            <NavLink to="/hub/gallery" className={({ isActive }) => `burger-link ${isActive ? 'active' : ''}`} onClick={onClose}>
              <Images size={18} />
              <span>Галерея отгрузок</span>
            </NavLink>
            <NavLink to="/settings" className={({ isActive }) => `burger-link ${isActive ? 'active' : ''}`} onClick={onClose}>
              <Settings size={18} />
              <span>Настройки</span>
            </NavLink>
            {user?.role === 'admin' && (
              <NavLink to="/admin" className={({ isActive }) => `burger-link ${isActive ? 'active' : ''}`} onClick={onClose}>
                <ShieldCheck size={18} />
                <span>Админ-панель</span>
              </NavLink>
            )}
          </nav>

          <div className="burger-section-label">Операционные хабы</div>
          <nav className="burger-nav">
            {DRAWER_HUBS.map((hub) => {
              const Icon = hub.icon;
              const count = hubCounts[hub.key] ?? 0;
              return (
                <NavLink
                  key={hub.key}
                  to={hub.route}
                  className={({ isActive }) => `burger-link ${isActive ? 'active' : ''}`}
                  onClick={onClose}
                >
                  <span className={`sidebar-hub-dot tone-${hub.tone}`}>
                    <Icon size={15} />
                  </span>
                  <span className="burger-link-text">{hub.label}</span>
                  <span className={`sidebar-count tabular-nums ${count > 0 ? 'has-items' : ''}`}>
                    {count}
                  </span>
                </NavLink>
              );
            })}
          </nav>
        </div>

        <div className="burger-footer">
          <button
            type="button"
            className="burger-logout-btn"
            onClick={() => {
              onClose();
              onLogout();
            }}
          >
            <LogOut size={17} />
            <span>Выйти из аккаунта</span>
          </button>
        </div>
      </div>
    </div>
  );
}

export default BurgerMenu;
