import { useEffect, useRef, useState } from 'react';
import { getApiBaseUrl } from '../utils/api';

export function useSSE(userName, onMessage) {
  const [status, setStatus] = useState('disconnected');
  const [isConnected, setIsConnected] = useState(false);
  const [reconnectAttempt, setReconnectAttempt] = useState(0);
  const eventSourceRef = useRef(null);
  const reconnectTimeoutRef = useRef(null);
  const mountedRef = useRef(true);
  const onMessageRef = useRef(onMessage);

  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  useEffect(() => {
    mountedRef.current = true;

    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }

    if (!userName || userName === 'Unknown') {
      setStatus('disconnected');
      setIsConnected(false);
      return;
    }

    const clientId = `client_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    const baseUrl = getApiBaseUrl();
    const url = `${baseUrl}/api/events/stream?client_id=${encodeURIComponent(clientId)}`;

    console.log('[SSE] Connecting to:', url);
    setStatus('connecting');
    const es = new EventSource(url, { withCredentials: true });
    eventSourceRef.current = es;

    es.onopen = () => {
      if (!mountedRef.current) return;
      console.log('[SSE] Connected ✅');
      setStatus('connected');
      setIsConnected(true);

      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
        reconnectTimeoutRef.current = null;
      }
    };

    es.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (onMessageRef.current) {
          onMessageRef.current(data);
        }
      } catch (err) {
        console.error('[SSE] Parse error:', err);
      }
    };

    es.onerror = (err) => {
      if (!mountedRef.current) return;
      console.log('[SSE] Error:', err, 'readyState:', es.readyState);

      if (es.readyState === EventSource.CLOSED) {
        setStatus('disconnected');
        setIsConnected(false);

        if (reconnectTimeoutRef.current) {
          clearTimeout(reconnectTimeoutRef.current);
        }
        reconnectTimeoutRef.current = setTimeout(() => {
          if (mountedRef.current) {
            console.log('[SSE] Reconnecting...');
            setReconnectAttempt((prev) => prev + 1);
          }
        }, 3000);
      }
    };

    return () => {
      mountedRef.current = false;

      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
        reconnectTimeoutRef.current = null;
      }

      if (eventSourceRef.current) {
        console.log('[SSE] Closing connection');
        eventSourceRef.current.close();
        eventSourceRef.current = null;
        setStatus('disconnected');
        setIsConnected(false);
      }
    };
  }, [userName, reconnectAttempt]);

  return { status, isConnected };
}
