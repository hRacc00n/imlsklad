import FormattedText from '../common/FormattedText';
import './PersonalTaskCard.css';

function PersonalTaskCard({ task, currentUser, onClick, onComplete, onEdit, onDelete }) {
  const {
    id,
    title,
    description,
    author,
    assigned_to = [],
    status,
    items_count = 0,
    completed_items_count = 0,
    comments_count = 0,
    created_at,
    due_date,
    is_overdue = false,
    priority = 'medium',
  } = task;

  const isAuthor = currentUser?.name === author;
  const isAdmin = currentUser?.role === 'admin';
  const isAssigned = assigned_to.includes(currentUser?.name);
  const isCompleted = status === 'completed';
  const hasItems = items_count > 0;
  const allItemsCompleted = hasItems && completed_items_count === items_count;

  const isActuallyCompleted = isCompleted || (hasItems && allItemsCompleted);

  const getStatusLabel = () => {
    if (isActuallyCompleted) return { label: '✅ Выполнена', class: 'status-completed' };
    return { label: '🔄 В работе', class: 'status-active' };
  };

  const statusInfo = getStatusLabel();

  const handleComplete = (e) => {
    e.stopPropagation();
    if (onComplete && !hasItems) {
      onComplete(id);
    }
  };

  const handleEdit = (e) => {
    e.stopPropagation();
    if (onEdit) onEdit(task);
  };

  const handleDelete = (e) => {
    e.stopPropagation();
    if (onDelete) onDelete(id);
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    return dateStr;
  };

  const canComplete = !isActuallyCompleted && !hasItems && (isAuthor || isAssigned);
  const canEdit = (isAuthor || isAdmin) && Boolean(onEdit);
  const canDelete = isAuthor || isAdmin;

  const getPriorityColor = () => {
    switch (priority) {
      case 'high': return 'priority-high';
      case 'medium': return 'priority-medium';
      case 'low': return 'priority-low';
      default: return 'priority-medium';
    }
  };

  const getPriorityLabel = () => {
    switch (priority) {
      case 'high': return 'Высокий';
      case 'medium': return 'Средний';
      case 'low': return 'Низкий';
      default: return 'Средний';
    }
  };

  return (
    <div className="personal-task-card" onClick={() => onClick && onClick(task)}>
      <div className={`personal-task-status-bar ${statusInfo.class}`}>
        <span>{statusInfo.label}</span>
        <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
          {canEdit && (
            <button
              className="personal-task-delete-btn"
              onClick={handleEdit}
              title="Редактировать задачу"
            >
              ✏️
            </button>
          )}
          {canDelete && (
            <button
              className="personal-task-delete-btn"
              onClick={handleDelete}
              title="Удалить задачу"
            >
              🗑️
            </button>
          )}
        </div>
      </div>

      <div className="personal-task-card-body">
        <div className="personal-task-card-header">
          <h3 className="personal-task-title">{title}</h3>
          <span className="personal-task-date">🕐 {formatDate(created_at)}</span>
        </div>

        <div className="personal-task-meta">
          <span className="personal-task-author">👤 {author}</span>
          {assigned_to.length > 0 && (
            <span className="personal-task-assigned">
              👥 {assigned_to.join(', ')}
            </span>
          )}
        </div>

        <div className="personal-task-due">
          {due_date && (
            <span className={`personal-task-due-date ${is_overdue && !isActuallyCompleted ? 'overdue' : ''}`}>
              📅 {formatDate(due_date)}
              {is_overdue && !isActuallyCompleted && ' ⚠️ Просрочена'}
            </span>
          )}
          <span className={`personal-task-priority ${getPriorityColor()}`}>
            {getPriorityLabel()}
          </span>
        </div>

        {description && (
          <div className="personal-task-description">
            <FormattedText text={description} compact maxLength={200} />
          </div>
        )}

        <div className="personal-task-footer">
          <div className="personal-task-stats">
            {hasItems && (
              <span className="personal-task-items">
                📋 {completed_items_count}/{items_count}
              </span>
            )}
            {comments_count > 0 && (
              <span className="personal-task-comments">
                💬 {comments_count}
              </span>
            )}
          </div>

          <div className="personal-task-actions">
            {canComplete && (
              <button
                className="personal-task-complete-btn"
                onClick={handleComplete}
              >
                ✅ Выполнить
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default PersonalTaskCard;
