# LifeOS

Личная система управления днём. Она сама держит расписание, ставит намазы по солнцу, напоминает
о блоках, считает серии, ведёт учёбу, деньги, сон, Коран и близких и раз в неделю подстраивает план.

Главный вход — **Telegram-бот**: утренний план, напоминания с кнопками, вечерний итог и быстрый ввод
обычным текстом. **Сайт** нужен для обзора и правок: расписание, задачи, цели, аналитика.
Всё работает на маленьком сервере 24/7, с ежедневным бэкапом и сторожем.

Сайт можно открыть друзьям: вход **через Google** в один клик, сессия держится 90 дней, на телефон
ставится как приложение. Для владельца есть **админка** с живым дашбордом: кто и как пользуется,
какие разделы нужны, состояние сервера, управление пользователями.

- Полное руководство пользователя: [`docs/GUIDE.md`](docs/GUIDE.md)
- Сервер и обслуживание: [`infra/server/README.md`](infra/server/README.md)
- Требования и архитектура: [PRD](LifeOS%20Product%20Requirements.md), [SDD](LifeOS%20System%20Design%20Document.md)

## Скриншоты

Все скриншоты сняты на демо-аккаунте, не на реальных данных.

### Telegram-бот

| Утренний план | 🎯 Что сейчас? |
| --- | --- |
| ![Утренний план](docs/screenshots/bot-morning.png) | ![Что сейчас](docs/screenshots/bot-now.png) |
| **Итог дня** | **Обзор недели и подстройка** |
| ![Итог дня](docs/screenshots/bot-evening.png) | ![Обзор недели](docs/screenshots/bot-review.png) |

<p align="center"><b>Учёба, деньги, близкие</b><br><img src="docs/screenshots/bot-life.png" alt="Учёба, деньги, близкие" width="49%"></p>

### Сайт: главная

| Главная | Намазы сегодня, важные даты, статистика, цели |
| --- | --- |
| ![Главная](docs/screenshots/personal-dashboard.png) | ![Намазы](docs/screenshots/personal-prayers.png) |

### Сайт: расписание

| День и свободное время | Неделя |
| --- | --- |
| ![День](docs/screenshots/personal-schedule-day.png) | ![Неделя](docs/screenshots/personal-schedule-week.png) |
| **Месяц** | **Список** |
| ![Месяц](docs/screenshots/personal-schedule-month.png) | ![Список](docs/screenshots/personal-schedule-list.png) |

### Сайт: задачи и цели

| Задачи | Карточка задачи |
| --- | --- |
| ![Задачи](docs/screenshots/personal-tasks.png) | ![Карточка задачи](docs/screenshots/personal-task-drawer.png) |
| **Входящие** | **Цели** |
| ![Входящие](docs/screenshots/personal-inbox.png) | ![Цели](docs/screenshots/personal-goals.png) |

<p align="center"><b>Цель: прогресс по страницам</b><br><img src="docs/screenshots/personal-goal-detail.png" alt="Цель" width="49%"></p>

### Сайт: анализ

| Аналитика: неделя | Аналитика: месяц |
| --- | --- |
| ![Неделя](docs/screenshots/personal-analytics-week.png) | ![Месяц](docs/screenshots/personal-analytics-month.png) |
| **Обзор недели** | **AI-ассистент: согласия на чтение** |
| ![Обзор недели](docs/screenshots/personal-review.png) | ![AI-ассистент](docs/screenshots/personal-assistant.png) |

### Сайт: вход, настройки, светлая тема

| Вход | Настройки профиля |
| --- | --- |
| ![Вход](docs/screenshots/personal-login.png) | ![Настройки](docs/screenshots/personal-settings.png) |
| **Главная, светлая тема** | **Неделя, светлая тема** |
| ![Светлая главная](docs/screenshots/personal-dashboard-light.png) | ![Светлая неделя](docs/screenshots/personal-schedule-week-light.png) |

### Сайт на телефоне

| Главная | Расписание | Задачи | Ещё |
| --- | --- | --- | --- |
| ![Главная на телефоне](docs/screenshots/personal-mobile-dashboard.png) | ![Расписание на телефоне](docs/screenshots/personal-mobile-schedule.png) | ![Задачи на телефоне](docs/screenshots/personal-mobile-tasks.png) | ![Раздел «Ещё» на телефоне](docs/screenshots/personal-mobile-more.png) |

<details><summary>Ранние версии (фазы 0–4), включая скрытые сейчас модули</summary>

| Аналитика: неделя | Аналитика: месяц |
| --- | --- |
| ![Аналитика](docs/screenshots/phase3-analytics-week.png) | ![Месяц](docs/screenshots/phase3-analytics-month.png) |
| **AI-ассистент: черновик ждёт подтверждения** | **Обзор недели** |
| ![AI-ассистент](docs/screenshots/phase3-assistant.png) | ![Обзор недели](docs/screenshots/phase3-review.png) |
| **Самочувствие** | **Уведомления** |
| ![Самочувствие](docs/screenshots/phase4-wellness.png) | ![Уведомления](docs/screenshots/phase4-bell.png) |
| **Привычки** | **Привычка: серии и тепловая карта** |
| ![Привычки](docs/screenshots/phase2-habits.png) | ![Привычка](docs/screenshots/phase2-habit-detail.png) |
| **Цель и этапы** | **Учёт времени** |
| ![Цель](docs/screenshots/phase2-goal-detail.png) | ![Таймер](docs/screenshots/phase2-time.png) |
| **Дневник** | **Главная: привычки и цели** |
| ![Дневник](docs/screenshots/phase2-journal.png) | ![Главная](docs/screenshots/phase2-dashboard-widgets.png) |
| **Главная (фаза 1)** | **Расписание — неделя** |
| ![Главная](docs/screenshots/phase1-dashboard.png) | ![Неделя](docs/screenshots/phase1-week.png) |
| **День и свободное время** | **Задачи** |
| ![День](docs/screenshots/phase1-day.png) | ![Задачи](docs/screenshots/phase1-tasks.png) |
| **Карточка задачи** | **Тёмная тема** |
| ![Карточка задачи](docs/screenshots/phase1-task-drawer.png) | ![Тёмная тема](docs/screenshots/phase1-week-dark.png) |
| **Вход** | **Настройки** |
| ![Вход](docs/screenshots/01-login-light.png) | ![Настройки](docs/screenshots/04-settings-light.png) |

| AI-ассистент | Привычки | Задачи | Главная |
| --- | --- | --- | --- |
| ![AI-ассистент на телефоне](docs/screenshots/phase3-mobile-assistant.png) | ![Привычки на телефоне](docs/screenshots/phase2-mobile-habits.png) | ![Задачи на телефоне](docs/screenshots/phase1-mobile-tasks.png) | ![Главная на телефоне](docs/screenshots/08-dashboard-mobile.png) |

</details>

## Возможности

Подробно каждый пункт описан в [`docs/GUIDE.md`](docs/GUIDE.md).

| Область | Что умеет |
| --- | --- |
| [День в Telegram](docs/GUIDE.md#1-как-устроен-день) | ☀️ утренний план, ⏰ напоминание за 5 мин до намаза и в начале каждого блока с кнопками «Выполнено / Пропустил / +10 мин», 🌙 итог дня в 22:30, 📋 обзор недели в воскресенье, 🏁 итоги месяца |
| [Меню бота](docs/GUIDE.md#2-меню-бота) | 🎯 Что сейчас? (одно дело под текущее окно), 📅 Сегодня, ⏭ Дальше, 🕌 Намазы, 📊 Неделя, 📥 Задачи, ⚙️ Профиль |
| [Быстрый ввод](docs/GUIDE.md#4-быстрый-ввод-просто-пиши-боту) | «Сдать лабу в пятницу» → задача со сроком; «-300 такси» → трата; «билеты ASD 5», «коран 5», «стр 15»; «? вопрос» → ИИ; голосовые |
| [Намазы](docs/GUIDE.md#5-намазы) | Время по солнцу без интернета (MWL, Аср по ханафитам), раскладка в свободные окна на 2 недели вперёд, жума, азкары после Фаджра и Асра, сунна-пост, режим Рамадана (сухур, ифтар, таравих) |
| [Серии](docs/GUIDE.md#6-серии-и-итоги) | 🔥 серии и рекорды по видам блоков: намазы, English, проекты, домашка, прогулки, чтение, гитара, подготовка, азкары |
| [Обзор недели](docs/GUIDE.md#7-обзор-недели-и-подстройка) | Выполнение за 7 дней; то, что сделано меньше чем наполовину, бот предлагает перенести на вечер или сократить; выбор проекта недели |
| [Учёба](docs/GUIDE.md#8-учёба-и-сессия) | `/exam` — экзамен с датой и билетами; подготовка сама ставится на 7 дней до экзамена; прогресс по билетам и нужный темп |
| [Деньги](docs/GUIDE.md#9-деньги) | Траты одной строкой, категория угадывается, месячный лимит с остатком «≈ N сом в день» |
| [Сон](docs/GUIDE.md#10-сон) | Оценка сна утром кнопкой; `/sleep` показывает, как сон влияет на выполнение дел |
| [Близкие](docs/GUIDE.md#11-близкие) | Дни рождения и «давно не общались» с кнопкой «📞 Написал(а)» |
| [Книги, английский, Коран](docs/GUIDE.md#12-книги-английский-коран) | Прогресс книги, фраза дня, хатм Корана на 604 страницы |
| [ИИ и голос](docs/GUIDE.md#13-ии-и-голос) | Вопросы ИИ по своим данным, распознавание голосовых (через OpenRouter, нужен баланс) |
| [Надёжность](docs/GUIDE.md#14-надёжность) | Сервер 24/7 на systemd, ежедневный дамп базы, сторож каждые 30 мин, `/status` |
| [Админка](docs/GUIDE.md#16-админка) | Дашборд: кто и как работает, какие разделы используют, график активности, состояние базы, Redis, Celery и бэкапа; блокировка, выход на всех устройствах, объявления, CSV; все данные |
| [Сайт](docs/GUIDE.md#15-сайт) | Главная с виджетом «Намазы сегодня», расписание (день / неделя / месяц / список), задачи и входящие, цели, аналитика, обзор недели, AI-ассистент, светлая и тёмная тема, телефон |

### Команды бота

| Команда | Пример | Что делает |
| --- | --- | --- |
| `/now` | | Одно дело на сейчас |
| `/today`, `/next`, `/namaz`, `/week`, `/tasks`, `/profile` | | То же, что кнопки меню |
| `/focus` | | Выбрать проект недели |
| `/review` | | Обзор недели прямо сейчас |
| `/exams` | | Экзамены: отсчёт, билеты, темп |
| `/exam` | `/exam ASD 13.01 40` | Новый экзамен (предмет, дата, билеты) |
| `/money` | | Траты месяца по категориям |
| `/limit` | `/limit 15000` | Лимит трат на месяц |
| `/quran` | `/quran 5` | Хатм Корана: показать или добавить страницы |
| `/ramadan` | `/ramadan 08.02 09.03` | Режим Рамадана на эти даты |
| `/people` | | Близкие |
| `/person` | `/person Мама 05.03 7` | Добавить человека: имя, день рождения, «напоминать раз в N дней» |
| `/sleep` | | Сон за неделю и его влияние |
| `/book` | `/book Скотный двор 120` | Новая книга |
| `/read` | `/read 15` | Прочитанные страницы |
| `/ask` | `/ask что у меня завтра?` | Вопрос ИИ |
| `/status` | | Всё ли работает: напоминания, бэкап, намазы на завтра |

## Вход, доступ и админка

| Что | Как устроено |
| --- | --- |
| Вход через Google | Кнопка «Войти через Google» на странице входа. Аккаунт создаётся при первом входе, даже если регистрация по паролю закрыта. Включается переменной `GOOGLE_CLIENT_ID` |
| Долгая сессия | Пароль не нужен после перезагрузки: refresh-cookie живёт `JWT_REFRESH_DAYS` дней (на сервере 90) и продлевается при каждом открытии |
| Приложение на телефоне | iPhone: Safari → «Поделиться» → «На экран „Домой“». Android: Chrome → ⋮ → «Установить приложение» |
| Доступ из интернета | `tailscale funnel` публикует сайт по HTTPS; без него сайт виден только в своей сети Tailscale |
| Админка | Тема Unfold, адрес секретный (`DJANGO_ADMIN_URL`). Дашборд: активные люди, отчёт «кто как работает», использование разделов, график за 14 дней, база, Redis, Celery, бэкапы. Пользователи: блокировка, выход на всех устройствах, объявления в приложение и Telegram, выгрузка CSV. Все данные приложения — просмотр и правка |
| Вход в админку без пароля | Ярлык «LifeOS — админка» по SSH получает одноразовую ссылку на 60 секунд (`manage.py admin_link <email>`) |

Подробно: [`docs/GUIDE.md`](docs/GUIDE.md#15-сайт) (вход и телефон) и [`docs/GUIDE.md`](docs/GUIDE.md#16-админка) (админка).
Настройка на сервере: [`infra/server/README.md`](infra/server/README.md).

## Быстрый старт (локально)

Нужны Docker и Docker Compose.

```bash
make up
```

| Что | Адрес |
| --- | --- |
| Сайт | http://localhost:27340 |
| API | http://localhost:27341/api/v1/ |
| Swagger | http://localhost:27341/api/v1/docs/ |
| Django-админка | http://localhost:27341/admin/ |
| Письма (Mailpit) | http://localhost:27344 |
| Production-сборка сайта | http://localhost:27346 |

Личные значения (ключи, токен бота, AI) хранятся в `.env` в корне репозитория; `make` передаёт его
в compose. Администратор:

```bash
docker compose -f infra/compose/docker-compose.yml exec backend python manage.py create_admin admin@lifeos.local
```

Бот может работать только в одном месте. Если он запущен на сервере, на ноутбуке
`TELEGRAM_BOT_TOKEN` оставьте пустым.

Ярлык в меню приложений, автозапуск и графический мастер настроек:

```bash
bash infra/scripts/lifeos-install-desktop.sh
```

<details><summary>Без Docker (SQLite)</summary>

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements/dev.txt
cp .env.example .env
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 27341
```

```bash
cd frontend
npm ci
npm run dev
```

Vite проксирует `/api` на `http://localhost:27341`, поэтому cookie и CSRF работают без CORS.
Без Celery добавьте `AI_RUN_INLINE=true`.

</details>

## Сервер (24/7)

Ubuntu 22.04 с 1 ГБ памяти, без Docker: API, Celery worker с beat, Telegram-бот и ежедневный дамп
базы как systemd-сервисы. Сайт открыт в интернете через `tailscale funnel` по адресу
`https://lifeos.<tailnet>.ts.net`; друзья входят через Google. Первая установка и проверки — в
[`infra/server/README.md`](infra/server/README.md).

Обновление с ноутбука:

```bash
LIFEOS_HOST=ubuntu@SERVER LIFEOS_SSH_KEY=path/to/key infra/server/deploy.sh
```

Проверка: `/status` в боте или на сервере

```bash
systemctl is-active lifeos-web lifeos-worker lifeos-bot
```

### ИИ

ИИ выключен по умолчанию. Включается в `.env` (на сервере — `~/lifeos/.env`):

| `AI_PROVIDER` | Что нужно | Модель |
| --- | --- | --- |
| `openrouter` | `OPENROUTER_API_KEY` и баланс | `AI_MODEL`, например `openai/gpt-4o-mini` |
| `anthropic` | `ANTHROPIC_API_KEY` | `AI_MODEL`, по умолчанию `claude-opus-5-5` |
| `ollama` | Ollama на хосте, `OLLAMA_BASE_URL=http://host.docker.internal:11434/v1` | `AI_MODEL`, например `qwen2.5:7b` |
| `fake` | ничего, работает без сети (демо и тесты) | — |

```bash
AI_ENABLED=true
AI_PROVIDER=openrouter
AI_MODEL=openai/gpt-4o-mini
```

Ассистент читает только разрешённые разделы и сам ничего не меняет: он создаёт черновики действий,
которые подтверждаются в приложении. Голосовые распознаются через Whisper на OpenRouter.

## Архитектура

```mermaid
flowchart LR
  TG[Telegram] <--> BOT[lifeos-bot<br/>long polling]
  WEB[Сайт React] --> API[lifeos-web<br/>Django + DRF]
  BOT --> DB[(PostgreSQL)]
  API --> DB
  BEAT[lifeos-worker<br/>Celery + beat] --> DB
  BEAT --> TG
  BEAT <--> R[(Redis)]
  BACKUP[lifeos-backup.timer] --> DB
```

Модульный монолит на Django 5.2: бизнес-логика в `services` (запись) и `selectors` (чтение с
фильтром по пользователю), views тонкие. Фронтенд — React 19, TypeScript, Vite, TanStack Query.

| Приложение | За что отвечает |
| --- | --- |
| `apps/notifications` | Telegram-бот: меню, утренний план и вечерний итог (`bot.py`), обзор недели (`review.py`), серии (`growth.py`), сторож (`health.py`), разбор текста (`parse.py`), голос (`voice.py`); реестр расширений `MORNING / EVENING / MONTH / MESSAGES / CALLBACKS` |
| `apps/prayers` | Время намазов по солнцу (`calc.py`), раскладка по дню, жума, азкары, Рамадан (`services.py`) |
| `apps/life` | Экзамены и подготовка, траты и лимит, сон, Коран, близкие, книги; подключается к боту через реестр (`telegram.py`) |
| `apps/schedule` | События, серии (RRULE), конфликты, свободное время |
| `apps/tasks` | Задачи, подзадачи, входящие |
| `apps/goals` | Цели, этапы, прогресс |
| `apps/analytics`, `apps/reviews` | Метрики и обзор недели на сайте |
| `apps/ai_assistant` | Провайдеры ИИ, инструменты, черновики действий |
| `apps/accounts` | Пользователь, профиль, JWT |
| `apps/habits`, `journal`, `time_tracking`, `wellness`, `dashboard` | Модули ранних фаз; часть скрыта в меню сайта (`HIDDEN_MODULES` в `frontend/src/app/navigation.ts`) |

### Фоновые задачи (Celery beat)

| Задача | Как часто |
| --- | --- |
| Напоминания о намазах и блоках | каждую минуту |
| Утренний план и вечерний итог | каждую минуту (по времени профиля) |
| Намазы на 2 недели вперёд | каждые 6 ч |
| Подготовка к экзаменам | каждые 6 ч |
| Проверка перегрузки | каждые 6 ч |
| Сторож (`health_check`) | каждые 30 мин |
| Напоминание об обзоре недели, истечение черновиков ИИ, чистка ключей идемпотентности | каждый час |
| Чистка старых уведомлений | раз в сутки |

Дамп базы делает отдельный `lifeos-backup.timer` (раз в сутки, в `~/lifeos/backups/`, старые не
удаляются автоматически).

## Проверки

```bash
make test
```

или по отдельности в запущенном стеке:

```bash
docker compose -f infra/compose/docker-compose.yml exec backend python -m pytest -q
```

```bash
docker compose -f infra/compose/docker-compose.yml exec frontend npx vitest run
```

Фронтенд без Docker: `cd frontend && npm test && npm run lint && npm run typecheck && npm run i18n:check`.
CI (GitHub Actions): lint, проверка миграций, pytest на PostgreSQL, OpenAPI, фронтенд, security
(pip-audit, bandit, npm audit, gitleaks), Playwright e2e.

## Структура

```
backend/
  config/              настройки (base/local/test/production), urls, celery и beat
  common/              ошибки, базовые модели, audit, idempotency, время, логи, health
  apps/                модули (см. «Архитектура»)
frontend/src/
  app/                 router, layouts, навигация, провайдеры
  modules/             страницы и компоненты по модулям
  shared/              api-клиент, store, общие компоненты
  locales/{ru,en,ky}/  переводы
infra/
  compose/             docker-compose для ноутбука
  server/              setup.sh, deploy.sh, systemd-юниты, nginx
  scripts/, desktop/   ярлык, автозапуск, бэкап
docs/
  GUIDE.md             руководство пользователя
  screenshots/
android/               Android-обёртка
```

## Правила разработки

- Каждый шаг — отдельный коммит в стиле Conventional Commits.
- Views без бизнес-логики → `services` и `selectors` (всегда с фильтром по `user`); чужой объект → 404.
- Время в БД — UTC; локальные даты через `common.time`, `datetime.now()` в бизнес-коде запрещён.
- Новые функции бота подключаются через реестр в `apps/notifications/bot.py`, а не правкой меню.
- Новые ключи переводов — во все три языка (`npm run i18n:check`).
- Публичный IP сервера в репозиторий не коммитится: `deploy.sh` берёт его из `LIFEOS_HOST`.
