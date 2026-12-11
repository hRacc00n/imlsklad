import { useState, useEffect } from 'react';
import FileUploader from '../common/FileUploader';
import RichTextEditor from '../common/RichTextEditor';
import './PersonalTaskFormModal.css';

function toDateTimeLocal(dateStr) {
  if (!dateStr) return '';
  const str = String(dateStr).trim();
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(str)) {
    return str.slice(0, 16);
  }
  if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}/.test(str)) {
    return str.slice(0, 16).replace(' ', 'T');
  }
  if (/^\d{4}-\d{2}-\d{2}$/.test(str)) {
    return `${str}T18:00`;
  }
  // Формат DD.MM.YYYY HH:MM или DD.MM.YYYY
  const ruMatch = str.match(/^(\d{2})\.(\d{2})\.(\d{4})(?:\s+(\d{2}):(\d{2}))?/);
  if (ruMatch) {
    const [, dd, mm, yyyy, hh = '18', min = '00'] = ruMatch;
    return `${yyyy}-${mm}-${dd}T${hh}:${min}`;
  }
  const parsed = new Date(str);
  if (Number.isNaN(parsed.getTime())) return '';
  const y = parsed.getFullYear();
  const m = String(parsed.getMonth() + 1).padStart(2, '0');
  const d = String(parsed.getDate()).padStart(2, '0');
  const h = String(parsed.getHours()).padStart(2, '0');
  const mi = String(parsed.getMinutes()).padStart(2, '0');
  return `${y}-${m}-${d}T${h}:${mi}`;
}

function PersonalTaskFormModal({
  isOpen,
  onClose,
  onSubmit,
  currentUser,
  isSubmitting = false,
  initialTask = null,
}) {
  const isEditMode = Boolean(initialTask?.id);

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [assignedTo, setAssignedTo] = useState([]);
  const [items, setItems] = useState([]);
  const [newItem, setNewItem] = useState('');
  const [existingFiles, setExistingFiles] = useState([]);
  const [newFiles, setNewFiles] = useState([]);
  const [users, setUsers] = useState([]);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [dueDate, setDueDate] = useState('');
  const [showOnlyOnDay, setShowOnlyOnDay] = useState(false);
  const [priority, setPriority] = useState('medium');
  const [error, setError] = useState('');

  useEffect(() => {
    if (isOpen) {
      loadUsers();
      setError('');
      setNewItem('');
      setNewFiles([]);

      if (initialTask?.id) {
        setTitle(initialTask.title || '');
        setDescription(initialTask.description || '');
        setAssignedTo(Array.isArray(initialTask.assigned_to) ? initialTask.assigned_to : []);
        setItems(
          Array.isArray(initialTask.items)
            ? initialTask.items.map((item) =>
                typeof item === 'string'
                  ? { text: item, is_completed: false }
                  : {
                      id: item.id,
                      text: item.text || '',
                      is_completed: Boolean(item.is_completed),
                    }
              )
            : []
        );
        setExistingFiles(Array.isArray(initialTask.files) ? initialTask.files : []);
        setDueDate(toDateTimeLocal(initialTask.due_date));
        setShowOnlyOnDay(Boolean(initialTask.show_only_on_day));
        setPriority(initialTask.priority || 'medium');
      } else {
        setTitle('');
        setDescription('');
        setAssignedTo([]);
        setItems([]);
        setExistingFiles([]);
        setDueDate('');
        setShowOnlyOnDay(false);
        setPriority('medium');
      }
    }
  }, [isOpen, initialTask]);

  const loadUsers = async () => {
    setLoadingUsers(true);
    try {
      const response = await fetch('/api/users', { credentials: 'include' });
      const data = await response.json();
      setUsers(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Ошибка загрузки пользователей:', err);
    } finally {
      setLoadingUsers(false);
    }
  };

  if (!isOpen) return null;

  const handleAddItem = () => {
    if (newItem.trim()) {
      setItems([...items, { text: newItem.trim(), is_completed: false }]);
      setNewItem('');
    }
  };

  const handleRemoveItem = (index) => {
    setItems(items.filter((_, i) => i !== index));
  };

  const handleItemKeyDown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      handleAddItem();
    }
  };

  const handleUserToggle = (userName) => {
    if (assignedTo.includes(userName)) {
      setAssignedTo(assignedTo.filter((u) => u !== userName));
    } else {
      setAssignedTo([...assignedTo, userName]);
    }
  };

  const allFiles = [...existingFiles, ...newFiles];

  const handleRemoveFile = (isExisting, index) => {
    if (isExisting) {
      setExistingFiles((prev) => prev.filter((_, i) => i !== index));
    } else {
      setNewFiles((prev) => prev.filter((_, i) => i !== index));
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    setError('');
    if (!title.trim()) {
      setError('Введите название задачи');
      return;
    }

    const preparedItems = isEditMode
      ? items
          .filter((item) => item.text && item.text.trim())
          .map((item) =>
            item.id !== undefined
              ? { id: item.id, text: item.text.trim() }
              : { text: item.text.trim() }
          )
      : items
          .map((item) => (typeof item === 'string' ? item.trim() : item.text.trim()))
          .filter(Boolean);

    onSubmit(
      {
        title: title.trim(),
        description: description.trim(),
        assigned_to: assignedTo,
        items: preparedItems,
        due_date: dueDate || null,
        show_only_on_day: showOnlyOnDay,
        priority: priority,
      },
      allFiles
    );
  };

  return (
    <div className="personal-task-form-overlay" onClick={onClose}>
      <div className="personal-task-form-content" onClick={(e) => e.stopPropagation()}>
        <button className="personal-task-form-close" onClick={onClose}>✕</button>

        <h2>{isEditMode ? '✏️ Редактировать задачу' : '📋 Создать задачу'}</h2>

        <form onSubmit={handleSubmit}>
          <div className="personal-task-form-field">
            <label>Название задачи *</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Введите название задачи"
              required
              disabled={isSubmitting}
            />
          </div>

          <div className="personal-task-form-field">
            <label>Описание</label>
            <RichTextEditor
              value={description}
              onChange={setDescription}
              placeholder="Опишите задачу... Enter — перенос строки"
              rows={4}
              disabled={isSubmitting}
            />
          </div>

          <div className="personal-task-form-field">
            <label>Исполнители</label>
            <div className="personal-task-users-list">
              {loadingUsers ? (
                <span>Загрузка пользователей...</span>
              ) : (
                users.map((user) => (
                  <label key={user.id} className="personal-task-user-checkbox">
                    <input
                      type="checkbox"
                      checked={assignedTo.includes(user.name)}
                      onChange={() => handleUserToggle(user.name)}
                      disabled={isSubmitting}
                    />
                    <span>{user.name}</span>
                  </label>
                ))
              )}
            </div>
            <small className="personal-task-form-hint">
              Если не выбраны исполнители, вы будете исполнителем
            </small>
          </div>

          <div className="personal-task-form-field">
            <label>Подпункты (чекбоксы)</label>
            <div className="personal-task-items-input">
              <input
                type="text"
                value={newItem}
                onChange={(e) => setNewItem(e.target.value)}
                onKeyDown={handleItemKeyDown}
                placeholder="Введите подпункт и нажмите Enter"
                disabled={isSubmitting}
              />
              <button
                type="button"
                onClick={handleAddItem}
                disabled={!newItem.trim() || isSubmitting}
              >
                Добавить
              </button>
            </div>
            {items.length > 0 && (
              <div className="personal-task-items-list">
                {items.map((item, index) => (
                  <div key={item.id ?? `new-${index}`} className="personal-task-item-tag">
                    <span>{item.is_completed ? '☑️' : '☐'} {item.text}</span>
                    <button
                      type="button"
                      onClick={() => handleRemoveItem(index)}
                      disabled={isSubmitting}
                      title="Удалить подпункт"
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="personal-task-form-field">
            <label>Файлы</label>
            <FileUploader
              onFilesChange={setNewFiles}
              existingFiles={[]}
            />
          </div>

          {allFiles.length > 0 && (
            <div className="personal-task-form-files-preview">
              <label>Прикреплённые файлы:</label>
              <div className="personal-task-form-files-list">
                {existingFiles.map((file, index) => (
                  <div key={`existing-${index}`} className="personal-task-form-file-item">
                    <span className="file-icon">📎</span>
                    <span className="file-name">{file.name}</span>
                    {file.size ? (
                      <span className="file-size">{(file.size / 1024).toFixed(1)} KB</span>
                    ) : null}
                    <button
                      type="button"
                      className="file-remove-btn"
                      onClick={() => handleRemoveFile(true, index)}
                      disabled={isSubmitting}
                      title="Удалить файл"
                    >
                      ✕
                    </button>
                  </div>
                ))}
                {newFiles.map((file, index) => (
                  <div key={`new-file-${index}`} className="personal-task-form-file-item">
                    <span className="file-icon">📎</span>
                    <span className="file-name">{file.name}</span>
                    {file.size ? (
                      <span className="file-size">{(file.size / 1024).toFixed(1)} KB</span>
                    ) : null}
                    <button
                      type="button"
                      className="file-remove-btn"
                      onClick={() => handleRemoveFile(false, index)}
                      disabled={isSubmitting}
                      title="Удалить файл"
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="personal-task-form-field">
            <label>Срок выполнения</label>
            <input
              type="datetime-local"
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
              disabled={isSubmitting}
            />
            <small className="personal-task-form-hint">
              Если не указано время, срок считается до конца дня
            </small>
          </div>

          <div className="personal-task-form-field personal-task-form-checkbox">
            <label>
              <input
                type="checkbox"
                checked={showOnlyOnDay}
                onChange={(e) => setShowOnlyOnDay(e.target.checked)}
                disabled={isSubmitting}
              />
              Показывать только в день события
            </label>
            <small className="personal-task-form-hint">
              Если включено, задача появится в календаре только в день срока выполнения
            </small>
          </div>

          <div className="personal-task-form-field">
            <label>Приоритет</label>
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              disabled={isSubmitting}
            >
              <option value="low">Низкий</option>
              <option value="medium">Средний</option>
              <option value="high">Высокий</option>
            </select>
          </div>

          {error && <div className="news-form-error">{error}</div>}

          <div className="personal-task-form-actions">
            <button
              type="button"
              className="personal-task-form-cancel"
              onClick={onClose}
              disabled={isSubmitting}
            >
              Отмена
            </button>
            <button
              type="submit"
              className="personal-task-form-submit"
              disabled={isSubmitting}
            >
              {isSubmitting
                ? (isEditMode ? 'Сохранение...' : 'Создание...')
                : (isEditMode ? '💾 Сохранить изменения' : '📋 Создать задачу')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default PersonalTaskFormModal;
