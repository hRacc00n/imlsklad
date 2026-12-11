import { useState, useEffect } from 'react';
import PhotoUploader from '../common/PhotoUploader';
import ImageGallery from '../common/ImageGallery';
import FormattedText from '../common/FormattedText';
import RichTextEditor from '../common/RichTextEditor';
import './GalleryModal.css';

function GalleryModal({
  isOpen,
  album,
  onClose,
  onUpdate,
  onAddComment,
  currentUser,
  userRole,
  comments = [],
  onCommentEdit,
  onCommentDelete,
  isSubmitting = false,
}) {
  const [city, setCity] = useState('');
  const [description, setDescription] = useState('');
  const [isEditingCard, setIsEditingCard] = useState(false);
  const [editError, setEditError] = useState('');
  const [isSavingCard, setIsSavingCard] = useState(false);

  const [newPhotos, setNewPhotos] = useState([]);
  const [isAddingPhotos, setIsAddingPhotos] = useState(false);
  const [galleryOpen, setGalleryOpen] = useState(false);
  const [galleryIndex, setGalleryIndex] = useState(0);
  const [commentText, setCommentText] = useState('');
  const [editingCommentId, setEditingCommentId] = useState(null);
  const [editingCommentText, setEditingCommentText] = useState('');
  const [isSubmittingComment, setIsSubmittingComment] = useState(false);

  useEffect(() => {
    if (album) {
      setCity(album.city || '');
      setDescription(album.description || '');
      setNewPhotos([]);
      setIsEditingCard(false);
      setEditError('');
    }
  }, [album]);

  if (!isOpen || !album) return null;

  const canEdit = currentUser?.name === album.author || userRole === 'admin';

  const handleSaveCardDetails = async () => {
    const trimmedCity = city.trim();
    if (!trimmedCity) {
      setEditError('Укажите наименование карточки');
      return;
    }

    setEditError('');
    setIsSavingCard(true);
    try {
      await onUpdate(album.id, {
        city: trimmedCity,
        description,
        photos: [],
        author: currentUser?.name,
      });
      setIsEditingCard(false);
    } finally {
      setIsSavingCard(false);
    }
  };

  const handleCancelEditCard = () => {
    setCity(album.city || '');
    setDescription(album.description || '');
    setEditError('');
    setIsEditingCard(false);
  };

  const handleSavePhotos = async () => {
    if (newPhotos.length === 0) {
      return;
    }

    await onUpdate(album.id, {
      photos: newPhotos,
      author: currentUser?.name,
    });

    setNewPhotos([]);
    setIsAddingPhotos(false);

    window.dispatchEvent(new CustomEvent('sse-message', {
      detail: {
        type: 'gallery_updated',
        data: {
          action: 'updated',
          album_id: album.id,
        },
      },
    }));
  };

  const handlePhotoClick = (index) => {
    setGalleryIndex(index);
    setGalleryOpen(true);
  };

  const handleSendComment = async () => {
    if (!commentText.trim()) return;
    setIsSubmittingComment(true);
    try {
      await onAddComment(album.id, commentText.trim());
      setCommentText('');
    } finally {
      setIsSubmittingComment(false);
    }
  };

  const handleEditComment = (commentId, newText) => {
    onCommentEdit(commentId, newText);
    setEditingCommentId(null);
    setEditingCommentText('');
  };

  const handleDeleteComment = (commentId) => {
    if (confirm('Удалить комментарий?')) {
      onCommentDelete(commentId);
    }
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    if (Number.isNaN(date.getTime())) return String(dateStr);
    return date.toLocaleString('ru-RU', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const allPhotos = album.photos || [];

  return (
    <div className="gallery-modal-overlay" onClick={onClose}>
      <div className="gallery-modal-content" onClick={(e) => e.stopPropagation()}>
        <button className="gallery-modal-close" onClick={onClose}>✕</button>

        <div className="gallery-modal-body">
          {/* Заголовок и редактирование наименования/описания */}
          <div className="gallery-modal-header">
            {isEditingCard ? (
              <div className="gallery-modal-edit-form">
                <div className="gallery-modal-edit-field">
                  <label>Наименование карточки *</label>
                  <input
                    type="text"
                    value={city}
                    onChange={(e) => {
                      setCity(e.target.value);
                      setEditError('');
                    }}
                    placeholder="Например: Москва, Склад №2..."
                    disabled={isSavingCard}
                  />
                </div>
                <div className="gallery-modal-edit-field">
                  <label>Описание</label>
                  <RichTextEditor
                    value={description}
                    onChange={setDescription}
                    placeholder="Описание отгрузки... Enter — перенос строки"
                    rows={3}
                    compact
                    disabled={isSavingCard}
                  />
                </div>
                {editError && <div className="gallery-modal-edit-error">{editError}</div>}
                <div className="gallery-modal-edit-actions">
                  <button
                    type="button"
                    className="gallery-modal-edit-cancel"
                    onClick={handleCancelEditCard}
                    disabled={isSavingCard}
                  >
                    Отмена
                  </button>
                  <button
                    type="button"
                    className="gallery-modal-edit-save"
                    onClick={handleSaveCardDetails}
                    disabled={isSavingCard}
                  >
                    {isSavingCard ? 'Сохранение...' : '💾 Сохранить'}
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="gallery-modal-title-row">
                  <h2>{album.city}</h2>
                  {canEdit && (
                    <button
                      type="button"
                      className="gallery-modal-edit-card-btn"
                      onClick={() => setIsEditingCard(true)}
                      title="Редактировать наименование и описание"
                    >
                      ✏️ Редактировать
                    </button>
                  )}
                </div>
                <div className="gallery-modal-meta">
                  <span>📅 {formatDate(album.date)}</span>
                  <span>👤 {album.author}</span>
                  <span>📸 {album.photos_count || allPhotos.length || 0} фото</span>
                </div>
              </>
            )}
          </div>

          {/* Фотографии */}
          <div className="gallery-modal-photos">
            {allPhotos.length > 0 ? (
              <div className="gallery-modal-photos-grid">
                {allPhotos.map((photo, index) => (
                  <div
                    key={index}
                    className="gallery-modal-photo-item"
                    onClick={() => handlePhotoClick(index)}
                  >
                    <img src={photo} alt={`Фото ${index + 1}`} />
                  </div>
                ))}
              </div>
            ) : (
              <div className="gallery-modal-no-photos">
                <p>📷 Нет фотографий</p>
              </div>
            )}
          </div>

          {/* Добавление фото (доступно всем пользователям) */}
          <div className="gallery-modal-add-photos">
            <button
              className="gallery-modal-add-photos-btn"
              onClick={() => setIsAddingPhotos(!isAddingPhotos)}
            >
              {isAddingPhotos ? '✕ Скрыть' : '➕ Добавить фотографии'}
            </button>

            {isAddingPhotos && (
              <div className="gallery-modal-photo-uploader">
                <PhotoUploader
                  onPhotosChange={setNewPhotos}
                  existingPhotos={[]}
                />
                {newPhotos.length > 0 && (
                  <button
                    className="gallery-modal-save-btn"
                    onClick={handleSavePhotos}
                    disabled={isSubmitting}
                  >
                    {isSubmitting ? 'Сохранение...' : '💾 Сохранить фото'}
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Описание */}
          {!isEditingCard && album.description && (
            <div className="gallery-modal-description">
              <FormattedText text={album.description} />
            </div>
          )}

          {/* Комментарии */}
          <div className="gallery-modal-comments">
            <h4>💬 Комментарии ({comments.length})</h4>

            {comments.length === 0 ? (
              <p className="gallery-modal-no-comments">Нет комментариев</p>
            ) : (
              <div className="gallery-modal-comments-list">
                {comments.map((comment) => (
                  <div key={comment.id} className="gallery-modal-comment">
                    <div className="gallery-modal-comment-header">
                      <span className="gallery-modal-comment-author">
                        {comment.author}
                      </span>
                      <span className="gallery-modal-comment-date">
                        {formatDate(comment.created_at)}
                        {comment.is_edited && ' (ред.)'}
                      </span>
                    </div>

                    {editingCommentId === comment.id ? (
                      <div className="gallery-modal-comment-edit">
                        <RichTextEditor
                          value={editingCommentText}
                          onChange={setEditingCommentText}
                          placeholder="Редактировать комментарий... Enter — перенос строки"
                          rows={3}
                          compact
                          onSubmitShortcut={() => {
                            if (editingCommentText.trim()) {
                              handleEditComment(comment.id, editingCommentText);
                            }
                          }}
                        />
                        <div className="gallery-modal-comment-edit-actions">
                          <button type="button" onClick={() => setEditingCommentId(null)}>Отмена</button>
                          <button
                            type="button"
                            onClick={() => handleEditComment(comment.id, editingCommentText)}
                            disabled={!editingCommentText.trim()}
                          >
                            Сохранить
                          </button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div className="gallery-modal-comment-text">
                          <FormattedText text={comment.text} compact />
                        </div>
                        {currentUser?.name === comment.author && (
                          <div className="gallery-modal-comment-actions">
                            <button
                              onClick={() => {
                                setEditingCommentId(comment.id);
                                setEditingCommentText(comment.text);
                              }}
                              className="gallery-modal-comment-edit-btn"
                              title="Редактировать"
                            >
                              ✏️
                            </button>
                            <button
                              onClick={() => handleDeleteComment(comment.id)}
                              className="gallery-modal-comment-delete-btn"
                              title="Удалить"
                            >
                              🗑️
                            </button>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Форма добавления комментария */}
            <div className="gallery-modal-comment-input">
              <RichTextEditor
                value={commentText}
                onChange={setCommentText}
                placeholder="Написать комментарий... Enter — перенос строки, Ctrl+Enter — отправить"
                rows={3}
                compact
                disabled={isSubmittingComment}
                onSubmitShortcut={handleSendComment}
              />
              <div className="gallery-modal-comment-submit-row">
                <button
                  type="button"
                  onClick={handleSendComment}
                  disabled={!commentText.trim() || isSubmittingComment}
                >
                  {isSubmittingComment ? 'Отправка...' : 'Отправить'}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Галерея для просмотра фото в полном размере */}
      <ImageGallery
        photos={allPhotos}
        isOpen={galleryOpen}
        onClose={() => setGalleryOpen(false)}
        initialIndex={galleryIndex}
      />
    </div>
  );
}

export default GalleryModal;
