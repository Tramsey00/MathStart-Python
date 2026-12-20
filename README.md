# MathStart

**[Передача и запуск на Selectel](deploy/SELECTEL.md)** · PR #110, MS-N017 и MS-N019. Закрытый банк передаётся отдельно.

**[Найти и изменить урок](curriculum/INDEX.md)** · [Карта папок](docs/repository-map.md) · [Задачи команды](docs/tasks/INDEX.md)

Образовательный сайт: FastAPI/Pydantic, SQLAlchemy/Alembic, PostgreSQL и
React/TypeScript с immutable Content/SSG. Исходники 263 тем 5–10 классов объединены
в main. Публичная интеграция MS-T011 и учебный цикл до MS-N014 включительно вошли в main.
Каталог, уроки и самопроверка доступны гостям. Проверяемые попытки, помощь,
раскрытие и история привязаны к аккаунту. Проверка ответов выполняется на сервере.

**Ключ Selectel для запуска не требуется.** Без него работают обычная практика,
проверка ответов и прогресс. Для дополнительного разбора ошибок в практике см.
[настройку провайдера и бюджета](docs/practice-analyzer.md). По умолчанию отправка выключена.

[PR #108](https://github.com/Tramsey00/MathStart-Python/pull/108) добавил диагностику и тренировки MS-N016 поверх
[банка из 150 заданий на 66 темах](specs/exercises/grades-5-10.md) и MS-N015.
Кабинет показывает историю, карту навыков, практику и динамику выбранного и всех классов.
График использует [правила текущего банка](specs/progress/bank-mastery-v2.md).
Закрытые пакеты оператора не входят в Git. Обновление исходников не публикует банк.
Интерфейс использует React Router, Vite, Three.js для орбиты и Base UI Select для сортировки.
Для полного командного тестирования нужен закрытый архив MathStart-grades-5-10-v1.zip от ответственного за банк.
См. [очередь](docs/tasks/INDEX.md), [отложенные задачи](docs/backlog/README.md)
и [контракты](specs/current-contracts.md).

Основной командный dev на Windows — **host-dev**. Нужны Git, Python 3.12,
Node 24/npm 11, PowerShell, Docker Desktop и включённые длинные пути Windows.
Vite/FastAPI работают на Windows, PostgreSQL — в Docker. Используйте одну обычную
папку проекта. MS-N017 и MS-N019 вошли в main через #110. Ветка MS-N025 добавляет [личные заметки](skills/tasks/n025-platform-quality-notes/SKILL.md) и требует схемы v01_0013. Для опубликованной основной версии используйте main.

```powershell
git -c http.version=HTTP/1.1 -c core.longpaths=true -c core.autocrlf=false clone --branch ms-n017-practice-plan --single-branch https://github.com/Tramsey00/MathStart-Python.git MathStart-Python
Set-Location MathStart-Python
git config core.longpaths true
git config core.autocrlf false
git config http.version HTTP/1.1
# Только новый checkout. Получите ZIP по закрытому каналу и положите рядом с папкой проекта.
Expand-Archive ..\MathStart-grades-5-10-v1.zip -DestinationPath .
python scripts/team_setup.py
# Ежедневный запуск
npm.cmd --prefix frontend run dev:host
```

Первая подготовка включает `.venv`, locked dependencies, свою БД и явные schema/
Content планы с review полного SHA256, затем установку навыков и заданий.
Ключи ИИ не нужны для локальной проверки ответов, прогресса, диагностики и тренировок. Пошаговые команды — в
[инструкции host-dev](docs/local-development-host.md). Уже подготовленный clone
можно использовать как основную рабочую папку; отдельный host-check не требуется.

Один адрес **http://127.0.0.1:8131**: главная /, каталог /materials и уроки
/materials/7-algebra-8, /materials/8-algebra-32, /materials/5-math-12,
/materials/8-geometry-6. PostgreSQL хранится в persistent volume, настройки —
в ignored var/. API и HMR/WebSocket same-origin.

Повторный запуск, получение изменений и остановка:

```powershell
npm.cmd --prefix frontend run dev:host
# После сохранения своих изменений и отдельного Git pull:
git pull --ff-only
# Изменения зависимостей/схемы/Content подготавливаются явно по инструкции.
# Для повторного запуска остановленного окружения:
npm.cmd --prefix frontend run dev:host
# Остановить свой экземпляр, сохранив данные:
npm.cmd --prefix frontend run dev:host:stop
```

Исходники остаются в обычном checkout. React/CSS обновляются через HMR,
Python в backend/ перезапускает только FastAPI. Существующий content.json обновляет dev-only проекцию,
не опубликованную БД/API. Startup не выполняет DDL, install, seed или publication.
Локальные данные сохраняются после остановки.

[Полная инструкция, review/digests и ограничения](docs/local-development.md).
[Основной Windows host-dev](docs/local-development-host.md) и альтернативный
полный Compose описаны отдельно.

| Путь | Назначение |
| --- | --- |
| backend/ | Content/Users/Staff, API, persistence, schema/publication CLI |
| frontend/ | React/TypeScript, HMR и immutable build |
| curriculum/, site_content/, static/ | Учебный контент, структура, tracked assets |
| deploy/ | Production images/Compose/runbooks и отдельный Compose dev |
| dev.ps1, scripts/container_dev.py | Четыре операции командного local workflow |
| specs/ | Доменные контракты и manifests |
| docs/tasks/, skills/tasks/ | Единый реестр и карточки основной программы |
| docs/backlog/, skills/backlog/ | Представление реестра и карточки отложенных задач |
| var/ | Игнорируемые private config/plans/logs; БД/dependencies/builds в volumes |

Автоматические suites выключены решением пользователя 25.10.2026. Npm test
сообщает NOT_RUN; полные suites/typecheck/gates — только по отдельному поручению.
Dev/setup их не вызывают; доменные validators и publication guards сохранены.
[Политика проверок](docs/frontend/testing-policy.md).

Статус конкретных candidate и целевого контроля —
[карточка MS-T002A](skills/tasks/t002a-team-local-start/SKILL.md), [PR #58](https://github.com/Tramsey00/MathStart-Python/pull/58).
Review, merge PR #58 и контроль независимого clone main завершены. MS-T002A
принята пользователем 08.11.2026. Статусы классов и приёмки указаны в
[очереди](docs/tasks/INDEX.md). Текущий кандидат описан в [MS-N015](skills/tasks/0015-progress-history/SKILL.md).

[AGENTS](AGENTS.md), [архитектура/версии](ARCHITECTURE.md), [продукт](PRODUCT.md),
[очередь](docs/tasks/INDEX.md), [история](docs/maintenance.md),
[release](deploy/RELEASE.md), [recovery](deploy/RECOVERY.md).
