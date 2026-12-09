import json
import os
import tempfile
from threading import RLock

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, 'data')

_locks_guard = RLock()
_file_locks = {}


def _get_file_lock(filename):
    with _locks_guard:
        if filename not in _file_locks:
            _file_locks[filename] = RLock()
        return _file_locks[filename]


def _resolve_data_path(filename):
    safe_name = os.path.basename(filename)
    return safe_name, os.path.join(DATA_DIR, safe_name)


def load_json(filename):
    """Потокобезопасно загружает данные из JSON-файла в папке data"""
    safe_name, file_path = _resolve_data_path(filename)
    lock = _get_file_lock(safe_name)

    with lock:
        if os.path.exists(file_path):
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return []


def save_json(filename, data):
    """Атомарно и потокобезопасно сохраняет данные в JSON-файл в папке data"""
    safe_name, file_path = _resolve_data_path(filename)
    lock = _get_file_lock(safe_name)

    with lock:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode='w',
                encoding='utf-8',
                dir=DATA_DIR,
                prefix=f'.{safe_name}.',
                suffix='.tmp',
                delete=False
            ) as f:
                tmp_path = f.name
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, file_path)
            tmp_path = None
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass