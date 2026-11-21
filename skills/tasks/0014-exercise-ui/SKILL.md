---
name: mathstart-0014-exercise-ui
description: Выполнить MS-N014 — Четыре exercise UI, typed steps и help/reveal recovery. Использовать только для отдельно порученного задания из реестра MathStart.
---

# MS-N014 — Четыре exercise UI, typed steps и help/reveal recovery

## Пилот «Практики» · N014.1–N014.3

ТЗ закреплено в `a222f619b56ba13571cf83a56ce79458a5beac2f:specs/exercises/practice-pilot-v1.md`. Пользователь утвердил рубрику `g6_balance_01` и серверное дополнение для свободной записи и двух подтверждённых ошибок. Основа UI — PR #97 (`731b164`), финализация N013 — main (`602d9a7`). [Дополнение Assessment](../../../specs/exercises/practice-assessment-v1.md).

Для ручной приёмки нужен согласованный и опубликованный редакционный пакет. `/materials/6-math-9#practice` открывает координату. `/materials/6-math-21#practice` открывает поле уравнения и свободную запись. Проверить исходную отправку, исправление с подсказкой, нейтральный ввод, повторную загрузку и две вкладки. Тесты, smoke и runtime — `NOT_RUN_BY_USER_REQUEST`.

## Доступ к упражнениям — решение Руслана 16.11.2026

- Теория и публичная самопроверка без LLM доступны без входа. Гость может открыть существующие авторские вопросы и предусмотренный ими ответ/решение; вход не требуется для обычного чтения и локальной самопроверки.
- Публичная самопроверка не создаёт assessed Attempt, ProgressEvent, mastery или AIRun. Это отдельный публичный путь; persisted assessed SELF_CHECK сохраняет действующие authentication/owner/reveal контракты. Новые server-only answer_key/checker не выводить в public HTML/JSON/JS.
- Для гостя блок задания с помощником размыт и неинтерактивен. Поверх блюра читаемый текст «Задания с помощником доступны только авторизованным пользователям» и действие «Войти». Закрытые поля не фокусируются и не отправляются; screen reader получает понятное ограничение. Во время проверки сессии не показывать активный редактор.
- После входа безопасно вернуть пользователя к выбранной теме/заданию; только same-origin разрешённые return URLs. При expiry/logout закрыть helper submit, не переслать старое решение автоматически и не показать данные другого пользователя.
- Сервер до создания attempts/записи решений/постановки анализа проверяет authentication, CSRF и owner. Прямой guest запрос не вызывает Analyzer/Tutor/LLM и не создаёт AIRun или расход провайдера. Blur не считается защитой API.
- Приёмка: guest theory/self-check работает без login; helper gate и direct guest mutation denial; login return; expiry; отсутствие чужих данных и скрытых checker/solutions; нет mastery от публичной самопроверки. Проверки только в отдельно разрешённом scope.


## Проблема, цель и текущее состояние

Дать ученику реальные interaction modes с сохранением работы и доверия к серверу.

Исходные доказательства: Принятая design system, public exercise bank и persisted submit/help endpoints; legacy self-checks остаются отдельно.
После начала задания сверить это с actual HEAD, imports/build и принятыми upstream
результатами; описание не является доказательством будущей готовности.

## Зависимости и обязательные источники

Зависимости: MS-N013, MS-T009. Путь skill каждой — в едином реестре.
Открой от Git root: `AGENTS.md`, `ARCHITECTURE.md`, `PRODUCT.md`, `specs/product/learning-requirements.md`, `docs/tasks/INDEX.md`, `skills/verification/SKILL.md`, `docs/target-runtime.md`.
Связанные domain/API/UI contracts выбирай по перечисленным ниже модулям;
статус proposed не превращай в accepted по наличию tests.

## Границы, модули, данные и контракты

SELF_CHECK/final answer, ordered step editor, две structured schemas, hint/reveal confirmation, draft/revision/idempotency recovery.

Затрагивается: frontend exercise routes/components/clients, R02/R02A schemas, Assessment HTTP integration.
Вне scope: новые несогласованные механики/режимы, массовая конвертация авторского
контента, automatic deployment и реализация следующего задания.

## Backend, frontend и интеграция

- Backend: Устранить выявленные integration defects в рамках accepted contract; correctness/eligibility только серверные.
- Frontend: Raw work сохраняется, unknown schema controlled unsupported, pending/conflict не стирают новый ввод, reveal не скрытая DOM data; accessibility/keyboard.
- Интеграция и рекомендуемый порядок: Public dispatcher → simple final → ordered steps/structured → help/reveal/retry → real browser/server scenarios.

Один исполнитель выполняет части последовательно по зависимостям. Никаких
постоянных персональных владельцев, выбора модели или автоматической делегации.

## Ошибки, граничные случаи и совместимость

Double click, refresh/two tabs, out-of-order response, lost ACK, hint/reveal+submit race, screen reader, XSS payload, unknown schema/version.
Сохранить исторические IDs/данные, raw input и public/server boundary. Не считать
неподдерживаемую математику отрицательным knowledge evidence.

## Приёмка и проверки

Все четыре режима работают с реальным backend, no secret in HTML/JSON/JS/network до reveal, новый attempt не сбрасывает exposure.

Необходимые проверки: Type/unit/schema tests, no-JS theory, real browser matrix/owner/CSRF/secrecy/retry; visual screenshots просмотрены.
Записать actual SHA/tree, commands/exit/results, skipped/missing отдельно.
Portable pure не доказывает runtime. Для schema/runtime — только новые owned
disposable ресурсы по runbook; operating DB/acceptance stack не трогать.

## Артефакты, ревью и остановка

UI/clients, state matrix evidence, corrected integration findings и user acceptance.
Отдельные Issue и ветка от проверенного origin/main без `codex/`; существующие ветка/PR задания
продолжаются. Самопроверка → PR → отдельное ревью → fixes/affected rerun →
человеческая приёмка → решение пользователя о merge. PASS не означает ACCEPTED.

Не менять modes/eligibility ради UI. Будущий free-form mathematical editor вне принятого parser не внедрять.
При недостающем решении записать BLOCKED_DECISION с конкретным вопросом и
сохранить независимые подготовленные артефакты. После передачи остановиться.

## GitHub и ветка

Перед реализацией создать или продолжить GitHub Issue этого задания и отдельную ветку от актуального origin/main после fetch; без codex/ и /codex. Изменения передаются через PR со ссылкой на Issue. Не создавать дубли и не выполнять merge/закрытие Issue автоматически. Подробности — AGENTS.md.
