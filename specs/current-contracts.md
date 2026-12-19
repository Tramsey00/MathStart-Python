# Применение сохранённых контрактов

Для выбранного класса с 14.12.2026 действует [bank-mastery-v2](progress/bank-mastery-v2.md).
Его правила приоритетны для account/summary. Глобальная проекция N012 сохраняется.
Для MS-N016 применяются [general-v3 и training-v1](api/adaptive-n016.md)
и дополнение training-credit-v1 к bank-mastery-v2.

## MS-N017 и разбор MS-N019 · #109

[Контракт практики и AIRun](../docs/practice-analyzer.md) уточняет §9
[требований](product/learning-requirements.md). Для обычных заданий с решением
после повторного WRONG раскрытие явное. Индивидуальный разбор модели допускается без независимого доказательства, если нет достоверного противоречия. Анализ не меняет зачёт.
Диагностика, тренировки и frozen-версии сохраняют свою семантику.

## Knowledge и Progress · grades-5-10-v1

[Расширение словаря и карта выпуска](exercises/grades-5-10.md) для PR #105.
Коды pilot-v1 сохраняют идентичность. Для 40 дополнительных навыков действует
тот же численный контракт progress-v1 и правило завершений progress-v1.1.
Расширение меняет допустимый словарь, не изменяя frozen-источников.
Активация производится только вместе с явной публикацией пакета.

## Progress MS-N012 — подтверждение 19.11.2026

Пользователь передал подтверждение Руслана R03A/ADR-0005 и поручил runtime N012.
[Contract closeout](progress/N012-runtime-closeout-v1.md) фиксирует текущие решения:
ProgressEvent progress-v1, CompletionFact/projection progress-v1.1, neutral recent-ten,
global dual identity и verified Assessment DTO. Historical Proposed/PENDING и frozen
bytes не переписываются; для N012 применяется этот явный closeout. Реализация и
её отдельное ревью/человеческая приёмка учитываются отдельно. Finalization — N013.

20.10.2026. Основная архитектура — [ARCHITECTURE](../ARCHITECTURE.md).
R02/ADR-0002 и R03/ADR-0003 сохраняют domain invariants и exact fixtures.
R02A/ADR-0004, R03A/ADR-0005 и I02/I03 сохраняют source/proposed/accepted scope
своей версии; наличие tests или принятого переноса не создаёт нового approval.

Слова Django/DRF/models/serializers/management commands в frozen domain/UX
контрактах относятся к исходной платформе, которая заменена ADR-0006 и
[platform/auth/content/staff adapters](migration/r02-v1/README.md).
Действующее применение: SQLAlchemy/Alembic, FastAPI DTO/transport, opaque
PostgreSQL sessions/CSRF, React/SSG и explicit CLI. Frozen source не используется
как инструкция установить Django. Его bytes/digests не обновлены массово.
Это включает frozen r02-v1 README/platform с прежним «runtime does not exist»,
proposed statuses и персональными назначениями: они описывают исходный этап,
текущий код/приёмка PR54/55 имеют отдельные источники в maintenance/architecture.

`specs/ui/site-polish.md` и `topics-catalogue.md` — исторические source contracts
принятого поведения. Их запреты ветки/commit и port8000/Django/collectstatic
относятся к прежнему поручению, не к текущей разработке. Принятые source/URL/
search/permissions требования сохраняются, а новый редизайн определяется брифом
и решением пользователя. Historical no-redesign migration condition завершено.

Для нового задания: [единая очередь](../docs/tasks/INDEX.md), указанный task skill,
затем необходимые contracts и текущие runtime commands. Старые owners/deadlines,
pending migration snapshots и Harness dependencies не создают новую очередь.


## Текущая программа 24.10.2026

Полное старое ТЗ, старый source registry, I01 wireframes и дизайн-аудиты удалены
из checkout и доступны по Git b29a7ccdd07784cfcfd19278cbe59b30c83cd4ea/path.
[Новые задачи](../docs/tasks/INDEX.md) — единственный порядок;
[стандарт](../docs/frontend/lesson-migration.md) — инструкция переноса.
Текущие API/domain fixtures в specs сохранены, поскольку их читают код/тесты.
Старые UI MD не задают внешний вид: применяй [принятый UI](../docs/ux/shared-ui-contract.md).
Будущая семантика/численные требования сохранены в [learning requirements](product/learning-requirements.md).

## Identity MS-T009 — 13.11.2026

[Identity addendum](api/identity-t009.md) расширяет действующую Identity: вход,
ЛК, recovery, лимиты и v01_0003. Frozen R02 bytes остаются неизменными;
новые решения ожидают отдельного ревью и приёмки по карточке MS-T009.


## Приоритеты и публичный доступ — решение 16.11.2026

T010 (включая staff concurrency addendum из закрытого PR #79) отложена; этот addendum не объявляется внедрённым в main. Обязательный путь и отложенные задачи — docs/tasks/INDEX.md и docs/backlog/README.md. В T011 новый canonical URL используется напрямую; выведенный старый публичный учебный URL возвращает 404 без legacy redirect. Это заменяет прежнее правило сохранения legacy lesson URL/redirects, не технические HTTPS/auth redirects. Нужные transport-изменения оформляются addendum при реализации, frozen fixtures не переписываются.

Публичная самопроверка без LLM не требует входа и не создаёт assessed Attempt/ProgressEvent/mastery. Assessed API остаётся авторизованным. Guest helper блокируется UI и сервером до submit/Analyzer/Tutor/provider; подробности в N009/N014/N017.


## Транспортный addendum MS-T011

У редакции Content с React-уроками и каталогом `/materials` публичный индекс
содержит canonical страницы без автоматически порождённых учебных и home
aliases. Схемы delivery, index и immutable URL остаются прежними. Чтение
предыдущей закреплённой редакции сохраняет её индекс и digests.

Старый публичный учебный путь и неизвестная публичная страница после
активации получают HTML 404 на запрошенном URL. HEAD возвращает те же метаданные
ответа без тела. В React переход показывает тот же экран на запрошенном адресе.
Экран имеет noindex и общую оболочку MathStart. Закрытый staff HTML находится
за действующей серверной проверкой и получает общую 404 при отсутствии доступа.
API и immutable JSON сохраняют собственные ответы. Сбой Content или артефакта
возвращает предусмотренную техническую ошибку.

Для текущих React-уроков publication digest сохраняет формулу
`react-lesson-publication-v1` и включает проверенный snapshot и реальные
`lesson.json` и `content.json`. Поля `body_html`, `page_css`, `page_js`
в совместимой DB/delivery форме описывают отсутствие legacy представления.
Предыдущий React digest сверяется с проверенным source inventory установленного
receipt и текущими DB-данными через существующий fenced publisher.

## Assessment MS-N008

[Пилотный банк](exercises/pilot-bank-n008.md) применяет DTO и пути R02/R02A.
Гостевой доступ ограничен чтением опубликованных SELF_CHECK. Для оцениваемых
заданий требуется действующая сессия. Это применение решения 16.11.2026
к exercise GET; замороженные artifacts не меняются. Импорт, публикация и
архивирование выполняются явным CLI. Проверка ответа и раскрытие относятся
к следующим карточкам.
