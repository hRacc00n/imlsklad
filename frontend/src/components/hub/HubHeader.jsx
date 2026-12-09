import { ArrowLeft, Plus } from 'lucide-react';
import SearchBar from '../common/SearchBar';
import './HubHeader.css';

function HubHeader({
  title,
  hideCompleted,
  onHideCompletedChange,
  onCreate,
  onBack,
  isConnected,
  onSearch,
  searchPlaceholder = 'Поиск...',
  customButton = null,
}) {
  return (
    <div className="hub-header">
      <div className="hub-header-title-row">
        <button type="button" className="hub-btn-back" onClick={onBack}>
          <ArrowLeft size={16} />
          <span>Назад</span>
        </button>
        <h1>{title}</h1>
        {isConnected && (
          <span className="hub-sse-pill" title="Подключено в реальном времени">
            <span className="hub-sse-dot" />
            Live
          </span>
        )}
      </div>

      <div className="hub-actions">
        <SearchBar onSearch={onSearch} placeholder={searchPlaceholder} />
        <label className="hub-filter-checkbox">
          <input
            type="checkbox"
            checked={hideCompleted}
            onChange={(e) => onHideCompletedChange(e.target.checked)}
          />
          <span>Скрыть выполненные</span>
        </label>
        {onCreate && (
          <button type="button" className="hub-btn-create" onClick={onCreate}>
            <Plus size={16} />
            <span>Создать</span>
          </button>
        )}
        {customButton && customButton}
      </div>
    </div>
  );
}

export default HubHeader;
