import { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Package,
  Globe,
  Building2,
  Receipt,
  Plane,
  CheckSquare,
  Plus,
  Newspaper,
  ClipboardList,
  ChevronLeft,
  ChevronRight,
  Clock,
} from 'lucide-react';
import HubCard from '../components/hubs/HubCard';
import TasksTable from '../components/tasks/TasksTable';
import { useModal } from '../contexts/ModalContext';
import Calendar from '../components/calendar/Calendar';
import CalendarEventList from '../components/calendar/CalendarEventList';
import HubTaskFormModal from '../components/hub/HubTaskFormModal';
import { HUB_CONFIGS, HUB_TYPES } from '../config/hubConfigs';
import useTasks from '../hooks/useTasks';
import './Dashboard.css';

const HUB_CONFIG = [
  { key: 'arrivals', name: 'Поступления', subtitle: 'Приёмка и входной груз', icon: Package, tone: 'emerald', route: '/hub/arrivals' },
  { key: 'regions', name: 'Регионы', subtitle: 'Межгородские отгрузки', icon: Globe, tone: 'blue', route: '/hub/regions' },
  { key: 'spb', name: 'СПб', subtitle: 'Доставка по Петербургу', icon: Building2, tone: 'indigo', route: '/hub/spb' },
  { key: 'invoices', name: 'Счета', subtitle: 'Сверка и документы', icon: Receipt, tone: 'amber', route: '/hub/invoices' },
  { key: 'air_traffic', name: 'ЭйрТрафик', subtitle: 'Авианакладные AWB', icon: Plane, tone: 'sky', route: '/hub/airtraffic' },
  { key: 'tasks', name: 'Задачи', subtitle: 'Личные поручения', icon: CheckSquare, tone: 'slate', route: '/hub/tasks' },
];

function getShiftGreeting() {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 12) return 'Доброе утро';
  if (hour >= 12 && hour < 18) return 'Добрый день';
  if (hour >= 18 && hour < 23) return 'Добрый вечер';
  return 'Ночная смена';
}

function Dashboard({ user }) {
  const [hubs, setHubs] = useState(() => HUB_CONFIG.map((h) => ({ ...h, count: 0 })));
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);

  const navigate = useNavigate();

  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [hasPrevious, setHasPrevious] = useState(false);
  const [activeTasksTotal, setActiveTasksTotal] = useState(0);
  const [activeInProgressCount, setActiveInProgressCount] = useState(0);
  const [activeOverdueCount, setActiveOverdueCount] = useState(0);
  const [onlyOverdue, setOnlyOverdue] = useState(false);

  const { openModal, updateTask, openTaskForm, openNewsForm } = useModal();

  const arrivalsConfig = HUB_CONFIGS[HUB_TYPES.ARRIVALS];
  const [showArrivalModal, setShowArrivalModal] = useState(false);
  const [isArrivalPhotosUploading, setIsArrivalPhotosUploading] = useState(false);
  const { createTask: createArrivalTask, loading: arrivalSubmitting } = useTasks({
    apiUrl: arrivalsConfig.apiUrl,
  });

  const [selectedDate, setSelectedDate] = useState(new Date());
  const selectedDateRef = useRef(selectedDate);
  const [calendarEvents, setCalendarEvents] = useState([]);
  const [dayEvents, setDayEvents] = useState([]);

  const [eventTypeFilters, setEventTypeFilters] = useState(() => {
    const saved = localStorage.getItem('calendar_event_type_filters');
    if (saved) {
      try {
        return JSON.parse(saved);
      } catch {
        return { tasks: true, duties: true, vacations: true, news: true };
      }
    }
    return { tasks: true, duties: true, vacations: true, news: true };
  });

  const loadActiveTasks = useCallback(
    async (page = 1, overdueOnly = onlyOverdue) => {
      try {
        const overdueParam = overdueOnly ? '&only_overdue=true' : '';
        const response = await fetch(
          `/api/tasks/active?user_name=${encodeURIComponent(user?.name || '')}&user_role=${user?.role || ''}&page=${page}&per_page=10${overdueParam}`,
          { cache: 'no-store' }
        );
        const data = await response.json();
        const items = data.data || [];
        setTasks(items);
        setActiveTasksTotal(data.summary?.total ?? data.pagination?.total ?? items.length);
        setActiveInProgressCount(
          typeof data.summary?.in_progress === 'number'
            ? data.summary.in_progress
            : items.filter((t) => t.status === 'in_progress').length
        );
        setActiveOverdueCount(
          typeof data.summary?.overdue === 'number' ? data.summary.overdue : 0
        );
        setCurrentPage(data.pagination?.page || 1);
        setTotalPages(data.pagination?.total_pages || 1);
        setHasNext(data.pagination?.has_next || false);
        setHasPrevious(data.pagination?.has_previous || false);
      } catch (err) {
        console.error('Ошибка загрузки активных задач:', err);
      } finally {
        setLoading(false);
      }
    },
    [user?.name, user?.role, onlyOverdue]
  );

  const toggleOverdueFilter = () => {
    const next = !onlyOverdue;
    setOnlyOverdue(next);
    loadActiveTasks(1, next);
  };

  const goToPage = (page) => {
    if (page < 1 || page > totalPages) return;
    loadActiveTasks(page, onlyOverdue);
  };

  const handleTaskClick = (taskOrTaskId, eventType) => {
    if (typeof taskOrTaskId === 'number' || (typeof taskOrTaskId === 'string' && !isNaN(taskOrTaskId))) {
      const itemId = Number(taskOrTaskId);

      if (eventType === 'news') {
        fetch(`/api/calendar/news/${itemId}`)
          .then((r) => r.json())
          .then((news) => openModal(news, 'news'))
          .catch((err) => console.error('Ошибка загрузки новости:', err));
        return;
      }

      fetch(`/api/personal-tasks/${itemId}`)
        .then((r) => r.json())
        .then((task) => openModal(task, 'personal_task'))
        .catch((err) => console.error('Ошибка загрузки задачи:', err));
      return;
    }

    const task = taskOrTaskId;
    const taskType = task.type || 'arrival';

    openModal(task, taskType, {
      onTake: async (taskId) => {
        try {
          const response = await fetch(`/api/tasks/${taskType}/${taskId}/take`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ user_name: user?.name || 'Неизвестно' }),
          });
          const data = await response.json();
          if (data.success) {
            updateTask({ ...task, status: 'in_progress', assigned_to: user?.name });
            await loadActiveTasks();
          }
        } catch (err) {
          console.error(err);
        }
      },
      onComplete: async (taskId) => {
        try {
          const response = await fetch(`/api/tasks/${taskType}/${taskId}/complete`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ user_name: user?.name || 'Неизвестно' }),
          });
          const data = await response.json();
          if (data.success) {
            updateTask({ ...task, status: 'completed' });
            await loadActiveTasks();
          }
        } catch (err) {
          console.error(err);
        }
      },
      onDecline: async (taskId) => {
        try {
          const response = await fetch(`/api/tasks/${taskType}/${taskId}/decline`, {
            method: 'PUT',
          });
          const data = await response.json();
          if (data.success) {
            updateTask({ ...task, status: 'new', assigned_to: null });
            await loadActiveTasks();
          }
        } catch (err) {
          console.error(err);
        }
      },
      onReassign: async (taskId) => {
        try {
          const response = await fetch(`/api/tasks/${taskType}/${taskId}/reassign`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ user_name: user?.name || 'Неизвестно' }),
          });
          const data = await response.json();
          if (data.success) {
            updateTask({ ...task, assigned_to: user?.name });
            await loadActiveTasks();
          }
        } catch (err) {
          console.error(err);
        }
      },
      onEdit: async (taskId, values, photos) => {
        try {
          const response = await fetch(`/api/tasks/${taskId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ...values, photos }),
          });
          const data = await response.json();
          if (data.success) {
            updateTask({ ...task, ...data.task });
            await loadActiveTasks();
          }
        } catch (err) {
          console.error(err);
        }
      },
      onUploadPhotos: async (taskId, photos) => {
        try {
          const response = await fetch(`/api/tasks/${taskId}/photos`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ photos }),
          });
          const data = await response.json();
          if (data.success) {
            updateTask({ ...task, photos: data.photos });
            await loadActiveTasks();
          }
        } catch (err) {
          console.error(err);
        }
      },
      onRefresh: loadActiveTasks,
      onPhotoUploadStart: () => {},
      onPhotoUploadComplete: () => {},
    });
  };

  const loadStats = useCallback(async () => {
    try {
      const ts = Date.now();
      const fetchOpts = { cache: 'no-store' };
      const [arrivals, invoices, regions, spb, airTraffic, personal] = await Promise.all([
        fetch(`/api/tasks/arrivals/stats?_=${ts}`, fetchOpts).then((r) => r.json()).catch(() => ({})),
        fetch(`/api/tasks/invoices/stats?_=${ts}`, fetchOpts).then((r) => r.json()).catch(() => ({})),
        fetch(`/api/tasks/regions/stats?_=${ts}`, fetchOpts).then((r) => r.json()).catch(() => ({})),
        fetch(`/api/tasks/spb/stats?_=${ts}`, fetchOpts).then((r) => r.json()).catch(() => ({})),
        fetch(`/api/tasks/air_traffic/stats?_=${ts}`, fetchOpts).then((r) => r.json()).catch(() => ({})),
        fetch(`/api/personal-tasks/stats?user_name=${encodeURIComponent(user?.name || '')}&_=${ts}`, fetchOpts)
          .then((r) => r.json())
          .catch(() => ({})),
      ]);

      const countMap = {
        arrivals: arrivals.active_count || 0,
        invoices: invoices.active_count || 0,
        regions: regions.active_count || 0,
        spb: spb.active_count || 0,
        air_traffic: airTraffic.active_count || 0,
        tasks: personal.active_count || 0,
      };

      setHubs(HUB_CONFIG.map((h) => ({ ...h, count: countMap[h.key] ?? 0 })));
    } catch (err) {
      console.error('Ошибка загрузки статистики:', err);
    }
  }, [user?.name]);

  const formatLocalDate = (d) => {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${day}`;
  };

  const loadCalendarEvents = useCallback(
    async (year, month) => {
      if (!user?.name) return;
      try {
        const response = await fetch(
          `/api/calendar/events?year=${year}&month=${month}&user_name=${encodeURIComponent(user.name)}`,
          { cache: 'no-store' }
        );
        const data = await response.json();
        const eventsList = data.events || [];
        setCalendarEvents(eventsList);

        const currentSelectedDate = selectedDateRef.current;
        if (currentSelectedDate) {
          const dateStr = formatLocalDate(currentSelectedDate);
          const filtered = eventsList.filter((event) => {
            const eventDate = event.date ? event.date.split('T')[0] : '';
            return eventDate === dateStr && event._is_event === true;
          });
          setDayEvents(filtered);
        }
      } catch (err) {
        console.error('Ошибка загрузки событий календаря:', err);
      }
    },
    [user?.name]
  );

  const refreshCalendar = useCallback(() => {
    if (!user?.name) return;
    const currentMonth = selectedDateRef.current || new Date();
    loadCalendarEvents(currentMonth.getFullYear(), currentMonth.getMonth() + 1);
  }, [user?.name, loadCalendarEvents]);

  useEffect(() => {
    selectedDateRef.current = selectedDate;
  }, [selectedDate]);

  const handleDaySelect = (date) => {
    setSelectedDate(date);
    selectedDateRef.current = date;
    const dateStr = formatLocalDate(date);
    const filtered = calendarEvents.filter((event) => {
      const eventDate = event.date ? event.date.split('T')[0] : '';
      return eventDate === dateStr && event._is_event === true;
    });
    setDayEvents(filtered);
  };

  useEffect(() => {
    loadStats();
    loadActiveTasks();
    const now = new Date();
    loadCalendarEvents(now.getFullYear(), now.getMonth() + 1);

    const handleSSEEvent = (event) => {
      const data = event.detail;
      if (!data) return;

      if (data.type === 'user_role_updated') {
        loadActiveTasks();
        loadStats();
        return;
      }

      if (data.type === 'hub_stats_updated' && data.data?.hub_type) {
        loadStats();
      }

      if (
        data.type === 'task_created' ||
        data.type === 'task_updated' ||
        data.type === 'task_deleted' ||
        data.type === 'comment_count_updated'
      ) {
        loadActiveTasks();
        loadStats();
        refreshCalendar();
      }

      if (
        data.type === 'personal_task_created' ||
        data.type === 'personal_task_updated' ||
        data.type === 'personal_task_deleted'
      ) {
        loadStats();
        refreshCalendar();
      }

      if (
        data.type === 'news_created' ||
        data.type === 'news_updated' ||
        data.type === 'news_deleted' ||
        data.type === 'news_hidden'
      ) {
        refreshCalendar();
      }
    };

    const handleRoleUpdate = () => {
      loadActiveTasks();
      loadStats();
    };

    window.addEventListener('sse-message', handleSSEEvent);
    window.addEventListener('user-role-updated', handleRoleUpdate);
    return () => {
      window.removeEventListener('sse-message', handleSSEEvent);
      window.removeEventListener('user-role-updated', handleRoleUpdate);
    };
  }, [loadActiveTasks, loadStats, loadCalendarEvents, refreshCalendar]);

  const personalOpenCount = hubs.find((h) => h.key === 'tasks')?.count || 0;
  const displayName = (user?.name || '').trim() || 'Коллега';
  const todayLabel = new Date().toLocaleDateString('ru-RU', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  });

  const handleCreateArrival = async (values, photos) => {
    try {
      await createArrivalTask(values, photos);
      setShowArrivalModal(false);
      await Promise.all([loadActiveTasks(), loadStats()]);
    } catch (err) {
      alert(err?.message || 'Ошибка при создании поступления');
    }
  };

  return (
    <div className="dashboard">
      {/* Shift Hero Card */}
      <section className="dashboard-hero">
        <div className="dashboard-hero-main">
          <div className="dashboard-hero-date">{todayLabel}</div>
          <h2 className="dashboard-hero-title">
            {getShiftGreeting()}, {displayName}
          </h2>
          <p className="dashboard-hero-subtitle">
            Операционная сводка по складским хабам, отгрузкам и задачам смены
          </p>

          <div className="dashboard-quick-actions">
            <button
              type="button"
              className="dash-action-btn dash-action-primary"
              onClick={() => setShowArrivalModal(true)}
            >
              <Plus size={16} />
              <span>Поступление</span>
            </button>
            <button
              type="button"
              className="dash-action-btn dash-action-secondary"
              onClick={() =>
                openTaskForm(() => {
                  loadStats();
                  refreshCalendar();
                })
              }
            >
              <CheckSquare size={16} />
              <span>Новая задача</span>
            </button>
            <button
              type="button"
              className="dash-action-btn dash-action-secondary"
              onClick={() =>
                openNewsForm(() => {
                  refreshCalendar();
                })
              }
            >
              <Newspaper size={16} />
              <span>Новая новость</span>
            </button>
          </div>
        </div>

        <div className="dashboard-kpi-grid">
          <div className="dashboard-kpi-card">
            <span className="dashboard-kpi-label">Открыто в хабах</span>
            <span className="dashboard-kpi-value tabular-nums">{activeTasksTotal}</span>
            <span className={`dashboard-kpi-hint ${activeOverdueCount > 0 ? 'hint-danger' : ''}`}>
              {activeOverdueCount > 0
                ? `с прошлых дней: ${activeOverdueCount}`
                : 'в актуальных задачах'}
            </span>
          </div>
          <div className="dashboard-kpi-card">
            <span className="dashboard-kpi-label">В работе сейчас</span>
            <span className="dashboard-kpi-value tabular-nums accent-blue">{activeInProgressCount}</span>
            <span className="dashboard-kpi-hint">из актуальных задач</span>
          </div>
          <div className="dashboard-kpi-card">
            <span className="dashboard-kpi-label">Личные задачи</span>
            <span className="dashboard-kpi-value tabular-nums accent-emerald">{personalOpenCount}</span>
            <span className="dashboard-kpi-hint">открытых поручений</span>
          </div>
        </div>
      </section>

      {/* Operational Hubs Grid */}
      <section className="hubs-section">
        <div className="section-header-row">
          <h2 className="section-title">Операционные хабы</h2>
          <span className="section-meta">Нажмите на хаб для перехода</span>
        </div>
        <div className="hubs-grid">
          {hubs.map((hub) => (
            <HubCard
              key={hub.key}
              name={hub.name}
              subtitle={hub.subtitle}
              icon={hub.icon}
              tone={hub.tone}
              count={hub.count}
              onClick={() => navigate(hub.route)}
            />
          ))}
        </div>
      </section>

      {/* Calendar & Day Events */}
      <section className="calendar-section">
        <div className="calendar-container">
          <div className="calendar-wrapper">
            <Calendar
              onDaySelect={handleDaySelect}
              selectedDate={selectedDate}
              events={calendarEvents}
              eventTypeFilters={eventTypeFilters}
              onMonthChange={(year, month) => {
                const newDate = new Date(year, month - 1, 1);
                setSelectedDate(newDate);
                selectedDateRef.current = newDate;
                setDayEvents([]);
                loadCalendarEvents(year, month);
              }}
              onCreateTask={() => {
                openTaskForm(() => {
                  loadStats();
                  refreshCalendar();
                });
              }}
              onCreateNews={() => {
                openNewsForm(() => {
                  refreshCalendar();
                });
              }}
            />
          </div>
          <div className="calendar-events-wrapper">
            <CalendarEventList
              events={dayEvents}
              date={selectedDate}
              onTaskClick={handleTaskClick}
              eventTypeFilters={eventTypeFilters}
              onEventTypeFiltersChange={setEventTypeFilters}
            />
          </div>
        </div>
      </section>

      {/* Active Tasks Table */}
      <section className="tasks-section">
        <div className="section-header-row">
          <div className="section-title-group">
            <h2 className="section-title">
              <ClipboardList size={19} className="section-title-icon" />
              <span>Актуальные задачи</span>
            </h2>
            {(activeOverdueCount > 0 || onlyOverdue) && (
              <button
                type="button"
                className={`sla-filter-btn ${onlyOverdue ? 'active' : ''}`}
                onClick={toggleOverdueFilter}
                title="Показать только задачи, оставшиеся с прошлых дней"
              >
                <Clock size={14} />
                <span>С прошлых дней</span>
                <span className="sla-filter-count tabular-nums">{activeOverdueCount}</span>
              </button>
            )}
          </div>
          {totalPages > 1 && (
            <div className="pagination">
              <button
                type="button"
                className="pagination-btn"
                onClick={() => goToPage(currentPage - 1)}
                disabled={!hasPrevious}
              >
                <ChevronLeft size={16} />
                <span>Назад</span>
              </button>
              <span className="pagination-info tabular-nums">
                {currentPage} / {totalPages}
              </span>
              <button
                type="button"
                className="pagination-btn"
                onClick={() => goToPage(currentPage + 1)}
                disabled={!hasNext}
              >
                <span>Вперёд</span>
                <ChevronRight size={16} />
              </button>
            </div>
          )}
        </div>

        <TasksTable tasks={tasks} loading={loading} onRowClick={handleTaskClick} />
      </section>

      <HubTaskFormModal
        isOpen={showArrivalModal}
        onClose={() => setShowArrivalModal(false)}
        onSubmit={handleCreateArrival}
        title="Новое поступление"
        fields={arrivalsConfig.formFields || []}
        initialValues={{}}
        initialPhotos={[]}
        submitLabel="Создать"
        isSubmitting={arrivalSubmitting}
        isPhotosUploading={isArrivalPhotosUploading}
        onPhotoUploadStart={() => setIsArrivalPhotosUploading(true)}
        onPhotoUploadComplete={() => setIsArrivalPhotosUploading(false)}
      />
    </div>
  );
}

export default Dashboard;
