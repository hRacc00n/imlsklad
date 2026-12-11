import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { Clock, Flame, UserCheck } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import SearchBar from '../components/common/SearchBar';
import HubFilterBar from '../components/hub/HubFilterBar';
import PersonalTaskCard from '../components/personal-tasks/PersonalTaskCard';
import PersonalTaskFormModal from '../components/personal-tasks/PersonalTaskFormModal';
import { HUB_TYPES, getHubConfig } from '../config/hubConfigs';
import { useModal } from '../contexts/ModalContext';
import './PersonalTasksHub.css';

const DEFAULT_PERSONAL_FILTERS = {
  status: 'active',
  overdue: false,
  highPriority: false,
  assignedToMe: false,
};

function TasksHub() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const config = getHubConfig(HUB_TYPES.TASKS);

  const [tasks, setTasks] = useState([]);
  const [counts, setCounts] = useState(null);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [filters, setFilters] = useState(() => ({ ...DEFAULT_PERSONAL_FILTERS }));
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingTask, setEditingTask] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const requestIdRef = useRef(0);
  const perPage = config.perPage || 10;
  const { openModal } = useModal();

  const loadTasks = useCallback(async (resetPage = true, explicitPage = null) => {
    if (!user?.name) return;

    const requestId = ++requestIdRef.current;

    try {
      const currentPage = resetPage ? 1 : (explicitPage ?? page);
      if (resetPage) {
        setPage(1);
        setLoading(true);
      }

      const params = new URLSearchParams({
        page: String(currentPage),
        per_page: String(perPage),
        status: filters.status,
        user_name: user.name,
      });
      if (filters.overdue) params.set('filter_overdue', 'true');
      if (filters.highPriority) params.set('priority', 'high');
      if (filters.assignedToMe) params.set('assigned_to_me', 'true');
      if (searchQuery) params.set('search', searchQuery);

      const url = `${config.apiUrl}?${params.toString()}`;
      const response = await fetch(url, { credentials: 'include' });
      const data = await response.json();

      if (requestId !== requestIdRef.current) return;

      const items = Array.isArray(data.data) ? data.data : [];
      if (resetPage) {
        setTasks(items);
      } else {
        setTasks((prev) => {
          const existingIds = new Set(prev.map((t) => t.id));
          const uniqueNew = items.filter((t) => !existingIds.has(t.id));
          return [...prev, ...uniqueNew];
        });
      }

      if (data.counts && typeof data.counts === 'object') {
        setCounts(data.counts);
      }

      setHasNext(data.pagination?.has_next || false);
      setLoading(false);
      setLoadingMore(false);
    } catch (err) {
      if (requestId !== requestIdRef.current) return;
      console.error('Ошибка загрузки задач:', err);
      setLoading(false);
      setLoadingMore(false);
    }
  }, [config.apiUrl, page, perPage, searchQuery, filters, user?.name]);

  useEffect(() => {
    loadTasks(true);
  }, [searchQuery, filters, user?.name]);

  useEffect(() => {
    const handleSSEEvent = (event) => {
      const data = event.detail;
      if (
        data?.type === 'personal_task_created' ||
        data?.type === 'personal_task_updated' ||
        data?.type === 'personal_task_deleted'
      ) {
        loadTasks(true);
      }
    };

    window.addEventListener('sse-message', handleSSEEvent);
    return () => window.removeEventListener('sse-message', handleSSEEvent);
  }, [loadTasks]);

  const handleBack = () => navigate('/');

  const handleSearch = (query) => {
    setSearchQuery(query);
  };

  const handleStatusChange = useCallback((status) => {
    setFilters((prev) => {
      if (prev.status === status) return prev;
      return { ...prev, status };
    });
  }, []);

  const handleToggleQuickFilter = useCallback((key) => {
    setFilters((prev) => ({ ...prev, [key]: !prev[key] }));
  }, []);

  const handleResetFilters = useCallback(() => {
    setFilters({ ...DEFAULT_PERSONAL_FILTERS });
  }, []);

  const hasActiveFilters =
    filters.status !== DEFAULT_PERSONAL_FILTERS.status ||
    filters.overdue ||
    filters.highPriority ||
    filters.assignedToMe;

  const statusTabs = useMemo(
    () => [
      { value: 'active', label: 'В работе', count: counts?.active },
      { value: 'completed', label: 'Выполненные', count: counts?.completed, tone: 'success' },
      { value: 'all', label: 'Все', count: counts?.all },
    ],
    [counts]
  );

  const quickFilters = useMemo(
    () => [
      {
        key: 'overdue',
        label: 'Просроченные',
        active: filters.overdue,
        count: counts?.overdue,
        icon: Clock,
        tone: 'danger',
      },
      {
        key: 'highPriority',
        label: 'Высокий приоритет',
        active: filters.highPriority,
        count: counts?.high_priority,
        icon: Flame,
        tone: 'warning',
      },
      {
        key: 'assignedToMe',
        label: 'Назначены мне',
        active: filters.assignedToMe,
        count: counts?.assigned_to_me,
        icon: UserCheck,
        tone: 'primary',
      },
    ],
    [filters.overdue, filters.highPriority, filters.assignedToMe, counts]
  );

  const handleLoadMore = () => {
    if (hasNext && !loadingMore) {
      const nextPage = page + 1;
      setLoadingMore(true);
      setPage(nextPage);
      loadTasks(false, nextPage);
    }
  };

  const handleEditTaskClick = async (task) => {
    try {
      const response = await fetch(`/api/personal-tasks/${task.id}`, { credentials: 'include' });
      const fullTask = await response.json();
      setEditingTask(fullTask);
      setShowCreateModal(true);
    } catch (err) {
      console.error('Ошибка загрузки задачи для редактирования:', err);
      alert('Не удалось загрузить задачу для редактирования');
    }
  };

  const handleSaveTask = async (values, files) => {
    setIsSubmitting(true);
    try {
      const isEdit = Boolean(editingTask?.id);
      const url = isEdit ? `/api/personal-tasks/${editingTask.id}` : '/api/personal-tasks';
      const method = isEdit ? 'PUT' : 'POST';

      const response = await fetch(url, {
        method,
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: values.title,
          description: values.description || '',
          author: user?.name,
          assigned_to: values.assigned_to || [],
          items: values.items || [],
          files: files || [],
          due_date: values.due_date || null,
          show_only_on_day: values.show_only_on_day || false,
          priority: values.priority || 'medium',
        }),
      });
      const data = await response.json();
      if (data.success) {
        setShowCreateModal(false);
        setEditingTask(null);
        loadTasks(true);
      } else {
        alert(data.message || (isEdit ? 'Ошибка при сохранении задачи' : 'Ошибка при создании задачи'));
      }
    } catch (err) {
      console.error('Ошибка сохранения задачи:', err);
      alert('Ошибка при сохранении задачи');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleTaskClick = async (task) => {
    try {
      const response = await fetch(`/api/personal-tasks/${task.id}`, { credentials: 'include' });
      const fullTask = await response.json();
      openModal(fullTask, 'personal_task');
    } catch (err) {
      console.error('Ошибка загрузки задачи:', err);
      alert('Ошибка при открытии задачи');
    }
  };

  const handleCompleteTask = async (taskId) => {
    try {
      const response = await fetch(`/api/personal-tasks/${taskId}/complete`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_name: user?.name }),
      });
      const data = await response.json();
      if (data.success) {
        loadTasks(true);
      } else {
        alert(data.message || 'Ошибка при выполнении задачи');
      }
    } catch (err) {
      console.error('Ошибка выполнения задачи:', err);
      alert('Ошибка при выполнении задачи');
    }
  };

  const handleDeleteTask = async (taskId) => {
    if (!confirm('Удалить задачу?')) return;
    try {
      const response = await fetch(`/api/personal-tasks/${taskId}`, {
        method: 'DELETE',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ author: user?.name }),
      });
      const data = await response.json();
      if (data.success) {
        loadTasks(true);
      } else {
        alert(data.message || 'Ошибка при удалении задачи');
      }
    } catch (err) {
      console.error('Ошибка удаления задачи:', err);
      alert('Ошибка при удалении задачи');
    }
  };

  return (
    <div className="personal-tasks-hub">
      <div className="personal-tasks-header">
        <h1>📋 {config.title}</h1>
        <div className="personal-tasks-actions">
          <SearchBar
            onSearch={handleSearch}
            placeholder="Поиск по задачам..."
          />
          <button
            className="personal-tasks-btn-create"
            onClick={() => {
              setEditingTask(null);
              setShowCreateModal(true);
            }}
          >
            ➕ Создать задачу
          </button>
          <button className="personal-tasks-btn-back" onClick={handleBack}>
            ← Назад
          </button>
        </div>
      </div>

      <HubFilterBar
        className="personal-tasks-filter-bar"
        statusTabs={statusTabs}
        activeStatus={filters.status}
        onStatusChange={handleStatusChange}
        quickFilters={quickFilters}
        onToggleQuickFilter={handleToggleQuickFilter}
        hasActiveFilters={hasActiveFilters}
        onReset={handleResetFilters}
      />

      {loading && tasks.length === 0 ? (
        <p className="personal-tasks-loading">Загрузка...</p>
      ) : tasks.length === 0 ? (
        <div className="personal-tasks-empty">
          {searchQuery || hasActiveFilters ? (
            <>
              <p>🔍 По выбранным фильтрам задач не найдено</p>
              <p className="personal-tasks-empty-hint">Попробуйте изменить условия фильтрации или сбросить фильтры</p>
              {hasActiveFilters && (
                <button
                  type="button"
                  className="personal-tasks-empty-reset"
                  onClick={handleResetFilters}
                >
                  Сбросить фильтры
                </button>
              )}
            </>
          ) : (
            <>
              <p>📋 Нет задач</p>
              <p className="personal-tasks-empty-hint">Создайте первую задачу, нажав кнопку "Создать задачу"</p>
            </>
          )}
        </div>
      ) : (
        <>
          <div className="personal-tasks-grid">
            {tasks.map((task) => (
              <PersonalTaskCard
                key={task.id}
                task={task}
                currentUser={user}
                onClick={handleTaskClick}
                onComplete={handleCompleteTask}
                onEdit={handleEditTaskClick}
                onDelete={handleDeleteTask}
              />
            ))}
          </div>

          {hasNext && (
            <div className="personal-tasks-load-more">
              <button
                onClick={handleLoadMore}
                disabled={loadingMore}
                className="personal-tasks-load-more-btn"
              >
                {loadingMore ? 'Загрузка...' : 'Показать еще'}
              </button>
              <span className="personal-tasks-load-more-info">
                Показано {tasks.length} задач
              </span>
            </div>
          )}
        </>
      )}

      {/* Модалка создания/редактирования задачи */}
      <PersonalTaskFormModal
        isOpen={showCreateModal}
        onClose={() => {
          setShowCreateModal(false);
          setEditingTask(null);
        }}
        onSubmit={handleSaveTask}
        currentUser={user}
        isSubmitting={isSubmitting}
        initialTask={editingTask}
      />
    </div>
  );
}

export default TasksHub;
