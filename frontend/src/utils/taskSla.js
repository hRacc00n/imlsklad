/**
 * Вычисляет SLA-статус открытой задачи по дате создания.
 * - Просрочена с прошлых дней (calendar date < today): level = 'overdue'
 * - Зависла сегодня (новая > 4 ч или в работе > 8 ч): level = 'warning'
 */
export function parseTaskDate(dateStr) {
  if (!dateStr) return null;
  if (dateStr instanceof Date) {
    return Number.isNaN(dateStr.getTime()) ? null : dateStr;
  }

  const raw = String(dateStr).trim();
  if (!raw) return null;

  // Формат Flask: "YYYY-MM-DD HH:MM" или "YYYY-MM-DD HH:MM:SS"
  const localMatch = raw.match(
    /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?$/
  );
  if (localMatch) {
    const [, y, m, d, hh = '0', mm = '0', ss = '0'] = localMatch;
    const parsed = new Date(
      Number(y),
      Number(m) - 1,
      Number(d),
      Number(hh),
      Number(mm),
      Number(ss)
    );
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }

  const parsed = new Date(raw);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

export function getTaskSlaInfo(task) {
  if (!task || task.status === 'completed' || task.status === 'Завершена') {
    return null;
  }

  // Если бэкенд уже прислал overdue_days
  const createdDate = parseTaskDate(task.created_at);
  const now = new Date();

  let daysOverdue = typeof task.overdue_days === 'number' ? task.overdue_days : 0;
  let hoursElapsed = 0;

  if (createdDate) {
    const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const createdStart = new Date(
      createdDate.getFullYear(),
      createdDate.getMonth(),
      createdDate.getDate()
    );
    const computedDays = Math.round((todayStart - createdStart) / 86400000);
    if (typeof task.overdue_days !== 'number') {
      daysOverdue = Math.max(0, computedDays);
    }
    hoursElapsed = Math.max(0, Math.floor((now.getTime() - createdDate.getTime()) / 3600000));
  }

  if (daysOverdue >= 1) {
    const label =
      daysOverdue === 1 ? 'С вчера' : `Просрочена ${daysOverdue} д.`;
    return {
      level: 'overdue',
      isFromPreviousDays: true,
      daysOverdue,
      hoursElapsed,
      label,
      title: `Задача открыта с ${task.created_at || 'прошлых дней'} (${daysOverdue} дн. назад)`,
    };
  }

  if (task.status === 'new' && hoursElapsed >= 4) {
    return {
      level: 'warning',
      isFromPreviousDays: false,
      daysOverdue: 0,
      hoursElapsed,
      label: `Ждёт ${hoursElapsed} ч`,
      title: `Новая задача без исполнителя уже ${hoursElapsed} ч`,
    };
  }

  if (task.status === 'in_progress' && hoursElapsed >= 8) {
    return {
      level: 'warning',
      isFromPreviousDays: false,
      daysOverdue: 0,
      hoursElapsed,
      label: `В работе ${hoursElapsed} ч`,
      title: `Задача находится в работе уже ${hoursElapsed} ч`,
    };
  }

  return null;
}
