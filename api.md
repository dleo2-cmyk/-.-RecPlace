# Контракт API в объёме labs

База: `http://127.0.0.1:8787/labs/v1` (мок) → тот же путь на настоящем API, когда он появится.
Только чтение. В каждом ответе есть `collected_at` — дата сбора данных.

## Как связаны клиент и компания

Клиент агентства и компания в песочнице — **одно и то же**, просто у них разные
идентификаторы: `cl-01` в портфеле = `lab-1` в данных присутствия, `cl-02` = `lab-2` и так
далее. В карточке компании продублировано поле `client_id`, чтобы связь была видна в данных,
а не только здесь.

Присутствие есть только у первых трёх клиентов портфеля — этого достаточно для задания.

## Ловушки в типах, о которых стоит знать заранее

- `is_junk` в заявках — **строка «да» / «нет»**, а не булево. Наивная проверка `if lead.is_junk`
  посчитает мусором все заявки и не выдаст никакой ошибки. Сравнивайте со значением.
- `filled_percent` в карточке приходит **долей от 0 до 1**, а не процентом.
- CSV: разделитель — **точка с запятой**, кодировка **utf-8-sig**. Так их открывает Excel
  на русской локали. Если читаете кодом — берите `portfolio.json`, там те же данные
  и никакой возни: `csv.DictReader` по умолчанию ждёт запятую и молча вернёт кашу.

## Запуск

`python3 mock/server.py` — порт 8787. Можно передать другой: `python3 mock/server.py 8797`.

## Ручки

### `GET /clients`
Портфель агентства: 23 компании, 45 полей на каждую. Значимых из них 14, остальное — обычный
шум рабочей выгрузки. Фильтр: `?manager=Ирина`.

Значимые поля: `client_id` · `brand` · `niche` · `city` · `manager` · `contract_since` ·
`monthly_fee` · `rating` · `reviews_total` · `reviews_unanswered` · `visibility_top10` ·
`visibility_outside_top20` · `card_filled_percent` · `good_place`.

Те же данные лежат в `fixtures/clients.csv`.

### `GET /leads?client_id=cl-01&limit=500`
Заявки за три месяца: 402 штуки, 20 полей. Значимое: `date` · `channel` · `service` ·
`status` · `is_junk` · `junk_reason` · `amount` · `response_time_min`.

Те же данные лежат в `fixtures/leads.csv`.

### `GET /history/{client_id}`
Присутствие на старте работ и сейчас: `before` и `after`, в каждом `date`,
`reviews_unanswered`, `visibility_top10`, `visibility_outside_top20`, `card_filled_percent`.
Нужно, чтобы сравнить результат с тем, что обещали клиенту.

Что именно обещали и когда начали — поля `service_sold`, `promise`, `service_started`
в карточке клиента из `/clients`.

### `GET /company`
Список компаний песочницы. `{ items: [...], collected_at }`

### `GET /company/{id}`
Карточка: `brand`, `city`, `address`, `rubric`, `site`, `phone` и объект `card`:

`filled_percent` · `rating` · `categories_count` · `photos_count` ·
`story_categories_count` · `owner_confirmed` · `paid_promotion` · `good_place` · `last_news` ·
`contacts` / `total_contacts` · `services_photo` · `services_description` ·
`all_services_with_photo_and_description` · `price_understandable` · `price_categories_count`

### `GET /company/{id}/reviews`
`average_rating` · `distribution` (по звёздам 1–5) · `positive` / `neutral` / `negative` ·
`not_answered` · `average_answering_time_sec` · `sample_positive` · `sample_negative` ·
`summary` · `swot` (`strengths`, `weaknesses`, `opportunities`, `threats`)

Отдельных отзывов с датами и текстами здесь нет: audit API отдаёт агрегаты, разбор и SWOT.
Полные тексты собирает отдельный парсер — это другой источник и другой PRD.

### `GET /company/{id}/visibility`
`top10` · `top11_20` · `outside_top20` · `share_in_top10_percent` · `leader_top10` ·
`samples[{ query, position }]` — примеры запросов с позицией в картах.

### `GET /company/{id}/market`
Потенциал вокруг точки: `radius_m` · `residents` · `resident_users` · `average_check` ·
`employees` · `employee_users` · `employee_average_check` · `market_value_overall` /
`_realized` / `_available` · `leader_users_percent`.

⚠️ Это **не** трафик карточки. Переходов и действий по месяцам в API нет.

### `GET /company/{id}/competitors?limit=3`
Те же поля карточки по конкурентам. `{ items: [...], collected_at }`

## Состояния

Вызываются параметром `?state=` — чтобы нарисовать все состояния, не ломая данные.

| Параметр | Ответ | Когда так бывает в жизни |
|---|---|---|
| `?state=empty` | `200`, раздел пустой, `collected_at: null` | данных по разделу ещё нет |
| `?state=loading` | `202` + `retry_after` | сбор данных идёт |
| `?state=stale` | `200` + `stale: true` | площадка не ответила, отдан последний срез |
| `?state=limit` | `429` + `retry_after` | лимит на ключ исчерпан |
| `?state=forbidden` | `403` | ключа нет или он отозван |

Запрос компании вне песочницы (`/company/lab-9`) отдаёт `403` без параметров.

Все пять состояний обязательны в интерфейсе. Экран, у которого нарисовано только «всё
хорошо», приёмку не проходит.
