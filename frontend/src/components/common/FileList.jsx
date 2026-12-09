import { useState } from 'react';
import './FileList.css';

function FileList({ files, onView, onDownload, onShare }) {
  const [copiedIndex, setCopiedIndex] = useState(null);
  const [sharingIndex, setSharingIndex] = useState(null);

  if (!files || files.length === 0) {
    return <div className="file-list-empty">Нет файлов</div>;
  }

  const getFileIcon = (filename) => {
    const ext = filename.split('.').pop().toLowerCase();
    switch (ext) {
      case 'pdf':
        return '📄';
      case 'doc':
      case 'docx':
        return '📝';
      case 'xls':
      case 'xlsx':
        return '📊';
      case 'jpg':
      case 'jpeg':
      case 'png':
      case 'gif':
        return '🖼️';
      default:
        return '📎';
    }
  };

  const handleDownload = (file) => {
    if (onDownload) {
      onDownload(file);
      return;
    }
    const url = file.path.startsWith('/') ? file.path : `/${file.path}`;
    const link = document.createElement('a');
    link.href = url;
    link.download = file.name;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const handleShareClick = async (file, index) => {
    if (!onShare || sharingIndex !== null) return;
    setSharingIndex(index);
    try {
      const ok = await onShare(file);
      if (ok) {
        setCopiedIndex(index);
        setTimeout(() => setCopiedIndex(null), 2500);
      }
    } finally {
      setSharingIndex(null);
    }
  };

  return (
    <div className="file-list">
      <div className="file-list-header">
        <span>Список файлов ({files.length})</span>
      </div>
      <div className="file-list-items">
        {files.map((file, index) => (
          <div key={index} className="file-list-item">
            <div className="file-info">
              <span className="file-icon">{getFileIcon(file.name)}</span>
              <span className="file-name" title={file.name}>
                {file.name}
              </span>
            </div>
            <div className="file-actions">
              {onView && (
                <button
                  type="button"
                  className="file-action-btn view"
                  onClick={() => onView(file)}
                  title="Посмотреть"
                >
                  👁️ Посмотреть
                </button>
              )}
              <button
                type="button"
                className="file-action-btn download"
                onClick={() => handleDownload(file)}
                title="Скачать"
              >
                ⬇️ Скачать
              </button>
              {onShare && (
                <button
                  type="button"
                  className="file-action-btn view"
                  onClick={() => handleShareClick(file, index)}
                  disabled={sharingIndex === index}
                  title="Создать и скопировать короткую публичную ссылку"
                >
                  {sharingIndex === index
                    ? '⏳...'
                    : copiedIndex === index
                      ? '✅ Скопировано'
                      : '🔗 Ссылка'}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default FileList;