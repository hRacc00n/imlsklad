import { Routes, Route, Navigate } from 'react-router-dom';
import { useAuth } from './contexts/AuthContext';
import { AppProvider } from './contexts/AppContext';
import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { useModal } from './contexts/ModalContext';
import {
  Login,
  Dashboard,
  UsersPage,
  RolesPage,
  SettingsPage,
  SystemPage,
  ArrivalsHub,
  RegionsHub,
  SpbHub,
  InvoicesHub,
  AirTrafficHub,
  TasksHub,
} from './pages';
import Layout from './components/Layout';
import AdminLayout from './components/AdminLayout';
import { RegionalContractorsPage, NewsHub } from './pages';
import TaskModal from './components/modals/TaskModal';
import PersonalTaskModal from './components/personal-tasks/PersonalTaskModal';
import PersonalTaskFormModal from './components/personal-tasks/PersonalTaskFormModal';
import GalleryHub from './pages/GalleryHub';
import DutiesPage from './pages/DutiesPage';
import VacationsPage from './pages/VacationsPage';
import NewsFormModal from './components/news/NewsFormModal';
import ComplaintPage from './pages/ComplaintPage';
import ReceiptPage from './pages/ReceiptPage';
import ErrorTypesPage from './pages/ErrorTypesPage';
import ComplaintCategoriesPage from './pages/ComplaintCategoriesPage';
import ComplaintsPage from './pages/ComplaintsPage';
import StatisticsPage from './pages/StatisticsPage';
import OfflineIndicator from './components/common/OfflineIndicator';
import './App.css';

function App() {
  const { user, authLoading, login, logout } = useAuth();
  const location = useLocation();
  const { 
    openModal, 
    task,
    taskType, 
    updateTask,
    isTaskFormOpen, 
    editingTask,
    closeTaskForm, 
    taskFormCallback,
    isNewsFormOpen,
    editingNews,
    closeNewsForm,
    newsFormCallback,
  } = useModal();

  // Обработка task_id из URL (при клике на push-уведомление)
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const taskId = params.get('task_id');
    const urlTaskType = params.get('type') || 'task'; // personal_task или task
    
    if (taskId) {
      // Очищаем URL от параметра
      window.history.replaceState({}, '', window.location.pathname);
      
      // Определяем API в зависимости от типа
      const apiUrl = urlTaskType === 'personal_task' 
        ? `/api/personal-tasks/${taskId}`
        : `/api/tasks/${taskId}`;
      
      // Загружаем задачу и открываем модалку
      fetch(apiUrl, { credentials: 'include' })
        .then(r => r.json())
        .then(loadedTask => {
          const modalType = urlTaskType === 'personal_task' ? 'personal_task' : (loadedTask.type || 'arrival');
          openModal(loadedTask, modalType);
        })
        .catch(err => console.error('Ошибка загрузки задачи из push:', err));
    }
  }, [location, openModal]);

  // Обработка события открытия задачи из push-уведомления (из sw.js)
  useEffect(() => {
    const handleOpenTask = async (event) => {
      const { task_id, task_type } = event.detail;
      if (task_id) {
        try {
          // Определяем API в зависимости от типа
          const apiUrl = task_type === 'personal_task' 
            ? `/api/personal-tasks/${task_id}`
            : `/api/tasks/${task_id}`;
          
          const response = await fetch(apiUrl, { credentials: 'include' });
          const loadedTask = await response.json();
          const modalType = task_type === 'personal_task' ? 'personal_task' : (loadedTask.type || 'arrival');
          openModal(loadedTask, modalType);
        } catch (err) {
          console.error('Ошибка открытия задачи из push:', err);
        }
      }
    };

    window.addEventListener('open-task-from-push', handleOpenTask);
    return () => window.removeEventListener('open-task-from-push', handleOpenTask);
  }, [openModal]);

  // Обработчик создания/редактирования личной задачи из глобальной формы
  const handleSubmitPersonalTask = async (values, files) => {
    if (!user?.name) return;
    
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
          author: user.name,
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
        if (isEdit && data.task && taskType === 'personal_task' && task?.id === editingTask.id) {
          updateTask(data.task);
        }
        closeTaskForm();
        if (taskFormCallback) taskFormCallback(data.task);
      } else {
        alert(data.message || (isEdit ? 'Ошибка при сохранении задачи' : 'Ошибка при создании задачи'));
      }
    } catch (err) {
      console.error('Ошибка сохранения задачи:', err);
      alert('Ошибка при сохранении задачи');
    }
  };

  // Обработчик создания/редактирования новости из глобальной формы
  const handleSubmitNews = async (values) => {
    if (!user?.name) return;
    
    try {
      const isEdit = Boolean(editingNews?.id);
      const url = isEdit ? `/api/calendar/news/${editingNews.id}` : '/api/calendar/news';
      const method = isEdit ? 'PUT' : 'POST';

      const response = await fetch(url, {
        method,
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(values),
      });
      const data = await response.json();
      if (data.success) {
        if (isEdit && data.news && (taskType === 'news' || task?.type === 'news') && task?.id === editingNews.id) {
          updateTask({ ...task, ...data.news });
        }
        closeNewsForm();
        if (newsFormCallback) newsFormCallback(data.news);
      } else {
        alert(data.message || (isEdit ? 'Ошибка при сохранении новости' : 'Ошибка при создании новости'));
      }
    } catch (err) {
      console.error('Ошибка сохранения новости:', err);
      alert('Ошибка при сохранении новости');
    }
  };

  if (location.pathname === '/complaint') {
    return <ComplaintPage />;
  }

  if (location.pathname === '/receipt') {
    return <ReceiptPage />;
  }

  if (authLoading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh', color: '#64748b' }}>
        Проверка сессии...
      </div>
    );
  }

  if (!user) {
    return <Login onLogin={login} />;
  }

  return (
    <AppProvider>
      <Routes>
        <Route element={<Layout user={user} onLogout={logout} />}>
          {/* Главная */}
          <Route path="/" element={<Dashboard user={user} onLogout={logout} />} />

          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/news" element={<NewsHub />} />
          
          {/* Хабы */}
          <Route path="/hub/arrivals" element={<ArrivalsHub />} />
          <Route path="/hub/regions" element={<RegionsHub />} />
          <Route path="/hub/spb" element={<SpbHub />} />
          <Route path="/hub/invoices" element={<InvoicesHub />} />
          <Route path="/hub/airtraffic" element={<AirTrafficHub />} />
          <Route path="/hub/tasks" element={<TasksHub />} />
          <Route path="/hub/gallery" element={<GalleryHub />} />
          
          {/* Админка */}
            <Route
              path="/admin"
              element={user.role === 'admin' ? <AdminLayout /> : <Navigate to="/" replace />}
            >
            <Route path="users" element={<UsersPage user={user} onLogout={logout} />} />
            <Route path="roles" element={<RolesPage />} />
            <Route path="system" element={<SystemPage />} />
            <Route path="regional-contractors" element={<RegionalContractorsPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="/admin/duties" element={<DutiesPage user={user} />} />
            <Route path="/admin/vacations" element={<VacationsPage user={user} />} />
            <Route path="/admin/error-types" element={<ErrorTypesPage />} />
            <Route path="/admin/complaint-categories" element={<ComplaintCategoriesPage />} />
            <Route path="/admin/complaints" element={<ComplaintsPage />} />
            <Route path="/admin/statistics" element={<StatisticsPage />} />
            <Route index element={<Navigate to="/admin/users" replace />} />
          </Route>
          
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
      {taskType === 'personal_task' ? <PersonalTaskModal /> : <TaskModal />}
      
      {/* Глобальная форма создания/редактирования личной задачи */}
      <PersonalTaskFormModal
        isOpen={isTaskFormOpen}
        onClose={closeTaskForm}
        onSubmit={handleSubmitPersonalTask}
        currentUser={user}
        initialTask={editingTask}
      />

      {/* Глобальная форма создания/редактирования новости */}
      <NewsFormModal
        isOpen={isNewsFormOpen}
        onClose={closeNewsForm}
        onSubmit={handleSubmitNews}
        currentUser={user}
        initialNews={editingNews}
      />

      <OfflineIndicator />
    </AppProvider>
  );
}

export default App;
