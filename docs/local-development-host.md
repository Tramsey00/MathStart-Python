# Host-dev на Windows

Запускайте команды из той копии проекта, исходники которой нужно показать.
При отдельном host-dev worktree сверьте его HEAD и локальные правки отдельно от основной папки.
После изменения lockfile установите зависимости именно в рабочей копии по инструкции ниже.
HMR не переносит файлы между worktree и не обновляет опубликованный банк.

Основной командный режим с 07.11.2026. Vite и FastAPI работают на Windows,
PostgreSQL — в Docker Desktop. [Полный Docker Compose](local-development.md#альтернативный-полный-docker-compose)
доступен как альтернативный режим.
Режимы используют отдельные данные и настройки. Перед переключением остановите
активный режим, чтобы освободить общий порт 8131.

После первой подготовки (шаги 1–3) на каждый день достаточно двух команд.

Используйте одну обычную папку проекта, например `C:\Projects\MathStart-Python`.
Название папки произвольное. `MathStart-host-check` использовалась для контроля;
создавать дополнительную копию для работы не нужно. Если коллега уже подготовил
проект в своей папке, он может продолжать там. Не перемещайте настроенный checkout
и не копируйте `var/`, venv или volumes между папками. Для другой папки выполните
первую подготовку заново с собственной БД. Старая установка останется сохранена.

```powershell
npm.cmd --prefix frontend run dev:host
# Из второго терминала того же checkout:
npm.cmd --prefix frontend run dev:host:stop
```

Команды ниже рассчитаны на ветку PR #108 до слияния, затем на main. Основной сайт — React + Content + FastAPI + PostgreSQL,
один browser origin **http://127.0.0.1:8131**. Это локальная установка, не production.

## Требования

- Windows, PowerShell, Git с long paths; короткий путь checkout.
- Windows `LongPathsEnabled=1`. Python копирует файлы в длинные staging-пути.
  `git config core.longpaths true` действует только на Git. До подготовки проверьте
  `Get-ItemPropertyValue -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled`.
  Если значение отличается от `1`, в PowerShell администратора выполните
  `New-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled -Value 1 -PropertyType DWord -Force`
  и перезагрузите Windows. Host-dev проверяет настройку до запуска БД;
  init/content/publish — до соответствующих изменений. Скрипты не меняют реестр.
- Python **3.12** с venv/pip (`python --version`). Если работает launcher,
  первую команду venv можно заменить на `py -3.12 -m venv .venv`.
- Node **24.x**, npm **11.x** по engines frontend/package.json. Docker/CI
  закреплены на Node 24.21.0/npm 11.19.0; фактически проверенные локальные
  версии записаны в карточке MS-T002A.
- Docker Desktop с работающим Linux engine; Compose этому host-dev пути не нужен.
  PostgreSQL image закреплён digest из deploy/compose.yaml.
- Доступ к GitHub, PyPI, npm и Docker registry при первой установке.
- Свободные loopback 8131/8132 и 55449 для своей БД. Последний можно изменить
  через `init --pg-port 55450`. Не завершайте неизвестных владельцев портов.

Runtime packages закреплены requirements.lock и вложенными locks; frontend —
package-lock.json. Django/DRF и oracle не нужны. Assets/шрифты/curriculum берутся
из Git. Не копируйте чужие var/, БД, .env, cookies, runner или готовые builds.

## Первая установка с банком

Выполните блок из [README](../README.md) в новом полном клоне с запущенным Docker Desktop.
До merge используйте ms-n017-practice-plan. Получите ZIP у оператора по закрытому каналу
только при наличии доступа к материалам. В корне ZIP один файл
`var/private/practice-5-10/full-skills.json`. SHA256 файла
`fc03e8605c4bf36a58e4f58f848fd048be6b30b3c99dad793a7d236f821819d4`
проверяется до создания БД. Не публикуйте архив, ключи или каталог var.
Не копируйте чужие настройки и данные. Для скачивания зависимостей и образа нужен интернет.

`python scripts/team_setup.py` выполняет шаги 1–3 после clone, включая установку банка.
Дважды откройте указанный JSON в редакторе и после сверки введите полный SHA256 из вывода.
У схемы должны быть FRESH, пустая БД mathstart_dev, local_schema и v01_0013,
у Content — локальный origin 8131 и previous=null. Полная публикация может занять
десятки минут без вывода в терминал. Внешний лимит на каждый из этапов publish и resume
составляет 30 минут. Не прерывайте процесс во время проверки страниц.
При прерывании сохраните состояние и продолжайте с соответствующего шага вручную.
Для ежедневной работы используйте dev:host. Создайте новый локальный аккаунт через /auth.
Проверка ответов и прогресс работают без ключа Selectel. Файл selectel.json
нужен только для [дополнительного разбора ошибок](practice-analyzer.md).
При обновлении старого приватного файла задайте output_limit 2560 для нового лимита.

## 1. Clone и locked установка вручную

В PowerShell из родительского каталога (выберите своё новое имя папки):

```powershell
git -c http.version=HTTP/1.1 -c core.longpaths=true -c core.autocrlf=false clone --branch ms-n017-practice-plan --single-branch https://github.com/Tramsey00/MathStart-Python.git MathStart-Python
Set-Location MathStart-Python
git config core.longpaths true
git config core.autocrlf false
git config http.version HTTP/1.1
git rev-parse HEAD
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --no-deps -r requirements.lock
& .\.venv\Scripts\python.exe -m pip check
npm.cmd --prefix frontend ci --no-audit --no-fund
```

Активация venv не требуется, execution policy PowerShell не мешает запуску.
Используйте полный clone с HTTP/1.1: некоторые build inputs читают точные
historical Git pins.

Если у вас уже есть рабочий clone, начните с перехода в него и проверки ветки/SHA.
Clone и повторная установка готовых зависимостей не нужны. Создайте `.venv`, если
его ещё нет. Новому host-dev в существующей папке нужны шаги 2–3.
Остановите прежний dev перед первой публикацией и запуском, освободив 8131/8132.
Новая установка хранит runtime settings в `var/local/team/private-env.json`,
сохраняя старые настройки preview в `var/local/lesson-preview/private-env.json`.
Установки коллег, созданные до этого изменения, продолжают читать прежний файл
по своей installation.json; вручную переносить настройки не нужно.

## 2. Своя БД и явная schema

```powershell
& .\.venv\Scripts\python.exe scripts/team_local.py init
& .\.venv\Scripts\python.exe scripts/team_local.py schema-preview
```

Init создаёт уникальный labelled Docker container и persistent volume,
PostgreSQL только на 127.0.0.1:55449, отдельные nonsuperuser schema/runtime roles,
случайные пароли и ключи в ignored var/. Пароли не передаются в argv и не
печатаются. Application tables и пользователи пока не создаются.
Runtime не владеет DDL; отдельная schema-role используется явными CLI подготовки.

Просмотрите локально var/local/team/schema.json: profile=FRESH, table_count=0,
ожидаемые target_head и database/role binding. Private plans/config не публикуйте.
Preview печатает REVIEW_REQUIRED: plan SHA256 … . Подставьте digest за 30 минут:

```powershell
& .\.venv\Scripts\python.exe scripts/team_local.py schema-apply --reviewed-plan-sha256 <SCHEMA_SHA256>
```

Это обычные backend.release_migrate preview/apply/check с signature, maintenance,
code/DB identity и expiry guards. Явный шаг устанавливает schema и permission
metadata. Пользователь/operator для публичных страниц не требуется и автоматически
не создаётся. Если позже нужен staff, initial operator создаётся отдельно по
[release runbook](../deploy/RELEASE.md), до появления других пользователей.

Повторный `schema-preview` не перезаписывает существующий `schema.json` и может
отказать с `FileExistsError`. Для применения используйте исходный просмотренный
план, пока он действителен. Если план истёк, сохраните его и согласуйте новый.
После успешного `APPLIED` и `CHECKED` переходите к контенту. Не повторяйте FRESH
установку поверх уже установленной схемы. Фраза `does not reconcile an uncertain
prior apply` — постоянная часть вывода check; сама по себе она не означает сбой.

## 3. Content prepare → build → plan → publication

Остановите свой dev перед первой публикацией: временный FastAPI gateway
использует 8131 для обязательных HTTP publication probes.

```powershell
& .\.venv\Scripts\python.exe scripts/team_local.py content
```

Команда вызывает обычный prepare-bootstrap из tracked source точного HEAD,
frontend.build_public с verified immutable input/receipt digests и publication
plan. В текущую редакцию входят 263 React-урока, главная, каталог, страницы
«О проекте» и «Контакты». Suites/typecheck/source gates не запускаются; штатные доменные
валидаторы и integrity/publication guards сохранены. Build занимает несколько
минут, вывод в var/local/team/logs/.

Просмотрите var/local/team/publication.json: initial install, previous=null,
origin http://127.0.0.1:8131, ожидаемые release/changes. Content печатает digest:

```powershell
& .\.venv\Scripts\python.exe scripts/team_local.py publish --reviewed-plan-sha256 <PUBLICATION_SHA256>
```

Publish запускает временный обычный FastAPI gateway, выполняет fenced
backend.content.publish publish с обязательными HTTP probes, ждёт COMPLETE и
останавливает только свой временный процесс. Нет synthetic activation,
отключения guards, hosts override или чужой БД. До публикации runtime UNREADY.
Только этот явный шаг публикует Content в БД.

На Windows холодная полная валидация release может превысить HTTP timeout первого
publication probe. Setup допускает одно ограниченное продолжение: читает durable
status, требует свой operation/owner/generation, db_committed=true, activation=APPLIED,
RECOVERY_REQUIRED/PUBLIC_VERIFICATION_FAILED и ожидаемый active release. Затем
продлевает свою lease, прогревает read cache запросом с timeout 60 секунд и точным
сравнением immutable index, снова продлевает lease и выполняет обычный CLI resume.
Все HTTP guards publisher остаются с timeout 5 секунд; domain commit не повторяется.
Warmup сам по себе не является acknowledgement. Успех — только phase COMPLETE
после всех обычных probes. Первый отказ и resume сохраняются отдельными logs.
Другое/неизвестное состояние, mismatch или повторный отказ останавливают установку.

Init/schema/content — первая установка: существующие файлы не перезаписываются.
Не повторяйте apply/publish вслепую после ошибки/неопределённого COMMIT: состояние
и private logs сохранены; status/recovery — по [RELEASE](../deploy/RELEASE.md)
и [RECOVERY](../deploy/RECOVERY.md). Повтор bootstrap поверх данных не нужен.
При изменении schema/состава/URL контента нужна отдельная подготовка release.

### 3.1. Банк после успешной публикации Content

```powershell
& .\.venv\Scripts\python.exe scripts/team_local.py practice
```

Команда загружает pilot-v1 из Git и grades-5-10-v1 из закрытого пакета.
Ожидаются 150 опубликованных заданий и 50 активных навыков. Повтор той же редакции
безопасен. Для замены другого опубликованного банка требуется отдельный операторский план.
При обычном старте публикации нет.

## 4. Ежедневный старт и остановка

На v01_0013 пропустите миграции ниже. С v01_0012 используйте TARGET_0012 и имена файлов с 0012. С v01_0011 используйте TARGET_0011 и имена файлов с 0011, с v01_0010 — TARGET_0010 и 0010. [Разбор практики и приватная конфигурация](practice-analyzer.md). Для v01_0009 замените TARGET_0008 на
TARGET_0009 и 0008 на 0009 в именах файлов примера.

Для установленной N012 (`v01_0008`) используйте план `TARGET_0008`.
Для N009/N011 (`v01_0007`) сохранён профиль `TARGET_0007`.
Для N008 (`v01_0006`) сохранён профиль `TARGET_0006`.
Для схем `v01_0005`, `v01_0004` и `v01_0003` используйте соответственно
`TARGET_0005`, `TARGET_0004` и `TARGET_0003` во всех командах ниже и откройте
соответствующий файл плана. Остановите host-dev и выполните команды.

```powershell
npm.cmd --prefix frontend run dev:host:stop
& .\.venv\Scripts\python.exe scripts/team_local.py db-start
& .\.venv\Scripts\python.exe scripts/team_local.py schema-preview --profile TARGET_0008
# Просмотрите var/local/team/schema-target-0008.json и подтвердите точный SHA256.
& .\.venv\Scripts\python.exe scripts/team_local.py schema-apply --profile TARGET_0008 --reviewed-plan-sha256 <SCHEMA_SHA256>
```

Команда проверяет схему `v01_0013` и выдаёт `local_runtime` права для
финализации Assessment, записи Progress и работы с users_topic_note. Если сохранены маркер и квитанция
`APPLIED` в `logs/schema-target-0008-apply.log`, используйте тот же digest.

```powershell
& .\.venv\Scripts\python.exe scripts/team_local.py finish-acl --profile TARGET_0008 --reviewed-plan-sha256 <SCHEMA_SHA256>
```

После успеха продолжайте обычным `dev:host`. Существующая публикация Content
используется при запуске. Если неприменённый план истёк, сохраните его под
другим именем и подготовьте новый. При отсутствии квитанции и наличии маркера
сначала сверяйте результат с оператором по регламенту восстановления.

MS-T009 добавляет reviewed Alembic v01_0003. Для существующей схемы v01_0002
используйте явный `backend.release_migrate preview --profile TARGET_0002`
с отдельным новым plan-file и schema environment, затем review точного digest,
`apply --maintenance --reviewed-plan-sha256` и `check`. Остановите host-dev
штатно перед maintenance. После применения schema-role выдаёт runtime-role
те же DML/sequence grants для новых таблиц, как при первой schema-apply.
Не повторяйте FRESH поверх существующих пользователей и не перезаписывайте
старый schema.json. Startup не выполняет миграцию. Контракт —
[Identity addendum](../specs/api/identity-t009.md).

В host-dev `/auth` и `/account/` обслуживаются текущим React через Vite;
API остаётся на FastAPI через тот же origin. В собранной версии эти маршруты
получают verified anonymous private shell. Обновление UI в host-dev не является
публикацией нового immutable release. Почтовая доставка по умолчанию не настроена;
fake существует только в профильных тестах, не в запущенном сайте.

```powershell
npm.cmd --prefix frontend run dev:host
```

Дождитесь сообщения «Host-dev готов». Команда запускает свою PostgreSQL,
Vite и FastAPI, затем ждёт HTTP 200 от главной и API классов через 8131.
Терминал остаётся занят и показывает логи. Откройте:

- http://127.0.0.1:8131/
- http://127.0.0.1:8131/api/v1/grades/
- http://127.0.0.1:8131/materials/7-algebra-8

Vite обслуживает React/HMR WebSocket на 8131, внутренний FastAPI — loopback 8132.
API/assets/private/legacy идут через same-origin proxy с исходными Host/Origin/
cookies. FastAPI автоматически перезапускает рабочий процесс при изменении
`backend/**/*.py`. Vite и адрес 8131 остаются доступны. Запрос к API в момент
перезапуска может потребовать повторения.

Обычный startup читает release, готовит read-only dev view и запускает процессы.
Он не делает DDL, seed, создание пользователей, build, publication или tests.
Vite не получает private значения из JSON.

React/CSS обновляются через HMR без build. Существующий React content.json
вызывает reload и dev-only projection с валидацией identity/schema: БД,
опубликованный API и установленный release не изменяются. Новые URL/темы/relations/
renderer_version требуют явной подготовки Content. Private/legacy UI пока
используют собранную версию; их HMR не входит в этот этап.

Остановите режим через Ctrl+C или из второго PowerShell того же checkout:

```powershell
npm.cmd --prefix frontend run dev:host:stop
```

Supervisor завершает Vite и FastAPI и останавливает свою PostgreSQL. Volume,
схема, Content и настройки сохраняются для следующего запуска. При ошибке
до готовности supervisor останавливает только БД, которую запустил сам.
Если терминал был принудительно закрыт и своя БД осталась работать, используйте
`& .\.venv\Scripts\python.exe scripts/team_local.py db-stop`.
Логи операций Docker — в `var/local/team/logs/`. Если 8131 или 8132 занят,
остановите известный вам режим его штатной командой.

## Чистый профиль для проверки практики и прогресса

Остановите работающий host-dev обычной командой и запустите его с явным флагом:

```powershell
npm.cmd --prefix frontend run dev:host -- --enable-profile-reset
```

Войдите на [локальный сайт](http://127.0.0.1:8131/account/) и откройте
**Личный кабинет → Мой класс → Начать заново (dev)**. Откроется новый ученик
с тем же выбранным классом и пустой учебной историей. Новый профиль доступен
через выданную браузерную сессию. Для возврата к прежнему профилю войдите с его
обычными учётными данными. Прежние попытки, черновики и прогресс сохраняются.
Если ответ потерялся, «Повторить переключение (dev)» продолжит тот же запрос.

При обычном `dev:host`, запуске собранной версии и в production действие
отключено. Для ручной сверки завершите задание без подсказки, откройте чистый
профиль и повторно выполните то же задание. Сравните историю и серверные
статусы навыков до и после перезагрузки страницы.

## После git pull

Сохраните свои правки и выполните `git pull --ff-only`.

- Обычные изменения React/CSS и Python в `backend/` подхватываются в работающем
  режиме. Если окружение остановлено, выполните `dev:host`. Для изменений
  launcher, Vite config или настроек запуска перезапустите режим.
- Если изменились Python locks или frontend package/lock, остановите режим и
  повторите соответствующую locked установку из шага 1.
- Если изменилась схема или опубликованный состав Content (каталог, URL,
  связи, renderer или release inputs), нужна явная подготовка совместимой схемы
  или Content по [регламенту](../deploy/RELEASE.md) с review точного SHA256.
  Шаги 2–3 описывают первую установку. Для существующих данных используйте
  [штатную подготовку нового выпуска](../backend/READ_RUNTIME.md#обновление-публичного-выпуска-ms-t011)
  и отдельное подтверждение плана. На время
  подготовки остановите dev и поднимите только свою БД командой
  `& .\.venv\Scripts\python.exe scripts/team_local.py db-start`. После подготовки
  обычный start прочитает обновлённую установку.

## Собранная FastAPI-версия без Vite

После остановки dev, при работающей своей БД:

```powershell
& .\.venv\Scripts\python.exe scripts/lesson_server.py
```

Адрес тот же 8131, установленный immutable Content/SSG release; Node runtime
не нужен. Остановка Ctrl+C. Возврат к HMR — `npm.cmd --prefix frontend run dev:host`.
Режимы не работают одновременно.

## Статус командного режима

Ежедневный цикл проверен на подготовленном checkout Windows. Пользователь сообщил
об успешном запуске у Владимира (точный SHA a44c5f7, с включением длинных путей и
штатным восстановлением публикации) и Ильи (SHA не сообщён). Эти сообщения
подтверждают запуск, но не дополнительные HMR/авторелоад или полные suites.
Отдельное review завершено, PR #58 объединён с main 07.11.2026. Независимый
GitHub clone опубликованного main прошёл первую подготовку по утверждённым планам,
просмотр трёх адресов/урока с графиком и stop/restart с сохранением данных/config.
Повторный старт занял 25,000 с при работающем Docker Desktop. Новые результаты
MS-T002A явно приняты пользователем 08.11.2026; ограничения контроля сохраняются.
Замеры и точный проверенный код указаны в [карточке MS-T002A](../skills/tasks/t002a-team-local-start/SKILL.md).



## Повторный запуск и dev-кеш

Обычный dev:host не выполняет tests/typecheck/smoke, установку, schema apply
или Content publication. Проверяются своя конфигурация/БД и готовность процессов.
Подготовленная dev-проекция повторно используется при неизменных байтах выпуска,
настройках, Python-коде преобразования и JSON-контрактах. Изменение этих входов
или повреждение кеша вызывает обычную подготовку со штатной валидацией.
Это не кеш опубликованного API и не изменение протокола публикации.

Кеш: var/local/dev/public-view.json и public-view.cache.json. Для принудительной
подготовки можно удалить только public-view.cache.json при остановленном dev.
Изменение текущего content.json для уже опубликованной React-темы читает HMR;
новые темы/URL требуют явной подготовки Content. Git pull сам по себе не меняет
активный выпуск в БД. Не копировать var/ между рабочими папками.
