import {
  Package,
  Globe,
  Building2,
  Receipt,
  Plane,
  CheckSquare,
  MessageSquare,
  Clock,
} from 'lucide-react';
import { getTaskSlaInfo } from '../../utils/taskSla';
import './TasksTable.css';

const HUB_META = {
  arrival: { icon: Package, tone: 'emerald', label: 'Поступление' },
  receipt: { icon: Package, tone: 'emerald', label: 'Приёмка' },
  regions: { icon: Globe, tone: 'blue', label: 'Регионы' },
  spb: { icon: Building2, tone: 'indigo', label: 'СПб' },
  invoices: { icon: Receipt, tone: 'amber', label: 'Счета' },
  air_traffic: { icon: Plane, tone: 'sky', label: 'ЭйрТрафик' },
  tasks: { icon: CheckSquare, tone: 'slate', label: 'Задачи' },
};

const STATUS_META = {
  new: { label: 'Новая', className: 'status-new' },
  in_progress: { label: 'В работе', className: 'status-progress' },
  completed: { label: 'Выполнена', className: 'status-done' },
};

function TasksTable({ tasks, loading, onRowClick }) {
  if (loading) {
    return (
      <div className="tasks-table-wrap">
        <div className="tasks-loading">Загрузка актуальных задач...</div>
      </div>
    );
  }

  if (!tasks || tasks.length === 0) {
    return (
      <div className="tasks-table-wrap">
        <div className="tasks-empty-state">Нет актуальных задач на смене</div>
      </div>
    );
  }

  return (
    <div className="tasks-table-wrap">
      <table className="tasks-table">
        <thead>
          <tr>
            <th>Заказ / документ</th>
            <th>Контрагент</th>
            <th>Комментарий</th>
            <th>Статус</th>
            <th>Исполнитель</th>
          </tr>
        </thead>
        <tbody>
          {tasks.map((task) => {
            const meta = HUB_META[task.type] || HUB_META.tasks;
            const Icon = meta.icon;
            const status = STATUS_META[task.status] || STATUS_META.new;
            const sla = getTaskSlaInfo(task);

            const isInvoice = task.type === 'invoices';
            const isOrder = task.type === 'regions' || task.type === 'spb';
            const isAirTraffic = task.type === 'air_traffic';

            let orderColumn = task.supplier || task.title || '—';
            let contractorColumn = task.author || '—';

            if (isInvoice) {
              orderColumn = task.title || 'Без номера';
              contractorColumn = task.supplier || '—';
            } else if (isOrder) {
              orderColumn = task.order_number || task.title || 'Без номера';
              contractorColumn = task.contractor || task.supplier || 'Неизвестно';
            } else if (isAirTraffic) {
              orderColumn = task.awb_number || task.title || 'Без номера';
              contractorColumn = task.city || 'Не указан';
            }

            return (
              <tr
                key={`${task.type || 'task'}-${task.id}`}
                className={`task-row-clickable ${sla?.level === 'overdue' ? 'task-row-overdue' : ''}`}
                onClick={() => onRowClick && onRowClick(task)}
              >
                <td>
                  <div className="task-order-cell">
                    <span className={`task-hub-badge tone-${meta.tone}`} title={meta.label}>
                      <Icon size={14} />
                    </span>
                    <span className="task-tracking mono-code">{orderColumn}</span>
                    {task.comments_count > 0 && (
                      <span className="task-comments-badge tabular-nums">
                        <MessageSquare size={12} />
                        {task.comments_count}
                      </span>
                    )}
                  </div>
                </td>
                <td className="task-contractor">{contractorColumn}</td>
                <td className="task-description">{task.comment || '—'}</td>
                <td>
                  <div className="task-status-cell">
                    <span className={`task-status-badge ${status.className}`}>
                      {status.label}
                    </span>
                    {sla && (
                      <span
                        className={`task-sla-badge sla-${sla.level}`}
                        title={sla.title}
                      >
                        <Clock size={11} />
                        {sla.label}
                      </span>
                    )}
                  </div>
                </td>
                <td className="task-assignee">{task.assigned_to || 'Не назначен'}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default TasksTable;
