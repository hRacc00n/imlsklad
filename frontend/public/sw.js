// Service Worker для push-уведомлений и базового кэша статики
const CACHE_NAME = 'imlsklad-v3';
const STATIC_ASSETS = [
  '/manifest.json',
  '/favicon.svg',
  '/pwa-192x192.png',
  '/pwa-512x512.png',
  '/apple-touch-icon.png',
];

// Установка Service Worker
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(STATIC_ASSETS);
    })
  );
  self.skipWaiting();
});

// Активация Service Worker (удаляем устаревшие кэши)
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((cacheName) => {
          if (cacheName !== CACHE_NAME) {
            return caches.delete(cacheName);
          }
          return null;
        })
      );
    }).then(() => self.clients.claim())
  );
});

// Получение push-уведомления
self.addEventListener('push', (event) => {
  let data = {};

  if (event.data) {
    try {
      data = event.data.json();
    } catch (e) {
      data = {
        title: 'Новое уведомление',
        body: event.data.text(),
        icon: '/favicon.svg',
        badge: '/favicon.svg',
        url: '/',
        task_id: null,
      };
    }
  }

  const title = data.title || 'IMLSKLAD';
  const options = {
    body: data.body || 'Новое уведомление',
    icon: data.icon || '/favicon.svg',
    badge: data.badge || '/favicon.svg',
    data: {
      url: data.url || '/',
      task_id: data.task_id || null,
      task_type: data.task_type || 'task',
    },
    requireInteraction: true,
    vibrate: [200, 100, 200],
  };

  event.waitUntil(
    self.registration.showNotification(title, options)
  );
});

// Клик по уведомлению
self.addEventListener('notificationclick', (event) => {
  event.notification.close();

  const url = event.notification.data?.url || '/';
  const taskId = event.notification.data?.task_id;
  const taskType = event.notification.data?.task_type || (url.startsWith('/hub/tasks') ? 'personal_task' : 'task');

  // Формируем URL с параметром для открытия модалки
  let targetUrl = url;
  if (taskId) {
    const separator = url.includes('?') ? '&' : '?';
    targetUrl = `${url}${separator}task_id=${encodeURIComponent(taskId)}&type=${encodeURIComponent(taskType)}`;
  }

  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true })
      .then((clientList) => {
        // Если есть открытое окно нашего сайта — фокусируем его
        for (const client of clientList) {
          if (client.url.startsWith(self.location.origin) && 'focus' in client) {
            client.postMessage({
              type: 'OPEN_TASK',
              task_id: taskId,
              task_type: taskType,
              url: targetUrl,
            });
            return client.focus();
          }
        }
        // Иначе открываем новое окно
        if (self.clients.openWindow) {
          return self.clients.openWindow(targetUrl);
        }
        return null;
      })
  );
});

// Обработка сообщений от клиента
self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

// Безопасная обработка сетевых запросов
self.addEventListener('fetch', (event) => {
  // Не перехватываем POST/PUT/DELETE и т.д.
  if (event.request.method !== 'GET') {
    return;
  }

  const url = new URL(event.request.url);

  // Чужие домены, API (включая SSE) и загруженные файлы всегда идут напрямую в сеть
  if (
    url.origin !== self.location.origin ||
    url.pathname.startsWith('/api/') ||
    url.pathname.startsWith('/uploads/')
  ) {
    return;
  }

  // HTML-навигация — Network-First, чтобы обновления сайта подхватывались сразу
  if (event.request.mode === 'navigate') {
    event.respondWith(
      fetch(event.request).catch(() => caches.match('/index.html'))
    );
    return;
  }

  // Статические файлы из кэша, остальное — из сети
  event.respondWith(
    caches.match(event.request).then((response) => {
      return response || fetch(event.request);
    })
  );
});
