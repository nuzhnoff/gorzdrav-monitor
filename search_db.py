#!/usr/bin/env python3
"""
Интерактивный поиск врача через API Горздрава и добавление в отслеживание.

Сохраняет врача в:
  - doctor_info.json  (словарь id -> инфо)
  - watchlist.json    (список словарей с lpu_id)

Запуск:
  python3 search_db.py
"""

import json
import os
import sys
from pathlib import Path

# Доверяем системным сертификатам (актуально для Orange Pi)
CERT_PATH = "/etc/ssl/certs/ca-certificates.crt"
if os.path.exists(CERT_PATH):
    os.environ.setdefault("SSL_CERT_FILE", CERT_PATH)
    os.environ.setdefault("REQUESTS_CA_BUNDLE", CERT_PATH)

import requests

API = "https://gorzdrav.spb.ru/_api/api/v2"
TIMEOUT = 10

BASE = Path(__file__).resolve().parent
WATCHLIST_FILE = BASE / "watchlist.json"
DOCTOR_INFO_FILE = BASE / "doctor_info.json"

DEFAULT_DISTRICT_ID = "16"  # Пушкинский


def fetch(path: str):
    url = f"{API}{path}"
    try:
        r = requests.get(url, timeout=TIMEOUT)
        if r.status_code != 200:
            print(f"  [!] HTTP {r.status_code}: {url}")
            return []
        data = r.json()
        if not data.get("success"):
            print(f"  [!] API success=false для {path}")
            return []
        return data.get("result") or []
    except Exception as e:
        print(f"  [!] Ошибка запроса {url}: {e}")
        return []


def choose_from_list(title: str, items: list, label_fn):
    """
    Показывает нумерованный список и просит выбрать.
    Поддерживает:
      - номер из списка
      - 's текст' — фильтр по подстроке
      - 'a' — показать все (сбросить фильтр)
      - '0' — отмена
    Возвращает выбранный элемент или None.
    """
    if not items:
        print(f"{title}: пусто.")
        return None

    filtered = items
    while True:
        print(f"\n=== {title} ({len(filtered)} из {len(items)}) ===")
        for i, it in enumerate(filtered, 1):
            print(f"  {i:3d}. {label_fn(it)}")
        print("  0 — назад/отмена | s <текст> — фильтр | a — все")

        try:
            raw = input("Выбор: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None

        if raw == "0":
            return None
        if raw.lower().startswith("s "):
            q = raw[2:].strip().lower()
            filtered = [
                it for it in items
                if q in label_fn(it).lower()
            ]
            if not filtered:
                print("Ничего не найдено по фильтру.")
                filtered = items
            continue
        if raw.lower() == "a":
            filtered = items
            continue
        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(filtered):
                return filtered[idx - 1]
        print("Некорректный ввод.")


def lpu_label(x: dict) -> str:
    short = x.get("lpuShortName") or ""
    full = x.get("lpuFullName") or ""
    addr = x.get("address") or x.get("lpuAddress") or ""
    parts = [short or full or "—"]
    if short and full and full.strip() != short.strip():
        parts.append(full)
    if addr:
        parts.append(addr)
    return f"{' — '.join(parts)} (id={x.get('id')})"


def doctor_label(x: dict) -> str:
    name = x.get("name") or "—"
    did = x.get("id")
    free = x.get("freeTicketCount", 0)
    aria = x.get("ariaNumber") or "—"
    nearest = x.get("nearestDate") or "—"
    return f"{name} (id={did}, талонов: {free}, участок: {aria}, ближайший: {nearest})"


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_doctor(record: dict):
    did = str(record["id"])

    # 1. doctor_info.json — словарь id -> инфо
    info = load_json(DOCTOR_INFO_FILE, {})
    if isinstance(info, list):
        info = {str(x.get("id")): x for x in info if isinstance(x, dict)}
    elif not isinstance(info, dict):
        info = {}
    info[did] = record
    DOCTOR_INFO_FILE.write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 2. watchlist.json — список словарей
    raw = load_json(WATCHLIST_FILE, [])
    if isinstance(raw, dict):
        raw = raw.get("doctors", list(raw.values()))
    if not isinstance(raw, list):
        raw = []

    existing = []
    found = False
    for item in raw:
        if isinstance(item, str):
            item_obj = {"id": item}
        elif isinstance(item, dict):
            item_obj = dict(item)
        else:
            continue
        if str(item_obj.get("id") or item_obj.get("doctor_id")) == did:
            item_obj.update(record)
            found = True
        existing.append(item_obj)

    if not found:
        existing.append(record)

    WATCHLIST_FILE.write_text(
        json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main():
    print("Поиск врача для отслеживания")
    districts = fetch("/shared/districts")
    if not districts:
        print("Не удалось получить список районов.")
        sys.exit(1)

    # Пушкинский по умолчанию ставим первым
    districts.sort(key=lambda d: 0 if str(d.get("id")) == DEFAULT_DISTRICT_ID else 1)

    district = choose_from_list(
        "Районы",
        districts,
        lambda d: f"{d.get('name')} (id={d.get('id')})",
    )
    if not district:
        return

    district_id = str(district["id"])
    district_name = district.get("name", "—")

    lpus = fetch(f"/shared/district/{district_id}/lpus")
    lpu = choose_from_list(
        "Поликлиники (ЛПУ)",
        lpus,
        lpu_label,
    )
    if not lpu:
        return

    lpu_id = str(lpu["id"])
    lpu_name = lpu.get("lpuShortName") or lpu.get("lpuFullName") or "—"

    specs = fetch(f"/schedule/lpu/{lpu_id}/specialties")
    spec = choose_from_list(
        "Специальности",
        specs,
        lambda x: f"{x.get('name')} (id={x.get('id')})",
    )
    if not spec:
        return

    spec_id = str(spec["id"])
    spec_name = spec.get("name", "—")

    doctors = fetch(f"/schedule/lpu/{lpu_id}/speciality/{spec_id}/doctors")
    doctor = choose_from_list(
        "Врачи",
        doctors,
        doctor_label,
    )
    if not doctor:
        return

    record = {
        "id": str(doctor["id"]),
        "lpu_id": lpu_id,
        "name": doctor.get("name", str(doctor["id"])),
        "specialty": spec_name,
        "district": district_name,
        "lpu_name": lpu_name,
        "aria": doctor.get("ariaNumber") or "",
    }

    save_doctor(record)
    print("\n=== Сохранено ===")
    print(f"Врач   : {record['name']} (id={record['id']})")
    print(f"ЛПУ    : {record['lpu_name']} (lpu_id={record['lpu_id']})")
    print(f"Спец.  : {record['specialty']}")
    print(f"Район  : {record['district']}")
    if record.get("aria"):
        print(f"Участок: {record['aria']}")
    print("\nФайлы doctor_info.json и watchlist.json обновлены.")
    print("Теперь можно запускать monitor.py.")


if __name__ == "__main__":
    main()
