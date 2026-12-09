import { useState, useEffect } from 'react';
import {
  History,
  ChevronDown,
  ChevronUp,
  PlusCircle,
  PlayCircle,
  CheckCircle2,
  RotateCcw,
  ArrowRightLeft,
  Pencil,
  Camera,
  AlertCircle,
} from 'lucide-react';
import './TaskHistoryTimeline.css';

const ACTION_STYLE = {
  created: { icon: PlusCircle, tone: 'slate', label: 'Задача создана' },
  taken: { icon: PlayCircle, tone: 'blue', label: 'Взята в работу' },
  reassigned: { icon: ArrowRightLeft, tone: 'amber', label: 'Переназначена' },
  declined: { icon: RotateCcw, tone: 'rose', label: 'Возвращена в новые' },
  completed: { icon: CheckCircle2, tone: 'emerald', label: 'Завершена' },
  updated: { icon: Pencil, tone: 'indigo', label: 'Отредактирована' },
  photos_added: { icon: Camera, tone: 'sky', label: 'Добавлены фото' },
  error_added: { icon: AlertCircle, tone: 'rose', label: 'Отмечена ошибка' },
};

function TaskHistoryTimeline({ taskId, refreshKey }) {
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(false);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    if (!taskId) return;
    let cancelled = false;
    setLoading(true);

    fetch(`/api/tasks/${taskId}/history`, {
      credentials: 'include',
      cache: 'no-store',
    })
      .then((res) => (res.ok ? res.json() : { history: [] }))
      .then((data) => {
        if (!cancelled) {
          setEvents(Array.isArray(data?.history) ? data.history : []);
        }
      })
      .catch((err) => {
        console.error('Ошибка загрузки истории действий:', err);
        if (!cancelled) setEvents([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [taskId, refreshKey]);

  return (
    <div className="task-history-section">
      <button
        type="button"
        className="task-history-toggle"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
      >
        <span className="task-history-toggle-left">
          <History size={15} />
          <span>История действий</span>
          <span className="task-history-count tabular-nums">{events.length}</span>
        </span>
        {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
      </button>

      {expanded && (
        <div className="task-history-body">
          {loading && events.length === 0 ? (
            <div className="task-history-empty">Загрузка истории...</div>
          ) : events.length === 0 ? (
            <div className="task-history-empty">История действий пока пуста</div>
          ) : (
            <ol className="task-history-list">
              {events.map((ev) => {
                const style = ACTION_STYLE[ev.action] || ACTION_STYLE.updated;
                const Icon = style.icon;
                return (
                  <li key={ev.id} className="task-history-item">
                    <span className={`task-history-dot tone-${style.tone}`}>
                      <Icon size={13} />
                    </span>
                    <div className="task-history-content">
                      <div className="task-history-row">
                        <span className="task-history-action">
                          {ev.action_label || style.label}
                        </span>
                        <span className="task-history-time tabular-nums">
                          {ev.created_at || '—'}
                        </span>
                      </div>
                      <div className="task-history-meta">
                        <span className="task-history-user">{ev.user_name || 'Система'}</span>
                        {ev.comment && ev.comment !== (ev.action_label || style.label) && (
                          <span className="task-history-comment"> · {ev.comment}</span>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      )}
    </div>
  );
}

export default TaskHistoryTimeline;
