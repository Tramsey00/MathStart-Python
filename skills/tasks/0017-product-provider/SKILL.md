---
name: mathstart-0017-product-provider
description: Выполнить MS-N017 — Selectel Token Factory, AIRun и отказоустойчивая проверка. Использовать только для отдельно порученного задания из реестра MathStart.
---

# MS-N017 — Selectel Token Factory, AIRun и отказоустойчивая проверка

## Доступ — 16.11.2026

Provider adapter вызывается только из авторизованного owner-bound учебного сценария. Guest submission не создаёт AIRun, не ставит LLM-job и не расходует provider budget. Блюр на frontend не заменяет серверные guards; публичная самопроверка не вызывает LLM.

## Кандидат #109 · [PR #110](https://github.com/Tramsey00/MathStart-Python/pull/110)

Версия teacher-v2 от a3533ace. [Контракт и ограничения](../../../docs/practice-analyzer.md).
Модель локализует ошибку и формирует индивидуальное explanation. 71 предметный
и общий код доступен для отбора. OTHER служебный. Достоверное опровержение
исключает показ. model_feedback и confirmed раздельны, оба без влияния на Progress.
Проверены 15 offline-тестов, рендер React и синтетическая практика PostgreSQL 16
с fake. Миграция прежняя v01_0012. Бюджет 0 ₽. SHA, команды и ограничения в PR.
Ревью, приёмка, контрольная выборка и live остаются открыты.

## Проблема, цель и текущее состояние

[Issue #109](https://github.com/Tramsey00/MathStart-Python/issues/109) · основание — main после #108.
Сначала реализовать серверный адаптер, затем в этой же поставке подключить
[сценарий практики MS-N019](../0019-product-evaluation/SKILL.md). Описания
в карточках задают план. Статус MERGED у MS-N016 относится к интеграции кода.

## Решения для первой версии

- Selectel Token Factory, Chat Completions, https://api.tf.selcloud.ru/v1,
  алиас qwen4-35b-a3b. Адрес и модель задаются на сервере. Ключ берётся из
  приватной конфигурации, не попадает в Git, клиент, логи, трассировки или отчёты.
- Бюджет 0 ₽. По умолчанию внешние вызовы отключены даже при наличии ключа.
  Разработка на локальном имитаторе. Не отправлять данные провайдеру до отдельного
  разрешения на расходы и состав передаваемых данных. Пример настройки без секрета.
- До отправки ограничивать размер контекста и ответа, частоту и бюджет.
  При неизвестном остатке не отправлять. Учитывать стоимость и токены по ответу
  провайдера, неизвестные величины хранить как неизвестные. Исключить двойной
  учёт reasoning. Версионировать тариф, промпт, схему и классификатор.
- Единственный потребитель — обычная практика MS-N019. Сначала сохранить
  серверный результат. Не удерживать транзакцию проверки во время сетевого вызова.
  Общий срок 12 секунд, максимум один вызов, повторы SDK отключить.
- Однократность обеспечить атомарно по владельцу и версии конкретного задания
  практики, включая параллельные вкладки, новые попытки и повторную доставку.
  До отправки закрепить право вызова в БД. После таймаута, сбоя или неопределённого
  исхода не отправлять снова. Перезагрузка не запускает анализ. Состояние
  выключенного провайдера не должно расходовать право вызова.
- AIRun хранит корреляцию, версии, статус, длительность, расход и обезличенную
  причину отказа. Валидированный разбор привязать к исходной попытке. Не хранить
  копии сырого запроса, эталона и ответа модели в телеметрии. Миграции через
  Alembic, без DDL при запуске. Совместимость с host-dev и командной установкой.
- Внешний ответ недоверенный. Строгая локальная проверка JSON и доменных
  ограничений обязательна даже при поддержке формата провайдером.
  В AIRun сохранять исходное безопасное explanation. Статус model_feedback
  отделяет оценку модели от независимо подтверждённого типа ошибки (confirmed). Оба статуса
  исключены из долгосрочной оценки знаний. Сбой не меняет вердикт, историю зачёта, помощь, попытки и прогресс.

## Зависимости и обязательные источники

Зависимости: MS-N016. Путь skill каждой — в едином реестре.
Открой от Git root: `AGENTS.md`, `ARCHITECTURE.md`, `PRODUCT.md`, `specs/product/learning-requirements.md`, `docs/tasks/INDEX.md`, `skills/verification/SKILL.md`, `docs/target-runtime.md`.
Связанные domain/API/UI contracts выбирай по перечисленным ниже модулям;
статус proposed не превращай в accepted по наличию tests.

## Границы, модули, данные и контракты

Provider/model/budget/privacy decision, infrastructure adapter, schemas/prompt versions, redaction/usage, таймаут без повторов и deterministic fallback.

Затрагивается: backend/llm или infrastructure provider, AIRun persistence/Alembic, versioned prompts, fake test provider.
Вне scope: новые несогласованные механики/режимы, массовая конвертация авторского
контента, automatic deployment и реализация следующего задания.

## Backend, frontend и интеграция

- Backend: Общий срок 12 с, один вызов без повторов, minimal context, unknown code/ref abstain, никакого direct Progress ORM.
- Frontend: Сохранить штатную проверку при любом состоянии провайдера. Сбоев и технических подробностей ученику не показывать.
- Интеграция и рекомендуемый порядок: Согласовать provider/budget/privacy → interface/fake → schema/domain gate → adapter → отдельно разрешённый live smoke.

Один исполнитель выполняет части последовательно по зависимостям. Никаких
постоянных персональных владельцев, выбора модели или автоматической делегации.

## Ошибки, граничные случаи и совместимость

Malformed JSON/schema, low confidence, timeout/rate/budget exhaustion, injection, SDK error, unavailable network, unknown usage/cost.
Сохранить исторические IDs/данные, raw input и public/server boundary. Не считать
неподдерживаемую математику отрицательным knowledge evidence.

## Приёмка и проверки

Обычные tests offline; bad output не создаёт strong negative; actual metadata без PII, provider outage не скрывает working core.

Необходимые проверки: Fake-provider schema/security/deadline/fallback tests; separate live evidence только после явного budget/provider approval.
Записать actual SHA/tree, commands/exit/results, skipped/missing отдельно.
Portable pure не доказывает runtime. Для schema/runtime — только новые owned
disposable ресурсы по runbook; operating DB/acceptance stack не трогать.

## Артефакты, ревью и остановка

Decision, adapter/AIRun/prompts/migrations, redacted smoke и limitations.
Отдельные Issue и ветка от проверенного origin/main без `codex/`; существующие ветка/PR задания
продолжаются. Самопроверка → PR → отдельное ревью → fixes/affected rerun →
человеческая приёмка → решение пользователя о merge. PASS не означает ACCEPTED.

До provider/security/budget решения не делать live calls и не выдумывать цену. Новая SDK dependency через review.
При недостающем решении записать BLOCKED_DECISION с конкретным вопросом и
сохранить независимые подготовленные артефакты. После передачи остановиться.

## GitHub и ветка

Перед реализацией создать или продолжить GitHub Issue этого задания и отдельную ветку от актуального origin/main после fetch; без codex/ и /codex. Изменения передаются через PR со ссылкой на Issue. Не создавать дубли и не выполнять merge/закрытие Issue автоматически. Подробности — AGENTS.md.
