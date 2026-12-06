import os
import threading
import time

import psycopg
from flask import Flask, jsonify

app = Flask(__name__)
INSTANCE_ID = os.environ.get("INSTANCE_ID", "instance-1")
PORT = int(os.environ.get("PORT", "5001"))
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5433/lab7"
)

JOB_KEY = 7001
JOB_INTERVAL = 10


@app.get("/health")
def health():
    return jsonify(status="ok", instance_id=INSTANCE_ID)


@app.get("/process")
def process():
    return jsonify(instance_id=INSTANCE_ID)


@app.post("/visits")
def add_visit():
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE counters SET value = value + 1
                WHERE name = 'visits'
                RETURNING value
            """)
            value = cur.fetchone()[0]
    return jsonify(visits=value, instance_id=INSTANCE_ID)


@app.get("/visits")
def get_visits():
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT value FROM counters WHERE name = 'visits'")
            value = cur.fetchone()[0]
    return jsonify(visits=value, instance_id=INSTANCE_ID)


def run_job():
    # Все операции выполняются в одной транзакции.
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(%s)", (JOB_KEY,))
            locked = cur.fetchone()[0]
            slot = int(time.time()) // JOB_INTERVAL * JOB_INTERVAL

            if not locked:
                print(f"[{INSTANCE_ID}] slot={slot}: skipped (lock busy)", flush=True)
                return

            cur.execute("SELECT 1 FROM job_runs WHERE slot = %s", (slot,))
            if cur.fetchone() is not None:
                print(f"[{INSTANCE_ID}] slot={slot}: skipped (already done)", flush=True)
                return

            # Учебная задача: вывод сообщения в журнал.
            print(f"[{INSTANCE_ID}] slot={slot}: running job", flush=True)
            cur.execute("""
                INSERT INTO job_runs (slot, instance_id, started_at)
                VALUES (%s, %s, CURRENT_TIMESTAMP)
            """, (slot, INSTANCE_ID))
    # COMMIT выполнен, транзакционная блокировка освобождена.
    print(f"[{INSTANCE_ID}] slot={slot}: job completed", flush=True)


def periodic_job():
    while True:
        try:
            run_job()
        except psycopg.Error as error:
            print(f"[{INSTANCE_ID}] job error: {error}", flush=True)
        # Следующий запуск — в начале следующего 10-секундного интервала.
        time.sleep(JOB_INTERVAL - time.time() % JOB_INTERVAL)


if __name__ == "__main__":
    threading.Thread(target=periodic_job, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT, debug=False)
