import os
import threading
import time

import requests
from flask import Flask, Response, jsonify, request

app = Flask(__name__)

# Общий пул: недоступные экземпляры остаются в списке.
BACKENDS = os.environ.get(
    "BACKENDS", "127.0.0.1:5001,127.0.0.1:5002,127.0.0.1:5003"
)
instances = []
for address in BACKENDS.split(","):
    host, port = address.strip().rsplit(":", 1)
    instances.append({"host": host, "port": int(port), "available": False})
lock = threading.Lock()
request_number = 0


def check_instance(instance):
    url = f"http://{instance['host']}:{instance['port']}/health"
    try:
        response = requests.get(url, timeout=1, allow_redirects=False)
        return response.status_code == 200
    except requests.RequestException:
        return False


def check_all_instances():
    with lock:
        snapshot = list(instances)
    for instance in snapshot:
        available = check_instance(instance)
        with lock:
            instance["available"] = available


def health_check():
    while True:
        check_all_instances()
        time.sleep(5)


def choose_instance():
    global request_number
    with lock:
        active = [instance for instance in instances if instance["available"]]
        if not active:
            return None
        instance = active[request_number % len(active)]
        request_number += 1
        return instance.copy()


@app.get("/instances")
def get_instances():
    with lock:
        return jsonify(instances)


@app.post("/instances")
def add_instance():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="host and port are required"), 400
    host = data.get("host")
    port = data.get("port")
    if not isinstance(host, str) or not host.strip() or type(port) is not int or not 1 <= port <= 65535:
        return jsonify(error="invalid host or port"), 400
    host = host.strip()
    instance = {"host": host, "port": port, "available": False}
    instance["available"] = check_instance(instance)
    with lock:
        if any(item["host"] == host and item["port"] == port for item in instances):
            return jsonify(error="instance already exists"), 409
        instances.append(instance)
        return jsonify(instance), 201


@app.delete("/instances/<host>:<int:port>")
def delete_instance(host, port):
    with lock:
        for instance in instances:
            if instance["host"] == host and instance["port"] == port:
                instances.remove(instance)
                return jsonify(status="deleted", host=host, port=port)
    return jsonify(error="instance not found"), 404


@app.route("/", defaults={"path": ""}, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"], provide_automatic_options=False)
@app.route("/<path:path>", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"], provide_automatic_options=False)
def proxy(path):
    instance = choose_instance()
    if instance is None:
        return jsonify(error="no available instances"), 503

    url = f"http://{instance['host']}:{instance['port']}/{path}"
    headers = {}
    if request.content_type:
        headers["Content-Type"] = request.content_type
    try:
        response = requests.request(
            method=request.method,
            url=url,
            params=request.query_string,
            data=request.get_data(),
            headers=headers,
            timeout=5,
            allow_redirects=False,
        )
    except requests.RequestException:
        return jsonify(error="instance unavailable"), 502

    # Возвращаем тело ответа, код состояния и тип содержимого.
    return Response(
        response.content,
        status=response.status_code,
        content_type=response.headers.get("Content-Type"),
    )


if __name__ == "__main__":
    # Проверяем пул перед приёмом запросов, затем каждые 5 секунд.
    check_all_instances()
    threading.Thread(target=health_check, daemon=True).start()
    app.run(host="0.0.0.0", port=8000, debug=False)
