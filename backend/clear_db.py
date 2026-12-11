import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(__file__), "downloads.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def clear_playlist(playlist_id):
    conn = get_conn()
    try:
        conn.execute("DELETE FROM downloads WHERE playlist_id = ?", (playlist_id,))
        conn.commit()
    finally:
        conn.close()
