import sqlite3
from flask import current_app
from config import Config


class DatabaseConnection:
    def __init__(self, db_path=None, immediate: bool = False):
        if db_path:
            self.db_path = db_path
        else:
            try:
                self.db_path = current_app.config["DATABASE"]
            except RuntimeError:
                self.db_path = Config.DATABASE
        self.immediate = immediate
        self.conn = None

    def __enter__(self):
        self.conn = sqlite3.connect(
            self.db_path,
            timeout=15.0,
            isolation_level=None if self.immediate else "",
        )
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.execute("PRAGMA busy_timeout = 15000;")
        self.conn.execute("PRAGMA synchronous = NORMAL;")
        if self.immediate:
            self.conn.execute("BEGIN IMMEDIATE;")
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.conn:
            try:
                if self.immediate:
                    if self.conn.in_transaction:
                        if exc_type is None:
                            self.conn.execute("COMMIT;")
                        else:
                            self.conn.execute("ROLLBACK;")
                else:
                    if exc_type is None:
                        self.conn.commit()
                    else:
                        self.conn.rollback()
            finally:
                self.conn.close()
