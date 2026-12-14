# Guestbook — базовая наблюдаемость

Учебный сервис гостевой книги на FastAPI + PostgreSQL с базовым стеком наблюдаемости.

## Запуск

1. Скопируйте `.env.example` в `.env`.
2. При необходимости измените локальные пароли в `.env`.
3. Запустите Docker Desktop.
4. В каталоге проекта выполните:

```bash
docker compose up --build
```

## Сервисы

- API: http://localhost:8000
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (логин `admin`, пароль из `GRAFANA_PASSWORD`, по умолчанию `admin`)
- Alertmanager: http://localhost:9093

## Проверки

```bash
curl -i http://localhost:8000/health
curl -i http://localhost:8000/ready
curl -s http://localhost:8000/metrics
```

`/health` проверяет только, что процесс приложения отвечает. `/ready` проверяет PostgreSQL с таймаутом и возвращает HTTP 503 при недоступности базы.

Проверка readiness при остановленной БД:

```bash
docker compose stop db
curl -i http://localhost:8000/health
curl -i http://localhost:8000/ready
docker compose start db
```

Метрики доступны на `/metrics`. RED-дашборд автоматически загружается в Grafana и содержит панели запросов, ошибок и задержки.

## Нагрузка и алерт

Установите k6, затем выполните:

```bash
k6 run load-test.js
```

Правило `GuestbookHighRequestRate` срабатывает, когда средняя частота запросов превышает 2 запроса/сек в течение 10 секунд. Уведомление передаётся Alertmanager на `/alerts/webhook` и записывается приложением как `alert_received`.

Логи приложения:

```bash
docker compose logs -f app
```

Состояние алертов можно посмотреть в Prometheus: Status → Rules / Alerts.

## Остановка

```bash
docker compose down
```

Для удаления также данных PostgreSQL и Grafana:

```bash
docker compose down -v
```

## Примечания

- Не добавляйте `.env` в Git. В репозитории хранится только `.env.example`.
- Пароли в `.env.example` — шаблонные значения; задайте собственные перед использованием.
- Метрики используют ограниченные значения меток (`method`, шаблон маршрута, `status`), а не `user_id` или другие уникальные идентификаторы.
