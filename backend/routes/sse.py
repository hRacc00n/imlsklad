import json
import time
from queue import Empty

from flask import Response, request

from services.sse_service import sse_service
from utils.security import (
    admin_required,
    get_client_ip,
    get_current_user,
    login_required,
)


# ===== Глобальный Publisher для отправки событий =====
class SSEPublisher:
    def __init__(self):
        self.service = sse_service

    def publish(self, event_type, data):
        """Отправить событие всем подключенным клиентам"""
        message = {
            'type': event_type,
            'data': data,
            'timestamp': time.time()
        }
        self.service.broadcast(message)
        print(f"[SSE] Published: {event_type} -> {data}")


sse_publisher = SSEPublisher()


def register_sse_routes(app):

    @app.route('/api/events/stream')
    @login_required
    def sse_stream():
        current_user = get_current_user()
        client_id = request.args.get('client_id', f'unknown_{int(time.time())}')
        user = current_user['name']
        ip = get_client_ip()

        print(f"[SSE] Connect: {client_id} (user: {user})")

        def generate():
            q = sse_service.add_client(client_id, None, user=user, ip=ip)
            if q is None:
                yield f"data: {json.dumps({'type': 'error', 'message': 'Too many connections'})}\n\n"
                return

            yield f"data: {json.dumps({'type': 'connected', 'message': 'Connected'})}\n\n"

            try:
                while True:
                    try:
                        data = q.get(timeout=15)
                        if isinstance(data, dict) and data.get('type') == 'close':
                            print(f"[SSE] Received close signal for {client_id}")
                            break
                        yield f"data: {json.dumps(data)}\n\n"
                    except Empty:
                        yield f": keep-alive {time.time()}\n\n"
            except GeneratorExit:
                print(f"[SSE] GeneratorExit: {client_id}")
                return
            except Exception as e:
                print(f"[SSE] Exception: {client_id} - {e}")
            finally:
                print(f"[SSE] Cleaning up: {client_id}")
                sse_service.remove_client(client_id)

        return Response(
            generate(),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no',
                'Connection': 'keep-alive',
                'Content-Type': 'text/event-stream; charset=utf-8'
            }
        )

    # ========== ЭНДПОЙНТЫ ДЛЯ АДМИН-ПАНЕЛИ ==========

    @app.route('/api/events/stats')
    @admin_required
    def sse_stats():
        """Получить список всех активных SSE соединений (только админ)"""
        connections = sse_service.get_all_connections()
        return {
            'total': len(connections),
            'connections': connections
        }

    @app.route('/api/events/close/<client_id>', methods=['POST'])
    @admin_required
    def sse_close(client_id):
        """Принудительно закрыть SSE соединение (только админ)"""
        success = sse_service.close_connection(client_id)
        if success:
            return {'success': True, 'message': f'Соединение {client_id} закрыто'}
        return {'success': False, 'message': 'Соединение не найдено'}, 404

    @app.route('/api/events/test', methods=['POST'])
    @admin_required
    def sse_test():
        """Тестовый эндпоинт для отправки сообщений всем клиентам (только админ)"""
        data = request.get_json(silent=True) or {}
        message = str(data.get('message') or 'Test notification')

        sse_service.broadcast({
            'type': 'test',
            'message': message,
            'timestamp': time.time()
        })

        return {'success': True, 'message': 'Message sent'}