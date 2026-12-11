import { useState, useEffect, useCallback, useRef } from 'react';

function createDefaultFilters(defaultStatus) {
  return {
    status: defaultStatus,
    onlyMine: false,
    overdue: false,
    withErrors: false,
  };
}

/**
 * Хук для управления списком задач (загрузка, пагинация, фильтрация)
 */
export function useTaskList(config = {}) {
  const {
    apiUrl = '/api/tasks',
    perPage = 10,
    hideCompletedByDefault = true,
  } = config;

  const defaultStatus = hideCompletedByDefault ? 'active' : 'all';

  const [tasks, setTasks] = useState([]);
  const [counts, setCounts] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(null);

  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);
  const [hasNext, setHasNext] = useState(false);

  const [searchQuery, setSearchQuery] = useState('');

  const [filters, setFilters] = useState(() => createDefaultFilters(defaultStatus));

  const requestIdRef = useRef(0);

  const loadTasks = useCallback(
    async (pageNum = 1, append = false) => {
      const requestId = ++requestIdRef.current;

      try {
        if (append) {
          setLoadingMore(true);
        } else {
          setLoading(true);
        }
        setError(null);

        const params = new URLSearchParams({
          page: String(pageNum),
          per_page: String(perPage),
          status: filters.status,
        });
        if (filters.onlyMine) params.set('only_mine', 'true');
        if (filters.overdue) params.set('overdue', 'true');
        if (filters.withErrors) params.set('with_errors', 'true');
        if (searchQuery) params.set('search', searchQuery);

        const url = `${apiUrl}?${params.toString()}`;
        const response = await fetch(url, { credentials: 'include' });
        const data = await response.json();

        if (requestId !== requestIdRef.current) return;

        const items = Array.isArray(data.data) ? data.data : [];
        if (append) {
          setTasks((prev) => {
            const seen = new Set(prev.map((item) => item.id));
            const uniqueNew = items.filter((item) => !seen.has(item.id));
            return [...prev, ...uniqueNew];
          });
        } else {
          setTasks(items);
        }

        if (data.counts && typeof data.counts === 'object') {
          setCounts(data.counts);
        }

        setTotalPages(data.pagination?.total_pages || 0);
        setHasNext(data.pagination?.has_next || false);
        setPage(pageNum);
      } catch (err) {
        if (requestId !== requestIdRef.current) return;
        console.error('[useTaskList] Ошибка:', err);
        setError(err.message);
      } finally {
        if (requestId === requestIdRef.current) {
          setLoading(false);
          setLoadingMore(false);
        }
      }
    },
    [apiUrl, perPage, filters, searchQuery]
  );

  const setFilter = useCallback((key, value) => {
    setFilters((prev) => {
      if (prev[key] === value) return prev;
      return { ...prev, [key]: value };
    });
    setPage(1);
  }, []);

  const toggleFilter = useCallback((key) => {
    setFilters((prev) => ({ ...prev, [key]: !prev[key] }));
    setPage(1);
  }, []);

  const resetFilters = useCallback(() => {
    setFilters(createDefaultFilters(defaultStatus));
    setPage(1);
  }, [defaultStatus]);

  const hasActiveFilters =
    filters.status !== defaultStatus ||
    filters.onlyMine ||
    filters.overdue ||
    filters.withErrors;

  const loadMore = useCallback(() => {
    if (!loadingMore && hasNext) {
      const nextPage = page + 1;
      setPage(nextPage);
      loadTasks(nextPage, true);
    }
  }, [loadingMore, hasNext, page, loadTasks]);

  const refresh = useCallback(() => {
    setPage(1);
    loadTasks(1, false);
  }, [loadTasks]);

  useEffect(() => {
    loadTasks(1, false);
  }, [loadTasks]);

  return {
    tasks,
    counts,
    loading,
    loadingMore,
    error,
    page,
    totalPages,
    hasNext,
    loadMore,
    refresh,
    filters,
    setFilter,
    toggleFilter,
    resetFilters,
    hasActiveFilters,
    searchQuery,
    setSearchQuery,
  };
}

export default useTaskList;
