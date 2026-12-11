import { useState, useEffect } from 'react';
import RichTextEditor from '../common/RichTextEditor';
import './NewsFormModal.css';

function normalizeDateForInput(dateStr) {
  if (!dateStr) return '';
  const str = String(dateStr).trim();
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(str)) {
    return str.slice(0, 16);
  }
  if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}/.test(str)) {
    return str.slice(0, 16).replace(' ', 'T');
  }
  if (/^\d{4}-\d{2}-\d{2}$/.test(str)) {
    return `${str}T09:00`;
  }
  const date = new Date(str);
  if (Number.isNaN(date.getTime())) return '';
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  const hours = String(date.getHours()).padStart(2, '0');
  const minutes = String(date.getMinutes()).padStart(2, '0');
  return `${year}-${month}-${day}T${hours}:${minutes}`;
}

function NewsFormModal({
  isOpen,
  onClose,
  onSubmit,
  currentUser,
  isSubmitting = false,
  initialNews = null,
}) {
  const isEditMode = Boolean(initialNews?.id);

  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [eventDate, setEventDate] = useState('');
  const [showFrom, setShowFrom] = useState('');
  const [showTo, setShowTo] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (isOpen) {
      setError('');
      if (initialNews?.id) {
        setTitle(initialNews.title || '');
        setContent(initialNews.content || '');
        setEventDate(normalizeDateForInput(initialNews.event_date || initialNews.date));
        setShowFrom(normalizeDateForInput(initialNews.show_from || initialNews.event_date || initialNews.date));
        setShowTo(normalizeDateForInput(initialNews.show_to || initialNews.event_date || initialNews.date));
      } else {
        setTitle('');
        setContent('');
        setEventDate('');
        setShowFrom('');
        setShowTo('');
      }
    }
  }, [isOpen, initialNews]);

  if (!isOpen) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    setError('');

    if (!title.trim()) {
      setError('Укажите заголовок новости');
      return;
    }
    if (!content.trim()) {
      setError('Укажите текст новости');
      return;
    }
    if (!eventDate) {
      setError('Укажите дату события');
      return;
    }
    if (!showFrom || !showTo) {
      setError('Укажите период показа');
      return;
    }
    if (showFrom > showTo) {
      setError('Дата начала показа не может быть позже даты окончания');
      return;
    }

    onSubmit({
      title: title.trim(),
      content: content.trim(),
      event_date: eventDate,
      show_from: showFrom,
      show_to: showTo,
      author: currentUser?.name,
    });
  };

  return (
    <div className="news-modal-overlay" onClick={onClose}>
      <div className="news-modal-content" onClick={(e) => e.stopPropagation()}>
        <button className="news-modal-close" onClick={onClose}>✕</button>
        <h2>{isEditMode ? '✏️ Редактировать новость' : '📰 Создать новость'}</h2>

        <form onSubmit={handleSubmit}>
          <div className="news-form-group">
            <label>Заголовок *</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Введите заголовок новости"
              required
              disabled={isSubmitting}
            />
          </div>

          <div className="news-form-group">
            <label>Текст новости *</label>
            <RichTextEditor
              value={content}
              onChange={setContent}
              placeholder="Введите текст новости... Enter — перенос строки"
              rows={6}
              disabled={isSubmitting}
            />
          </div>

          <div className="news-form-group">
            <label>Дата события *</label>
            <input
              type="datetime-local"
              value={eventDate}
              onChange={(e) => setEventDate(e.target.value)}
              required
              disabled={isSubmitting}
            />
          </div>

          <div className="news-form-row">
            <div className="news-form-group">
              <label>Показывать с *</label>
              <input
                type="datetime-local"
                value={showFrom}
                onChange={(e) => setShowFrom(e.target.value)}
                required
                disabled={isSubmitting}
              />
            </div>
            <div className="news-form-group">
              <label>Показывать по *</label>
              <input
                type="datetime-local"
                value={showTo}
                onChange={(e) => setShowTo(e.target.value)}
                required
                disabled={isSubmitting}
              />
            </div>
          </div>

          {error && <div className="news-form-error">{error}</div>}

          <div className="news-form-actions">
            <button
              type="button"
              className="news-form-cancel"
              onClick={onClose}
              disabled={isSubmitting}
            >
              Отмена
            </button>
            <button
              type="submit"
              className="news-form-submit"
              disabled={isSubmitting}
            >
              {isSubmitting
                ? (isEditMode ? 'Сохранение...' : 'Создание...')
                : (isEditMode ? '💾 Сохранить изменения' : '📰 Создать новость')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default NewsFormModal;
