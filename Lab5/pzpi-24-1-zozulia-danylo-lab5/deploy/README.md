# Розгортання системи BedWise

Склад системи:

- `server/` – серверна частина (FastAPI, PostgreSQL 16), образ Docker збирається з `server/Dockerfile`;
- `iot/` – прошивка контролера ESP32 (PlatformIO), середовище `wokwi` – для симулятора Wokwi;
- `deploy/` – ця інструкція.

Серверну частину розгорнуто на платформі Render: вебсервіс Docker і база даних Render Postgres.
Платформа сама отримує сертифікат TLS для адреси `*.onrender.com`, приймає з'єднання HTTPS
і передає запити контейнеру; з'єднання HTTP переадресовуються на HTTPS.

## 1. База даних

Render → New → Postgres:

| Поле           | Значення                                                                                  |
| ------------------ | ------------------------------------------------------------------------------------------------- |
| Name               | `bedwise-db`                                                                                    |
| Database           | `bedwise`                                                                                       |
| User               | `bedwise`                                                                                       |
| Region             | Frankfurt (EU Central)                                                                            |
| PostgreSQL Version | **16** – збігається з версією `pg_dump` в образі сервера |
| Plan               | Free                                                                                              |

Після створення скопіювати `Internal Database URL` (для сервера) та `External Database URL`
(для початкового заповнення з комп'ютера).

## 2. Вебсервіс

Render → New → Web Service → Public Git Repository:
`https://github.com/NureZozuliaDanylo/ark-pzpi-24-1-zozulia-danylo`

| Поле          | Значення                                                            |
| ----------------- | --------------------------------------------------------------------------- |
| Name              | `bedwise`; Render додає до адреси суфікс: `https://bedwise-bzvj.onrender.com` |
| Language          | Docker                                                                      |
| Branch            | `main`                                                                    |
| Region            | той самий, що в бази даних                              |
| Root Directory    | `Lab5/pzpi-24-1-zozulia-danylo-lab5/server`                               |
| Dockerfile Path   | `./Dockerfile`                                                            |
| Instance Type     | Free                                                                        |
| Health Check Path | `/health`                                                                 |

Змінні середовища:

| Змінна                  | Значення                                                                                             |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `BEDWISE_DATABASE_URL`      | `Internal Database URL` бази даних (`postgresql://…` сервер перетворює сам) |
| `BEDWISE_JWT_SECRET`        | кнопка Generate – випадковий рядок                                                     |
| `BEDWISE_SCHEDULER_ENABLED` | `true`                                                                                                     |

Під час запуску контейнер застосовує міграції Alembic (`alembic upgrade head`), потім стартує
uvicorn на порту зі змінної `PORT`. Перевірка: `https://bedwise-bzvj.onrender.com/health`
повертає `{"status":"ok"}`, специфікація API – `https://bedwise-bzvj.onrender.com/docs`.

## 3. Початкові дані та адміністратор

З папки `server/` на комп'ютері (PowerShell):

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.demo setup --url https://bedwise-bzvj.onrender.com
$env:BEDWISE_DATABASE_URL = "<External Database URL>"
python -m scripts.make_admin danylo@example.com
```

`scripts.demo setup` працює через звичайний API: створює користувачів, сад із чотирма грядками,
пристрій і журнал вимірювань та друкує ключ пристрою. Роль адміністратора через API отримати
неможливо, тому `scripts.make_admin` під'єднується до бази даних напряму.

## 4. IoT-клієнт

Реальна плата під'єднується до сервера напряму за адресою `https://bedwise-bzvj.onrender.com`;
адресу сервера, мережу Wi-Fi і ключ задають через вебсторінку налаштування або послідовний порт.

У симуляторі Wokwi мікроконтролер виконує операції над еліптичними кривими в десятки разів
повільніше за справжній (одне множення точки P-256 – близько 1,8 с часу симуляції), тому
рукопожаття TLS не завершується до того, як сервер розриває з'єднання. Через це симульований пристрій
надсилає запити свого API на цей комп'ютер за HTTP, а шлюз `deploy/wokwi_gateway.py` передає їх
серверу за HTTPS. Шлюз пропускає лише запити `/api/v1/iot/` і приймає з'єднання тільки від
програм цього комп'ютера.

```
python deploy/wokwi_gateway.py
cd iot
pio run -e wokwi
```

Прошивка для Wokwi під'єднується до мережі `Wokwi-GUEST` і до адреси
`http://host.wokwi.internal:8090` (`BEDWISE_SERVER_URL` у `platformio.ini`). Після запуску
симулятора залишається ввести ключ пристрою: `set device_key <ключ>`.

Сертифікат сервера реальна плата перевіряє за кореневими сертифікатами з `iot/src/root_certificate.h`:
ISRG Root X1 (Let's Encrypt) і GlobalSign Root CA (ланцюжок Google Trust Services, яким
користується Render).

## 5. Обмеження безкоштовного тарифу

- Вебсервіс зупиняється після 15 хвилин без запитів; перший запит після цього чекає запуску
  контейнера до хвилини. Пристрій, що надсилає дані щохвилини, не дає сервісу зупинитися.
- Файлова система контейнера тимчасова: резервні копії в `/srv/data` зникають після
  перезапуску, тому копію після створення завантажують на комп'ютер (`GET /api/v1/admin/backups/{name}`).
- Безкоштовна база даних діє 30 днів.

## 6. Розгортання на власному сервері

`server/docker-compose.yml` запускає PostgreSQL 16 і сервер у контейнерах:
`docker compose up -d --build --wait`. Перед ним ставлять обернений проксі (наприклад, Nginx) із
сертифікатом TLS; адміністратор може завантажити сертифікат або створити самопідписаний через
API (`/api/v1/admin/certificate`), файли зберігаються в `/srv/data/certificates`.
