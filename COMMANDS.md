sudo systemctl status gorzdrav-monitor.servicecd ~/gorzdrav_spb_checkbot && cat > COMMANDS.md << 'EOF'
# Шпаргалка по управлению Gorzdrav Monitor

## Управление монитором (systemd)

    sudo systemctl start gorzdrav-monitor.service      # запустить
    sudo systemctl stop gorzdrav-monitor.service       # остановить
    sudo systemctl restart gorzdrav-monitor.service    # перезапустить
    sudo systemctl status gorzdrav-monitor.service     # статус
    sudo journalctl -u gorzdrav-monitor.service -f     # логи в реальном времени
    sudo journalctl -u gorzdrav-monitor.service -n 50  # последние 50 строк
    sudo journalctl -u gorzdrav-monitor.service --since today  # за сегодня
    sudo systemctl disable gorzdrav-monitor.service    # отключить автозапуск
    sudo systemctl enable gorzdrav-monitor.service     # включить автозапуск

## Работа с проектом

    cd ~/gorzdrav_spb_checkbot       # перейти в проект
    source venv/bin/activate          # активировать venv
    deactivate                        # выйти из venv
    python build_db.py                # собрать базу врачей (один раз)
    python search_db.py               # интерактивный поиск + выбор врача
    python monitor.py                 # запустить монитор вручную (для теста)
    python test_email.py              # проверить отправку email

## Работа с базой данных

    # Сколько всего врачей
    python -c "import sqlite3; c=sqlite3.connect('doctors.db'); print(c.execute('SELECT COUNT(*) FROM doctors').fetchone()[0]); c.close()"

    # Найти врача по ID
    python -c "import sqlite3; c=sqlite3.connect('doctors.db'); print(c.execute('SELECT id,name,speciality_name,lpu_name FROM doctors WHERE id=?',('959',)).fetchone()); c.close()"

    # Найти врачей по фамилии
    python -c "import sqlite3; c=sqlite3.connect('doctors.db'); [print(r) for r in c.execute(\"SELECT id,name,speciality_name,lpu_name FROM doctors WHERE name LIKE '%Иванов%'\").fetchall()]; c.close()"

    # Список поликлиник
    python -c "import sqlite3; c=sqlite3.connect('doctors.db'); [print(r) for r in c.execute('SELECT DISTINCT lpu_id, lpu_name FROM doctors ORDER BY lpu_name').fetchall()]; c.close()"

    # Врачей по поликлиникам
    python -c "import sqlite3; c=sqlite3.connect('doctors.db'); [print(r) for r in c.execute('SELECT lpu_name, COUNT(*) FROM doctors GROUP BY lpu_name ORDER BY COUNT(*) DESC').fetchall()]; c.close()"

## Работа с doctor_info.json

    cat doctor_info.json                    # посмотреть
    python -m json.tool doctor_info.json    # красиво
    nano doctor_info.json                   # редактировать

## Работа с .env

    cat .env | sed 's/\(YANDEX_PASSWORD="\).*/\1***"/'   # посмотреть (пароль замазан)
    nano .env                                             # редактировать
    python -c "from dotenv import load_dotenv; import os; load_dotenv(); print('LOGIN:', os.getenv('YANDEX_LOGIN')); print('TO:', os.getenv('EMAIL_RECEIVER'))"

## Git

    git status                                # статус
    git ls-files                              # файлы в репозитории
    git ls-files | grep -E "\.env$|doctor_info\.json$|\.db$|venv/"   # проверить секреты
    git log --oneline -10                     # история коммитов
    git diff monitor.py                       # изменения в файле
    git add monitor.py                        # добавить файл
    git add -A                                # добавить всё
    git commit -m "Описание"                  # закоммитить
    git push                                  # запушить
    git pull                                  # подтянуть
    git remote -v                             # проверить remote

## Токен GitHub

    git config --global credential.helper 'cache --timeout=86400'   # кеш на 24 часа
    # При push: Username = nuzhnoff, Password = Personal Access Token (не пароль!)

## Система

    ip addr show | grep "inet "                                    # IP-адрес
    cat /sys/class/thermal/thermal_zone0/temp | awk '{print $1/1000 " °C"}'   # температура CPU
    df -h                                                           # место на диске
    free -h                                                         # память
    sudo reboot                                                     # перезагрузка
    sudo shutdown -h now                                            # выключение

## SSH (с компьютера)

    ssh nuzhnoff@192.168.0.108

## Быстрый чек-лист

    cd ~/gorzdrav_spb_checkbot && source venv/bin/activate

    sudo systemctl status gorzdrav-monitor.service | grep Active     # монитор запущен?
    sudo journalctl -u gorzdrav-monitor.service -n 5                 # логи идут?
    cat doctor_info.json | python -m json.tool                       # врач выбран?
    ls -lh doctors.db                                                # база на месте?
    python test_email.py                                             # почта настроена?

## Алиасы (добавить в ~/.bashrc)

    alias gz-logs='sudo journalctl -u gorzdrav-monitor.service -f'
    alias gz-status='sudo systemctl status gorzdrav-monitor.service'
    alias gz-restart='sudo systemctl restart gorzdrav-monitor.service'
    alias gz-stop='sudo systemctl stop gorzdrav-monitor.service'
    alias gz-start='sudo systemctl start gorzdrav-monitor.service'
    alias gz-doc='python -m json.tool ~/gorzdrav_spb_checkbot/doctor_info.json'
    alias gz-cd='cd ~/gorzdrav_spb_checkbot && source venv/bin/activate'

Применить: source ~/.bashrc

## Типичные проблемы

| Проблема | Команда |
|---|---|
| Монитор не работает | sudo systemctl status gorzdrav-monitor.service |
| Письма не приходят | python test_email.py |
| Талоны не находятся | sudo journalctl -u gorzdrav-monitor.service -n 20 |
| Сменил врача — не переключился | sudo systemctl restart gorzdrav-monitor.service |
| База устарела | python build_db.py |
| Git спрашивает пароль | git config --global credential.helper 'cache --timeout=86400', при push — токен |
| Случайно закоммитил секрет | git rm --cached .env doctor_info.json, перевыпустить токен/пароль |
EOF
grep -qxF 'COMMANDS.md' .gitignore || echo 'COMMANDS.md' >> .gitignore
git check-ignore -v COMMANDS.md
wc -l COMMANDS.md
