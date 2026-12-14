---
name: mathstart-0015-progress-history
description: Выполнить MS-N015 — Прогресс, история и завершение onboarding. Использовать только для отдельно порученного задания из реестра MathStart.
---

# MS-N015 — Прогресс, история и завершение onboarding

## Проблема, цель и текущее состояние

Показать объяснимое знание и собственную историю без client-side начислений.

Исходные доказательства: Progress read projections N012 и real attempt UI N014; current onboarding хранит выбор без assessed initialization.
После начала задания сверить это с actual HEAD, imports/build и принятыми upstream
результатами; описание не является доказательством будущей готовности.

## Зависимости и обязательные источники

Зависимости: MS-N014. Путь skill каждой — в едином реестре.
Открой от Git root: `AGENTS.md`, `ARCHITECTURE.md`, `PRODUCT.md`, `specs/product/learning-requirements.md`, `docs/tasks/INDEX.md`, `skills/verification/SKILL.md`, `docs/target-runtime.md`.
Связанные domain/API/UI contracts выбирай по перечисленным ниже модулям;
статус proposed не превращай в accepted по наличию tests.

## Границы, модули, данные и контракты

Skill/topic aggregate/list-map, recent attempts/errors/help, self-report marker, onboarding progress integration и resume.

Затрагивается: frontend account/progress/history, Progress/Users read APIs и accepted CompletionFact projections.
Вне scope: новые несогласованные механики/режимы, массовая конвертация авторского
контента, automatic deployment и реализация следующего задания.

## Backend, frontend и интеграция

- Backend: Owner pagination, topic PRIMARY denominator, no-evidence vs no mapping, self-report one-time policy и чтение без writes.
- Frontend: Mastery/confidence/status/coverage различимы, accessible list alternative графу, loading/error не подменяют нулями, raw feedback объясним.
- Интеграция и рекомендуемый порядок: Read DTO/aggregation tests → history pagination → progress list/map → onboarding integration → browser review.

Один исполнитель выполняет части последовательно по зависимостям. Никаких
постоянных персональных владельцев, выбора модели или автоматической делегации.

## Ошибки, граничные случаи и совместимость

Empty history/zero denominator, late event updates, neutral completion снимает MASTERED, foreign record, stale/offline data, archived topic.
Сохранить исторические IDs/данные, raw input и public/server boundary. Не считать
неподдерживаемую математику отрицательным knowledge evidence.

## Приёмка и проверки

UI точно отражает server state и explanation; reading/XP не дают mastery; diagnostic placeholder не имитирует готовую N016.

Необходимые проверки: Aggregation/owner/API tests, frontend units и real browser accessibility/mobile/history scenarios.
Записать actual SHA/tree, commands/exit/results, skipped/missing отдельно.
Portable pure не доказывает runtime. Для schema/runtime — только новые owned
disposable ресурсы по runbook; operating DB/acceptance stack не трогать.

## Артефакты, ревью и остановка

Views/read contracts, state/denominator evidence и review.
Отдельные Issue и ветка от проверенного origin/main без `codex/`; существующие ветка/PR задания
продолжаются. Самопроверка → PR → отдельное ревью → fixes/affected rerun →
человеческая приёмка → решение пользователя о merge. PASS не означает ACCEPTED.

Непринятые onboarding initialization решения вынести человеку; не использовать новый алгоритм в frontend.
При недостающем решении записать BLOCKED_DECISION с конкретным вопросом и
сохранить независимые подготовленные артефакты. После передачи остановиться.

## GitHub и ветка

Перед реализацией создать или продолжить GitHub Issue этого задания и отдельную ветку от актуального origin/main после fetch; без codex/ и /codex. Изменения передаются через PR со ссылкой на Issue. Не создавать дубли и не выполнять merge/закрытие Issue автоматически. Подробности — AGENTS.md.

## Кандидат от 07.12.2026

[Issue #102](https://github.com/Tramsey00/MathStart-Python/issues/102), ветка
`ms-n015-progress-history`. База после fetch — `6c5f82bad5f1be9f55e940b71742e540bed87077`,
tree `bf60dcf027156dcfa4fd6f79b871faaa427b579d` (PR #97).

- «История» читает собственные попытки от новых к старым по подписанному курсору. Условие берётся
  из закреплённой версии, outcome и причина зачёта — из сохранённого Assessment.
  Полный ответ и шаги загружаются через существующее чтение попытки по запросу ученика.
  [Дополнение DTO](../../../specs/api/schemas/attempt-history-v1.addendum.json).
- «Прогресс» показывает серверные значения по навыкам и темам. В покрытие входят активные
  PRIMARY-привязки. Для опубликованной темы без таких привязок есть отдельное состояние.
  [Дополнение Progress](../../../specs/progress/account-progress-n015-v1.json).
- Учебная настройка завершает существующий сценарий START_ZERO. По решению пользователя
  от 07.12.2026 самоотметка остаётся отдельным действием в «Прогрессе» по одноразовому
  правилу N012. Из кабинета можно вернуться к каталогу своего класса или открыть тему
  из списка прогресса. Диагностика обозначена как недоступная до N016.

Тесты, сборка, typecheck и браузерные прогоны — `NOT_RUN_BY_USER_REQUEST`.
В PR фиксируются SHA кандидата, статическая сверка и ограничения. Отдельное
ревью и человеческая приёмка пока не проводились.

## Дашборд выбранного класса · 14.12.2026

Кандидат [PR #105](https://github.com/Tramsey00/MathStart-Python/pull/105), база
`b8927da466ecb3be61263db8b7c40913e2564630`, дерево реализации до этой записи
`d0c9e527fd4b0ac2635e8dcc21aa3e3ad47a9a7e`. Шапка, сводка и карта читают один
снимок. Assessment группирует завершённые проверки владельца по действующим версиям
заданий класса за всё время и по дням за неделю (МСК). Архив доступен через историю.
Формулы и запись прогресса без изменений, достижимость MASTERED остаётся ограниченной.
Выполнены статическая сверка исходников и генерация DTO через
`node frontend/scripts/generate-progress.mjs`. Тесты, typecheck, сборка и браузерные
прогоны — `NOT_RUN_BY_USER_REQUEST`. Независимое ревью и ручная приёмка ожидаются.

## Расчёт по текущему банку · 14.12.2026

Отдельное поручение пользователя заменяет прежнюю семантику класса. База
`14ca5ddb656c8915adf38bb703cddb0f575b8e15`, дерево реализации до записи
`bb68e38b818c77494c7cdd76bf9a82091fcc01a8`. [bank-mastery-v2](../../../specs/progress/bank-mastery-v2.md)
пересчитывает выбранный класс при чтении, без изменения глобального replay,
истории или БД. Защита от повторного зачёта после помощи сохранена. Для
повторного самостоятельного подтверждения нужен другой содержательный вариант.

- `python -m unittest backend.tests.test_bank_mastery backend.tests.test_progress.ParityTests` — 10/10.
  На отдельном PostgreSQL 16 прошли три метода PostgreSQLProgressTests для подтверждения
  пары событие/факт, конкурентных дублей и отказа в самооценке после практики.
- `node frontend/scripts/generate-progress.mjs`, `git diff --cached --check` выполнены.
  В host-dev READ ONLY сверены схемы ответов для 5–10 классов, повторный расчёт,
  агрегаты preview-bank и соответствие 150 версий карте. Изолированная симуляция
  даёт 100 и MASTERED для 50 кодов во всех 52 сочетаниях с классом.
  Для equation_balance из четырёх самостоятельных решений получено 100 вместо 87,6.
- Браузер, полный QA и сборка не запускались. Требуются архитектурное ревью
  границ глобального и контекстного знания, независимое ревью и ручная приёмка.
  N016 не начата.

## Динамика знаний · 14.12.2026

База `dfb29feb14612013863cd5b116e7faf62b1bf179`, дерево реализации до записи
`6725e0e0c3a9f85f775a200ad59b22ea0ee36b1c`. Только экран прогресса запрашивает
`account/summary/?trend=1`. Ряд показывает первую оценку и изменения по текущим
PRIMARY, самооценкам и времени проверок с зачётом bank-mastery-v2. Это реконструкция
на нынешнем банке. При расхождении со сводкой ряд недоступен. Архив и история
попыток сохранены. Изменены шкала в шапке, стрелка и ссылки карты, убран список
последних проверок. Формулы не менялись.

Статически сверены источники, импорты и контракт. Выполнена генерация
`node frontend/scripts/generate-progress.mjs`. Тесты, сборка, typecheck,
браузерные прогоны — `NOT_RUN_BY_USER_REQUEST`. Ручная приёмка и ревью ожидаются.

## Сравнение классов и история · PR #105

База `e02f4af184b1e4b6aee7b8246cd2cc42e2996d9e`, дерево до этой записи
`07d102524ae542cf507bc1017c971601bea9fd0b`. В сводке одного владельца
other_grades содержит средние остальных классов. Только при trend=1 добавляются
ряды по текущему банку. Сохраняются моменты первых проверок с неизменившейся
оценкой. Легенда показывает последнее известное значение на выбранный момент.
Линии соединяют наблюдения, промежуточные оценки не рассчитываются.
Обновлены панель шапки, тексты и действие сводки, карта, подтверждение класса,
группировка попыток и раскрытие подробностей. Формулы и запись не менялись.

Статически сверены источники, фильтрация по владельцу, привязки классов,
компоненты и контракт. Выполнены `node frontend/scripts/generate-progress.mjs`
и `git diff --cached --check`. Тесты, typecheck, сборка и браузерные прогоны
— `NOT_RUN_BY_USER_REQUEST`. Ревью и ручная приёмка ожидаются.

## Акценты истории · PR #105

База `07798a649ae0bd60634023c52ec575f6d68792a3`, дерево стилей до записи
`aac4bc1cef919f57d19c8585e10c368d3e64072b`. В account-details.css оформлены
значок результата и индикатор раскрытия. Статически сверены разметка, темы,
фокус и reduced motion. `git diff --cached --check` без замечаний.
Прогоны приложения и сборка — `NOT_RUN_BY_USER_REQUEST`.
Отдельное ревью и визуальная приёмка ожидаются.
