// Универсальный базовый URL для API
// Локально запросы /api и /uploads проксируются через vite.config.js на localhost:5000,
// на сервере — через Nginx. Это гарантирует корректную работу cookie-сессий.
export const getApiBaseUrl = () => {
  return '';
};

// Универсальный fetch с отправкой cookie-сессии
export const apiFetch = (url, options = {}) => {
  const baseUrl = getApiBaseUrl();
  return fetch(`${baseUrl}${url}`, {
    credentials: 'include',
    ...options,
  });
};