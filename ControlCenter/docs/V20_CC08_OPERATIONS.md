# CC-08 — действующий V20 Control Center: операторская приёмка и обслуживание

**SOURCE update 22.11.2026:** MAIN `0e569be6cb3c7cce1f7224e7f1fef6be38f6ba52`; [START HERE](V20_START_HERE_SOURCE_MAP.md), [контракт CC-07](V20_CC07_COMMAND_CONTRACT.md), [телеметрия/security/CI](V20_DATA_SECURITY_TESTS.md), [реестр](V20_DOCUMENT_REGISTER_20261122.md). Физическая приёмка в этом документе датирована 20.11; текущее состояние роботов и FINAM **UNKNOWN** без новой независимой проверки.

**Срез доказательств: 20.11.2026, источник — сообщения оператора Intel и GitHub PR #568.** Эта запись не заменяет текущие проверки Windows Task, kill switch, FINAM или брокерских защит.

## Рабочий интерфейс и безопасность

- `C:\Control Center\v20-preview-d80f2446\v20_app.py`, `http://127.0.0.1:8502`. Три робота: **v20-shallow, v20-obv, v20-inside**; вкладки **Главная / Журнал / Управление**. READONLY refresh не инициирует управление. Состояние Task/kill switch и свежесть относятся только к моменту конкретного наблюдения.
- Действующий набор кнопок: **START, PAUSE, STOP, RESTART, ВОССТАНОВИТЬ** для каждого робота. Команды отдельно подтверждаются, кроме PAUSE (одно нажатие); защищённый CC-07 проверяет SID/Task, SHA скриптов, ограничения исходного V20, approval, журнал и FINAM FLAT там, где требуется. Кнопки **не являются отключённым макетом**, как в архивной приёмке 24.10.
- **Никогда не повторять** START/STOP/RESTART/RECOVER при сообщении «Результат не подтверждён»: сначала независимый Task/kill switch check, FINAM position/order evidence и CC-07 `v20-control.jsonl`. Внутреннюю аварийную блокировку V20 не обходить. Не выключать работающего робота ради искусственного теста.
- Поле `HEALTHY` в локальном статусе не является доказательством FINAM FLAT, действующего стопа или безопасной брокерской позиции. Исторический FINAM READONLY-снимок не выдавать за текущую сверку.

## Подтверждённые события и ограничения приёмки

| Дата / источник | Подтверждено | Не доказано |
|---|---|---|
| 28.10, физическое наблюдение владельца (история ниже в Roadmap) | Shallow STOP→START; отдельный RESTART Shallow; START/PAUSE наблюдались на трёх роботах | Универсальная успешность RESTART/STOP каждого робота и все брокерские аварийные сценарии |
| 09–10.11, Intel установка и READONLY | CC-07 с RECOVER: 12/12 PREVIEW, 3/3 защитных отказа RECOVER при ARMED; Inside `Running/ARMED/PASS/healthy=True` после инцидента | Успешное восстановление при подтверждённом реальном HALT |
| 20.11, PowerShell Intel `cc07_safe_install_20261120_v3.ps1` | `cc07_install=pass`; после установки `cc07_install_status=already_current`; оператор: «кнопки работают» | Не подтверждено, какие именно кнопки дополнительно были нажаты 20.11 |
| 20.11, GitHub CI [#44711373064](https://github.com/alkospacer123/market-pattern-discovery/actions/runs/44711373064) | `completed/success` для PR #568 `b9da21b3b5e530460ed54100add999fa5afcf131`; 757 PASS, 15 SKIPPED | CI не означает физическую LIVE-проверку FINAM или сделок |

Точные Git blob установленных файлов: `controller/cc07-v20-operator.ps1=10de325be0335733a248c412943f39d45bd93c62`; `v20_admin_control.py=ef2fa2cd6b0ddfefc920548995274f123c5884bf`. Launcher V20 на Intel: `e1de4aad7a98cdc84768c1811131c3ad079d7d90`, проверены оба закреплённых SHA модулей. Установщик изменил **только** Control Center (`cc07_only_controlcenter_files_changed=yes`, `cc07_no_v20_task_no_finam_no_arm=yes`). Backup: `C:\Users\alkos\downloads\cc07-verified-install-20261120-125138\backup`.

## Обслуживание после обновления V20

1. Проверить установленный launcher/operator **только чтением** и сверить точные Git blob с разрешёнными CC-07 pins. **Не ослаблять проверку SHA.** Любая неизвестная версия — блокировка до независимого сравнения исходников и тестов.
2. Изменять только `ControlCenter/` в отдельном Draft PR, хранить резервную копию, требовать Windows CI SUCCESS **для точного head**; проверка установленной версии не запускает роботов. После разрешённой установки проверить `-mode check` (`already_current`) и штатный UI.
3. PREVIEW изолирован от исполнения. Реальные START/STOP/RESTART/RECOVER выполнять только по отдельному операторскому решению и после необходимых актуальных broker/Task/kill-switch доказательств. Не применять единый сценарий к каждому роботу ради формальной приёмки.
4. Если UI отказал по `cc07_script_hash_mismatch`, не подменять неизвестный код или SHA. Если `FAILED_UNKNOWN`, выполнять ручную сверку; автоматического retry нет.
5. Для передачи Kimi: этот PR содержит Control Center, **не** установленный V20 код. GitHub пока не выдаёт точные blob `e1de4aad…`, `0fc4c454…` и `5d30270d…`; полноценный recovery/restore-test и включение этих версий — задачи отдельных ответственных проектов. PR #568 **MERGED 20.11.2026** (merge `66093575312010ea2ecd92b5cddef063f1340488`); этот GitHub Merge не доказывает новую физическую установку или LIVE. Требуется отдельная проверка Intel для любой будущей версии.

## Открытая приёмка

- Подтвердить STOP/RESTART и успешный RECOVER на естественных, безопасных сценариях, если они возникнут; не создавать аварии и сделки искусственно.
- Независимо удостоверять FINAM состояния только утверждённой READONLY-процедурой. Не обещать, что local heartbeat подтверждает брокерские стопы.
- После документационного коммита проверить manifest, CI и отсутствие изменений вне `ControlCenter/`; затем отдельное решение о Merge, **без автоматического ARM**.

## PG10.2 — подготовленный coordinated package, recovery и rotation (SOURCE candidate)

PR #618 содержит единый offline package для трёх V20 и CC; физическая установка в рамках подготовки НЕ выполнялась. [Manifest](../../V20_TradingSystem_M15/V20-08/pg10-2-release-manifest.json) различает raw SHA256, raw Git blob и Git-filtered blob; canonical package profile — `core.autocrlf=false;LF`. Installer не скачивает файлы и не меняет Python/dependencies.

1. До отдельно разрешённой установки проверить exact PR HEAD/CI, распаковать package в admin-owned disposable staging и выполнить только чтение: `pg10-2-all3-cc-install.ps1 -mode check -PackageRoot <package>`. `check` сверяет bytes и installed identities, но не доказывает FINAM/LIVE.
2. Установка требует отдельного разрешения, все три HALTED и свежий FINAM FLAT 3/3, новый пустой backup path. `-mode install` проверяет SQLite backup и весь backup до target writes, создаёт durable `transaction.json` с release/backup identities, `coherent_before` и исходным CC running state, блокирует CC command mutex и прекращает новые операторские действия. V20 workers и CC останавливаются; каждый target заменяется через temp+fsync+atomic replace/move. CC запускается только если он работал до установки. PASS требует нового Python process с точным runtime/args, нового PID listener `127.0.0.1:8502`, HTTP health и new source pins — запись файлов сама по себе не `CC_RUNNING_PASS`. Автоматического ARM нет.
3. Парный `-mode rollback -PackageRoot <package> -BackupRoot <backup>` допускается только для `COMPLETED` transaction и при отсутствии новых recovery journals/release history и rotated live/audit archives. Иначе rollback технически запрещён; forward recovery — `-mode install` с той же проверенной transaction/BackupRoot и стабильным transaction ID, чтобы завершить новый release без перезаписи backup. Новый backup создаётся только для независимой установки без существующей transaction. Журналы/counters/request IDs/SQLite/unknown intents не удаляются и не объединяются.
4. Прерванная установка использует `-mode recover -PackageRoot <package> -BackupRoot <backup>` для восстановления прежней версии либо `-mode install` с тем же BackupRoot для forward recovery. Повторный install не создаёт новый GUID и не повторяет SQLite/file backup: transaction ID и исходное `cc_was_running` сохраняются. Перед восстановлением заново проверяются transaction, весь backup, release binding, admin, HALTED, quiescence и каждый target: только точные backup-old либо package-new raw bytes. Неизвестные/disappeared bytes не перезаписываются; restore тоже атомарен. После получения согласованной NEW пары до запуска workers повторно выполняется штатный FINAM FLAT gate. Для восстановления прежней версии получаются backup identities, V20 Running+HALTED и CC process/listener/health с backup source IDs. Смешанная launcher/runtime пара не используется для FINAM proof. При `MIXED` сначала выполняется отдельно разрешённая внешняя FINAM READONLY-сверка, затем передаётся `-RecoveryPhrase 'PG10_2_EXTERNAL_FINAM_READONLY_FLAT_CONFIRMED <transaction-id>'`; без неё записей нет. Это явная аттестация внешней проверки, не внутренний FINAM PASS и не обход gate. Некогерентная recovery point не восстанавливается: требуется forward install.
5. После crash/reboot/power loss/timeout не повторять последнюю команду. Сопоставить request ID, `cc07-requests`, control audit, active release, Task/switch и FINAM positions/orders/SLTP. Только после независимой сверки применяется typed `resolve_recovery` из CC-07; он архивирует release и не выполняет исходную операцию. Startup Task/Ready/Running сам по себе не разрешает ARM и не доказывает защиту.
6. JSONL rotation — отдельная явная maintenance-операция, не side effect `check`, UI, installer или Task. `deployment/v20_jsonl_history.py <active.jsonl> [--robot <id>]` атомарно переименовывает active segment в `archive/` с count/first/last/SHA256 в имени и создаёт новый active. `--verify-archives` проверяет bytes. Неизвестный/повреждённый archive, overlap или rotation во время snapshot дают fail-closed отказ; архивы не удалять. Реальную rotation производственных журналов выполнять только по отдельной операторской процедуре.

Оставшиеся запреты: никаких искусственных LIVE аварий, FINAM writes, автоматического ARM, очистки durable HALT или повторения unknown command. Результаты exact-head CI и остаточные UNKNOWN — профильные STATUS/JOURNAL.

### Последующая проверка после перезагрузки Intel — NOT_RUN

Физическая перезагрузка в PG10.2 не выполняется. После отдельно разрешённой будущей перезагрузки оператор выполняет только наблюдение до любых команд:

1. Сверить startup Tasks всех трёх: точные launcher/robot/working-directory/SID, фактический Running/Ready/Unknown и отсутствие незапланированных mutations. Task startup не является ARM или broker-health proof.
2. Проверить сохранность kill switches и durable state/identity без очистки `execution_halt`, intents или unknown writes; восстановление выполняется только существующим GET-only recognition. Не повторять заявки и команды.
3. Проверить CC runtime/process args, source pins и loopback listener 8502. Если CC не восстановился, использовать согласованный stop/start path, не подменять HEALTHY записью файлов. Не отправлять операторские команды для проверки.
4. Сверить active+archive JSONL, request IDs, release/audit evidence и монотонные счётчики; не удалять, не объединять и не ротировать журналы ради проверки.
5. Убедиться, что ни один робот не был самовольно ARM. Только затем отдельно разрешённая FINAM READONLY-сверка positions/orders/fills/SLTP; несогласованные/unknown данные остаются UNKNOWN и эскалируются без повторных writes.

## PG10.3.1 — CC-only snapshot ownership: подготовленный install/rollback (не выполняется)

Этот маршрут относится только к [PR #629](https://github.com/alkospacer123/market-pattern-discovery/pull/629). До отдельных разрешений владельца на merge/install/restart он **NOT_RUN**. CC acceptance остаётся PARTIAL; фактический V20 install PASS не меняется. All-three installer не использовать: для CC-only обновления не требуются и не разрешаются V20/FINAM/SQLite/Task operations.

Изменяемая пара под `C:\Control Center\v20-preview-d80f2446`:

| Target | OLD installed Git blob / raw SHA256 | NEW candidate Git blob / raw SHA256 |
|---|---|---|
| `deployment/v20_live_export.py` | `cb2fabea9f2e90d3198e9c306268db0df7d8251e` / `84f4b037a2eac79be85e40d5cf12af39a735d455c6e51833f534151fa3d0ad97` | `acdd3749848decf1abc9f1dd6690f05b8d69cfa8` / `def541fbee6387c20b210f555b29d3ed1131371483e6edc04e6fce2e935cdd08` |
| `cc/v20_manual_export.py` | `9aeb2238191c07ede2790cf43d5dc4bc6ec38c1b` / `695f356c21a8ceda5a0881bd473cc05071184be6eb650ebd7ff4cbc170033a54` | `0a19b6ea840edeb2664ff3e67011d0ea3e1a3f07` / `1d71c3899f64b27adcd5646e89f6571d7b3b5367d03f163e00da6383daa15073` |

Release manifest candidate SHA256: `2f6ee5009b41348bf73fc551ae1e3a2fae43fc41b89694a02eb2615f12dc5bb0`. Baseline, ordered patches и installer identity не изменены.

1. До любых записей получить отдельные merge/install/restart разрешения. Использовать только exact-head CI artifact, чьи run ID и SHA256 фактически записаны в описании #629; при их отсутствии/несовпадении — STOP. Проверить обе NEW source identities и обе фактические OLD installed identities по raw bytes, admin, отсутствие reparse и сохранность ACL. UNKNOWN/mismatch не исправлять догадкой.
2. Создать новый admin-owned, ранее не существовавший `C:\Control Center\cc-snapshot-owner-backup-<UTC>`; не перезаписывать прежние backups. Сохранить точную OLD-пару, OLD/NEW identities, manifest/package SHA256, точный PR HEAD и исходное CC process state. Проверить backup побайтово до target writes. Snapshots, `data/`, CC-07 requests/releases/audits и V20 журналы в backup/restore не включать.
3. Остановить только identity-verified CC parent/child по существующему process contract; не останавливать и не запускать robot Tasks. Установить ровно две NEW files через temp+fsync+atomic replace с сохранением trusted target DACL/owner. После записи проверить обе NEW raw identities до запуска. Не менять launcher, venv/dependencies, policy/receiver/ACL и другие CC files.
4. При ошибке, неизвестном результате или mixed OLD/NEW паре панель не запускать и запись не повторять вслепую. Проверить backup, атомарно восстановить обе OLD files, повторно проверить OLD raw identities и только затем использовать разрешённый CC start. Любая неизвестная целевая версия — STOP для независимого сравнения, а не повторная установка.
5. Если панель исходно работала, запустить только её существующим `C:\Control Center\cc-panel-launch.ps1`. Проверить venv parent→runtime child, новый PID loopback listener 8502, HTTP health и NEW source pins. HTTP 200 сам по себе не является acceptance.
6. Нажать «Обновить данные» один раз: Shallow/OBV/Inside должны быть приняты существующим receiver и корректно отображены со свежими heartbeat; snapshots должны иметь owner `BUILTIN\Administrators` при неизменном DACL. Выполнить второй Refresh для repeat-publication и повторного receiver acceptance 3/3. Только после этого CC PARTIAL можно закрыть фактическим PASS. Не выполнять START/STOP/RESTART/RECOVER, ARM или durable-HALT-clear для приёмки.
7. Откат разрешён только отдельно: остановить только CC, проверить точный backup и текущие NEW bytes, атомарно восстановить обе OLD files, проверить OLD identities и запустить CC только если она исходно работала. Проверить process/health/OLD pins; snapshots и журналы не откатывать. Rollback восстанавливает прежний код **вместе с известным ownership defect** и не является CC acceptance PASS; устранение требует forward install исправленной пары.
8. Если после установки возникли новые неизвестные CC recovery journals/release history или смешанное состояние, не удалять их и не откатывать автоматически. Сначала независимая READONLY-сверка; V20 durable state/SQLite/intents не входят в CC-only rollback никогда.

## PG10.3 — будущий LIVE reconcile Inside после инцидента 01.12.2026 (не выполнять без отдельного разрешения)

Этот раздел — процедура для отдельно разрешённого будущего запуска обновлённого worker. Подготовка PR, merge, установка и наличие ручной защиты не разрешают боевой reconcile. Нельзя редактировать SQLite или удалять durable keys вручную.

1. Получить свежий FINAM GET-only срез позиций и всех относящихся заявок. Inside должен оставаться HALTED; ARM запрещён. Исторический срез 19:11 МСК не используется как текущий preflight.
2. Для открытой позиции подтвердить symbol/side/quantity, единственную активную SLTP, её ID/`WATCHING`/SIDE_BUY, SL/TP и полное SL+TP coverage, отсутствие других активных заявок и неактивность старого `28071058`. Ожидаемые уровни инцидента: SL `2322.0`, TP6 `2264.5`; при другом фактическом состоянии применять модель к новым данным, не копировать числа вслепую.
3. Отдельно подтвердить по FINAM GLDRUBF FLAT и сохранить обезличенные ссылки на исходный exit order `2030875036809756270` и trade `2030875036805520764` как incident evidence; для будущего запуска проверить актуальный набор trades, а не считать эти IDs новыми.
4. При расхождении, отсутствии старого/нового order evidence или UNKNOWN остановиться до любой reconcile-записи. Не повторять cancel/POST и не подменять read-back догадкой.
5. Обновлённый существующий worker сначала делает durable-only `flat_cleanup` только доказанно закрытого GLDRUBF. Для открытого IMOEXF допускается только adopt точно проверенной ручной защиты в существующий R070 transition record. Если IMOEXF уже закрыт брокером и активных заявок инструмента нет, существующий `cancel_stop_after_flat_once()` выполняет только `BROKER_FLAT_NO_ACTIVE_STOP` cleanup и `_close_flat()`; повторный adopt и переписывание истории не требуются. Старый `CANCEL_ACK_UNVERIFIED` не вызывает новый cancel/POST; брокерские writes запрещены при настоящем аварийном `execution_halt`. Активная SLTP либо активная REGULAR/non-SLTP в повторном snapshot дают WAIT без marker/резерва; ошибка GET или новая позиция запрещают cleanup. Узкое штатное завершение initial SLTP уже начатого ENTRY при его собственном pre-POST checkpoint не является reconcile/adopt и не разрешает другие торговые действия.
6. Выполнить независимый GET-only read-back: локальное состояние соответствует FINAM, GLDRUBF закрыт, у ещё открытого IMOEXF нет `flat_cleanup`, а у закрытого он записан один раз и резерв освобождён. Для открытой позиции единственная защита сохраняет ID/уровни/полное покрытие; дублей и новых входов нет в обоих случаях.
7. `execution_halt` снимается только существующей явной operator-approved процедурой после успешного reconcile. Restart и ARM — отдельные разрешения владельца; adopt не снимает HALT автоматически.
8. При сбое сохранить HALT и существующую брокерскую защиту, прекратить продвижение и вернуться к READONLY-диагностике. Не отменять и не пересоздавать SLTP ради восстановления учёта.

## PG10.3 — выбранное будущее внедрение: CC-first, естественное закрытие, затем FLAT-only

**Заключение инженерной проверки: FLAT-only POSSIBLE при выполнении всех условий ниже. Установка V20 с открытыми Inside/Shallow — NOT POSSIBLE с текущим installer.** Это не текущий FINAM PASS и не разрешение на операции. Protected-position installer в данном PR не разрабатывается.

1. Сначала требуется отдельное разрешение владельца на merge/install. Зафиксировать exact code/state baseline, backup/compatible rollback и свежую FINAM защиту всех роботов. Старый PASS не заменяет preflight.
2. Отдельно разрешённый CC-first этап использует существующую CC-only процедуру точных backup/SHA/ACL/process checks только для CC entries manifest, не all-three installer и не V20 targets. Новый controller сохраняет pins прежнего launcher, поэтому CC candidate совместим со старым V20. Торговые workers не останавливаются. Подтвердить ручной Refresh: критический Inside FAULT с полным `last_error_code`, новый `observed_at` у всех трёх и пересчёт STALE/UNHEALTHY по heartbeat. Это не broker-health proof.
3. Не закрывать позиции и не пересоздавать SLTP ради установки. Дождаться естественного исполнения существующих брокерских SLTP Inside и Shallow и их неактивности. Пока есть позиция или активная заявка, V20 install не начинать. Если необходимо запретить новые входы до ожидания, требуется отдельная owner-approved HALT-операция; она не выполняется автоматически.
4. Получить новый FINAM preflight: Shallow/OBV/Inside имеют ноль позиций и ноль активных заявок, результат всех закрытий известен, сохранены ссылки на exit orders/trades. Проверить kill switches HALTED 3/3. Durable `execution_halt` Inside сохраняется; его очистка не требуется и запрещена как precondition workaround.
5. После естественного FLAT у Inside штатно могут остаться две RECONCILED entry без `flat_cleanup`: GLDRUBF с исходным protected-fill/stop proof и IMOEXF с исходным proof, записью `r070_protect3=CANCEL_ACK_UNVERIFIED`, неосвобождёнными резервами и неизменной entry/fill/TP6 историей. Ручной SLTP не был принят старым worker. Такой durable mismatch **допускается** существующим installer: `broker-flat` вызывает отдельный `--readonly`, который читает только FINAM positions/orders и не открывает SQLite; installer не требует `execution_halt=NONE` или заранее чистые ledger markers. Это не ослабление и не обход gate.
6. Выполнить существующий `-mode check`, затем отдельно разрешённый `-mode install` без изменения gates. Installer сам создаёт штатный SQLite backup, повторяет FLAT checks, останавливает workers/CC, атомарно устанавливает package, проверяет NEW identities и запускает все три только HALTED. Никакого дополнительного ручного restart, правки SQLite, удаления durable keys, cancel/POST или ARM не требуется; контролируемые stop/start внутри installer остаются частью отдельного install-разрешения.
7. В первых свежих циклах установленного BASE+12 `_close_executed_flat_entries()` закрывает GLDRUBF по exact terminal stop и FLAT; если terminal order уже omitted, обычный no-active путь использует тот же существующий transport. Для не-adopted IMOEXF pre-reconcile вызывает `cancel_stop_after_flat_once()` только при FLAT и отсутствии активных заявок инструмента: создаётся `flat_cleanup=BROKER_FLAT_NO_ACTIVE_STOP`, затем `_close_flat()` один раз освобождает резерв. При уже существующем marker после crash `_close_flat()` идемпотентно завершает только незавершённое освобождение; открытая позиция cleanup не получает.
8. Ретроактивный adopt уже закрытого IMOEXF не выполняется и не нужен. Фактическая ручная защита учитывается по FINAM terminal order/trade evidence; исходный `:stop`, fills, entry time, model-derived `new_wire` и incident transition record не переписываются. Если отдельный reconcile был разрешён до закрытия, применяется предыдущий раздел open-position adopt, но это не часть FLAT-only installer.
9. Выполнить независимый read-back: оба Inside entry имеют ровно один неизменный cleanup marker, резервы только закрытых позиций освобождены, повторные циклы не добавляют записи, FINAM остаётся FLAT/0 active, durable HALT сохранён, новых cancel/POST/входов нет. У всех роботов сверить NEW runtime/launcher/controller pins и свежие HALTED cycles.
10. ARM и снятие durable `execution_halt` — только отдельные существующие owner-approved процедуры после успешного LIVE-контроля. При ошибке или UNKNOWN остановить последовательность, не трогать брокерские заявки и не повторять unknown command. Recovery/rollback — только по существующему runbook с отдельным разрешением и совместимым backup; durable state и журналы сохраняются.

Offline DERIVED regressions воспроизводят естественный FLAT обеих Inside entry, crash после marker, повторные циклы и смену snapshot с появившейся активной защитой: broker cancel/POST отсутствуют, резервы закрытых позиций освобождаются один раз, открытая позиция не становится FLAT. Фактическое будущее исполнение этой процедуры остаётся NOT_RUN.

### Установка при открытых защищённых позициях — отдельный STOP

- Текущий `pg10-2-all3-cc-install.ps1` требует HALTED+FINAM FLAT 3/3, и этот PR не ослабляет gate. Нельзя применять его к открытым Inside/Shallow, закрывать позиции ради установки или выдавать protected-position процедуру за существующую возможность.
- Если владелец отдельно запросит установку до естественного FLAT, потребуется новый независимо согласованный пакет и review. В этом PR такой режим не проектируется и не реализуется; до него применим только CC-first, затем STOP для V20.
- До и после любого отдельно разрешённого будущего restart сверять позицию, SLTP ID/status/side/SL/TP/quantity coverage и отсутствие дублей. Во время настоящего аварийного durable HALT worker может делать только GET-only наблюдение и разрешённые durable-only cleanup/adopt; торговые writes запрещены. Отдельный существующий ENTRY checkpoint допускает лишь строго проверенное завершение его первоначальной полной защиты, но не новый/повторный ENTRY, exit, cancel, Protect3 или автоматическое снятие HALT.

## Архив: исходная OFFLINE-приёмка 24–25 октября 2026

Нижеследующие записи оставлены без удаления для воспроизводимости истории. Они описывают **тогдашний** STAGING, не работу текущей панели.

---

# CC-08 — V20 Control Center: журнал приёмки и обслуживание (OFFLINE)

Состояние на 24.10.2026. Только проект `ControlCenter/`, панель `127.0.0.1:8502`; старый H1 Streamlit 8501, торговые проекты и роботы не затронуты. Это не LIVE-пуск, не проверка ордеров/позиций FINAM и не право управлять Windows Tasks.

## Реестр доказательств

| Часть | Источник доказательства | Фактически принято | Не доказано |
|---|---|---|---|
| CC-03 | Intel preview `8502` (24.10) | Отдельный экран, старый 8501 сохранён | Боевой runtime V20 |
| CC-04 | Intel ручной READONLY-check (24.10 15:14 МСК) | 3/3 STAGING, LIVE OFF, Windows Tasks DISABLED, workers=0 по доступным процессам | Heartbeat, kill switch, reconciliation |
| CC-05 | Intel `cc05_install=pass`, FINAM historical (24.10 15:49 МСК) | 3/3 обезличенных исторических READONLY PASS от 24.10 09:07:32 МСК | Финансы/позиции/заявки *сейчас* |
| Компактный UI / Журнал | Intel `cc_compact_install=pass`, снимки (24.10 16:20 и 21:57 МСК) | Главная компактная, три раскрытых блока Журнала и историческая FINAM-маркировка физически проверены | Актуальные LIVE-события / брокерские остатки не подтверждены |
| CC-06 | CI #40115884660 SUCCESS, Intel offline-команда (24.10) | 12/12 отказов, Windows Tasks `unchanged_disabled_3_of_3`, FINAM не вызывался | Исполнение команд |
| CC-07 OFFLINE UI | CI #40117395472 SUCCESS, Intel `cc07_disabled_ui_install=pass`, снимок (24.10 21:51 МСК) | 3 × 4 *отключённые* кнопки на вкладке «Управление» | Управление задачами, разрешение LIVE |

Исходник рабочей панели CC-07: `9bb7e2ba5bc1f9fe2a423700ee1af829c558ee2e`; этот SHA применён только к `v20_app.py` на Intel preview 8502. GitHub PR #568 Draft, не merged. Отчёты и даты — **точечные наблюдения**, не непрерывный мониторинг.

## Что оператор должен видеть

- Главная: отдельно Shallow / OBV / Inside; статус + Heartbeat + Windows Task + Kill switch, последняя ошибка только при наличии. STAGING · LIVE OFF **не HEALTHY**.
- Журнал: отдельные раскрывающиеся блоки; **до десяти последних завершённых циклов** каждого робота (новые сверху), причина и результат, а также диагностика. Исторический FINAM READONLY **с рабочего экрана удалён**; справка хранится в этом offline-документе. Отсутствие событий не равняется нулю реальных торгов.
- Управление: 12 отключённых кнопок START / PAUSE / STOP / RESTART, без обработчиков. Пока нет отдельного разрешения, это **макет интерфейса**, не контроллер реальных роботов.
- Единственный действующий элемент — ручная кнопка «Обновить данные». Навигация вкладок, повторный rerun Streamlit и открытие экрана сами не должны опрашивать торговые источники.

## Свежесть данных

- Метка «Последняя проверка» — момент **попытки ручного обновления панели**. `—` до первого клика новой сессии — ожидаемо. Эта метка не означает успешное чтение.
- Heartbeat принимает `HEALTHY` только при подтверждённой свежести; просроченный свыше 300 секунд подтверждённый heartbeat — `UNHEALTHY`; при отсутствии проверенного источника — **НЕТ ДАННЫХ**, не `UNHEALTHY` и не `HEALTHY`.
- Историческая FINAM-квитанция наблюдалась **24.10.2026 09:07:32 МСК**. Она оставлена как архивное доказательство CC-05 и больше **не читается и не выводится из Streamlit** при ручном refresh. Старый PASS не подтверждает деньги, позиции или стопы сейчас.
- Windows Task `DISABLED` и workers `0` подтверждались для конкретных выполненных операторских проверок, не выдавать их за постоянную телеметрию.

## Минимальная реакция на инциденты

| Симптом | Реакция без торговых действий |
|---|---|
| STAGING · LIVE OFF / DISABLED | Нормальное состояние до запуска V20. Не включать Task из панели |
| НЕТ ДАННЫХ по Heartbeat или Kill switch | Не трактовать как HEALTHY или FAIL; нажать ручное «Обновить данные» и проверить отметку источника |
| STALE/UNHEALTHY при известном источнике | Оставить статус «не подтверждено», изучить Журнал и провести штатный отдельный readonly `check`; **не** перезапускать Task автоматически |
| Финансовая квитанция только историческая или источник недоступен | Не показывать текущие деньги/позиции; для актуальных брокерских данных нужна отдельная авторизованная READONLY-проверка, не Streamlit |
| Отсутствие доступа, SID mismatch, ACL/manifest mismatch | Остановить внедрение и диагностировать идентичность и источник; не повышать права панели для обхода |
| UI 8502 не открывается/искажён | Сохранить логи и установленную резервную копию; не изменять 8501 и торговые проекты; восстановление UI только отдельной операторской процедурой |
| Кнопки управления внезапно активны | Остановить приёмку новой сборки; такой UI не является CC-07 OFFLINE-approved; не нажимать команды |

## Поддержка без изменения торговых задач

1. При каждом обновлении кода проверять фактический `main`, точный SHA Draft PR и SUCCESS Windows CI **именно этого SHA**; сверять хеш каждого устанавливаемого файла с манифестом.
2. Менять только файл/настройки новой preview-панели 8502 после резервного копирования. Не затрагивать `TradingSystemLab`, `IntradayLab`, `V20_TradingSystem_M15`, FINAM, Windows Tasks, панель 8501.
3. Физическая приёмка: убедиться в трёх независимых карточках, режиме ручного refresh, раскрывающемся Журнале и 12 **отключённых** кнопках. Фиксировать дату наблюдения и SHA установленного UI; не утверждать о LIVE без реальных доказательств.
4. Исторические резервные копии UI: `C:\Control Center\cc05-install-1ac589d2\backup`, `C:\Control Center\cc05-compact-ef66aa99\backup`, `C:\Control Center\cc07-disabled-ui-9bb7e2ba\backup` (точные пути подтверждены выводами установщиков).

## Открытые условия до финального CC-08 и реального CC-07

- **PASS: содержимое раскрытых секций Журнала на Intel** подтверждено двумя скриншотами 24.10.2026 21:57 МСК, включая время ручного обновления 21:57:30 МСК. Проверка не подтверждает текущий broker state или торговые события.
- Повторная физическая инспекция разделов после любого будущего изменения UI, сохранение локальных операторских журналов и актуальная проверка свежести источников.
- Реальный контроллер задач / права / audit trail / семантика PAUSE не созданы и не приняты. Существующий V20-07 `start/restart` отказывает при LIVE OFF; команда `pause` не поддерживается. Дальнейшая торговая авторизация вне текущей OFFLINE-приёмки.

**CC-08 статус: Draft offline-документация.** Не маркировать как финальный PASS до отдельной проверки актуальности и пользовательской приёмки.

## CC-08: отдельная физическая приёмка раскрытого Журнала (24.10.2026, 21:57 МСК)

- Оператор передал **два скриншота** реальной панели `127.0.0.1:8502`: вкладка «Журнал», все три раскрытых секции Shallow, OBV, Inside. На втором изображении подтверждена отметка `Последняя проверка: 24.10.2026 21:57:30 МСК` — это лишь время *ручного запроса панели*, а не обновления FINAM.
- В каждой секции: `STAGING · LIVE OFF`; «Подтверждённых событий пока нет»; `Worker: 0`; «Исполнение заблокировано»; `Reconciliation: НЕТ ДАННЫХ`; «Последняя ошибка: НЕТ ДАННЫХ».
- Во всех трёх секциях корректно сохранено время исходного FINAM READONLY-наблюдения **24.10.2026 09:07:32 МСК** и текст: «Деньги PASS на момент проверки; текущий статус брокера неизвестен». Исторический PASS не выдаётся за обновлённое состояние брокера.
- **CC-08 JOURNAL DISPLAY PHYSICAL PASS**: перенос деталей из компактной Главной, раскрытие трёх независимых секций и историческая маркировка проверены. **Не проверены** полнота будущих LIVE-циклов, реальные инциденты, состояния исполнения и автоматический журнал торгов: источники находятся в STAGING.
- Внешний CC-08 offline operational playbook и CI документирования остаются отдельными критериями. **Полный CC-08 / LIVE-operations PASS не объявлять** по этим двум скриншотам.

## CC-08: согласованное упрощение рабочего Журнала (24.10.2026; Draft до CI и Intel)

- По решению владельца исторический `FINAM READONLY` и строка `Деньги PASS` исключены из рабочего Журнала. Панель `v20_app.py` больше **не импортирует и не вызывает `cc.v20_finam.acquire`** даже при ручном обновлении. Сам CC-05 модуль проверки и обезличенный архив остаются в `ControlCenter` для доказательств и могут проверяться отдельно от интерфейса, не потребляя торговых токенов.
- Журнал остаётся по трём независимым роботам и отображает только полученные подтверждённые события. Контракт `cc.v20.readonly.v1` строго принимает не более десяти отсортированных по времени `events` с полями `at,cycle,result,code`; UI показывает их **новейшими сверху**. Это не подтверждает, что V20 уже публикует полную ленту последних десяти циклов: V20 пока STAGING, действующий источник событий отсутствует. Дополнить источник **только отдельной авторизованной будущей разработкой V20**; менять frozen V20 сейчас запрещено.
- Исходная физическая приёмка Журнала от 24.10.2026 21:57 МСК относится к **предыдущему** UI. Повторная физическая приёмка FINAM-free интерфейса **PASS** (24.10.2026 22:22 МСК); сохранены оба этапа исторического доказательства, но отчёт FINAM не используется в текущем рабочем Журнале.
- Содержимое баланса и денежные суммы наблюдаются в FINAM-терминале, а не в Control Center. Остаются технические статусы Windows Task, heartbeat, отсутствие событий и причины ошибок.

## CC-08: результат обновлённого Журнала без FINAM (24.10.2026, 22:22 МСК)

- Установленный на Intel `v20_app.py` соответствует `0d180922c12deb2612b99bab4b23ef9f99dbba53`; native Windows CI #40124087130 **SUCCESS**. Операторский вывод `cc08_journal_install=pass`, `cc08_finam_ui=removed_no_read`, `cc08_controls=12_disabled`, backup `C:\control center\cc08-journal-0d180922\backup`.
- Скриншот пользователя, адрес `127.0.0.1:8502`, 24.10.2026 22:22 МСК: Shallow, OBV, Inside — три раскрытые секции, все `STAGING · LIVE OFF`, `Worker: 0`, исполнение заблокировано; нет подтверждённых событий, Reconciliation и последняя ошибка `НЕТ ДАННЫХ`; строк `FINAM READONLY` и `Деньги PASS` нет. Метка попытки ручного обновления **22:22:22 МСК** не подтверждает новые циклы.
- **FINAM-FREE JOURNAL OFFLINE UI PHYSICAL PASS**. Модуль проверки исторического отчёта CC-05 и документация архива не удалены, UI его не читает. Контракт до 10 событий на робота проверен тестами, но отсутствие runtime publisher V20 означает, что реальные последние 10 циклов ещё не подтверждены. Полный CC-08 LIVE/incident-operations acceptance остаётся открытым.

## Итоговая проверка OFFLINE-обслуживания (25.10.2026)

Аудит Draft PR #568 по исходному exact head `6573f0a0484ac6a67a6549bcd947e37d497b6413`: GitHub `main` оставался `6f352acfac7ebdfabba73e143c4dfea3a6e48507`, Windows CI #40125233302 **SUCCESS**, весь diff (19 файлов) внутри `ControlCenter/`. Защищённые TradingSystemLab, IntradayLab, V20_TradingSystem_M15, стратегии, конфигурации, роботы, результаты и Windows Tasks не менялись. Физические доказательства CC-03–CC-08 приведены выше, включая три раскрытых FINAM-free журнала и 12 отключённых кнопок.

**Итог CC-08 OFFLINE: PLAYBOOK/ЖУРНАЛ ПРИНЯТЫ.** Правила отклонения неизвестного источника, TTL=300 секунд, неизменяемой исторической FINAM-квитанции, ручного refresh, процедур восстановления UI и отрицательных тестов определены. Это документирование существующих проверок, **не тест реальных LIVE-инцидентов**. Ни один текст ниже не является разрешением включать робот или Tasks.

Перед будущей LIVE-приёмкой отдельно требуется подтвердить: (1) approved CC-02 policy и отдельно принятый CC-owned read-only publisher V20, экспортирующий именно последние 10 завершённых циклов; (2) свежесть heartbeat и независимую диагностику kill switch / ошибки / инцидента; (3) явно авторизованный контроллер управления с журналом действий, разделением прав, согласованным PAUSE; (4) восстановление после отказа на реальном runtime. До этого `CC-02/06/07/08 LIVE` остаются **не приняты**, UI строго STAGING; GitHub PR #568 Draft и не объединён.
