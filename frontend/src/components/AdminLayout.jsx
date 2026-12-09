import { Outlet, NavLink } from 'react-router-dom';
import {
  ShieldCheck,
  Users,
  KeyRound,
  CalendarClock,
  Palmtree,
  AlertTriangle,
  FolderKanban,
  MessageSquareWarning,
  BarChart3,
  Building2,
  Server,
  Settings,
} from 'lucide-react';
import './AdminLayout.css';

const ADMIN_LINKS = [
  { to: '/admin/users', label: 'Пользователи', icon: Users },
  { to: '/admin/roles', label: 'Роли', icon: KeyRound },
  { to: '/admin/duties', label: 'Дежурства', icon: CalendarClock },
  { to: '/admin/vacations', label: 'Отпуска', icon: Palmtree },
  { to: '/admin/error-types', label: 'Типы ошибок', icon: AlertTriangle },
  { to: '/admin/complaint-categories', label: 'Категории жалоб', icon: FolderKanban },
  { to: '/admin/complaints', label: 'Жалобы', icon: MessageSquareWarning },
  { to: '/admin/statistics', label: 'Статистика', icon: BarChart3 },
  { to: '/admin/regional-contractors', label: 'Контрагенты', icon: Building2 },
  { to: '/admin/system', label: 'Система', icon: Server },
  { to: '/admin/settings', label: 'Настройки', icon: Settings },
];

function AdminLayout() {
  return (
    <div className="admin-layout-wrapper">
      <div className="admin-layout">
        <aside className="admin-sidebar">
          <div className="admin-sidebar-header">
            <ShieldCheck size={18} />
            <span className="admin-sidebar-title">Админ-панель</span>
          </div>

          <nav className="admin-sidebar-nav">
            {ADMIN_LINKS.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) => `admin-nav-link ${isActive ? 'active' : ''}`}
                >
                  <Icon size={16} />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>
        </aside>

        <main className="admin-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export default AdminLayout;
