import { useState, useEffect, useCallback } from 'react';
import { Outlet, NavLink, useLocation, useNavigate } from 'react-router-dom';
import axios from 'axios';
import {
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
  Menu,
} from 'lucide-react';
import Header from './Header';
import BurgerMenu from './BurgerMenu';
import { getRoleLabel } from '../utils/roleUtils';
import './Layout.css';

const SIDEBAR_HUBS = [
  { key: 'arrivals', label: 'Поступления', route: '/hub/arrivals', icon: Package, tone: 'emerald', statsUrl: '/api/tasks/arrivals/stats' },
  { key: 'regions', label: 'Регионы', route: '/hub/regions', icon: Globe, tone: 'blue', statsUrl: '/api/tasks/regions/stats' },
  { key: 'spb', label: 'СПб', route: '/hub/spb', icon: Building2, tone: 'indigo', statsUrl: '/api/tasks/spb/stats' },
  { key: 'invoices', label: 'Счета', route: '/hub/invoices', icon: Receipt, tone: 'amber', statsUrl: '/api/tasks/invoices/stats' },
  { key: 'air_traffic', label: 'ЭйрТрафик', route: '/hub/airtraffic', icon: Plane, tone: 'sky', statsUrl: '/api/tasks/air_traffic/stats' },
  { key: 'tasks', label: 'Задачи', route: '/hub/tasks', icon: CheckSquare, tone: 'slate', statsUrl: '/api/personal-tasks/stats' },
];

function Layout({ user, onLogout }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [roles, setRoles] = useState([]);
  const [hubCounts, setHubCounts] = useState({});
  const location = useLocation();
  const navigate = useNavigate();

  const loadRoles = useCallback(async () => {
    try {
      const response = await axios.get('/api/roles');
      setRoles(Array.isArray(response.data) ? response.data : []);
    } catch (err) {
      console.error('Ошибка загрузки ролей:', err);
    }
  }, []);

  const loadHubCounts = useCallback(async () => {
    if (!user?.name) return;
    const ts = Date.now();
    try {
      const results = await Promise.all(
        SIDEBAR_HUBS.map(async (hub) => {
          const url =
            hub.key === 'tasks'
              ? `${hub.statsUrl}?user_name=${encodeURIComponent(user.name)}&_=${ts}`
              : `${hub.statsUrl}?_=${ts}`;
          try {
            const res = await fetch(url, { cache: 'no-store' });
            const data = await res.json();
            return [hub.key, data.active_count || 0];
          } catch {
            return [hub.key, 0];
          }
        })
      );
      setHubCounts(Object.fromEntries(results));
    } catch (err) {
      console.error('Ошибка загрузки счётчиков хабов:', err);
    }
  }, [user?.name]);

  useEffect(() => {
    loadRoles();
  }, [loadRoles]);

  useEffect(() => {
    loadHubCounts();
  }, [loadHubCounts, location.pathname]);

  useEffect(() => {
    const handleSSE = (event) => {
      const data = event.detail;
      if (!data) return;
      if (
        data.type === 'hub_stats_updated' ||
        data.type === 'task_created' ||
        data.type === 'task_updated' ||
        data.type === 'task_deleted' ||
        data.type === 'personal_task_created' ||
        data.type === 'personal_task_updated' ||
        data.type === 'personal_task_deleted' ||
        data.type === 'user_role_updated'
      ) {
        loadHubCounts();
      }
      if (data.type === 'user_role_updated') {
        loadRoles();
      }
    };

    window.addEventListener('sse-message', handleSSE);
    window.addEventListener('user-role-updated', loadHubCounts);
    return () => {
      window.removeEventListener('sse-message', handleSSE);
      window.removeEventListener('user-role-updated', loadHubCounts);
    };
  }, [loadHubCounts, loadRoles]);

  const roleLabel = getRoleLabel(user?.role, roles);
  const initials = (user?.name || 'IM')
    .split(' ')
    .map((p) => p[0])
    .filter(Boolean)
    .slice(0, 2)
    .join('')
    .toUpperCase();

  return (
    <div className="app-shell">
      {/* Persistent Desktop Sidebar */}
      <aside className="app-sidebar" aria-label="Основная навигация">
        <div className="sidebar-brand" onClick={() => navigate('/')}>
          <div className="sidebar-brand-mark">
            <Package size={20} strokeWidth={2.2} />
          </div>
          <div className="sidebar-brand-copy">
            <span className="sidebar-brand-title">IMLSKLAD</span>
            <span className="sidebar-brand-sub">Логистический центр</span>
          </div>
        </div>

        <div className="sidebar-scroll">
          <div className="sidebar-group">
            <div className="sidebar-group-label">Навигация</div>
            <nav className="sidebar-nav">
              <NavLink
                to="/"
                end
                className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
              >
                <LayoutDashboard size={18} />
                <span>Главная</span>
              </NavLink>
              <NavLink
                to="/news"
                className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
              >
                <Newspaper size={18} />
                <span>Новости</span>
              </NavLink>
              <NavLink
                to="/hub/gallery"
                className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
              >
                <Images size={18} />
                <span>Галерея</span>
              </NavLink>
              <NavLink
                to="/settings"
                className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
              >
                <Settings size={18} />
                <span>Настройки</span>
              </NavLink>
              {user?.role === 'admin' && (
                <NavLink
                  to="/admin"
                  className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
                >
                  <ShieldCheck size={18} />
                  <span>Админ-панель</span>
                </NavLink>
              )}
            </nav>
          </div>

          <div className="sidebar-group">
            <div className="sidebar-group-label">Операционные хабы</div>
            <nav className="sidebar-nav">
              {SIDEBAR_HUBS.map((hub) => {
                const Icon = hub.icon;
                const count = hubCounts[hub.key] ?? 0;
                return (
                  <NavLink
                    key={hub.key}
                    to={hub.route}
                    className={({ isActive }) => `sidebar-link sidebar-hub-link ${isActive ? 'active' : ''}`}
                  >
                    <span className={`sidebar-hub-dot tone-${hub.tone}`}>
                      <Icon size={15} />
                    </span>
                    <span className="sidebar-link-text">{hub.label}</span>
                    <span className={`sidebar-count tabular-nums ${count > 0 ? 'has-items' : ''}`}>
                      {count}
                    </span>
                  </NavLink>
                );
              })}
            </nav>
          </div>
        </div>

        <div className="sidebar-footer">
          <div className="sidebar-user" onClick={() => navigate('/settings')}>
            <div className="sidebar-user-avatar">{initials}</div>
            <div className="sidebar-user-meta">
              <div className="sidebar-user-name">{user?.name}</div>
              <div className="sidebar-user-role">{roleLabel}</div>
            </div>
          </div>
          <button
            type="button"
            className="sidebar-logout-btn"
            onClick={onLogout}
            title="Выйти из системы"
            aria-label="Выйти из системы"
          >
            <LogOut size={17} />
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="app-main-column">
        <Header
          user={user}
          onLogout={onLogout}
          roles={roles}
          onOpenMenu={() => setMenuOpen(true)}
        />
        <main className="layout-content">
          <Outlet />
        </main>
      </div>

      {/* Mobile Bottom Tab Bar */}
      <nav className="mobile-bottom-nav" aria-label="Мобильная навигация">
        <NavLink
          to="/"
          end
          className={({ isActive }) => `mobile-tab ${isActive ? 'active' : ''}`}
        >
          <LayoutDashboard size={20} />
          <span>Главная</span>
        </NavLink>
        <NavLink
          to="/hub/arrivals"
          className={({ isActive }) => `mobile-tab ${isActive ? 'active' : ''}`}
        >
          <Package size={20} />
          <span>Поступления</span>
          {(hubCounts.arrivals || 0) > 0 && (
            <span className="mobile-tab-badge tabular-nums">{hubCounts.arrivals}</span>
          )}
        </NavLink>
        <NavLink
          to="/hub/tasks"
          className={({ isActive }) => `mobile-tab ${isActive ? 'active' : ''}`}
        >
          <CheckSquare size={20} />
          <span>Задачи</span>
          {(hubCounts.tasks || 0) > 0 && (
            <span className="mobile-tab-badge tabular-nums">{hubCounts.tasks}</span>
          )}
        </NavLink>
        <NavLink
          to="/news"
          className={({ isActive }) => `mobile-tab ${isActive ? 'active' : ''}`}
        >
          <Newspaper size={20} />
          <span>Новости</span>
        </NavLink>
        <button
          type="button"
          className={`mobile-tab ${menuOpen ? 'active' : ''}`}
          onClick={() => setMenuOpen(true)}
        >
          <Menu size={20} />
          <span>Меню</span>
        </button>
      </nav>

      {/* Mobile Slide-Over Drawer (outside header so backdrop-filter never clips it) */}
      <BurgerMenu
        user={user}
        onLogout={onLogout}
        isOpen={menuOpen}
        onClose={() => setMenuOpen(false)}
        roles={roles}
        hubCounts={hubCounts}
      />
    </div>
  );
}

export default Layout;
