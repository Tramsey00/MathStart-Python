# MathStart на Selectel · передача PR #110

Начните с закрытого стенда. После слияния #110 фиксируйте проверенный SHA main с принятыми исправлениями.
Для ручной выкладки без LLM используйте [команды оператора](OPERATOR.md).
Они вызывают те же CLI, что описаны ниже. Не выполняйте обе последовательности на одной БД.
Проверены данные host-dev, импорт в отдельную PostgreSQL 16 и разбор Compose с тестовыми переменными.
Ниже приведён сценарий Bash по интерфейсам проекта. Сборку образов, запуск стека, публичный HTTPS,
публикацию через реальный домен и восстановление для этого кандидата ещё нужно отрепетировать.

## 1. Что получить

- Полный чистый Git checkout на Linux с неизменёнными окончаниями строк. В Git есть 263 темы
  5–10 классов, формулы, медиа, маршруты, 50 навыков, 13 зависимостей и 111 связей с темами.
  Диагностика и адаптивные тренировки используют тот же банк. Состояние новых пользователей формируется при работе.
- От владельца по защищённому каналу получить MathStart-grades-5-10-v1.zip.
  SHA256 архива `c0e8d92865bea660598e61d0e23d52ace6a940dcfa352d3291c218916959a5b1`.
  Сверить через sha256sum. Внутри только var/private/practice-5-10/full-skills.json.
  Распаковать в закрытый каталог оператора вне web-root и контекста сборки. Не переносить локальную БД,
  var целиком, аккаунты, историю, отладочные ответы и ключи. Для host-dev порядок [отдельный](../docs/local-development-host.md).
- Доступы по ролям к Git, проекту Selectel и сети, SSH, DNS, выпуску сертификатов, хранилищам
  секретов и резервных копий. Отдельный проектный ключ Token Factory нужен только для ИИ.

## 2. Сервер и конфигурация

Начальная схема для стенда — Linux x86-64 с Docker Engine, Compose ≥2.24.4, Git,
SSD с запасом под БД, несколько выпусков и сборку. Для первой репетиции можно начать с 4 vCPU и 8 ГБ ОЗУ,
размер уточнить по пику сборки и нагрузке. GPU не требуется. Время синхронизировать.
Публичный TCP 443 → Nginx edge → FastAPI/Uvicorn → PostgreSQL 16. БД и API доступны только внутри сети.
Отдельный оператор публикации собирает React/SSG, пишет в том public, API читает его без права записи.
Не раздавать файлы напрямую в обход проверки активной публикации.

1. Из корня собрать api и edge по [командам сборки](README.md), заменить метки на SHA и зафиксировать
   digest образов. Для публикации подготовить отдельную защищённую среду с полным checkout, Python 3.12
   в venv, Node 24.21.0 и npm 11.19.0. В образе api нет полного дерева и Node.
2. Создать два **новых** внешних именованных тома Docker (database и public), выбрать свободную подсеть,
   зарезервировать IP edge. Создать приватный каталог планов с записью для UID 10001.
   Заполнить файл параметров Compose по [списку RELEASE](RELEASE.md), включая MATHSTART_HTTP_PORT
   для интерполяции базового файла, MATHSTART_HTTPS_PORT и MATHSTART_TLS_DIRECTORY.
   Указать абсолютные пути. Файлы секретов хранить вне Git с минимальными правами.
3. В MATHSTART_POSTGRES_ENV_FILE задать POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD только для
   инициализации PostgreSQL. После старта db создать роли владельца схемы, приложения и публикации.
   Владельцу дать права создания объектов в целевой схеме. Приложению не давать superuser и DDL.
4. В MATHSTART_RUNTIME_ENV_FILE задать MATHSTART_DATABASE_URL вида
   `postgresql+psycopg://USER:PASSWORD@db:5432/DB` (экранировать специальные символы),
   MATHSTART_HTTP_SIGNING_KEY (случайный стойкий секрет, например 48 случайных байт в base64url),
   MATHSTART_PUBLIC_ORIGIN (https://ваш-домен без конечного слеша), MATHSTART_PUBLIC_ARTIFACT_DIGESTS
   (сначала `{}`, затем JSON из шага 4), MATHSTART_TRUSTED_PROXIES (JSON-массив только с IP edge).
   Для ротации предусмотрен MATHSTART_HTTP_SIGNING_FALLBACK_KEYS (JSON-массив).
   Compose задаёт MATHSTART_RELEASE_ROOT=/runtime/releases и MATHSTART_PUBLIC_ARTIFACT_ROOT=/runtime/frontend.
   В MATHSTART_SCHEMA_ENV_FILE переопределить MATHSTART_DATABASE_URL для владельца и задать отдельный
   MATHSTART_SCHEMA_SIGNING_KEY (минимум 32 случайных символа). Не выводить итоговый config с секретами.
5. Настроить A и при наличии IPv6 AAAA, сертификат с цепочкой tls.crt и tls.key для UID 101,
   автоматическое продление и перезагрузку edge. TLS overlay слушает **только loopback**.
   Нужен входной TCP-прокси на хосте до этого порта либо проверенный override привязки 443 к нужному адресу.
   Сохранить Host и HTTPS, проверить реальный IP, ограничить тела запросов и частоту на входе,
   закрыть служебные порты, для 80 оставить только HTTPS redirect и при необходимости ACME.
   Не доверять клиентским forwarded-заголовкам. До приёмки разрешить только команду и проверку publisher.

## 3. Первая схема

Указать ENV_FILE с параметрами Compose. Использовать один набор файлов на всех шагах.
Выполнять этапы раздельно, при ошибке остановиться. После старта db дождаться healthy,
подготовить роли и отключить прочие сеансы до apply.

```bash
dc=(docker compose --env-file "${ENV_FILE:?}" -f deploy/compose.yaml -f deploy/compose.tls.yaml)
"${dc[@]}" config -q
"${dc[@]}" up -d db
# После подготовки ролей, только на пустой БД
"${dc[@]}" run --rm --no-deps release preview --profile FRESH --plan-file /plans/schema.json
# Сверить базу, роль, профиль и head v01_0013, задать REVIEWED_SHA из проверенного плана
"${dc[@]}" run --rm --no-deps release apply --plan-file /plans/schema.json --maintenance --reviewed-plan-sha256 "${REVIEWED_SHA:?}"
"${dc[@]}" run --rm --no-deps release check
```

План действует 30 минут. API миграции не запускает. DBA выдаёт права на таблицы и последовательности
после миграции. Сверить [матрицу локальных прав](../backend/migrations/runtime_privileges.py),
разделить операции публикации, импорта и сайта. Скрипт привязан к local_runtime.
Утвердить и проверить production GRANT отдельно, включая assessment_ai_run. Не использовать dev setup.

## 4. Публикация сайта

Оператору нужны закрытая сеть db, собственный DSN в MATHSTART_DATABASE_URL, тот же origin,
оба пути /runtime из шага 2, том public с записью и доступ к HTTPS сайта с доверенным сертификатом.
Передать переменные в окружение процесса. W — новый приватный рабочий каталог вне checkout,
RID — уникальный идентификатор выпуска, OWNER_UUID — стабильный UUID владельца операции.
Сохранить их вместе с планами. Запускать из корня одного checkout.

```bash
set -eu
: "${W:?}" "${RID:?}" "${OWNER_UUID:?}" "${MATHSTART_PUBLIC_ORIGIN:?}"
python -m pip install --no-deps -r backend/infrastructure/http/requirements.lock
python -m pip check
npm --prefix frontend ci --maxsockets=1 --no-audit --no-fund
SHA=$(git rev-parse HEAD)
python -m backend.content.publish prepare-bootstrap --source-root . --source-sha "$SHA" \
  --release-id "$RID" --input-root "$W/inputs" --changes "$W/edition.json"
# Взять MANIFEST и RECEIPT из manifest_digest и input_receipt_digest
python -m frontend.build_public --input-root "$W/inputs" --release-id "$RID" \
  --manifest-digest "${MANIFEST:?}" --receipt-digest "${RECEIPT:?}" --output "$W/output" --origin "$MATHSTART_PUBLIC_ORIGIN"
# OUT — output_manifest_digest из последней строки сборки
roots=(--input-root "$W/inputs" --output-root "$W/output" --release-root /runtime/releases --artifact-root /runtime/frontend)
python -m backend.content.publish plan --changes "$W/edition.json" --plan "$W/publication.json" \
  --origin "$MATHSTART_PUBLIC_ORIGIN" --output-digest "${OUT:?}" "${roots[@]}"
```

Проверить план, SHA, origin, previous=null при первой установке. Добавить в MATHSTART_PUBLIC_ARTIFACT_DIGESTS
API и оператора пару вида `{"идентификатор-выпуска":"output_manifest_digest"}` с реальными значениями.
Сохранить ранее доверенные выпуски. На хосте выполнить `"${dc[@]}" up -d api edge`.
До первой активации возможен 503. В среде оператора продолжить в той же сессии.

```bash
python -m backend.content.publish publish --plan "$W/publication.json" --key "$RID" --owner "$OWNER_UUID" "${roots[@]}"
python -m backend.content.publish status
```

Дождаться COMPLETE и сверить активный RID. При обрыве проверить status, owner, operation-id
и generation. Возобновлять только свою операцию через renew/resume по справке CLI.
Не запускать параллельную публикацию и не менять указатели вручную.

## 5. Навыки и банк

В среде оператора проверить целевую БД. BANK_ROOT — каталог распаковки архива.
Для **новой** установки после публикации выполнить по шагам.

```bash
BANK="${BANK_ROOT:?}/var/private/practice-5-10/full-skills.json"
HASH=fc03e8605c4bf36a58e4f58f848fd048be6b30b3c99dad793a7d236f821819d4
printf '%s  %s\n' "$HASH" "$BANK" | sha256sum -c -
python -m backend.content.import_pilot_knowledge --apply
python -m backend.assessment.cli preview --package "$BANK"
# Сверить хеш и 150 версий. В preview также указан архив 29 старых версий для обновления.
python -m backend.assessment.cli publish --fresh --package "$BANK" --reviewed-sha256 "$HASH"
```

Режим --fresh для grades-5-10-v1 исключает архивирование и сохраняет проверку конфликтов.
На чистом каталоге ожидается changed=150, при повторе той же редакции 0.
Сверить 66 тем практики, 84 задания с ответом и 66 с решением. Правила и эталоны остаются на сервере.

## 6. ИИ и открытие доступа

Без файла и ключа обычная практика работает. Для включения по отдельному согласованию взять
[образец](../docs/selectel.example.json), создать новый файл вне Git для чтения UID 10001,
указать его абсолютный путь в MATHSTART_SELECTEL_FILE постоянного stack.env.
[Оператор](OPERATOR.md#selectel) автоматически подключит compose.selectel.yaml
при switch и rollback, проверит файл и сохранит требование к режиму в каталоге планов.
Сначала выполнить config, затем switch с проверенным активным RID и --compatible.
При выполнении команд вручную набор файлов Compose по-прежнему должен включать этот overlay.
Overlay подключает только API к дополнительной сети с выходом. Ограничить исходящий трафик
сетевыми правилами до DNS и api.tf.selcloud.ru:443. Проверить доступность без генерации.
В файле нужны api_key, enabled=true и согласованный положительный budget_rub. Оставить
debug_llm=false, пустые списки и имя отладки, qwen4-35b-a3b, direct, 2560 токенов, 20 с в коде.
Учесть таймаут внешнего прокси с запасом. Один запрос без повтора. Бюджет общий за всё время БД.
Сверить тариф, резервы и фактические списания в кабинете, установить внешний лимит и оповещения.
[Подробности](../docs/practice-analyzer.md). Не передавать ключ в VITE или браузер.

Перед открытием исключить Vite/HMR, reload, debug, MATHSTART_DISPOSABLE, локальные инструменты
и тестовые аккаунты. На стенде проверить readiness, HTTPS, cookies/CSRF, вход и уведомление о недоступности восстановления по почте,
гостевой и авторизованный сценарии, формулы, медиа, прогресс, диагностику и тренировки без ИИ.
Назначить владельцев мониторинга ошибок, диска, сертификатов, расходов и инцидентов.
Согласовать обработку данных учеников и отправку решений стороннему провайдеру до включения ИИ.

Руслан согласовал первый запуск без почтового сервиса. Доставку писем подключат отдельно.
До открытия проверить [обязательную репетицию обновления с заполненным банком](OPERATOR.md#rehearsal).
Первичная публикация на пустой БД не подтверждает сохранность данных при обновлении.

## 7. Резервирование и обновления

Согласовать допустимую потерю данных и время простоя. Настроить регулярную физическую копию PostgreSQL
с архивированием WAL и проверкой восстановления. Под защитой от записи сохранить согласованный комплект
БД, media, тома public, планов, manifests, карты digest, SHA и образов. Ключи хранить отдельно.
Шифровать копии, хранить вне сервера, контролировать сроки и регулярно восстанавливать в изоляции.
[Регламент восстановления](RECOVERY.md) описывает репетицию. Для аварии остановить запись,
восстановить в новые тома, проверить схему, активную публикацию и пользовательские данные до переключения.

При обновлении сделать копию, остановить запись, сверить текущий head. Если требуется миграция,
выбрать поддерживаемый TARGET-профиль из release preview --help по исходной версии и новый план
по [RELEASE](RELEASE.md). FRESH на существующей БД запрещён. Пересобрать из нового SHA,
подготовить новый RID и проверить предыдущую активную версию. Не переимпортировать банк автоматически.
Сохранить старые тома и выпуски. Откат приложения допустим только при совместимой схеме и данных.
Не заменять БД старой копией поверх новых попыток. Полный цикл выпуска и восстановления на стенде,
права ролей, сетевые ограничения и приёмка владельцем остаются условиями публичного старта.
