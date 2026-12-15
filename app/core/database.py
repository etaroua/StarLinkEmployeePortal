import sqlite3

from flask import g

from config import DATABASE
from app import app


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE, timeout=30)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
        g.db.execute("PRAGMA busy_timeout=30000")

    return g.db


@app.teardown_appcontext
def close_db(error=None):
    connection = g.pop("db", None)

    if connection is not None:
        connection.close()


def rows(sql, args=()):
    return db().execute(sql, args).fetchall()


def row(sql, args=()):
    return db().execute(sql, args).fetchone()


def save(sql, args=()):
    cursor = db().execute(sql, args)
    db().commit()
    return cursor.lastrowid


def count(sql, args=()):
    return row(sql, args)[0]


def insert(table, data):
    keys = list(data)
    placeholders = ",".join("?" for k in keys)

    return save(
        f"INSERT INTO {table} "
        f"({','.join(keys)}) VALUES ({placeholders})",
        tuple(data[k] for k in keys)
    )
