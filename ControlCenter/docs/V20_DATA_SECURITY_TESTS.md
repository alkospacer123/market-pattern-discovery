# V20 · данные, безопасность и проверки

**14.12.2026 · [Текущий состав CC](../STATUS.md).** Панель и управление — CC-09. Два файла мониторинга и почты — CC-10. Даты и результаты проверок указаны в [журнале](../JOURNAL.md).

## Что проверять перед выпуском

| Сценарий | Критерий | Тест в tests/ |
| --- | --- | --- |
| Управление | Девять адресных кнопок, отмена подтверждения, отсутствие повтора при перерисовке, Ready при старом цикле | test_v20_control_center.py, test_cc07_command_channel.py |
| Отказ и потеря ответа | Код запроса связан с отказом, неполное чтение не считается успехом, старые записи доступны | test_cc07_admin_control.py, test_pg10_2_cc_recovery.py |
| СБРОС и СТАРТ | Нет ARM при сбросе, обе проверки FLAT при остановке зависшей задачи и отказ при противоречивых ответах, штатный start после HALTED | test_cc07_operator_stage.py |
| Монитор и почта | Плановая пауза, реальная ошибка, отсутствие запросов при старой настройке, SMTP и восстановление состояния | test_v20_monitor.py |
| CC-10 | Карточки сводки без QUEUED, хронология ALERT, повреждение архива, таймаут чтения, повторная загрузка состояния после отказа SMTP | test_v20_monitor.py, сценарии test_cc10_* |
| Старый вход Diagnostics | Не обрабатывает накопленные задания независимо от времени | test_v20_engineering_agent.py |

Для приёмки штатного опроса [сопоставить время](V20_AUTONOMOUS_MONITORING.md) запуска через COM, оценку монитора и наблюдения всех трёх роботов. Нулевой код задачи сам по себе недостаточен. Для проверки доставки ALERT использовать отдельно согласованный учебный пример вне рабочего состояния. Не останавливать роботов.

Для тестов использовать синтетические данные, временные каталоги и имитацию брокера, задач и почты. Контрольные циклы не требуют живых торговых операций. Реальные ACL, Trust и Streamlit проверяются отдельными тестами Windows. Проверять результат именно на итоговом SHA. Не переносить результаты CI с прежних PR.

Источники показаний доступны только для чтения. Административная команда проходит через закреплённый контроллер. Не выводить секреты, полные журналы или данные учётных записей в письмо. Проверить отдельно отсутствие вызовов модели и отсутствие новых файлов запросов. Старые тесты вспомогательных функций не служат инструкцией для запуска агента.

---

## Сведения прежних выпусков

> Исторический раздел. Прежние схемы управления, включение агента и инструкции по установке не применяются к CC-09. Даты и результаты относятся к указанным версиям.

## 10.12.2026 — #662/#664/#665: действующая безопасность и физическая готовность

Installed host_nonadmin mode: ordinary ccpanel process, no AppContainer or repeated ACL provisioning. Existing NTFS permissions apply; same-account access to publisher credentials, queue and runtime is not prevented by an OS sandbox. Owner accepts these residual risks; operational contract prohibits credential access, direct GitHub publication/merge, installation and trading control. Job Object/output/disk limits, host publisher, reparse checks, locks/cancel/retry and v3 readiness receipt remain. Old receipt rejected; no claim of runtime or credential denial in this mode. #664 adds night no-I/O, daytime launch cutoff, same-cycle three-robot context and cancellation exit 0; #665 adds D2 instruction routing. Owner terminal confirms #665 11/11 physical readiness checks including source and one Kimi smoke, then AGENT_ACTIVATION_PASS. File hashes and instruction routing confirmed, actual model compliance on a real incident not yet verified. See [current route](V20_AUTONOMOUS_MONITORING.md), [STATUS](../STATUS.md) and [JOURNAL](../JOURNAL.md). Earlier AppContainer evidence below is historical.

## 06.12.2026 — historical autonomous monitoring and engineering isolation

[Архитектура и rollout](V20_AUTONOMOUS_MONITORING.md). Новый monitor использует существующий pinned exporter/receiver без изменения TTL/history. Дополнительные обязательные классы: incident dedup/restart, expected/unexpected HALT, transient recovery без агента, persistent FAULT/PENDING/source/TASK, SMTP до/после `DATA`, daily catch-up, AppContainer dual-principal ACL, Job-tree timeout, worker phase recovery, host GitHub identity, PR base/head repository/incident identity и hash-checked install/rollback.

**CC-AM remediation:** PR verification использует только поддерживаемые `gh pr view` fields, REST base/head repository identity и последние check-runs на точном `headRefOid`; серверный `--required` при их отсутствии не считается доказательством. SMTP принимает SENT только после 2xx на DATA, различает 4xx/5xx/UNKNOWN и применяет проверенный TLS context в SSL/STARTTLS. Disabled email не создаёт outbox; при 256/256 запись получает durable `OUTBOX_FULL`, а state/history продолжаются без исключения и повторных ALERT/daily. Optional bounded `pending_history` и `pending_notifications` в state и dedup по `event_id` закрывают crash до/после JSONL и до/после outbox для ALERT, RECOVERY, SUPERSEDED и DAILY без нового incident или повторного SMTP. Ежедневный отчёт ограничен 100 событиями, содержит активные инциденты и suppressed count текущего цикла; полная JSONL-история сохраняется. CC-AM-04 не изменялось.

**07.12.2026 — FAULT/HALTED response policy:** FAULT без перехода в HALTED требует два последовательных одинаковых подтверждения для email и Kimi; recovery до второго создаёт только `RECOVERY_OBSERVED` в durable JSONL без outbox, daily email или agent. Подтверждённый нештатный HALTED вызывает ALERT+AGENT_REQUEST на первом наблюдении с сохранением dedup. `HALT_*` с FAULT-циклом принимается только при согласованных `kill_switch=HALTED`, RUNNING task, healthy heartbeat, current cycle и `last_error_code`; `FAULT_*`, stale/mismatch/contradictory evidence не подтверждают HALT. Operator `verified_pause` остаётся healthy, включая FAULT-coded protective cycle. Пороги alert/agent разделены, прежние PENDING/source/task и crash/outbox guards сохранены.

**07.12.2026 — существующий репозиторий вместо fork:** фактический GitHub Free Private branch-protection API возвращает HTTP 403; у существующей учётной записи `push/admin`, поэтому она недоступна внутри sandbox. Используется host-only `publisher.py`: fresh empty `GH_CONFIG_DIR`, host clone от MAIN, incident branch `agent/<id>-fix`, чистая реконструкция файлов без agent Git metadata и единственный явный refspec без force/mirror. `publisher-home` и `publisher-work` не получают package ACE. Draft PR создаётся в `alkospacer123/market-pattern-discovery`, с REST identity и exact-HEAD check-runs. `.git` исключается case-insensitively, а `core.hooksPath` закреплён на пустую host-only директорию для всех Git-операций. Cancellation перед clone/push/PR create проверяется под общим `cancel.lock`. Activation v2 дополнительно связывает `publisher_sha256`, host login и publisher guard.

**07.12.2026 — GitHub metadata и Actions MAIN boundary:** host-only `reconstruct_changes()` отклоняет любые add/change/delete под case-insensitive `.github`, включая workflows/local actions и case-only rename с неизменным содержимым, до изменения clean tree, `git add`, commit, push и PR create. Неизменённые `.github` не мешают обычному fix. На проверенном MAIN `85c0cd59310a8f6d34ec2c45beeb9731ba4942cc` восемь workflows используют `contents: read`, не используют `pull_request_target` и не передают `secrets.*`; repository Actions secrets пуст. Checkout не сохраняет credentials, локальных actions нет, внешние actions закреплены полными SHA. PR-код исполняется тестами, но не получает write-token для MAIN. Глобальный `sha_pinning_required=false` не выдаётся за дополнительный барьер.

Шесть новых регрессий проверяют изменение/удаление workflow, добавление local action, реальный NTFS case-only rename, обычный fix с неизменным `.github` и отказ `publish_incident()` до `git add`/commit/push/PR create с неизменной clean-копией.

**Выполнено локально после CC-AM remediation:** **152 targeted PASS**, monitor **117/117 без skip**. Шесть реальных AppContainer tests запрещают read/write к runtime-shaped ACL и доступ к чужому incident, разрешают engineering write, захватывают stdout/stderr, ограничивают вывод, завершают точный child PID по timeout и обнаруживают paced/fast переполнение incident и прямую запись в `agent_home`; отдельный test доказывает отсутствие synthetic GitHub tokens в child environment. Реальный Git-процесс подтверждает scrubbed URL-helper и пустой reset-helper; manager отклоняется. Общий `cancel.lock` проверен при отмене после candidate selection с нулевым Kimi call, перед terminal write, после completed request и при lock-free COMPLETED+marker после crash. Также проверены recovery-state crash/restart, daily catch-up и disposable rollback allowlist. Отказ записи Task receipt испытан настоящим PowerShell try/catch с synthetic cmdlets: оба новых Tasks откатываются, реальный Task Scheduler не вызывается.

Прежний нефильтрованный полный запуск дал **859 passed/15 existing POSIX skips/6 failed** до последующих regression tests. Отказы несвязанных monitor тестов локальной среды: два `test_intel_preflight_native`, два `test_manual_os_native`, один `test_manual_os` termination-gate и один `test_windows_reader` ACL. Они не скрываются и не исправлялись вне scope. На текущем diff доступный suite с этими шестью явными исключениями: **916 passed/15 skipped/6 deselected**. Это не полный hosted PASS; новый exact-head Windows CI и отдельный deterministic monitor artifact обязательны.

**NOT_RUN:** production install/Tasks, реальная SMTP доставка, отдельная Kimi auth, host GitHub provisioning, physical AppContainer activation и автоматический PR agent. Activation требует host identity с `pull/push`, credential-free sandbox, physical read/write denial включая publisher-home/work, engineering write, timeout, output cap, incident+home disk watchdog, publisher guard, host-pinned source checkout + sandbox Python read/write (`gh_smoke`) и один Kimi file-copy smoke, v2 receipt с `publisher_sha256`. Mocks и runtime-shaped native tests не доказывают физическую изоляцию Intel. `email_enabled=false`, `agent_enabled=false` по умолчанию.

## 27.11.2026 — C3.2: текущий CI и дополнительные диагностические регрессии

[#602](https://github.com/alkospacer123/market-pattern-discovery/pull/602) принят в MAIN, #603 разделил исторический frozen CC-03 и active V20 SOURCE CI, [#609](https://github.com/alkospacer123/market-pattern-discovery/pull/609) допускает точный C3 документационный scope. Старый отказ #592 ниже — исторический, не текущий CI. На исходном HEAD #608 `86a5731f64e039c52c8c296a9dffedab44e161d1` CC docs/Main Admission SUCCESS, Windows native на docs-only не выполнялся. Это не installed/FINAM/LIVE acceptance.

При целевой диагностике сохраняй symptom/robot/session/observed_at/attempt time и исходное evidence; трассируй конкретное поле UI → session/cache/render → receiver/validation → publisher/exporter → фактический source. Не повторяй refresh/rerun, пока не установлены side effects. Дополнительные синтетические regression classes из профильного Skill:

- failed publisher → acquire того же старого snapshot: не считать новой публикацией; отдельно проверить attempt time vs observed_at, TTL после acquire, отсутствие воскрешения прежних положительных полей.
- clock rollback / будущие и naive timestamps: STALE не возвращается в свежий PASS без нового валидного source; проверить отдельно heartbeat и ARMED-cycle в LOCAL_REPORT/UNKNOWN, не только общий health.
- Streamlit startup, navigation, dialog, rerun, session/robot isolation: отсутствие неразрешённых source I/O/dispatch, повторного submit, сохранения cached positives после UNKNOWN; для зависимостей различать DECLARED / RESOLVED / IMPORTED / RUNTIME_LOADED, lockfile не подтверждает installed env.

- Дополнительно по применимости: duplicate keys/oversize/wrong robot/account, независимость отказа одного робота, неподтверждённые policy/root/owner/ACL/reparse/pins, раздельные observed/publish/acquire/render timestamps, concurrent busy без retry; журнал worker attempts не broker fills. Digest не authentication.
- Для operator path: invalid confirmation/release/SID/pins и каждый preflight gate с нулём dispatch/writes; timeout/missing marker после dispatch → FAILED_UNKNOWN и ноль автоматических повторов. Ручной повтор с новым request ID — отдельный технический interlock, не считать доказанным только по запрету регламента. Проверять durable began/finished, duplicate ID, crash windows, full/untrusted journal, rollback без удаления истории; точные gates из COC/CC-07, не реальная команда ради теста.

Это требования к будущим целевым проверкам, **NOT_RUN**, не новые доказанные LIVE-инциденты. Для действий — COC, CC-07 и CC-08. Не повторять экзамен или запускать реальную команду ради regression.

**PG10.2 test scope, PR #618:** `test_pg10_2_cc_recovery.py` моделирует crash до/после dispatch, reboot/power loss, PAUSE без release, timeout и legacy unknown release; проверяет durable restart, ноль retry и архивирование без удаления. `test_pg10_2_jsonl_history.py` проверяет deterministic archive identity, полную историю/счётчики/порядок, crash после atomic rename, concurrent writer/read, empty/64-MiB boundary, corrupt/unknown archive и rotation-during-read. `test_cc07_operator_stage.py` native PowerShell покрывает HALTED+PASS/PENDING и неизвестные коды; `test_v20_control_center.py` — AppTest без физического Intel/browser claim. На кодовом HEAD `ef094d51b7bfc0e32b2916dda9971acd7ff61657` run 46133704873 SUCCESS: 789 passed/15 allowed historical skips/0 failed, V20 UI targeted 57/57 без skip. Это synthetic SOURCE evidence, не installed/LIVE acceptance; exact-final-head CI фиксируется в handoff отдельно.

## 01.12.2026 — PG10.3 incident export candidate

Последний успешный snapshot перед инцидентом имел `observed_at=2026-12-01T10:14:04.872262+00:00`; это не доказанное время первого отказа. Точный 49-символьный `HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR` отклонялся regex с пределом 48 как `CC02_CYCLE_CODE_INVALID`. Общий fail-closed collect прерывался до publish всех роботов, а wrapper скрывал причину за `READONLY_EXPORT_FAILED`.

Candidate согласует history и receiver до 100 символов, сохраняя отказ 101+ и malformed codes. Точный HALT публикуется как `FAULT` с полным `last_error_code`; Shallow/OBV/Inside остаются в одном свежем snapshot. Известный `CC02_*` передаётся как `cc02_error=...` и возвращается wrapper только по полному безопасному regex; произвольный stderr/secrets не выводятся. TTL/heartbeat тестируются отдельно от engine FAULT. Новый scheduler не добавляется, принцип fail-closed сохраняется. Это offline/mock evidence, не установка CC и не текущий LIVE Refresh PASS.

## 02.12.2026 — PG10.3.1 NTFS snapshot ownership regression

Фактический UI Refresh 01.12 выявил разрыв publication→receipt: корректный JSON создавался через `NamedTemporaryFile` с owner `alkos`, а существующий `read_windows(..., admin_policy=True)` отклонял его как `POLICY_OWNER_OR_DACL_INVALID`. `READONLY_EXPORT_PASS` проверяет markers/publish, но не secure receiver или render. Прежняя CC acceptance скорректирована как PARTIAL; V20 installation PASS не затронут.

[PR #629](https://github.com/alkospacer123/market-pattern-discovery/pull/629) назначает временному файлу owner `BUILTIN\Administrators` до `os.replace` тем же owner-only механизмом, что CC-07 release: DACL не передаётся на изменение, прежние token privileges восстанавливаются в `finally`. Ошибка преобразуется в `CC02_SNAPSHOT_OWNER_NOT_ASSIGNED`; temp удаляется, прежний destination и его file identity сохраняются. Receiver, ACL и policy не ослаблены.

Один native elevated Windows regression исполняет реальные `publish()` и `receiver.acquire()` на disposable admin-only NTFS root: первая и повторная публикации 3/3, owner `O:BA`, побайтовое совпадение DACL SDDL и token privileges до/после, `LOCAL_REPORT`/`HALTED`/heartbeat `HEALTHY` 3/3. Fault injection owner assignment подтверждает sanitized ValueError, отсутствие `.cc02-*.tmp` и неизменность bytes/file identity всех destinations. Локально regression и связанные tests **19 PASS**; полный exact-head hosted Windows CI — в описании #629. Это disposable SOURCE evidence, не install или фактический UI PASS.

**Фактическая установка/UI postflight 02.12:** после MERGED #629 владелец разрешил CC-only install/restart. Проверенный artifact установлен только в две CC target files из BackupRoot `C:\Control Center\cc-snapshot-owner-backup-20261202T051403Z`; NEW 2/2 и исходные security descriptors подтверждены. Два последовательных Refresh в одной browser session дали `observed_at=2026-12-02T05:18:22.249124+00:00` и `2026-12-02T05:19:25.653804+00:00`: UI и существующий receiver приняли Shallow/OBV/Inside как `HALTED`, heartbeat `HEALTHY`, Task `RUNNING`, kill switch `HALTED`, `NOT_CONNECTED=0`. После обоих publishes owner `BUILTIN\Administrators`, DACL неизменен. Скриншот `ui-acceptance-second-refresh.png` SHA256 `dd1d0d152bccd14b122737fca0a57b6d8b807b54d8c0543e57d73136af76c8b5`; `acceptance.json` SHA256 `c1b90ea6c8c1033f217321e2a91c28e46a2a5ade513f289f700bd9109852f541`. **CC INSTALLED/UI PASS**, rollback NOT_RUN. Это фактический publish→receiver→render PASS, не новая FINAM/broker-protection проверка; V20 runtime/Tasks, FINAM, SQLite, switches и durable HALT не изменялись, ARM не выполнялся.

**CURRENT CODE SOURCE, 22.11.2026:** `main=0e569be6cb3c7cce1f7224e7f1fef6be38f6ba52`. Это не доказательство физического Intel/LIVE. [START HERE](V20_START_HERE_SOURCE_MAP.md), [CC-07](V20_CC07_COMMAND_CONTRACT.md).

## Источник каждого наблюдения

| Поле UI/контракта | Provenance | Чего НЕ доказывает |
|---|---|---|
| «Последняя проверка» | `v20_app.py`: время явного refresh, включая ошибку | Свежесть источника / FINAM |
| Task, kill switch, cycle/code | Pinned V20 `-mode check`, экспорт в CC-owned JSON | Фактические позиции, заявки, SLTP |
| Heartbeat | Дата последнего завершённого локального события `live-m15.jsonl`, а не timestamp UI | Broker HEALTHY, real protective stop |
| События Журнала | До 10 локальных worker attempts, newest first | Полнота брокерских fills и executions |
| `positions_local`, `stops_local`, `unresolved_local` | В текущем `deployment/v20_live_export.py` все **None** | FLAT, нуль позиций/риска, действующий SL |
| FINAM | Только независимая утверждённая broker READONLY-проверка | Нельзя выводить из HTTP 200, Task Running или старых квитанций |

`cc.v20.readonly.v1` из `cc/v20_contract.py` содержит `schema_id,robot_id,account_alias,observed_at,heartbeat_at,engine_state,task_state,kill_switch,cycle,positions_local,stops_local,unresolved_local,last_error_code,events,payload_sha256`. Строго проверяются имена трёх роботов, account aliases, SHA-256 digest, typed values, max 32 KiB и до 10 событий. `cc/v20_receiver.py` требует утверждённую NTFS policy, root file-ID, проверку owner/ACL/identity; policy.example **не активирует** источник.

TTL наблюдения — **300 секунд**. Просроченный/будущий/невалидный source → `STALE` / `UNKNOWN` / `NOT_CONNECTED` и сокрытие недостоверных текущих метрик; clock rollback не оживляет старый PASS. `HEALTHY` локального контракта требует свежести, Running, ARMED, локальный `unresolved_local=0`, а также заполненные `positions_local` и `stops_local` без противоречия «FLAT при ненулевых стопах». Свежая комбинация `positions_local>0`, `stops_local=0` даёт `FAULT / LOCAL_POSITION_WITHOUT_STOPS` независимо от заявленного `engine_state`; неполные exposure-поля при претензии на HEALTHY дают `UNKNOWN / LOCAL_EXPOSURE_DATA_MISSING`. `status_reason` — производное поле результата `parse()`, оно **не добавляется** в подписанную wire-схему. Текущий exporter не имеет независимых данных о positions/stops/unresolved (None), поэтому успешная публикация сама по себе не гарантирует HEALTHY. Даже согласованные counts не доказывают полноту quantity coverage или брокерские SLTP. `HALTED`, `STALE`, `FAULT` и отсутствие данных — разные состояния. Подробности: [инцидент HEALTHY/exposure](V20_HEALTH_EXPOSURE_FIX_20261126.md).

## Security и доверие
- STREAMLIT: исторический локальный адрес `127.0.0.1:8502`, реальный listener/bind/venv/ACL требуется проверить на Intel. Localhost сам по себе не авторизует управление.
- READONLY refresh и CC-07 execute — разные capabilities. Установленный админ-адаптер проверяет host, admin, pinned PS и отключённость альтернативного gateway; PS защищён точным blob, SID, ACL, release, stock check и broker-flat gate. Никаких обходов HALTED или изменения V20 ради панели.
- Не читать FINAM token/DPAPI, приватные SQLite/WAL, реальные account IDs; не публиковать сырые broker logs в GitHub/архив/Kimi. SHA доказывает байтовое совпадение SOURCE, а не результат торговли.
- Непрошедшая policy/ACL/PIN/schema/timeout → отказ/UNKNOWN, не запрашивать дополнительные привилегии автоматически. Физическое исправление/установка панели — только отдельный допуск с backup, hash parity, rollback и READONLY acceptance.
- `docs/SECURITY_BOUNDARY.md` описывает **исторический CC-03/H1 8501**, а не действующий CC-07/8502. Старые операторские панели и тесты сохранять как source evidence.

## Тестовый контракт и точная CI provenance

Изолированные synthetic tests: `tests/test_cc07_admin_control.py`, `test_cc07_command_channel.py`, `test_cc07_operator_stage.py`, `test_v20_controller.py`, `test_v20_live_export.py`, `test_v20_control_center.py`. Тесты запускать **только** в disposable environment с fixture/mock, без живых Windows Tasks, FINAM и Intel 8502. При отсутствии среды: `NOT RUN`.

- [PR #568](https://github.com/alkospacer123/market-pattern-discovery/pull/568) **MERGED** 20.11, merge commit `66093575312010ea2ecd92b5cddef063f1340488`. Финальный PR head `0fa36b4529efeaaf5526dd8521d54159cbbcaf6a`, его [Windows CI run #44716628573](https://github.com/alkospacer123/market-pattern-discovery/actions/runs/44716628573) `completed/success`. Ранний run [#44711373064](https://github.com/alkospacer123/market-pattern-discovery/actions/runs/44711373064) — `757 PASS / 15 SKIP` для **другого** exact head `b9da21b3b5e530460ed54100add999fa5afcf131`. Не переносить число тестов на другой SHA.
- `.github/workflows/controlcenter-cc03-windows-native.yml` — замороженная CC-03 Windows suite. Исходный `ci/scope_audit.py` выдаёт исторически ожидаемый **exit 1** для изменившегося общего корня. Workflow проверяет frozen source и явно распознаёт это исключение, **не исправляет его**; остальные native/JUnit gates отдельно. «Зелёный CI» здесь не `CC03_FULL_SCOPE_PASS` и не Intel/LIVE acceptance.
- По MAIN `0e569be…` GitHub Main Admission SUCCESS, специализированные проверки CC-03 были SKIPPED. Это не новый результат pytest CC07.
- В документационной ревизии 22.11 физические pytest/Windows PowerShell/real Streamlit click были **NOT RUN**; это историческая запись, не результат текущей ветки.
- 26.11.2026 для исправления HEALTHY/exposure в изолированном Linux disposable environment выполнен полный `pytest -q -p no:cacheprovider tests`: **729 passed, 57 skipped, 0 failed**. Целевые BASE-проверки до исправления: **14 failed**; после исправления: **14 passed**. Streamlit-проверки используют `AppTest`, а не физический браузер/Intel. Все 57 пропусков — Windows PowerShell/native/NTFS/transport; они остаются **NOT_VERIFIED**, а не PASS. Exact head SHA и provenance фиксируются в Draft PR; см. [отчёт исправления](V20_HEALTH_EXPOSURE_FIX_20261126.md).

## Known issues / UNKNOWN / NOT_VERIFIED

| Вопрос | Статус на 22.11 | Следующая безопасная проверка |
|---|---|---|
| Побайтовый installed UI/adapter/operator на Intel сейчас | **NOT_VERIFIED**; есть датированное свидетельство 20.11 | Отдельная READONLY SHA-сверка с разрешением доступа |
| Текущие ARMED/FLAT, реальные заявки/SLTP FINAM | **UNKNOWN** | Независимые свежие Task/switch/FINAM READONLY, не UI heartbeat |
| STOP/RESTART на каждом из трёх роботов | **NOT_VERIFIED** полностью | Только естественный разрешённый операторский сценарий; не останавливать ради теста |
| Успешный RECOVER при реальном HALT | **NOT_VERIFIED**; защитный отказ проверялся | Не инициировать искусственный HALT; ждать отдельного безопасного события и допуска |
| Полная установка/активность альтернативного gateway | **NOT_VERIFIED** | Сверить installed channel-policy и imports READONLY, не запускать второй канал |
| Новый docs-only PR и frozen CC-03 CI | **BLOCKED:** workflow `controlcenter-cc03-windows-native.yml` требует неизменный `HEAD:ControlCenter`. PR #592 исходный head `bd0817b19f2837e48b8c33bc298f4d2a92a06691` → run [45002006316](https://github.com/alkospacer123/market-pattern-discovery/actions/runs/45002006316) **FAIL** в identity guard: `CC_FROZEN_ORIGIN_CHANGED:HEAD:ControlCenter`; Windows tests **NOT RUN** | Нужен отдельный утверждённый review CI owner/общего проекта: безопасно разделить immutable CC03 baseline и docs-only проверки. Нельзя обходить gate или менять `.github/workflows` в этом ТЗ |
| Полная Windows pytest и физическая приёмка этого docs PR | **NOT RUN** | CI по точному PR HEAD; физические действия отдельным решением |
| Независимый полный Recovery/cold restore | **NOT_TESTED** | Общий финальный этап после Kimi |

**Операторская процедура при инциденте:** сохранить время, робот/действие/request_id, локальный результат и audit; при неизвестном исходе не повторять POST/команду и не менять switch; провести независимую READONLY сверку. Для отказа панели — отдельно разрешённый rollback **только Control Center** из точного backup после SHA/ACL review, без пересоздания Task или token.

## Ограничения физической приёмки и восстановление
Операторский `cc07_install=pass` и `already_current` на 20.11, некоторые START/PAUSE/STOP/RESTART — датированное INSTALLED свидетельство. Не проверены **сейчас** ARMED, FINAM positions/orders/SLTP, все STOP/RESTART и успешный RECOVER на естественном аварийном HALT. R5 final backup/R6 cold restore — в конце общего проекта, изолированно. При `FAILED_UNKNOWN` никакого автоматического повтора, только независимая проверка.

[Реестр документов](V20_DOCUMENT_REGISTER_20261122.md) · [Экзамен Kimi](V20_KIMI_EXAM.md).
