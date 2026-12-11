import { RotateCcw } from 'lucide-react';
import './HubFilterBar.css';

function HubFilterBar({
  statusTabs = [],
  activeStatus = 'active',
  onStatusChange,
  quickFilters = [],
  onToggleQuickFilter,
  hasActiveFilters = false,
  onReset,
  className = '',
}) {
  return (
    <div className={`hub-filter-bar ${className}`.trim()} role="region" aria-label="Фильтры задач">
      {statusTabs.length > 0 && (
        <div className="hub-filter-status-group" role="tablist" aria-label="Статус задач">
          {statusTabs.map((tab) => {
            const isActive = activeStatus === tab.value;
            const hasCount = typeof tab.count === 'number';
            return (
              <button
                key={tab.value}
                type="button"
                role="tab"
                aria-selected={isActive}
                className={`hub-filter-tab ${isActive ? 'is-active' : ''} ${tab.tone ? `tone-${tab.tone}` : ''}`.trim()}
                onClick={() => onStatusChange?.(tab.value)}
              >
                <span className="hub-filter-tab-label">{tab.label}</span>
                {hasCount && (
                  <span className="hub-filter-count">{tab.count}</span>
                )}
              </button>
            );
          })}
        </div>
      )}

      {(quickFilters.length > 0 || hasActiveFilters) && (
        <div className="hub-filter-quick-group">
          {quickFilters.map((filter) => {
            const Icon = filter.icon;
            const hasCount = typeof filter.count === 'number';
            const tone = filter.tone || 'primary';
            const highlightCount = !filter.active && hasCount && filter.count > 0 && (tone === 'danger' || tone === 'warning');
            return (
              <button
                key={filter.key}
                type="button"
                aria-pressed={filter.active}
                className={`hub-filter-chip tone-${tone} ${filter.active ? 'is-active' : ''}`.trim()}
                onClick={() => onToggleQuickFilter?.(filter.key)}
              >
                {Icon && <Icon size={14} className="hub-filter-chip-icon" />}
                <span>{filter.label}</span>
                {hasCount && (
                  <span className={`hub-filter-chip-count ${highlightCount ? `alert-${tone}` : ''}`.trim()}>
                    {filter.count}
                  </span>
                )}
              </button>
            );
          })}

          {hasActiveFilters && onReset && (
            <button
              type="button"
              className="hub-filter-reset"
              onClick={onReset}
              title="Сбросить фильтры к значениям по умолчанию"
            >
              <RotateCcw size={13} />
              <span>Сбросить</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export default HubFilterBar;
