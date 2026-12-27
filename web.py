#!/usr/bin/env python3
"""
Локальная веб-панель Gorzdrav Monitor для Orange Pi.
Только стандартная библиотека. Доступ только в пределах LAN.

Запуск:  python3 web.py
Открыть: http://192.168.0.102:8080
"""
import html
import json
import os
import subprocess
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent
STATE_FILE       = BASE / "state.json"
WATCHLIST_FILE   = BASE / "watchlist.json"
DOCTOR_INFO_FILE = BASE / "doctor_info.json"
LAST_CHECK_FILE  = BASE / "last_check.json"

HOST = "0.0.0.0"
PORT = 8080


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, data):
    Path(path).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def is_paused() -> bool:
    return bool(load_json(STATE_FILE, {}).get("paused", False))


def set_paused(paused: bool) -> None:
    save_json(STATE_FILE, {
        "paused": paused,
        "changed_at": datetime.now().isoformat(timespec="seconds"),
    })


def normalize_doctors():
    raw      = load_json(WATCHLIST_FILE, [])
    info_raw = load_json(DOCTOR_INFO_FILE, {})

    info_list = []
    if isinstance(info_raw, dict):
        if any(k in info_raw for k in ("id", "doctor_id")):
            info_list = [info_raw]
        else:
            info_list = list(info_raw.values())
    elif isinstance(info_raw, list):
        info_list = info_raw

    info_by_id = {}
    for d in info_list:
        if not isinstance(d, dict):
            continue
        did = str(d.get("id") or d.get("doctor_id") or "")
        if did:
            info_by_id[did] = d

    if isinstance(raw, dict):
        raw = raw.get("doctors", list(raw.values()))
    if not isinstance(raw, list):
        raw = []

    result = []
    for item in raw:
        if isinstance(item, str):
            did = item
            merged = {"id": did}
            merged.update(info_by_id.get(did, {}))
        elif isinstance(item, dict):
            did = str(item.get("id") or item.get("doctor_id") or "")
            merged = {"id": did}
            merged.update(info_by_id.get(did, {}))
            merged.update(item)
        else:
            continue

        result.append({
            "id": merged.get("id") or merged.get("doctor_id") or "",
            "name": (merged.get("name") or merged.get("doctor_name")
                     or merged.get("fio") or merged["id"]),
            "specialty": (merged.get("specialty") or merged.get("speciality")
                          or merged.get("spec") or "—"),
            "district": (merged.get("district") or merged.get("district_id")
                         or merged.get("area") or "—"),
        })
    return result


PAGE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="20">
<title>Gorzdrav Monitor — Orange Pi</title>
<style>
  :root {{ color-scheme: light; }}
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
         max-width: 900px; margin: 2rem auto; padding: 0 1rem; color: #1f2937; }}
  h1 {{ margin: 0 0 .25rem; font-size: 1.6rem; }}
  h2 {{ margin-top: 2rem; font-size: 1.2rem; }}
  .muted {{ color: #6b7280; font-size: .9rem; }}
  .status {{ display: inline-block; padding: .25rem .75rem; border-radius: 999px;
             font-weight: 600; font-size: .95rem; }}
  .status.running {{ background: #d1fae5; color: #065f46; }}
  .status.paused  {{ background: #fee2e2; color: #991b1b; }}
  .card {{ background: #f9fafb; border: 1px solid #e5e7eb;
           border-radius: 10px; padding: 1rem 1.25rem; margin: 1.25rem 0; }}
  .actions {{ display: flex; flex-wrap: wrap; gap: .75rem; margin-top: .75rem; }}
  button {{ font: inherit; font-weight: 600; padding: .65rem 1.25rem;
            border: none; border-radius: 8px; cursor: pointer; }}
  button.pause  {{ background: #f97316; color: #fff; }}
  button.pause:hover  {{ background: #ea580c; }}
  button.resume {{ background: #16a34a; color: #fff; }}
  button.resume:hover {{ background: #15803d; }}
  button.poweroff {{ background: #dc2626; color: #fff; }}
  button.poweroff:hover {{ background: #b91c1c; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: .5rem; }}
  th, td {{ text-align: left; padding: .55rem .5rem;
            border-bottom: 1px solid #e5e7eb; vertical-align: top; }}
  th {{ background: #f3f4f6; font-weight: 600; font-size: .9rem; }}
  code {{ background: #f3f4f6; padding: .1rem .35rem; border-radius: 4px;
          font-size: .88rem; }}
  a.refresh {{ color: #2563eb; text-decoration: none; }}
</style>
</head>
<body>
<h1>Gorzdrav Monitor</h1>
<p class="muted">Orange Pi PC · локальная панель управления</p>

<div class="card">
  <p style="margin: 0;">Статус монитора: {status_html}</p>
  <div class="actions">
    <form method="post" action="/toggle" style="margin:0;">
      {toggle_button_html}
    </form>
    <form method="post" action="/poweroff" style="margin:0;"
          onsubmit="return confirm('Выключить Orange Pi? Веб-панель и монитор перестанут работать, пока вы снова не включите питание.');">
      <button class="poweroff" type="submit">⏻ Выключить Orange Pi</button>
    </form>
  </div>
</div>

{last_check_html}

<h2>Сейчас отслеживается ({doctors_count})</h2>
{watching_html}

<p class="muted" style="margin-top: 2rem;">
  Автообновление каждые 20 секунд ·
  <a class="refresh" href="/">Обновить сейчас</a><br>
  Время на Orange Pi: {now}
</p>
</body>
</html>"""


def render_page() -> str:
    paused = is_paused()

    if paused:
        status_html = '<span class="status paused">⏸ На паузе</span>'
        toggle_button_html = (
            '<button class="resume" type="submit">'
            '▶ Возобновить мониторинг</button>'
        )
    else:
        status_html = '<span class="status running">● Активен</span>'
        toggle_button_html = (
            '<button class="pause" type="submit">'
            '⏸ Поставить на паузу</button>'
        )

    doctors = normalize_doctors()
    doctors_count = len(doctors)

    if doctors:
        rows = "".join(
            "<tr>"
            f"<td>{html.escape(str(d['name']))}</td>"
            f"<td>{html.escape(str(d['specialty']))}</td>"
            f"<td>{html.escape(str(d['district']))}</td>"
            f"<td><code>{html.escape(str(d['id']))}</code></td>"
            "</tr>"
            for d in doctors
        )
        watching_html = (
            "<table>"
            "<thead><tr>"
            "<th>Врач</th><th>Специальность</th><th>Район</th><th>ID</th>"
            "</tr></thead>"
            f"<tbody>{rows}</tbody>"
            "</table>"
        )
    else:
        watching_html = '<p class="muted">watchlist пуст — отслеживать нечего.</p>'

    last = load_json(LAST_CHECK_FILE, None)
    if isinstance(last, dict) and last.get("at"):
        errors = last.get("errors")
        errors_html = ""
        if errors:
            errors_html = (
                '<br><span style="color:#991b1b;">Ошибки: '
                + html.escape(", ".join(map(str, errors)))
                + '</span>'
            )
        last_check_html = (
            '<div class="card">'
            '<strong>Последняя проверка:</strong> '
            f'{html.escape(str(last.get("at", "")))}<br>'
            f'Врачей проверено: '
            f'{html.escape(str(last.get("doctors_count", "—")))}, '
            f'найдено талонов: '
            f'{html.escape(str(last.get("slots_found", "—")))}'
            f'{errors_html}'
            '</div>'
        )
    else:
        last_check_html = (
            '<div class="card muted">'
            'Последняя проверка: данных пока нет (монитор ещё не завершил цикл).'
            '</div>'
        )

    return PAGE.format(
        status_html=status_html,
        toggle_button_html=toggle_button_html,
        last_check_html=last_check_html,
        doctors_count=doctors_count,
        watching_html=watching_html,
        now=datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
    )


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body="", content_type="text/html; charset=utf-8",
              extra_headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", ""):
            try:
                self._send(200, render_page())
            except Exception as e:
                self._send(500, f"<h1>Ошибка</h1><pre>{html.escape(str(e))}</pre>")
        else:
            self._send(404, "<h1>404</h1>")

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
        except Exception:
            pass

        if path == "/toggle":
            set_paused(not is_paused())
            self._send(303, "", extra_headers={"Location": "/"})
        elif path == "/poweroff":
            # Выключаем Orange Pi. Сначала отвечаем браузеру, потом выключаемся.
            self._send(200, (
                "<!doctype html><meta charset='utf-8'>"
                "<h1>Выключение Orange Pi…</h1>"
                "<p>Питание можно будет вернуть только физически "
                "(кнопка/розетка).</p>"
            ))
            try:
                self.wfile.flush()
            except Exception:
                pass
            subprocess.Popen(["sudo", "shutdown", "-h", "now"])
        else:
            self._send(404, "Not found")

    def log_message(self, fmt, *args):
        print(f"[web] {self.address_string()} — {fmt % args}")


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Веб-панель: http://192.168.0.102:{PORT} (слушает {HOST}:{PORT})")
    print("Остановить: Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлено.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
