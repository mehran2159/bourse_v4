# -*- coding: utf-8 -*-
"""signal_database.py - SQLite برای سیگنال‌ها"""
import os
import json
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))


class Storage:
    def __init__(self, config):
        db_rel = (config.get('paths', {}).get('db') or 'data/bourse.db')
        self.db_path = db_rel if os.path.isabs(db_rel) else os.path.join(HERE, db_rel)
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _connect(self):
        return sqlite3.connect(self.db_path, timeout=15)

    def _init_db(self):
        with self._connect() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    strategy TEXT NOT NULL,
                    signal_date TEXT NOT NULL,
                    action TEXT NOT NULL,
                    price REAL, stop REAL, target REAL, score INTEGER,
                    meta TEXT,
                    notified INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(symbol, strategy, signal_date, action)
                );
                CREATE INDEX IF NOT EXISTS idx_signals_sym_date
                    ON signals(symbol, signal_date);
            """)

    def add_signal(self, symbol, strategy, signal_date, action,
                   price=None, stop=None, target=None, score=None, meta=None):
        try:
            with self._connect() as c:
                c.execute("""
                    INSERT INTO signals
                    (symbol, strategy, signal_date, action, price, stop, target, score, meta)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (symbol, strategy, signal_date, action, price, stop, target, score,
                      json.dumps(meta or {}, ensure_ascii=False)))
                return True
        except sqlite3.IntegrityError:
            return False

    def pending_notifications(self):
        with self._connect() as c:
            cur = c.execute("""
                SELECT id, symbol, strategy, signal_date, action,
                       price, stop, target, score, meta
                FROM signals WHERE notified = 0
                ORDER BY signal_date DESC, id DESC
            """)
            return cur.fetchall()

    def mark_notified(self, ids):
        if not ids:
            return
        placeholders = ','.join('?' * len(ids))
        with self._connect() as c:
            c.execute(f'UPDATE signals SET notified = 1 WHERE id IN ({placeholders})', ids)