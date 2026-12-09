import { useState } from 'react';
import { Download, Smartphone, CheckCircle2, Share, PlusSquare, X } from 'lucide-react';
import { usePWAInstall } from '../../hooks/usePWAInstall';
import './PWAInstallButton.css';

function PWAInstallButton({ variant = 'compact' }) {
  const { isInstallable, isInstalled, isIOS, install } = usePWAInstall();
  const [showGuide, setShowGuide] = useState(false);
  const [installing, setInstalling] = useState(false);

  const handleInstallClick = async () => {
    if (isInstallable) {
      setInstalling(true);
      try {
        await install();
      } finally {
        setInstalling(false);
      }
      return;
    }
    setShowGuide(true);
  };

  // Компактная кнопка в шапке — автоматически скрывается если уже установлено или недоступно
  if (variant === 'compact') {
    if (isInstalled || (!isInstallable && !isIOS)) {
      return null;
    }

    return (
      <>
        <button
          type="button"
          className="pwa-compact-btn"
          onClick={handleInstallClick}
          disabled={installing}
          title="Установить IMLSKLAD на устройство"
        >
          <Download size={15} />
          <span>Установить</span>
        </button>

        {showGuide && (
          <PWAInstallGuideModal isIOS={isIOS} onClose={() => setShowGuide(false)} />
        )}
      </>
    );
  }

  // Карточка в Настройках — всегда показывает актуальный статус и кнопку установки/инструкцию
  return (
    <>
      <div className="pwa-settings-card">
        <div className="pwa-settings-card-main">
          <div className={`pwa-settings-icon ${isInstalled ? 'installed' : ''}`}>
            {isInstalled ? <CheckCircle2 size={20} /> : <Smartphone size={20} />}
          </div>
          <div className="pwa-settings-copy">
            <div className="pwa-settings-title">
              Мобильное приложение (PWA)
              {isInstalled && <span className="pwa-installed-badge">Установлено</span>}
            </div>
            <p className="pwa-settings-desc">
              {isInstalled
                ? 'IMLSKLAD уже запущен в режиме отдельного приложения на вашем устройстве.'
                : isInstallable
                  ? 'Установите IMLSKLAD на главный экран смартфона или рабочий стол для быстрого запуска без адресной строки и получения push-уведомлений.'
                  : isIOS
                    ? 'Добавьте IMLSKLAD на экран «Домой» через Safari — приложение будет открываться на весь экран и поддерживать push-уведомления.'
                    : 'Установите IMLSKLAD как приложение через меню браузера (или откройте сайт по HTTPS на смартфоне), чтобы запускать его с главного экрана.'}
            </p>
          </div>
        </div>

        {!isInstalled && (
          <button
            type="button"
            className="pwa-settings-action-btn"
            onClick={handleInstallClick}
            disabled={installing}
          >
            <Download size={16} />
            <span>
              {installing
                ? 'Установка...'
                : isInstallable
                  ? 'Установить приложение'
                  : isIOS
                    ? 'Как установить на iPhone / iPad'
                    : 'Инструкция по установке'}
            </span>
          </button>
        )}
      </div>

      {showGuide && (
        <PWAInstallGuideModal isIOS={isIOS} onClose={() => setShowGuide(false)} />
      )}
    </>
  );
}

function PWAInstallGuideModal({ isIOS, onClose }) {
  return (
    <div
      className="pwa-guide-overlay"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="pwa-guide-modal" role="dialog" aria-modal="true" aria-label="Установка приложения">
        <div className="pwa-guide-header">
          <h3>{isIOS ? 'Установка на iPhone / iPad' : 'Установка IMLSKLAD на устройство'}</h3>
          <button type="button" className="pwa-guide-close" onClick={onClose} aria-label="Закрыть">
            <X size={18} />
          </button>
        </div>

        {isIOS ? (
          <ol className="pwa-guide-steps">
            <li>
              <span className="pwa-step-num">1</span>
              <span>
                Откройте сайт в браузере <strong>Safari</strong> и нажмите кнопку{' '}
                <strong className="pwa-inline-icon">
                  <Share size={14} /> Поделиться
                </strong>{' '}
                в нижней панели.
              </span>
            </li>
            <li>
              <span className="pwa-step-num">2</span>
              <span>
                Прокрутите меню вниз и выберите{' '}
                <strong className="pwa-inline-icon">
                  <PlusSquare size={14} /> На экран «Домой»
                </strong>
                .
              </span>
            </li>
            <li>
              <span className="pwa-step-num">3</span>
              <span>
                Нажмите <strong>Добавить</strong> — иконка IMLSKLAD появится на главном экране, и вы сможете включить push-уведомления.
              </span>
            </li>
          </ol>
        ) : (
          <ol className="pwa-guide-steps">
            <li>
              <span className="pwa-step-num">1</span>
              <span>
                На <strong>Android (Chrome / Edge / Яндекс)</strong> откройте меню браузера (<strong>⋮</strong>) и нажмите <strong>«Установить приложение»</strong> или <strong>«Добавить на главный экран»</strong>.
              </span>
            </li>
            <li>
              <span className="pwa-step-num">2</span>
              <span>
                На <strong>компьютере (Chrome / Edge)</strong> нажмите иконку установки в правой части адресной строки.
              </span>
            </li>
            <li>
              <span className="pwa-step-num">3</span>
              <span>
                На <strong>iPhone / iPad</strong> откройте сайт в <strong>Safari</strong> → <strong>Поделиться</strong> → <strong>На экран «Домой»</strong>.
              </span>
            </li>
          </ol>
        )}

        <button type="button" className="pwa-guide-done-btn" onClick={onClose}>
          Понятно
        </button>
      </div>
    </div>
  );
}

export default PWAInstallButton;
