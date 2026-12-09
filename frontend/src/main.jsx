import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import axios from 'axios';
import { AuthProvider } from './contexts/AuthContext';
import { ModalProvider } from './contexts/ModalContext';
import { ThemeProvider } from './contexts/ThemeContext';
import App from './App.jsx';
import './index.css';

// Ранний перехват события установки PWA (чтобы кнопка в Настройках всегда сработала)
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  window.__deferredPWAInstallPrompt = e;
  window.dispatchEvent(new CustomEvent('pwa-install-prompt-ready'));
});

// Все axios-запросы автоматически отправляют HttpOnly cookie-сессию
axios.defaults.withCredentials = true;

// Если сервер вернул 401 (сессия истекла) — уведомляем AuthContext
axios.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status;
    const url = error?.config?.url || '';
    if (status === 401 && !url.includes('/api/login') && !url.includes('/api/auth/me')) {
      window.dispatchEvent(new CustomEvent('auth-expired'));
    }
    return Promise.reject(error);
  }
);

// Регистрация Service Worker для push-уведомлений и PWA
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js')
      .then((registration) => {
        console.log('[SW] Service Worker зарегистрирован:', registration);
      })
      .catch((err) => {
        console.error('[SW] Ошибка регистрации:', err);
      });
  });

  navigator.serviceWorker.addEventListener('message', (event) => {
    if (event.data?.type === 'OPEN_TASK' && event.data?.task_id) {
      window.dispatchEvent(new CustomEvent('open-task-from-push', {
        detail: {
          task_id: event.data.task_id,
          task_type: event.data.task_type || 'task',
        },
      }));
    }
  });
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <ThemeProvider>
        <AuthProvider>
          <ModalProvider>
            <App />
          </ModalProvider>
        </AuthProvider>
      </ThemeProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
