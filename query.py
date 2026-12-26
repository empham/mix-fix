""" Simple code to test SQL queries"""

import sqlite3

with sqlite3.connect('Data/library.db') as conn:
    cursor = conn.cursor()
    cursor.execute("SELECT name, tbl_name FROM sqlite_master WHERE type = 'index';")
    for row in cursor.fetchall():
        print(row)