#!/usr/bin/env python3
"""
Управление списком отслеживаемых врачей.

Примеры:
  python3 watchlist.py list
  python3 watchlist.py add 959 482 "Бодня Наталия Николаевна" "Терапия" "Пушкинский"
  python3 watchlist.py remove 959
"""

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
WATCHLIST_FILE = BASE / "watchlist.json"


def load():
    try:
        data = json.loads(WATCHLIST_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
    if isinstance(data, dict):
        data = data.get("doctors", list(data.values()))
    if not isinstance(data, list):
        return []

    result = []
    for item in data:
        if isinstance(item, str):
            result.append({"id": item, "lpu_id": "", "name": item,
                           "specialty": "—", "district": "—"})
        elif isinstance(item, dict):
            result.append({
                "id": str(item.get("id") or item.get("doctor_id") or ""),
                "lpu_id": str(item.get("lpu_id") or item.get("lpuId") or ""),
                "name": item.get("name") or item.get("doctor_name") or "",
                "specialty": item.get("specialty") or "—",
                "district": item.get("district") or "—",
            })
    return result


def save(doctors):
    WATCHLIST_FILE.write_text(
        json.dumps(doctors, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def cmd_list():
    doctors = load()
    if not doctors:
        print("Список пуст.")
        return
    for d in doctors:
        print(f"{d['id']:>6}  ЛПУ {d['lpu_id'] or '—':>5}  "
              f"{d['name']}  ({d['specialty']}, {d['district']})")


def cmd_add(args):
    if len(args) < 2:
        print("Использование: python3 watchlist.py add <doctor_id> <lpu_id> "
              "[name] [specialty] [district]")
        sys.exit(1)

    doctor_id, lpu_id = str(args[0]), str(args[1])
    name      = args[2] if len(args) > 2 else doctor_id
    specialty = args[3] if len(args) > 3 else "—"
    district  = args[4] if len(args) > 4 else "—"

    doctors = load()
    for d in doctors:
        if d["id"] == doctor_id:
            d.update({"lpu_id": lpu_id, "name": name,
                      "specialty": specialty, "district": district})
            save(doctors)
            print(f"Обновлён врач {doctor_id} (ЛПУ {lpu_id}).")
            return

    doctors.append({
        "id": doctor_id,
        "lpu_id": lpu_id,
        "name": name,
        "specialty": specialty,
        "district": district,
    })
    save(doctors)
    print(f"Добавлен врач {doctor_id} (ЛПУ {lpu_id}).")


def cmd_remove(args):
    if not args:
        print("Использование: python3 watchlist.py remove <doctor_id>")
        sys.exit(1)
    doctor_id = str(args[0])
    doctors = load()
    new = [d for d in doctors if d["id"] != doctor_id]
    if len(new) == len(doctors):
        print(f"Врач {doctor_id} не найден.")
        return
    save(new)
    print(f"Удалён врач {doctor_id}.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        cmd_list()
        sys.exit(0)

    cmd = sys.argv[1].lower()
    rest = sys.argv[2:]
    if cmd == "list":
        cmd_list()
    elif cmd == "add":
        cmd_add(rest)
    elif cmd in ("remove", "del", "delete"):
        cmd_remove(rest)
    else:
        print("Команды: list | add <doctor_id> <lpu_id> [...] | remove <doctor_id>")
