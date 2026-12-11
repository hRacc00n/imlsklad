import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { useModal } from '../contexts/ModalContext';
import FormattedText from '../components/common/FormattedText';
import NewsFormModal from '../components/news/NewsFormModal';
import './NewsHub.css';

function NewsHub() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { openModal } = useModal();
  const [news, setNews] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showFormModal, setShowFormModal] = useState(false);
  const [editingNews, setEditingNews] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const isAdmin = user?.role === 'admin';

  const loadNews = async () => {
    try {
      const response = await fetch('/api/calendar/news', { credentials: 'include' });
      const data = await response.json();
      setNews(Array.isArray(data) ? data : []);
      setLoading(false);
    } catch (err) {
      console.error('Ошибка загрузки новостей:', err);
      setLoading(false);
    }
  };

  useEffect(() => {
    loadNews();
  }, []);

  useEffect(() => {
    const handleSSEEvent = (event) => {
      const data = event.detail;
      if (
        data?.type === 'news_created' ||
        data?.type === 'news_updated' ||
        data?.type === 'news_hidden' ||
        data?.type === 'news_deleted'
      ) {
        loadNews();
      }
    };

    window.addEventListener('sse-message', handleSSEEvent);
    return () => window.removeEventListener('sse-message', handleSSEEvent);
  }, []);

  const handleBack = () => navigate('/');

  const handleOpenCreate = () => {
    setEditingNews(null);
    setShowFormModal(true);
  };

  const handleOpenEdit = (e, newsItem) => {
    e.stopPropagation();
    if (!isAdmin && newsItem.author !== user?.name) return;
    setEditingNews(newsItem);
    setShowFormModal(true);
  };

  const handleSaveNews = async (values) => {
    setIsSubmitting(true);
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
        setShowFormModal(false);
        setEditingNews(null);
        loadNews();
      } else {
        alert(data.message || (isEdit ? 'Ошибка при сохранении новости' : 'Ошибка при создании новости'));
      }
    } catch (err) {
      console.error('Ошибка сохранения новости:', err);
      alert('Ошибка при сохранении новости');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleHide = async (e, newsId, isHidden) => {
    e.stopPropagation();
    if (!isAdmin) return;
    try {
      const response = await fetch(`/api/calendar/news/${newsId}/hide`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          author: user?.name,
          is_hidden: isHidden,
        }),
      });
      const data = await response.json();
      if (data.success) {
        loadNews();
      }
    } catch (err) {
      console.error('Ошибка скрытия новости:', err);
    }
  };

  const handleDelete = async (e, newsItem) => {
    e.stopPropagation();
    if (!isAdmin && newsItem.author !== user?.name) return;
    if (!confirm('Удалить новость?')) return;
    try {
      const response = await fetch(`/api/calendar/news/${newsItem.id}`, {
        method: 'DELETE',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ author: user?.name }),
      });
      const data = await response.json();
      if (data.success) {
        loadNews();
      }
    } catch (err) {
      console.error('Ошибка удаления новости:', err);
    }
  };

  const handleNewsClick = (newsItem) => {
    openModal(newsItem, 'news');
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    if (Number.isNaN(date.getTime())) return String(dateStr);
    return date.toLocaleDateString('ru-RU', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    });
  };

  const isNewsActive = (newsItem) => {
    if (newsItem.is_hidden) return false;
    const now = new Date();
    const todayStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
    const fromStr = (newsItem.show_from || '').slice(0, 10);
    const toStr = (newsItem.show_to || '').slice(0, 10);
    return todayStr >= fromStr && todayStr <= toStr;
  };

  return (
    <div className="news-hub">
      <div className="news-hub-header">
        <h1>📰 Новости</h1>
        <div className="news-hub-actions">
          <button className="news-hub-btn-create" onClick={handleOpenCreate}>
            ➕ Создать новость
          </button>
          <button className="news-hub-btn-back" onClick={handleBack}>
            ← Назад
          </button>
        </div>
      </div>

      {loading ? (
        <p className="news-hub-loading">Загрузка...</p>
      ) : news.length === 0 ? (
        <div className="news-hub-empty">
          <p>📰 Нет новостей</p>
          <p className="news-hub-empty-hint">Создайте первую новость, нажав кнопку "Создать новость"</p>
        </div>
      ) : (
        <div className="news-hub-grid">
          {news.map(item => (
            <div
              key={item.id}
              className={`news-card ${item.is_hidden ? 'news-card-hidden' : ''}`}
              onClick={() => handleNewsClick(item)}
            >
              <div className="news-card-header">
                <h3 className="news-card-title">{item.title}</h3>
                <div className="news-card-badge">
                  {item.is_hidden ? (
                    <span className="badge-hidden">Скрыта</span>
                  ) : isNewsActive(item) ? (
                    <span className="badge-active">Активна</span>
                  ) : (
                    <span className="badge-inactive">Неактивна</span>
                  )}
                </div>
              </div>

              <div className="news-card-meta">
                <span className="news-card-author">✍️ {item.author}</span>
                <span className="news-card-date">📅 {formatDate(item.event_date)}</span>
                <span className="news-card-period">
                  Показ: {formatDate(item.show_from)} — {formatDate(item.show_to)}
                </span>
              </div>

              <div className="news-card-content">
                <FormattedText text={item.content} compact maxLength={220} />
              </div>

              <div className="news-card-actions">
                {(isAdmin || item.author === user?.name) && (
                  <button
                    className="news-card-btn-edit"
                    onClick={(e) => handleOpenEdit(e, item)}
                  >
                    ✏️ Редактировать
                  </button>
                )}
                {isAdmin && (
                  <button
                    className="news-card-btn-hide"
                    onClick={(e) => handleHide(e, item.id, !item.is_hidden)}
                  >
                    {item.is_hidden ? '👁️ Показать' : '🙈 Скрыть'}
                  </button>
                )}
                {(isAdmin || item.author === user?.name) && (
                  <button
                    className="news-card-btn-delete"
                    onClick={(e) => handleDelete(e, item)}
                  >
                    🗑️ Удалить
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Модалка создания/редактирования новости */}
      <NewsFormModal
        isOpen={showFormModal}
        onClose={() => {
          setShowFormModal(false);
          setEditingNews(null);
        }}
        onSubmit={handleSaveNews}
        currentUser={user}
        isSubmitting={isSubmitting}
        initialNews={editingNews}
      />
    </div>
  );
}

export default NewsHub;
