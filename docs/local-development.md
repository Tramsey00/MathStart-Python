# Разработка MathStart

С 07.11.2026 основной командный режим на Windows —
[host-dev](local-development-host.md). Работайте в своей обычной папке проекта,
например `C:\Projects\MathStart-Python`. После первой подготовки запускайте
`npm.cmd --prefix frontend run dev:host`, останавливайте через
`npm.cmd --prefix frontend run dev:host:stop` из второго терминала этой папки.
Vite/FastAPI работают на Windows, PostgreSQL — в Docker. Каждый checkout имеет
собственные настройки и данные. Уже подготовленным коллегам достаточно сохранить
свою папку и получить изменения через Git; повторять установку не требуется.

## Альтернативный полный Docker Compose

Нужны **Git, Docker Desktop с Linux engine/Compose и PowerShell**. Python,
Node/npm и PostgreSQL на хосте не нужны. Примеры ниже используют `main` после
merge PR #58. Точный проверенный SHA и ограничения — в карточке MS-T002A.
Windows entry point `dev.cmd` вызывает локальный dev.ps1 через системный
PowerShell; execution policy задаётся только этому процессу, глобальные настройки
Windows не меняются. Все четыре операции реализованы в одном PowerShell workflow.
Это альтернативный локальный dev-путь; production Compose и его данные отдельны.
Статус проверки конкретного candidate — в [MS-T002A](../skills/tasks/t002a-team-local-start/SKILL.md).

## Первый запуск

Из родительской папки PowerShell, в собственный новый каталог:

```powershell
git -c http.version=HTTP/1.1 -c core.longpaths=true -c core.autocrlf=false clone --branch main --single-branch https://github.com/Tramsey00/MathStart-Python.git MathStart-team
Set-Location MathStart-team
git config core.longpaths true
git config core.autocrlf false
git config http.version HTTP/1.1
.\dev.cmd prepare
.\dev.cmd start
```

Откройте **http://127.0.0.1:8131**. На хосте публикуется только этот loopback-порт.
Для новой отдельной установки можно выбрать порт командой `.\dev.cmd prepare -NonInteractive -PublicPort 8133`. Выбранный порт сохраняется в профиле. В следующих командах параметр можно опустить. Профили без настройки используют 8131. Внутренний FastAPI остаётся на 8132.
Своя PostgreSQL работает без host-порта. В app-контейнере существующий supervisor
запускает Vite и внутренний FastAPI на loopback 8132; API, приватные страницы, ресурсы выпуска
и WebSocket используют тот же browser origin 8131 с исходными Host/Origin/cookies.
Подготовка использует отдельный одноразовый tools-контейнер того же dev image.

Docker Desktop должен быть уже в состоянии Engine running. Нужен доступ к
GitHub и package/image registries при первой загрузке. Не используйте shallow
clone: build читает некоторые точные historical Git pins. Используйте полный
clone этой ветки с HTTP/1.1: в текущей репетиции deferred blob fetch partial clone
зависал, тогда как полный GitHub transfer начался нормально. Локальные Git objects
автора для установки не используются.
Windows/PowerShell — целевой хост; другие ОС не объявляются проверенными.

## Команды

| Команда | Действие |
| --- | --- |
| `.\dev.cmd prepare` | Первая подготовка; повторно сохраняет DB/credentials и пропускает неизменившиеся шаги |
| `.\dev.cmd start` | Запуск подготовленной БД и Vite/FastAPI; без install, DDL, seed, build/publication |
| `.\dev.cmd update` | Явная подготовка изменений после вашего pull; останавливает только свой app |
| `.\dev.cmd schema-update` | Обновление установленной схемы `v01_0003`–`v01_0010` до `v01_0011` с отдельным review и выдачей runtime-прав |
| `.\dev.cmd stop` | Остановка своего app/DB с сохранением volumes, credentials и Content |
| `.\dev.cmd reconcile -OperationId <UUID> -ContentDigest <SHA256>` | Согласование локальной отметки готовности после завершённого внешнего recovery |

Reconcile использует уже работающую БД этой установки. Он проверяет сохранённый
план и исходники, установленные артефакты, завершённую операцию и свободный gate.
Состояние сохраняется атомарно перед снятием отметки review. Повтор с теми же
параметрами безопасен. Команда не меняет БД и не запускает приложение.

Prepare/update оставляют app остановленным: после завершения выполните start.
Start ждёт HTTP-готовности главной и API через 8131 (до пяти минут), затем
печатает адрес. На проверенном Windows bind mount холодный SSR занимал около
двух минут; не открывайте сайт до завершения команды. Если readiness не наступил,
команда сообщает ошибку и сохраняет данные; это не успешный запуск.
Stop не выполняет down -v, не удаляет volumes, не перезапускает Docker/WSL и не
завершает неизвестных владельцев 8131. Если порт занят, остановите известный
собственный режим его штатной командой. Конфигурацию production/acceptance не трогать.

## Обязательный review планов

Prepare объединяет locked install, schema и Content prepare/build/publication,
но не утверждает планы за человека. Сначала создаётся подписанный FRESH schema
plan. Команда показывает конкретный путь, digest и сводку: профиль, target head,
DB/role identity, table count и expiry. Просмотрите файл, затем введите **полный
SHA256 этого плана**. Enter оставит его pending без применения.

После schema строится Content plan с origin, previous release, input/output
digests и перечнем изменений. Его также нужно просмотреть и подтвердить точным
SHA256. Первый запуск поэтому требует двух отдельных решений; длинные pip/npm/
CLI команды вводить вручную не нужно. Startup никогда не спрашивает review и
не применяет изменения вместо prepare/update.

Для отложенного review или автоматизации без автоматического согласия:

```powershell
.\dev.cmd prepare -NonInteractive
# Exit 42: конкретный plan и review.json находятся в ignored var/compose/.
# После отдельного review подставьте полученный digest:
.\dev.cmd prepare -NonInteractive -SchemaDigest SCHEMA_SHA256
# Затем просмотрите полученный Content plan и подтвердите его:
.\dev.cmd prepare -NonInteractive -ContentDigest CONTENT_SHA256
```

Эти параметры передают ваше уже принятое решение по конкретному плану. Они не
подавляют validators. Истёкший неприменённый schema preview сохраняется и
заменяется новым preview с новым обязательным digest. Изменение source/code/DB
после review отклоняется штатным schema/publication протоколом. После неизвестного
COMMIT или оставшегося pending journal не повторяйте apply вслепую: установка
сохраняет state/plans/logs и требует нормального [recovery](../deploy/RECOVERY.md).

Первый local publication может столкнуться с cold-read timeout. Существующий
установщик допускает одно ограниченное продолжение: собственные committed/
activated owner/fence/release проверяются, exact index прогревается read-only,
затем выполняется обычный fenced resume. Domain commit не повторяется; HTTP
publication guards остаются 5 секунд. Успех — только COMPLETE после всех probes.

### Прерывание между схемой и выдачей runtime-прав

Перед apply установщик записывает schema-apply-pending.json. При ошибке
сохраните маркер, schema.json и logs/schema-apply.log в рабочем каталоге
операции. При подтверждённом APPLIED для того же digest, той же установки
и неизменённого кода оператор отдельно запускает
`.\dev.cmd finish-acl -SchemaDigest <reviewed-schema-sha256>`.
Для host-dev эквивалент — `team_local.py finish-acl --reviewed-plan-sha256 <digest>`.
При обновлении host-dev добавьте профиль исходной схемы к preview, apply и finish-acl.
Для перехода с v01_0010 на MS-N016 после резервной копии и остановки
писателей используйте в checkout, владеющем установкой, окружение host-dev.
Проверьте исходную ревизию, адрес БД, роль и целевую v01_0011.

```powershell
python scripts/team_local.py schema-preview --profile TARGET_0010
# Только после ревью плана и отдельного решения владельца
python scripts/team_local.py schema-apply --profile TARGET_0010 --reviewed-plan-sha256 <digest>
```

Перезапустите API и Vite на одной версии кода. Миграция не устанавливает
учебный пакет. Для практики нужны опубликованные версии и действующий Content.
Для установленной N012 используйте `--profile TARGET_0008`.

Команда сверяет подписанный план, квитанцию APPLIED, БД и роль, проверяет
физическую схему и транзакционно выдаёт и проверяет только runtime-права.
Схема и Content не применяются повторно. В Compose состояние сохраняется
до снятия маркера. Если квитанция отсутствует или состояние неоднозначно,
остановитесь для отдельной сверки оператором; apply не повторяйте.

<a id="обновление-установленной-compose-базы-до-v01_0004"></a>

<a id="обновление-установленной-compose-базы-до-v01_0005"></a>

<a id="обновление-установленной-compose-базы-до-v01_0006"></a>

<a id="обновление-установленной-compose-базы-до-v01_0007"></a>

<a id="обновление-установленной-compose-базы-до-v01_0008"></a>

### Обновление установленной Compose базы до v01_0011

Из checkout с кодом MS-N013 выполните команды ниже. Для установленной N012
(`v01_0008`) автоматически выбирается `TARGET_0008`. Для установленной N009/N011
(`v01_0007`) автоматически выбирается `TARGET_0007`; для N008 (`v01_0006`) —
`TARGET_0006`; для `v01_0005`,
`v01_0004` и `v01_0003` — соответственно `TARGET_0005`, `TARGET_0004` и `TARGET_0003`.

```powershell
.\dev.cmd schema-update -NonInteractive
# Просмотрите план установленной схемы в var/compose и подтвердите его точный SHA256.
.\dev.cmd schema-update -NonInteractive -SchemaDigest <SCHEMA_SHA256>
.\dev.cmd start
```

`schema-update` останавливает свой app, подготавливает нужный образ и запускает
собственную базу. Команда обновляет отпечаток схемы и список применённых миграций
после выдачи прав. Активный Content release и его отметки сохраняются. При
записанном `APPLIED` и оставшемся маркере используйте `finish-acl -SchemaDigest`
с тем же digest, затем `start`.

## Работа с исходниками и GitHub

Исходники bind-mounted из обычной папки checkout. Редактируйте их своим editor,
смотрите HMR React/CSS без release build, коммитьте и отправляйте через Git.
Polling включён для Windows mounts. Существующий React content.json вызывает
validated dev-only refresh; опубликованная БД/API при этом не изменяются.
Новые URL/темы/relations и готовый SSG release требуют явного update.

Для получения изменений от команды:

```powershell
# Сначала сохраните собственные правки обычным commit; не сбрасывайте dirty tree.
git pull --ff-only origin main
.\dev.cmd update
.\dev.cmd start
```

PR #58 слит; MS-T002A принята 08.11.2026. С MS-T003 — Issue → task branch
от origin/main → commit/push → PR → review → человеческое решение о merge.
Update не делает Git pull/reset/checkout и не переключает ветки самостоятельно.
Непринятые source/build-input правки перед publication нужно закоммитить;
при отказе они сохраняются. Обычный start/HMR не требует коммитить CSS-правку.

## Что обновляется и что сохраняется

- Изменение Dockerfile, Python locks и image COPY inputs вызывает build нового
  dev image. Docker layer cache сохраняет неизменившиеся dependency layers.
- Изменение frontend package/lock вызывает npm ci в named dependency volume.
  При том же digest повторная установка пропускается.
- Schema code fingerprint проверяется отдельно. Новая пустая DB получает только
  reviewed FRESH plan. Для существующей DB canonical physical schema check
  определяет совместимость code changes, без повторного fresh/stamp/seed.
  Для локальной схемы `v01_0003` используйте `schema-update` выше.
  Неизвестная revision graph или несовместимая schema останавливают update.
  Изменение/удаление уже применённого migration-файла также останавливает update.
- Изменения lesson/source/assets, non-UI frontend build inputs, каталога и route registry
  вызывают обычную полную Content preparation/build и новый review plan.
  Existing runtime/source conflicts сохраняют отказ Content protocol. Добавление
  тем/relations/URL идёт через существующий bootstrap/source planner; конфликтующее
  переименование старой catalog identity требует отдельного scoped решения.
- Повтор без новых inputs пропускает image/dependencies/schema/build/publication
  и проверяет совпадение сохранённого active release. Новая публикация не создаётся.
- DB живёт в собственном persistent volume. Credentials генерируются один раз
  в ignored var/compose. Подготовка/обновление/остановка их не ротируют.
  Отдельные schema/runtime roles не superuser; startup не создаёт пользователей.
- Dependencies, frontend caches/build и immutable release находятся в named
  volumes. Router build использует вложенную frontend/.cache/router-build: корень volume
  нельзя удалять при очистке сборщиком. Private plans и временные logs — только в ignored var/compose.
  Secrets и .git/var не доступны через Vite filesystem serving.

Не копируйте var/ или volumes автора. Checkout identity и уникальное имя Compose
project предотвращают неявное присоединение к другому локальному экземпляру.
Удаление volumes не входит ни в одну из четырёх операций.

## Host-dev и собранный режим

Основной режим на Windows — [host-dev](local-development-host.md).
Vite и FastAPI работают на хосте, PostgreSQL — в Docker. После отдельной первой
подготовки используйте `npm.cmd --prefix frontend run dev:host` и
`npm.cmd --prefix frontend run dev:host:stop`. Решение принято пользователем
07.11.2026 после сообщений об успешном запуске у двух коллег.
`scripts/lesson_server.py` сохраняет отдельный FastAPI/SSG просмотр без Vite.
В контейнерном prepare этот же настоящий gateway используется для обязательных
publication probes; production targets/Compose не заменены dev-конфигурацией.

## Границы контроля

Обычные npm/backend suites, typecheck, Playwright suites, check:dev, verify_repo,
source/docs/preservation gates не являются частью этих операций и не запускаются.
[Политика](frontend/testing-policy.md). Разрешённый конкретный clone/pull/update/
startup/HMR контроль и его точные SHA фиксируются отдельно в карточке MS-T002A.
MS-T002A принята 08.11.2026 после review, merge и контроля clone main.
MS-T003–MS-T008 могут назначаться параллельно по очереди; production deploy требует отдельного поручения.

## Ежедневный цикл полного Compose

После первоначальных clone → `dev.cmd prepare` (review точных schema/Content
планов) → `dev.cmd start` обычный рабочий день: `dev.cmd start`, правки через
HMR, `dev.cmd stop`. Данные и credentials остаются в прежних volumes/var.
Не выполняйте prepare после каждой правки React/CSS.

После merge, который выполняет человек: сохраните свои изменения, выполните
`git pull --ff-only origin main`, затем `dev.cmd update` → `dev.cmd start`.
PR #58 уже слит. Для новых порученных задач после приёмки MS-T002A:
`git fetch origin` → новая task branch от origin/main → commit/push → PR →
отдельное review → человеческое решение merge → pull main → update → start.
Update не выполняет Git-команды изменения checkout.

Compose разделяет fingerprint опубликованной сборки и dev Content inputs.
React/CSS читаются Vite без новой публикации; routing registry, server projection,
уроки, каталог и остальные build inputs сохраняют полный prepare/review путь.
Новый dev fingerprint существующего окружения записывается при совпадении старого
полного fingerprint либо после reviewed публикации. Неизвестный старый baseline
не принимается автоматически. Pending review не обходится. Опубликованный SSG
при UI-only update остаётся прежним; это режим dev, не обновление release.

Compose выводит TIMING для DB readiness, проверки ready и app HTTP readiness;
в логах app отдельно TIMING dev projection и internal API socket. Последний
измеряет доступность сокета, а не HTTP. Интервал healthcheck входит в app timing.
Не складывайте вложенные этапы как независимые измерения.

WSL/Linux запуск и его ускорение не подтверждены текущим Windows-контролем.
Исторические эксперименты и точные ограничения — в
[истории MS-T002A](../skills/tasks/t002a-team-local-start/HISTORY.md).
Не копируйте var/credentials между checkout и не удаляйте volumes при эксперименте.

### Завершение установщика после внешнего recovery

Если PostgreSQL уже подтвердил `COMPLETE / APPLIED`, а Content review ещё ожидает
подтверждения, выполните `dev.cmd reconcile -OperationId <UUID> -ContentDigest <SHA256>`.
Команда сверяет сохранённый план, обе копии immutable handoff, активный указатель
и свободный publication gate. Она атомарно сохраняет состояние установщика и
снимает review после записи. При сбое удаления review тот же вызов завершит
согласование. БД и релиз открываются только для чтения.
