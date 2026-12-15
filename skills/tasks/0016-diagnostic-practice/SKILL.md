---
name: mathstart-0016-diagnostic-practice
description: Выполнить MS-N016 — Диагностика и adaptive practice с возвратом. Использовать только для отдельно порученного задания из реестра MathStart.
---

# MS-N016 — Диагностика и adaptive practice с возвратом

## Кандидат от 15.12.2026

[Issue #106](https://github.com/Tramsey00/MathStart-Python/issues/106) · ms-n016-general-diagnostic от 0b998d34713e19fec72bff295b52eb7f1adf900b (#105).
READY_FOR_REVIEW. Отклонённый кандидат не входит в эту ветку. Ревью и приёмка отдельно.

## Решение пользователя от 15.12.2026

Одна общая диагностика охватывает **все шесть классов с 5 по 10 включительно**
независимо от выбранного класса профиля. Уточнение заменяет первоначальное
упоминание четырёх классов. Сохраняется общий лимит §10 до 10 заданий за сессию.

- Брать задания из действующих практик по тем же ID и опубликованным версиям.
  Зафиксировать класс, тему и PRIMARY-навык каждой выдачи. При наличии кандидатов
  обеспечить охват каждого класса до дополнительных заданий с учётом топологии.
  Одно измерение общего навыка не выдавать за шесть независимых проверок.
- Итог — рекомендуемый класс начала обучения с кратким обоснованием и конкретные
  темы для повторения по классам с переходами в уроки. Отделить проверенные
  темы от непроверенных. При недостатке данных явно показать ограничения.
  Пропуск, помощь и отсутствие кандидата сами по себе не доказывают пробел.
  Не переключать класс профиля без явного выбора ученика.
- Предлагать добровольную тренировку **только после прохождения всех заданий
  конкретного навыка** в текущем классе. Использовать серверный критерий
  «Пройдено» из N015 по уникальным актуальным заданиям при непустом наборе.
  Самооценка, повторы одного задания и счётчик попыток не заменяют прохождение.
  Учитывать задания навыка из разных тем. Проверять доступность и на сервере.
- Обычная тренировка содержит **2–3 задания**. Четвёртое не выдавать.
  Старый предел 7 отменён. Высокие показатели до старта не должны завершать
  тренировку после первого задания. Добровольный выход и исчерпание пула
  возможны раньше с явной причиной. Сохранить возврат к исходной теме.

Уточнения в диалоге 15.12.2026 приняты в [general-v1](../../../specs/api/adaptive-n016.md).
Для рекомендации требуются самостоятельные ответы за все шесть классов и две ошибки
в одном классе. Только свежие задания основ глубины 1–2. Два самостоятельных успеха
подряд завершают тренировку, иначе третье при наличии. Повторы запрещены.

## Цель

Замкнуть короткую целевую практику по prerequisite и возврат в исходную тему.

Ветка добавляет серверные сессии, миграцию v01_0011 и интерфейс кабинета и практики.
После начала задания сверить это с actual HEAD, imports/build и принятыми upstream
результатами; описание не является доказательством будущей готовности.

## Зависимости и обязательные источники

Зависимости: MS-N015. Путь skill каждой — в едином реестре.
Открой от Git root: `AGENTS.md`, `ARCHITECTURE.md`, `PRODUCT.md`, `specs/product/learning-requirements.md`, `docs/tasks/INDEX.md`, `skills/verification/SKILL.md`, `docs/target-runtime.md`.
Связанные domain/API/UI contracts выбирай по перечисленным ниже модулям;
статус proposed не превращай в accepted по наличию tests.

## Границы, модули, данные и контракты

Versioned deterministic policy, DiagnosticSession <=10, PracticeSession/Item, next/finish/abandon, real UI и origin fallback.

Затрагивается: backend/adaptive_practice, Assessment diagnostics/services, frontend practice/diagnostic, migrations.
Вне scope: новые несогласованные механики/режимы, массовая конвертация авторского
контента, automatic deployment и реализация следующего задания.

## Backend, frontend и интеграция

- Backend: Depth2/mastery/confidence ordering, supported published candidates, 2–3 задания, fresh-only/no-candidate semantics и одна active session.
- Frontend: Target/reason/count, unsupported/skip/degraded/no candidate, refresh resumes item; return topic/parent/catalogue без тупика.
- Интеграция и рекомендуемый порядок: Policy fixtures → persistence/idempotency → selection/finalization integration → real UI/return flow.

Один исполнитель выполняет части последовательно по зависимостям. Никаких
постоянных персональных владельцев, выбора модели или автоматической делегации.

## Ошибки, граничные случаи и совместимость

Pool exhausted, revealed versions, unknown skill, confidence<30 difficulty fallback, concurrent next, archive origin, abandon/offline.
Сохранить исторические IDs/данные, raw input и public/server boundary. Не считать
неподдерживаемую математику отрицательным knowledge evidence.

## Приёмка и проверки

Общая диагностика 5–10 до 10 заданий, класс по двум ошибкам при полном охвате, добровольные 2–3 свежих задания основ после полного прохождения навыка, нейтральные пропуски и возврат. Проверить правила §10 и нейтральность skip/unsupported, stable item under refresh, real evidence path и доступный возврат.

Необходимые проверки: Policy golden tests, real PG concurrency/session/atomicity/fresh/upgrade, browser full loop и replay.
Записать actual SHA/tree, commands/exit/results, skipped/missing отдельно.
Portable pure не доказывает runtime. Для schema/runtime — только новые owned
disposable ресурсы по runbook; operating DB/acceptance stack не трогать.

## Артефакты, ревью и остановка

Policy/session API/UI, candidate/return evidence и review.
Отдельные Issue и ветка от проверенного origin/main без `codex/`; существующие ветка/PR задания
продолжаются. Самопроверка → PR → отдельное ревью → fixes/affected rerun →
человеческая приёмка → решение пользователя о merge. PASS не означает ACCEPTED.

Изменение selection/stop semantics требует human contract decision; случайный порядок без seed не вводить.
При недостающем решении записать BLOCKED_DECISION с конкретным вопросом и
сохранить независимые подготовленные артефакты. После передачи остановиться.

## GitHub и ветка

Перед реализацией создать или продолжить GitHub Issue этого задания и отдельную ветку от актуального origin/main после fetch; без codex/ и /codex. Изменения передаются через PR со ссылкой на Issue. Не создавать дубли и не выполнять merge/закрытие Issue автоматически. Подробности — AGENTS.md.
