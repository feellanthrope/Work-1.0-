# Invictus AI Social Media Engine

Автоматизированная система создания и публикации контента для **Invictus** — сети фитнес-клубов №1 в Казахстане (55+ клубов, 85 000 активных клиентов).

## Архитектура

```
┌─────────────────────────────────────────────────────────┐
│  TREND TRACKER (каждые 4 часа)                          │
│  Google Trends KZ → TikTok → YouTube → Instagram        │
└───────────────────────┬─────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────┐
│  AI CONTENT GENERATOR (Claude Opus)                     │
│  Invictus Fitness | Invictus GO | Invictus Girls        │
│  Языки: Русский 🇷🇺 + Казахский 🇰🇿                     │
└───────────────────────┬─────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────┐
│  MODERATION DASHBOARD (http://localhost:8000)           │
│  Маркетолог: просмотр → редактирование → Одобрить/Откл  │
└───────────────────────┬─────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────┐
│  AUTO PUBLISHER (каждый час)                            │
│  Threads (Meta) → Instagram → Telegram                  │
└─────────────────────────────────────────────────────────┘
```

## Быстрый старт

### 1. Установить зависимости

```bash
python -m venv venv
source venv/bin/activate  # или venv\Scripts\activate на Windows
pip install -r requirements.txt
```

### 2. Настроить переменные окружения

```bash
cp .env.example .env
# Откройте .env и заполните ключи API
```

**Обязательно:**
- `ANTHROPIC_API_KEY` — для генерации постов через Claude

**Для публикации:**
- `THREADS_USER_ID` + `THREADS_ACCESS_TOKEN` — Meta Threads API

**Опционально (улучшает трекинг трендов):**
- `APIFY_TOKEN` — TikTok тренды
- `YOUTUBE_API_KEY` — YouTube тренды
- `ENSEMBLE_API_TOKEN` — Instagram хэштеги

### 3. Запустить полный pipeline (один раз)

```bash
python -m agents.scheduler --mode once --top 5 --platform threads
```

### 4. Запустить панель модерации

```bash
python -m dashboard.app
# Откройте http://localhost:8000
```

### 5. Запустить расписание (production)

```bash
python -m agents.scheduler --mode schedule --trend-interval 4
```

---

## Компоненты

### `agents/trend_tracker.py`
Собирает тренды из нескольких источников:
| Источник | Регион | API |
|----------|--------|-----|
| Google Trends | KZ + Global | pytrends (бесплатно) |
| TikTok | KZ + US | Apify API |
| YouTube | KZ | YouTube Data API v3 |
| Instagram | Global | EnsembleData API |

### `agents/content_generator.py`
Генерирует посты через Claude API:
- Бренд-голос Invictus (энергичный, честный, мотивирующий)
- 3 продукта: Invictus Fitness, Invictus GO, Invictus Girls
- 2 языка: Русский (ru) + Казахский (kz)
- 4 платформы: Threads, Instagram, Telegram, TikTok

### `dashboard/app.py`
Web-панель модерации (FastAPI + HTML):
- Просмотр всех сгенерированных постов
- Редактирование текста прямо в браузере
- Одобрение / отклонение с комментарием
- Перегенерация поста через Claude одним кликом

### `publisher/threads_publisher.py`
Публикует посты в Threads:
- Официальный Meta Threads API v21.0
- Двухшаговая публикация (container → publish)
- Dry-run режим без API ключей
- Сохраняет ID публикации и URL

### `agents/scheduler.py`
Оркестрирует весь pipeline:
- Разовый запуск (`--mode once`)
- Автоматическое расписание (`--mode schedule`)
- Только публикация (`--mode publish-only`)

---

## Платформы — план развития

| Фаза | Платформа | Статус |
|------|-----------|--------|
| 1 | Threads (Meta) | ✅ Готово |
| 2 | Instagram | Используйте Meta Graph API |
| 2 | Telegram Channel | Telegram Bot API |
| 3 | TikTok | TikTok Content Posting API (бета) |
| 3 | YouTube Shorts | YouTube Data API v3 |

---

## Структура проекта

```
Work-1.0-/
├── agents/
│   ├── trend_tracker.py      # Трекинг трендов
│   ├── content_generator.py  # Генерация контента
│   └── scheduler.py          # Оркестратор pipeline
├── dashboard/
│   ├── app.py                # FastAPI сервер
│   └── templates/
│       ├── index.html        # Список постов
│       └── post_detail.html  # Редактирование поста
├── publisher/
│   └── threads_publisher.py  # Публикация в Threads
├── data/
│   ├── trends/               # Кэш трендов
│   ├── posts/                # Все посты (pending.json)
│   └── approved/             # Очередь публикации (queue.json)
├── tests/
│   ├── test_content_generator.py
│   └── test_publisher.py
├── .env.example              # Шаблон переменных окружения
├── requirements.txt
└── README.md
```

---

## Получение API ключей

### Anthropic (Claude)
1. Зайдите на https://console.anthropic.com/
2. API Keys → Create Key

### Meta Threads API
1. https://developers.facebook.com/ → Create App → Business
2. Добавьте продукт "Threads API"
3. В Threads API → User Token Generator → Generate Token
4. Включите разрешения: `threads_content_publish`, `threads_read_engagement`
5. Ваш User ID: Meta Business Suite → Settings

### Apify (TikTok тренды)
1. https://apify.com/ — регистрация бесплатно
2. Settings → API → Personal API Tokens

### YouTube Data API
1. https://console.cloud.google.com/
2. Enable API → YouTube Data API v3
3. Credentials → Create API Key

---

## Тесты

```bash
pytest tests/ -v
```

---

## Продукты Invictus

- **Invictus Fitness** — флагман, 55+ клубов, бассейны, групповые тренировки
- **Invictus GO** — доступный формат с премиальным оборудованием, франшиза по всему КЗ
- **Invictus Girls** — эксклюзивно для женщин, уютная атмосфера, женские программы

Сайт: https://invictus.kz | Instagram: [@invictusfitnesskz](https://instagram.com/invictusfitnesskz)
