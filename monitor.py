#!/usr/bin/env python3
"""
Gorzdrav Monitor — отслеживает появление талонов и уведомляет по email.
Использует актуальный эндпоинт с lpu_id.
"""

import json
import os
import smtplib
import time
import traceback
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

# Страховка для systemd/cron: доверять системным сертификатам
CERT_PATH = "/etc/ssl/certs/ca-certificates.crt"
if os.path.exists(CERT_PATH):
    os.environ.setdefault("SSL_CERT_FILE", CERT_PATH)
    os.environ.setdefault("REQUESTS_CA_BUNDLE", CERT_PATH)

import requests
from dotenv import load_dotenv

load_dotenv()

# ================== КОНФИГ ==================
API_BASE = "https://gorzdrav.spb.ru/_api/api/v2"
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "60"))

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
EMAIL_FROM = os.getenv("EMAIL_FROM", SMTP_USER)
EMAIL_TO   = os.getenv("EMAIL_TO", "")

REQUEST_TIMEOUT = 15
RETRY_COUNT = 3
RETRY_DELAY = 3

# ================== ФАЙЛЫ ==================
BASE             = Path(__file__).resolve().parent
STATE_FILE       = BASE / "state.json"
WATCHLIST_FILE   = BASE / "watchlist.json"
DOCTOR_INFO_FILE = BASE / "doctor_info.json"
LAST_CHECK_FILE  = BASE / "last_check.json"


# ================== УТИЛИТЫ ==================
def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, data):
    try:
        Path(path).write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as e:
        log(f"не удалось записать {path}: {e}")


def is_paused() -> bool:
    return bool(load_json(STATE_FILE, {}).get("paused", False))


def log(msg: str) -> None:
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


# ================== API ==================
def api_get(path: str, retries: int = RETRY_COUNT):
    url = f"{API_BASE}{path}"
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(url, timeout=REQUEST_TIMEOUT)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            last_err = e
            if attempt < retries:
                log(f"retry {attempt}/{retries - 1} для {path}: {e}")
                time.sleep(RETRY_DELAY * attempt)
    raise last_err


def _parse_slot_item(item):
    """Превращает один элемент ответа API в унифицированный словарь."""
    if not isinstance(item, dict):
        return None

    # Дата/время могут быть в visitStart (ISO) или в visitDate + visitTime
    visit_start = item.get("visitStart") or ""
    visit_end = item.get("visitEnd") or ""
    date = item.get("visitDate") or ""
    tm = item.get("visitTime") or ""

    if visit_start:
        # например 2026-01-10T09:00:00
        date = visit_start[:10]
        tm = visit_start[11:16]
    elif not (date or tm):
        return None

    address = (
        item.get("address")
        or item.get("room")
        or item.get("ariaNumber")
        or item.get("cabinet")
        or ""
    )
    return {
        "date": date,
        "time": tm,
        "end": visit_end[11:16] if len(visit_end) >= 16 else "",
        "address": address,
        "id": str(item.get("id") or item.get("visitId") or ""),
    }


def extract_slots(data):
    """
    Терпимо разбирает ответ API: result может быть списком или словарём
    с ключами freeTickets / appointments.
    """
    if not data or not data.get("success"):
        return []

    result = data.get("result")
    candidates = []

    if isinstance(result, list):
        candidates = result
    elif isinstance(result, dict):
        if isinstance(result.get("freeTickets"), list):
            candidates = result["freeTickets"]
        elif isinstance(result.get("appointments"), list):
            candidates = result["appointments"]
        elif result.get("visitStart") or result.get("visitDate"):
            candidates = [result]

    slots = []
    for item in candidates:
        parsed = _parse_slot_item(item)
        if parsed:
            slots.append(parsed)
    return slots


def check_doctor(doctor_id: str, lpu_id: str):
    """
    Запрашивает свободные талоны врача через актуальный эндпоинт с lpu_id.
    """
    path = f"/schedule/lpu/{lpu_id}/doctor/{doctor_id}/appointments"
    data = api_get(path)
    return extract_slots(data)


def build_link(doctor_id: str, lpu_id: str = "") -> str:
    return "https://gorzdrav.spb.ru/service-lpu/talon"


# ================== EMAIL ==================
def send_email(subject: str, body_html: str, body_text: str) -> bool:
    if not (SMTP_USER and SMTP_PASS and EMAIL_TO):
        log("email не настроен (SMTP_USER/SMTP_PASS/EMAIL_TO) — пропуск")
        return False
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = EMAIL_FROM
        msg["To"] = EMAIL_TO
        msg.attach(MIMEText(body_text, "plain", "utf-8"))
        msg.attach(MIMEText(body_html, "html", "utf-8"))

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
            s.starttls()
            s.login(SMTP_USER, SMTP_PASS)
            s.send_message(msg)
        return True
    except Exception as e:
        log(f"ошибка отправки email: {e}")
        return False


def format_slots_text(slots):
    return "\n".join(
        f"• {s['date']} {s['time']} — {s['address']}" for s in slots
    )


def format_slots_html(doctor, slots, link):
    rows = "".join(
        f"<tr><td>{s['date']}</td><td>{s['time']}</td>"
        f"<td>{s['address']}</td></tr>"
        for s in slots
    )
    return f"""<html><body style="font-family: sans-serif;">
<h2>Найдены талоны: {doctor.get('name', doctor['id'])}</h2>
<p><b>Специальность:</b> {doctor.get('specialty', '—')}<br>
   <b>Район:</b> {doctor.get('district', '—')}<br>
   <b>ЛПУ:</b> {doctor.get('lpu_id', '—')}</p>
<table border="1" cellpadding="6" cellspacing="0">
  <tr><th>Дата</th><th>Время</th><th>Адрес/кабинет</th></tr>
  {rows}
</table>
<p><a href="{link}">Открыть в Горздраве</a></p>
</body></html>"""


def notify(doctor, slots):
    link = build_link(doctor["id"], doctor.get("lpu_id", ""))
    subject = f"Gorzdrav: талон к {doctor.get('name', doctor['id'])} ({len(slots)})"
    text = (
        f"Найдено талонов: {len(slots)}\n"
        f"Врач: {doctor.get('name', doctor['id'])}\n"
        f"Ссылка: {link}\n\n{format_slots_text(slots)}"
    )
    html = format_slots_html(doctor, slots, link)
    ok = send_email(subject, html, text)
    log(f"→ уведомление: {doctor.get('name', doctor['id'])} "
        f"({len(slots)} талонов) {'ok' if ok else 'FAIL'}")


# ================== WATCHLIST ==================
def load_doctors():
    raw = load_json(WATCHLIST_FILE, [])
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
            "lpu_id": str(merged.get("lpu_id") or merged.get("lpuId") or ""),
            "name": (merged.get("name") or merged.get("doctor_name")
                     or merged.get("fio") or merged["id"]),
            "specialty": (merged.get("specialty") or merged.get("speciality")
                          or merged.get("spec") or "—"),
            "district": (merged.get("district") or merged.get("district_id")
                         or merged.get("area") or "—"),
        })
    return result


# ================== ОДНА ИТЕРАЦИЯ ==================
def run_cycle(doctors):
    total_slots = 0
    errors = []

    for d in doctors:
        if is_paused():
            log("⏸ пауза во время цикла — прерываю итерацию")
            break

        lpu_id = d.get("lpu_id")
        if not lpu_id:
            msg = f"у врача {d['id']} отсутствует lpu_id — пропуск"
            log(msg)
            errors.append(msg)
            continue

        try:
            slots = check_doctor(d["id"], lpu_id)
        except Exception as e:
            log(f"ошибка для {d['id']} (ЛПУ {lpu_id}): {e}")
            errors.append(f"{d['id']}: {e}")
            continue

        log(f"врач {d['id']} ({d.get('name', '')}): найдено талонов {len(slots)}")
        if slots:
            total_slots += len(slots)
            notify(d, slots)

        time.sleep(0.5)

    save_json(LAST_CHECK_FILE, {
        "at":            datetime.now().isoformat(timespec="seconds"),
        "doctors_count": len(doctors),
        "slots_found":   total_slots,
        "errors":        errors or None,
    })
    log(f"цикл завершён: врачей={len(doctors)}, талонов={total_slots}, "
        f"ошибок={len(errors)}")


# ================== MAIN ==================
def main():
    log(f"Gorzdrav Monitor запущен (интервал {CHECK_INTERVAL}s)")
    if not (SMTP_USER and SMTP_PASS and EMAIL_TO):
        log("⚠ email не настроен — уведомления отправляться не будут")

    while True:
        try:
            if is_paused():
                log("⏸ пауза — пропускаю цикл")
                time.sleep(CHECK_INTERVAL)
                continue

            doctors = load_doctors()
            if not doctors:
                log("watchlist пуст — нечего проверять")
            else:
                log(f"проверяю {len(doctors)} врачей...")
                run_cycle(doctors)

            time.sleep(CHECK_INTERVAL)

        except KeyboardInterrupt:
            log("остановлено пользователем")
            break
        except Exception as e:
            log(f"непредвиденная ошибка: {e}")
            traceback.print_exc()
            time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
