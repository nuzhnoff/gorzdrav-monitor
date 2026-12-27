#!/usr/bin/env python3
"""Веб-сервер управления Orange Pi для Android-приложения (Solar2D)."""
import subprocess
from flask import Flask, jsonify

app = Flask(__name__)


@app.route("/api/ping")
def ping():
    # Проверка, что сервер жив и телефон до него достаёт
    return jsonify({"ok": True, "msg": "Orange Pi online"})


@app.route("/api/shutdown", methods=["POST"])
def shutdown():
    try:
        # Та же команда, что уже работает от кнопки ESP-01.
        # sudoers уже настроен (NOPASSWD), поэтому пароль не нужен.
        subprocess.run(["sudo", "shutdown", "-h", "now"], check=False)
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500
    return jsonify({"ok": True, "msg": "shutting down"})


if __name__ == "__main__":
    # 0.0.0.0 — слушать все интерфейсы (Ethernet/Wi-Fi), а не только localhost
    app.run(host="0.0.0.0", port=8080)
