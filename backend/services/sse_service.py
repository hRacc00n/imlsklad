# backend/services/sse_service.py
import queue
import time
from threading import RLock


class SSEService:
    def __init__(self):
        self.clients = {}
        self.lock = RLock()
        self.max_clients = 100
        self.max_queue_size = 200

    def add_client(self, client_id, queue_obj=None, user=None, ip=None):
        with self.lock:
            # Проверяем, есть ли уже соединение от этого пользователя с того же IP
            existing_client = None
            for cid, data in self.clients.items():
                if data.get('user') == user and data.get('ip') == ip:
                    existing_client = cid
                    break

            # Если есть существующее соединение — мягко закрываем его
            if existing_client:
                print(f"[SSE] Closing duplicate connection for {user} (ID: {existing_client})")
                try:
                    self.clients[existing_client]['queue'].put_nowait({'type': 'close'})
                except Exception:
                    pass
                self.clients.pop(existing_client, None)

            if len(self.clients) >= self.max_clients:
                return None

            if queue_obj is None:
                queue_obj = queue.Queue(maxsize=self.max_queue_size)

            self.clients[client_id] = {
                'queue': queue_obj,
                'user': user,
                'ip': ip,
                'connected_at': time.time()
            }
            return queue_obj

    def remove_client(self, client_id):
        with self.lock:
            if client_id in self.clients:
                del self.clients[client_id]
                return True
            return False

    def broadcast(self, message):
        """Отправить сообщение всем клиентам без блокировок"""
        with self.lock:
            dead_clients = []
            for client_id, client_data in list(self.clients.items()):
                try:
                    client_data['queue'].put_nowait(message)
                except (queue.Full, Exception):
                    dead_clients.append(client_id)

            for client_id in dead_clients:
                print(f"[SSE] Removing unresponsive client: {client_id}")
                self.clients.pop(client_id, None)

    def get_all_connections(self):
        """Получить список всех подключений"""
        with self.lock:
            return [
                {
                    'client_id': client_id,
                    'user': data['user'],
                    'ip': data['ip'],
                    'connected_at': data['connected_at']
                }
                for client_id, data in self.clients.items()
            ]

    def close_connection(self, client_id):
        """Принудительно закрыть соединение"""
        with self.lock:
            client_data = self.clients.get(client_id)
            if not client_data:
                return False
            try:
                client_data['queue'].put_nowait({'type': 'close'})
            except queue.Full:
                self.clients.pop(client_id, None)
            except Exception:
                self.clients.pop(client_id, None)
            return True


# Создаём глобальный экземпляр
sse_service = SSEService()