import { WifiOff } from 'lucide-react';
import { useOnlineStatus } from '../../hooks/useOnlineStatus';
import './OfflineIndicator.css';

function OfflineIndicator() {
  const isOnline = useOnlineStatus();

  if (isOnline) return null;

  return (
    <div className="offline-indicator" role="status" aria-live="polite">
      <WifiOff size={15} />
      <span>Нет подключения к сети — работа в офлайн-режиме</span>
    </div>
  );
}

export default OfflineIndicator;
