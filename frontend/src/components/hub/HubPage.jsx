import { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { UserCheck, Clock, AlertTriangle } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { useAppContext } from '../../contexts/AppContext';
import { useModal } from '../../contexts/ModalContext';
import TaskCard from '../tasks/TaskCard';
import ImageGallery from '../common/ImageGallery';
import HubHeader from './HubHeader';
import HubFilterBar from './HubFilterBar';
import HubTaskFormModal from './HubTaskFormModal';
import useTasks from '../../hooks/useTasks';
import useTaskList from '../../hooks/useTaskList';
import useTaskActions from '../../hooks/useTaskActions';
import HubTaskEditModal from './HubTaskEditModal';
import './HubPage.css';

function HubPage({ config, hideCreateButton = false, customHeaderButton = null }) {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { sse } = useAppContext();
  const { openModal } = useModal();
  const { getActions, canEdit, canDelete } = useTaskActions();

  // Галерея
  const [galleryOpen, setGalleryOpen] = useState(false);
  const [galleryIndex, setGalleryIndex] = useState(0);
  const [galleryPhotos, setGalleryPhotos] = useState([]);

  // Модалка создания
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [isPhotosUploading, setIsPhotosUploading] = useState(false);

  // Состояния для модалки редактирования
  const [showEditModal, setShowEditModal] = useState(false);
  const [editingTask, setEditingTask] = useState(null);

  // Хуки для работы с задачами
  const {
    tasks,
    counts,
    loading,
    loadingMore,
    hasNext,
    filters,
    setFilter,
    toggleFilter,
    resetFilters,
    hasActiveFilters,
    loadMore,
    refresh,
    searchQuery,
    setSearchQuery,
  } = useTaskList({
    apiUrl: config.apiUrl,
    perPage: config.perPage || 10,
    hideCompletedByDefault: config.hideCompletedByDefault !== false,
    storageKey: `${config.id}_filters_v1`,
    legacyStorageKey: `${config.id}_hide_completed`,
  });

  const {
    createTask,
    updateTask,
    deleteTask,
    takeTask,
    completeTask,
    declineTask,
    reassignTask,
    uploadPhotos,
    loading: taskLoading,
  } = useTasks({
    apiUrl: config.apiUrl,
    onSuccess: () => refresh(),
  });

  const handleEditTask = (task) => {
    setEditingTask(task);
    setShowEditModal(true);
  };

  const handleEditSubmit = async (taskId, values, photos) => {
    try {
      await updateTask(taskId, values, photos);
      setShowEditModal(false);
      setEditingTask(null);
      await refresh();
    } catch (err) {
      alert('Ошибка при обновлении задачи');
    }
  };

  const handleSearch = (query) => {
    console.log('[HubPage] Поиск:', query);
    setSearchQuery(query);
  };

  // Обработка SSE событий
  useEffect(() => {
    const handleSSEEvent = (event) => {
      const data = event.detail;
      console.log('[HubPage] ===== SSE EVENT =====');
      console.log('[HubPage] Type:', data.type);
      console.log('[HubPage] Full data:', data);
      
      if (data.type === 'task_created' || 
          data.type === 'task_updated' || 
          data.type === 'task_deleted' ||
          data.type === 'comment_count_updated') {
        console.log('[HubPage] Обновление списка задач, тип задачи:', data.type);
        refresh();
      }
    };

    window.addEventListener('sse-message', handleSSEEvent);
    return () => window.removeEventListener('sse-message', handleSSEEvent);
  }, [refresh]);

  // Поиск и смена фильтров автоматически запускают загрузку внутри useTaskList

  // Обработчики
  const handleBack = () => navigate('/');

  const handlePhotoClick = (task, photoIndex) => {
    const photosList =
      Array.isArray(task.photos) && task.photos.length > 0
        ? task.photos
        : task.image
          ? [task.image]
          : [];
    if (photosList.length === 0) return;
    setGalleryPhotos(photosList);
    setGalleryIndex(photoIndex || 0);
    setGalleryOpen(true);
  };

  const handleCardClick = (task) => {
    // Используем task.type (из БД) — приоритет над config.modalType
    // Это позволяет в одном хабе иметь задачи разных типов (arrival и receipt)
    const modalType = task.type || config.modalType || config.id;
    
    openModal(task, modalType, {
      onTake: takeTask,
      onComplete: completeTask,
      onDecline: declineTask,
      onReassign: reassignTask,
      onDelete: deleteTask,
      onEdit: updateTask,
      onUploadPhotos: uploadPhotos,
      onRefresh: refresh,
      onPhotoUploadStart: handlePhotoUploadStart,
      onPhotoUploadComplete: handlePhotoUploadComplete,
    });
  };

  const handlePhotoUploadStart = () => setIsPhotosUploading(true);
  const handlePhotoUploadComplete = () => setIsPhotosUploading(false);

  const handleCreateSubmit = async (values, photos) => {
    await createTask(values, photos);
    setShowCreateModal(false);
  };

  // Формируем поля формы из конфигурации
  const formFields = config.formFields || [];
  const supportsErrorsFilter = config.id === 'regions' || config.id === 'spb';

  const statusTabs = useMemo(
    () => [
      { value: 'active', label: 'Активные', count: counts?.active },
      { value: 'new', label: 'Новые', count: counts?.new },
      { value: 'in_progress', label: 'В работе', count: counts?.in_progress, tone: 'warning' },
      { value: 'completed', label: 'Выполненные', count: counts?.completed, tone: 'success' },
      { value: 'all', label: 'Все', count: counts?.all },
    ],
    [counts]
  );

  const quickFilters = useMemo(() => {
    const list = [
      {
        key: 'onlyMine',
        label: 'Мои',
        active: filters.onlyMine,
        count: counts?.mine,
        icon: UserCheck,
        tone: 'primary',
      },
      {
        key: 'overdue',
        label: 'Просроченные',
        active: filters.overdue,
        count: counts?.overdue,
        icon: Clock,
        tone: 'danger',
      },
    ];

    if (supportsErrorsFilter) {
      list.push({
        key: 'withErrors',
        label: 'С ошибками',
        active: filters.withErrors,
        count: counts?.with_errors,
        icon: AlertTriangle,
        tone: 'danger',
      });
    }

    return list;
  }, [filters.onlyMine, filters.overdue, filters.withErrors, counts, supportsErrorsFilter]);

  return (
    <div className="hub-page">
      <div className="hub-content">
        <HubHeader
          title={config.title}
          onCreate={hideCreateButton ? null : () => setShowCreateModal(true)}
          onBack={handleBack}
          isConnected={sse?.isConnected}
          onSearch={handleSearch}
          searchPlaceholder={`Поиск по ${config.title.toLowerCase()}...`}
          customButton={customHeaderButton}
        />

        <HubFilterBar
          statusTabs={statusTabs}
          activeStatus={filters.status}
          onStatusChange={(value) => setFilter('status', value)}
          quickFilters={quickFilters}
          onToggleQuickFilter={toggleFilter}
          hasActiveFilters={hasActiveFilters}
          onReset={resetFilters}
        />

        {loading && tasks.length === 0 ? (
          <p>Загрузка...</p>
        ) : tasks.length === 0 ? (
          <div className="hub-empty-state">
            <p className="hub-empty-title">
              {searchQuery || hasActiveFilters
                ? 'По выбранным фильтрам задач не найдено'
                : filters.status === 'active'
                  ? 'Все задачи выполнены 🎉'
                  : 'Нет задач'}
            </p>
            {hasActiveFilters && (
              <button
                type="button"
                className="hub-empty-reset-btn"
                onClick={resetFilters}
              >
                Сбросить фильтры
              </button>
            )}
          </div>
        ) : (
          <>
            <div className="hub-tasks-grid">
              {tasks.map((task) => (
                <TaskCard
                  key={task.id}
                  task={task}
                  currentUser={user}
                  onTake={() => takeTask(task.id)}
                  onComplete={() => completeTask(task.id)}
                  onDecline={() => declineTask(task.id)}
                  onReassign={() => reassignTask(task.id)}
                  onClick={handleCardClick}
                  onPhotoClick={(photoIndex) => handlePhotoClick(task, photoIndex)}
                  onEdit={handleEditTask} // ← открывает HubTaskEditModal
                  onDelete={() => {
                    if (confirm(`Удалить задачу от "${task.supplier || task.title}"?`)) {
                      deleteTask(task.id);
                    }
                  }}
                />
              ))}
            </div>

            {hasNext && (
              <div className="hub-load-more-wrapper">
                <button
                  className="hub-load-more-btn"
                  onClick={loadMore}
                  disabled={loadingMore}
                >
                  {loadingMore ? 'Загрузка...' : 'Показать еще'}
                </button>
                <span className="hub-load-more-info">
                  Показано {tasks.length} задач
                </span>
              </div>
            )}
          </>
        )}
      </div>

      <HubTaskFormModal
        isOpen={showCreateModal}
        onClose={() => setShowCreateModal(false)}
        onSubmit={handleCreateSubmit}
        title={`➕ ${config.title}`}
        fields={formFields}
        initialValues={{}}
        initialPhotos={[]}
        submitLabel="Создать"
        isSubmitting={taskLoading}
        isPhotosUploading={isPhotosUploading}
        onPhotoUploadStart={handlePhotoUploadStart}
        onPhotoUploadComplete={handlePhotoUploadComplete}
      />

      <HubTaskEditModal
        isOpen={showEditModal}
        onClose={() => {
          setShowEditModal(false);
          setEditingTask(null);
        }}
        onSubmit={handleEditSubmit}
        task={editingTask}
        fields={formFields}
        isSubmitting={taskLoading}
        isPhotosUploading={isPhotosUploading}
        onPhotoUploadStart={handlePhotoUploadStart}
        onPhotoUploadComplete={handlePhotoUploadComplete}
      />

      <ImageGallery
        photos={galleryPhotos}
        isOpen={galleryOpen}
        onClose={() => setGalleryOpen(false)}
        initialIndex={galleryIndex}
      />
    </div>
  );
}

export default HubPage;
