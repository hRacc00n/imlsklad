import os
import sqlite3
from contextlib import contextmanager
from sqlalchemy import create_engine, event
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# Путь к файлу БД (в папке data, которая в .gitignore)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, 'data', 'imlsklad.db')
DB_URL = f'sqlite:///{DB_PATH}'

# Создаём движок SQLAlchemy
engine = create_engine(
    DB_URL,
    connect_args={
        'check_same_thread': False,
        'timeout': 30,
    }
)


# Включаем WAL-режим и защиту от блокировок для каждого подключения SQLAlchemy
@event.listens_for(engine, 'connect')
def _set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute('PRAGMA journal_mode=WAL')
        cursor.execute('PRAGMA synchronous=NORMAL')
        cursor.execute('PRAGMA busy_timeout=10000')
        cursor.execute('PRAGMA cache_size=-20000')
    finally:
        cursor.close()


# Включаем WAL-режим при прямом подключении sqlite3 (если используется скриптами)
@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA synchronous=NORMAL')
    conn.execute('PRAGMA busy_timeout=10000')
    conn.execute('PRAGMA cache_size=-20000')
    try:
        yield conn
    finally:
        conn.close()


# ORM база
Base = declarative_base()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


@contextmanager
def get_db():
    """Контекстный менеджер для сессий SQLAlchemy"""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db():
    """Создаёт все таблицы"""
    Base.metadata.create_all(bind=engine)