# Лабораторная работа: мониторинг приложения с использованием Prometheus и Grafana

## Цель

Изучить основы мониторинга приложений: написать приложение с метриками в формате Prometheus, развернуть стенд в Docker Compose, настроить сбор метрик, составить PromQL-запросы и собрать дашборд в Grafana.

## Архитектура

```
app:8000  --HTTP /metrics-->  prometheus:9090  --PromQL-->  grafana:3000
```

Три контейнера работают в общей сети Docker Compose и обращаются друг к другу по именам сервисов. Приложение генерирует метрики, Prometheus опрашивает его каждые 5 секунд и хранит историю, Grafana запрашивает данные у Prometheus и рисует графики.

| Сервис | Образ | Доступ с компьютера |
|---|---|---|
| app | собирается из `Dockerfile` | http://localhost:8000/metrics |
| prometheus | prom/prometheus:v3.0.1 | http://localhost:9090 |
| grafana | grafana/grafana:11.3.0 | http://localhost:3000 |

## Запуск

```bash
docker compose up -d --build
docker compose ps
```

В Grafana нужно добавить источник данных Prometheus с адресом `http://prometheus:9090` и импортировать дашборд из [`grafana-dashboard.json`](grafana-dashboard.json).

## Метрики

| Метрика | Тип | Назначение |
|---|---|---|
| `lab_events_total` | Counter | общее количество событий, только растёт |
| `lab_temperature_celsius` | Gauge | текущая температура, 18–30 °C |
| `lab_load_percent` | Gauge | текущая загрузка, 5–95 % |
| `lab_operation_duration_seconds` | Histogram | распределение продолжительности операций по интервалам |

## Проверка работы

**Запущены три контейнера:**

![docker compose ps](screenshots/1_docker_compose_ps.png)

**Приложение отдаёт метрики:**

![Метрики приложения](screenshots/2_metrics.png)

**Prometheus получает метрики, состояние UP:**

![Targets](screenshots/3_prometheus_targets.png)

**Запрос `lab_temperature_celsius` в Prometheus:**

![Запрос в Prometheus](screenshots/4_prometheus_query.png)

**Источник данных в Grafana проверен:**

![Источник данных](screenshots/5_grafana_datasource.png)

**Базовый дашборд, пять обязательных панелей:**

![Базовый дашборд](screenshots/6_dashboard_before.png)

**Итоговый дашборд с дополнительной панелью:**

![Итоговый дашборд](screenshots/7_dashboard_final.png)

## PromQL-запросы

| Панель | Запрос | Что показывает |
|---|---|---|
| Текущая температура | `lab_temperature_celsius` | последнее значение температуры |
| Смоделированная загрузка | `lab_load_percent` | последнее значение загрузки |
| Интенсивность генерации событий | `sum(rate(lab_events_total[1m]))` | среднее число событий в секунду за минуту, около 0,87 |
| Продолжительность операций | `histogram_quantile(0.95, sum by (le) (rate(lab_operation_duration_seconds_bucket[5m])))` | время, в которое укладываются 95 % операций, около 0,28 с |
| Общее количество событий | `lab_events_total` | накопленное значение счётчика |
| Максимальная температура за 5 минут | `max_over_time(lab_temperature_celsius[5m])` | наибольшее значение за последние 5 минут |

Значения согласуются с кодом. Один цикл занимает 1 с паузы и в среднем 0,155 с операции, то есть 1 / 1,155 ≈ 0,87 события в секунду. Продолжительность операции распределена равномерно от 0,01 до 0,3 с, поэтому 95-й процентиль близок к 0,285 с.

## Самостоятельное задание

### Изменение параметра

В `app.py` увеличен шаг случайного изменения температуры:

```python
# было
temperature += random.uniform(-0.5, 0.5)
# стало
temperature += random.uniform(-2.0, 2.0)
```

Приложение пересобрано командой `docker compose up -d --build app`.

![Температура до и после изменения](screenshots/8_temperature_change.png)

Перезапуск был в 15:52 (на графике время UTC, 12:52). После него кривая стала гораздо резче. Стандартное отклонение температуры за 5 минут, `stddev_over_time(lab_temperature_celsius[5m])`, выросло с 1,1 до 3,6 °C. Границы 18–30 °C не менялись.

Счётчик `lab_events_total` после перезапуска начал считать с нуля, это видно по провалу на панели «Общее количество событий». При этом график интенсивности не нарушился: `rate()` учитывает сброс счётчика.

### Дополнительная панель

**Максимальная температура за 5 минут**, тип Time series, запрос `max_over_time(lab_temperature_celsius[5m])`.

Датчик показывает только текущее значение, и короткий скачок легко пропустить. Панель сохраняет пик видимым ещё 5 минут. На итоговом дашборде она держится на 30 °C: температура доходила до верхней границы и до изменения параметра, и после него.

## Исходный код

### app.py

```python
import random
import time

from prometheus_client import (
    Counter,
    Gauge,
    Histogram,
    start_http_server,
)


EVENTS_TOTAL = Counter(
    "lab_events_total",
    "Общее количество сгенерированных событий",
)

TEMPERATURE = Gauge(
    "lab_temperature_celsius",
    "Смоделированная температура в градусах Цельсия",
)

LOAD_PERCENT = Gauge(
    "lab_load_percent",
    "Смоделированная загрузка в процентах",
)

OPERATION_DURATION = Histogram(
    "lab_operation_duration_seconds",
    "Продолжительность выполнения смоделированной операции",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5),
)


def main():
    # HTTP-сервер предоставляет метрики на порту 8000.
    start_http_server(8000)

    temperature = 22.0

    while True:
        operation_started = time.monotonic()

        # Имитация выполнения полезной работы.
        time.sleep(random.uniform(0.01, 0.3))

        operation_duration = time.monotonic() - operation_started

        OPERATION_DURATION.observe(operation_duration)
        EVENTS_TOTAL.inc()

        # Случайное изменение температуры в заданных пределах.
        temperature += random.uniform(-2.0, 2.0)
        temperature = max(18.0, min(30.0, temperature))

        TEMPERATURE.set(temperature)
        LOAD_PERCENT.set(random.uniform(5.0, 95.0))

        time.sleep(1)


if __name__ == "__main__":
    main()
```

### requirements.txt

```
prometheus-client==0.21.1
```

### Dockerfile

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

EXPOSE 8000

CMD ["python", "-u", "app.py"]
```

### prometheus.yml

```yaml
global:
  scrape_interval: 5s
  evaluation_interval: 15s

scrape_configs:
  - job_name: monitoring-lab-app
    static_configs:
      - targets:
          - app:8000
```

### compose.yaml

```yaml
services:
  app:
    build:
      context: .
    ports:
      - "8000:8000"
    restart: unless-stopped

  prometheus:
    image: prom/prometheus:v3.0.1
    command:
      - --config.file=/etc/prometheus/prometheus.yml
      - --storage.tsdb.retention.time=1d
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - prometheus-data:/prometheus
    ports:
      - "9090:9090"
    depends_on:
      - app
    restart: unless-stopped

  grafana:
    image: grafana/grafana:11.3.0
    environment:
      GF_SECURITY_ADMIN_USER: admin
      GF_SECURITY_ADMIN_PASSWORD: admin
      GF_USERS_ALLOW_SIGN_UP: "false"
    volumes:
      - grafana-data:/var/lib/grafana
    ports:
      - "3000:3000"
    depends_on:
      - prometheus
    restart: unless-stopped

volumes:
  prometheus-data:
  grafana-data:
```

## Контрольные вопросы

1. **Что такое метрика и временной ряд?** Метрика — числовой показатель состояния системы. Временной ряд — последовательность её значений с отметками времени. В Prometheus ряд определяется именем метрики и набором меток.
2. **Чем модель сбора Prometheus отличается от push-модели?** Prometheus сам опрашивает приложения (pull). В push-модели приложения отправляют данные на сервер. При pull сервер управляет частотой опроса и сразу видит, что приложение недоступно.
3. **Чем Counter отличается от Gauge?** Counter только растёт и обнуляется при перезапуске, например число событий. Gauge может и расти, и падать, например температура.
4. **Для чего нужен Histogram?** Чтобы хранить распределение значений по интервалам и считать по нему процентили и среднее, например время выполнения операций.
5. **Почему для скорости изменения счётчика используется `rate()`?** Сам счётчик показывает накопленную сумму. `rate()` вычисляет средний прирост в секунду за интервал и учитывает сбросы счётчика.
6. **Чем отличаются `rate()` и `increase()`?** `rate()` возвращает прирост в секунду, `increase()` — полный прирост за интервал. `increase(x[5m])` равно `rate(x[5m])`, умноженному на 300 секунд.
7. **Почему указан `app:8000`, а не `localhost:8000`?** Внутри контейнера Prometheus `localhost` — это сам этот контейнер. Имя сервиса `app` встроенный DNS Docker Compose преобразует в адрес нужного контейнера.
8. **Почему Grafana обращается к `http://prometheus:9090`?** Запрос к источнику данных выполняет сервер Grafana из своего контейнера, а не браузер. Prometheus доступен ему по имени сервиса.
9. **Что означает состояние UP?** Последний опрос цели прошёл успешно: приложение ответило и отдало метрики в правильном формате.
10. **Какие преимущества даёт Docker Compose?** Весь стенд описан в одном файле и запускается одной командой, версии образов зафиксированы, сеть и тома создаются автоматически, результат одинаков на разных компьютерах.

## Вывод

Создан стенд мониторинга из трёх контейнеров. Приложение отдаёт четыре собственные метрики трёх типов, Prometheus собирает их каждые 5 секунд, Grafana показывает на шести панелях. Изменение параметра в коде сразу отразилось на графиках, а измеренные значения совпали с расчётными. Опыт с перезапуском показал, зачем для счётчиков нужна функция `rate()`: накопленное значение обнулилось, а интенсивность осталась верной.
