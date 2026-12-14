# V20 · карта источников Control Center

**14.12.2026 · [Текущий состав CC](../STATUS.md).** Панель и управление — CC-09. Два файла мониторинга и почты — CC-10. Даты и результаты проверок указаны в [журнале](../JOURNAL.md).

## С чего начать

Прочитать [общие инструкции](../../AGENTS.md), [STATUS](../STATUS.md), последнюю запись [JOURNAL](../JOURNAL.md) и [план](V20_CONTROL_CENTER_ROADMAP.md). Для эксплуатации использовать [команды](V20_CC07_COMMAND_CONTRACT.md) и [порядок приёмки](V20_CC08_OPERATIONS.md). Для разбора писем и времени опроса открыть [мониторинг](V20_AUTONOMOUS_MONITORING.md). Для передачи между исполнителями см. [профиль CC](../../recovery/kimi/CONTROL_CENTER.md).

| Вопрос | Источник в ControlCenter |
| --- | --- |
| Кнопки, подтверждение и сообщение о результате | `v20_app.py`, функции controls и send_control |
| Разделение по роботам, допуск и архив | `v20_admin_control.py`, функции _pending, submit и _dispatch |
| Действия и контрольное чтение | `controller/cc07-v20-operator.ps1`, функции proof, reset-preflight, reset-robot, settle |
| Задача, цикл, пауза, письмо | `cc/v20_monitor.py`, функции assess_report, process_assessment, process_cycle, incident_mail, daily_event |
| Сбор хронологии ALERT и обозначение пропусков | `v20_monitor.py`, функции _enrich_alerts и _diagnosis |
| Опрос, почтовая очередь и обслуживание | `v20_monitor.py`, функции run_once и confirm_planned_stop |
| Завершение прежнего Diagnostics без работы | `autonomous/engineering_agent.py`, функция main |

Установленное состояние сверяется с Intel отдельно. Идентификаторы прежних версий относятся к своим датам. Для любого изменения V20 передавать факты в профильный проект.

---

## Сведения прежних выпусков

> Исторический раздел. Прежние схемы управления, включение агента и инструкции по установке не применяются к CC-09. Даты и результаты относятся к указанным версиям.

**10.12.2026 — #662/#664/#665 MERGED / INSTALLED / PHYSICAL 11/11 PASS / AGENT_ACTIVATION_PASS.** Действующая архитектура — обычный non-admin `ccpanel`, без AppContainer; существующие Job Object, publisher, Tasks и NTFS-права сохранены, OS-изоляция не заявляется. #664: общая для трёх роботов дневная схема (07:00–00:00 МСК, новые Diagnostics до 22:00), комплексный фикс общей причины. #665: установлены worker, runbook и autonomous global AGENTS, физическая приёмка 11/11 и активация подтверждены владельцем; email=true, agent=true. #661 закрыт без Merge. [STATUS](../STATUS.md) и [штатный маршрут](V20_AUTONOMOUS_MONITORING.md). Следующая естественная проверка и реальная отработка инцидента с новыми инструкциями ещё не подтверждены; не повторять установку или smoke ради отчёта. Merge/install/activate — только по отдельному разрешению.

**CURRENT SOURCE/INSTALLED pointer, BASE+16 09.12.2026 (#659).** MAIN `e548dacaee7fe3f5d23e87af373607d49cc4add5`; transaction `c9f9820f64fe455ab0066a2564ab462b=COMPLETED`, installed identities 12/12. V20 launcher Git blob `39ce25658c39eb017a4ffdca1fcd304f3609a592`, CC controller `90a3fa9a1fc305859ba42bcc72bc5f9dfa4295ee`, admin `780523dcfa1fdfad509653088863f5a118e888f1`; controller/admin blobs совпадают с проверенным MAIN 11.12. CC-02 exporter/manual приняты #657 и сохранены. ARM/LIVE 3/3 — датированное подтверждение 09.12, не свежий брокерский срез. Новая точка PG10.7 — 09.12.2026 10:30:07.6329175 МСК (`2026-12-09T07:30:07.6329175Z`). Точные identities, backups и актуальные evidence — [CC STATUS](../STATUS.md) и [V20 STATUS](../../V20_TradingSystem_M15/STATUS.md).

**27.11.2026: FULL_PARITY_OWNER_ADMITTED.** Допуск и границы — Roadmap/Recovery STATUS. Общие COC и разрешения на операции неизменны.

**Действующий маршрут 27.11.2026:** начни с [STATUS](../STATUS.md) и релевантного [JOURNAL](../JOURNAL.md), общего AGENTS/COC; ниже dated SOURCE map, проверяй актуальный ref/blob и #602 SOURCE fix отдельно от INSTALLED. Для задачи открывай только необходимые CC-07/CC-08/data-security документы. Kimi exam — историческое evidence, не повторять.
**HISTORICAL SOURCE audit: 22.11.2026.** Baseline MAIN `0e569be6cb3c7cce1f7224e7f1fef6be38f6ba52`. Это точка проверки GitHub, НЕ доказательство состояния Intel/FINAM. Сначала прочесть [AGENTS](../../AGENTS.md), [паспорт Control Center](../../recovery/PROJECT_PASSPORT_CONTROL_CENTER.md), [правила источников](../../recovery/DOCUMENTATION_AUTHORITY_2026-11-22.md), затем этот документ.

**HISTORICAL MAIN+INSTALLED, CC-02 restored and autonomous agent enabled, PR #657, 08.12.2026:** MAIN `98722e11448febf76655e49f9702f6534d704d4c`, post-merge CI `48106101333` SUCCESS. Artifact `16187685354`, ZIP SHA256 `dcd0b36352c10544a66ca56e299838b9614549efabddc13eb68affa516ed0697`; под monitor.lock обновлены только CC-02 exporter `0eef070e…` и manual adapter `8f6e78a3…`, ACL сохранены. BackupRoot `C:\Control Center\cc02-pin-fix-backup-20261208T164005Z`, парный rollback готов, не выполнялся. Панель перезапущена существующим launcher, PID `13452`, health 200; UI READONLY PASS 3/3 ARMED/PASS/HEALTHY. Natural cycle 20:07 МСК закрыл `045ab3884a1f008e41578a2a` RECOVERED и отменил request CANCELLED_BY_RECOVERY без ручных изменений. Затем `agent_enabled=true` с сохранением SMTP/ACL/activation и policy SHA256 `3d995244…`. Natural post-enable cycle 20:37:37 МСК LastTaskResult=0, 3/3 PASS, active incidents/requests=0, Kimi/Diagnostics не запускались. Task XML 4/4 и definitions 2/2 сохранены, V20/FINAM/роботы/Tasks/PG10.7 не изменялись. Полные evidence — [STATUS](../STATUS.md), [JOURNAL](../JOURNAL.md), [architecture](V20_AUTONOMOUS_MONITORING.md). Documentation PR без Merge.

**HISTORICAL MAIN+INSTALLED, incident launch reliability and FINAM maintenance, PR #653, 08.12.2026:** исходная база MAIN `b36b67cb0a8c9c629393e2f0cb59e19f92663188`; текущий MAIN после Merge #653 `e8f0b6581ac34fe9c71661019693c76d01f79fc3`. Для incident `d98ea174e31852882a0c5671` первичная причина отсутствия Diagnostics остаётся **UNKNOWN**, потому что agent_start/stderr/Scheduler history не сохранились. Реализованы bounded durable launch attempts и read-back фактического Task LastRunTime плюс нового worker started_at/phase; STARTED без этих доказательств запрещён. Cancellation/cancel-pending, dedup, restart и late unknown Kimi state сохраняют fail-closed поведение. Для нового Shallow `FAULT_FINAM_HTTP_503` внутри 05:00–06:15 МСК добавлена отложенная эскалация с MAINTENANCE_OBSERVED вместо ALERT/agent; при первой проверке после 06:15 сохраняющийся FAULT немедленно даёт ALERT+AGENT_REQUEST. Журнал, counters, recovery/daily, остальные ошибки и нештатный HALTED не изменены; владелец принял узкий остаточный риск. Проверки: исходный полный offline-suite **953 PASS**, monitor-related **154/154 без skip**; после физически выявленных Scheduler clock-order fixes monitor **97/97 PASS**, package/boundary **39/39 PASS**, focused reviews **CLOSED**. Владелец разрешил точечный `SeBatchLogonRight` для ccpanel и временный `agent_enabled=false`; email, production request и activation сохранены. Финальный r5 подтвердил durable STARTED, genuine worker acceptance, четыре test-only ACL code 0 и **COMPLETED / NO_FIX_REQUIRED**, без model/GitHub/production queue; disposable Task удалён. **PHYSICAL LAUNCH ACCEPTANCE PASS**. PR #653 MERGED `e8f0b6581ac34fe9c71661019693c76d01f79fc3`, post-merge CI `48050922433` SUCCESS. Два monitor-файла **INSTALLED** из artifact `16160968050` под monitor.lock с сохранением ACL и парным backup `C:\Control Center\cc-monitor-incident-reliability-backup-20261208T114545Z`; rollback подготовлен, не выполнялся. `MONITOR_CONFIG_PASS`; естественный цикл **15:07:07 МСК** LastTaskResult=0, свежие assessments, source incidents=0, **NATURAL_MONITOR_CYCLE PASS**. Email=true, agent остаётся disabled, production request/activation/Tasks/history сохранены. V20/FINAM/Tasks/runtime/PG10.7 и activation-critical autonomous files не затрагиваются. Подробности — [архитектура](V20_AUTONOMOUS_MONITORING.md), [STATUS](../STATUS.md), [JOURNAL](../JOURNAL.md).

**HISTORICAL MAIN/INSTALLED pointer, HTML email accepted, 07.12.2026:** PR #651 MERGED `6516049f39418a7808c44475bcec6e93696b1ac9`, post-merge CI `47909660144` SUCCESS. Установлена согласованная пара monitor files из artifact `16097763755` под `monitor.lock`: entrypoint SHA256 `1927675cc30c3495ae2c211e98a273969515816c6707043c3c9b2f1053159a1e`, module SHA256 `a50eb9603836315782138e09ad40d8fda4bf3c1cfedb3c2d4e68048f5284a3af`; ACL и originals сохранены. BackupRoot `C:\Control Center\cc-monitor-email-backup-20261207T202937Z`, backup SHA256 `c74665c71a529b35508857a329e40e7d85b4018f601a39a283338e0ca43168b3`; парный rollback подготовлен, не выполнялся. `MONITOR_CONFIG_PASS`, естественный cycle `MONITOR_OK / READONLY_EXPORT_PASS` с LastTaskResult=0, activation receipt валиден, agent enabled. Original payload **16/16**, publisher/probe **2/2**, CC/V20 **13/13**, Tasks **4/4**, definitions **2/2**, панель PID `12924`, state/history под lock сохранены. Одно `TEST CC Daily 2026-12-07` в `multipart/alternative` (`text/plain` + `text/html`) отправлено один раз: SMTP **SENT**. Владелец подтвердил фактическое получение и корректное отображение в мобильной Яндекс Почте: **SMTP DELIVERY PASS / HTML VISUAL ACCEPTANCE PASS**; plain part подтверждён MIME-структурой. Owner acceptance evidence SHA256 `a7e2304cf9482fba842155c10192cbe28915bcc3c378c8a61a7ca2a2a160262d`. Production state/history/outbox не изменялись, искусственных incidents и дополнительных отправок не было. V20/FINAM/Tasks/PG10.7 не затрагивались. Подробности — [архитектура](V20_AUTONOMOUS_MONITORING.md), [STATUS](../STATUS.md), [JOURNAL](../JOURNAL.md); финальный documentation PR **NOT MERGED**.

**HISTORICAL SOURCE CANDIDATE, email presentation, 07.12.2026:** на MAIN `7e428ee80c5a97e695fb16d356e274c686ea0f42` подготовлены compact mobile light/dark HTML и сохранён plain text через `multipart/alternative` для daily/ALERT/RECOVERY/SUPERSEDED. Новые outbox records получают optional `body_html`, старые остаются `text/plain`; history/final state HTML не содержат, crash-before-outbox replay сохраняет временный pending HTML и прежний event ID. Daily включает summary, Shallow/OBV/Inside, actual states/heartbeat/Task/switch, active incidents, events 24h, monitor и agent status; аварийные — robot, incident ID, точный код и diagnostics. MSK без микросекунд, все dynamic HTML escaped, stdlib only. Проверки **74/74 monitor+package PASS** и полный offline-suite **926 PASS**, monitor-related **127/127 без skip**, 8 новых regressions включая crash replay и serialized size; stdlib-only boundary **32/32 PASS**, fresh-context review **CLOSED**, synthetic browser light/dark checks выполнены. Candidate **NOT INSTALLED / NOT MERGED / REAL SEND NOT RUN**; действующая activation и runtime не менялись. Предлагаемый update только двух code files под `monitor.lock` с BackupRoot и pair rollback. Подробности — [архитектура](V20_AUTONOMOUS_MONITORING.md), [STATUS](../STATUS.md) и [JOURNAL](../JOURNAL.md).

**HISTORICAL MAIN/INSTALLED pointer, autonomous agent activated, 07.12.2026:** PR #649 MERGED `df7f7fcb051bcbe3c196f468642b0976ec2d43cb`; merge tree совпал с финальным PR tree, post-merge Main Admission `47891561163` SUCCESS. Installed autonomous identities **11/11 MAIN MATCH**. Штатный `verify_isolation.py --approve` вернул exit `0`, `approved=true`, **11/11 PASS**; activation receipt валиден, SHA256 `0f50f53e3183a50f2a91aaa2cfcf565bde011b388ee68e565e89c042cb4a7072`. При active incidents/requests `0` и diagnostics `Ready` атомарно включён `agent_enabled=true` с сохранением SMTP-полей и ACL; приватный backup `C:\Control Center\data\private\v20-monitor-policy.before-agent-enable-20261207T183620Z.json`. `MONITOR_CONFIG_PASS`: email/agent enabled, activation valid. Исходные payload **18/18**, patched publisher+probe **2/2**, CC/V20 **13/13**, Task XML/states **4/4**, registered definitions **2/2**, панель PID `12924` сохранены. Принудительная диагностика/искусственные faults/тестовые PR не выполнялись; первая разработка только при естественном подтверждённом incident. V20/FINAM/runtime и PG10.7 не затрагивались. Activation documentation подготовлена отдельным PR, **NOT MERGED**. Полные evidence — [CC STATUS](../STATUS.md) и [JOURNAL](../JOURNAL.md).

**HISTORICAL MAIN/INSTALLED pointer, autonomous monitoring + agent preparation before activation, 07.12.2026:** PR #648 MERGED на MAIN `5f0bde6d6896095fc60ede374dd38be3d9703f19`; accepted source `0bb2ff19cb24e44c183324d597742886dcfd2350`. Штатный install подтвердил 20/20 NEW payload, исходные CC/V20 13/13 и Task XML 4/4; BackupRoot `C:\Control Center\cc-monitor-backup-20261207T093109Z`. Два новых Tasks работают по принятому расписанию :07/:37 и daily 18:00 МСК; четыре естественных цикла и фактические SMTP/daily delivery подтверждены владельцем: **SMTP DELIVERY PASS / DAILY DELIVERY PASS**. Разрешённый `-ProvisionAgent` и отдельные host-only GitHub/AppContainer Kimi authentication завершены; BackupRoot `C:\Control Center\cc-monitor-agent-backup-20261207T160215Z`. По отдельному разрешению установлен только исправленный `publisher.py` из CI artifact `cc-autonomous-monitor-47873953405-1` / ID `16082748644` (source `4b8381bd6bc2c5d87705846e7ce7445e36ee7c87`, ZIP SHA256 `da3e2b531102806b5ff491b69d883e057d1043f9fa17d36368f6d060f3034a5a`); BackupRoot `C:\Control Center\cc-monitor-publisher-fix-backup-20261207T171732Z`, installed publisher SHA256 `1b5c1f64fd387e496ef6e042501ef5caf4112568885bf84273b18dc6ef2fcbe7`, HTTPS MAIN read PASS. До последующего probe patch остальные payload 19/19, исходные CC/V20 13/13, Task XML/definitions и панель PID `12924` были сохранены. После source fix, regression **51/51 PASS**, полного offline-suite **918 PASS** и fresh-context review **CLOSED** владелец отдельно разрешил installed probe patch из exact-head CI artifact `cc-autonomous-monitor-47882962601-1` / ID `16089470503`. BackupRoot `C:\Control Center\cc-monitor-probe-fix-backup-20261207T181351Z`, backup SHA256 `8a42ada6333bc4ced4a784ff06c40769b7d21d546517126c07e9cb0d31e2ecd7`; original SHA256 `ad1f5bb61b1153c42611f5df1981ee7d256d6d54d263ee138ce24e41f8085d5d`, installed SHA256 `a9f54dfcc79ef4f1bef63daccac183d4838a1ed87258028a13a891e98818511f`, security descriptor сохранён. Повторный physical `verify_isolation.py` без `--approve` завершился exit `0`, `approved=true`, **PHYSICAL ISOLATION PASS 11/11**; evidence SHA256 `c6d30c1554fd97f6be51f4a4dbc4c1341f416c09e6aae295c8c95b79464d5291`. Исходные payload **18/18** и patched publisher+probe **2/2** подтверждены, installed guide остаётся accepted original. `agent_enabled=false`, activation отсутствует; agent enable, тестовые PR и Merge не выполнялись. TTL 300, history, V20/FINAM/runtime и действующие Tasks не изменялись, PG10.7 не прерывался. [Архитектура и gates](V20_AUTONOMOUS_MONITORING.md); полные evidence — [CC STATUS](../STATUS.md) и [JOURNAL](../JOURNAL.md).

**HISTORICAL SOURCE/INSTALLED pointer, PG10.4.5 03.12.2026 (superseded by BASE+16):** MAIN #638/#639 `e0b03134eda4434b7f9a51a01b16d69fed2b4af2`; BASE+13 установлен из accepted artifact `pg10-2-release-47174884679-1`, ZIP SHA256 `8540a094fefd8d27350ea365737630c9d72fe0108cf989fe7124242671b58266`. Transaction `f49fb5daf6284e6090009760170090a7=COMPLETED`, BackupRoot `C:\V20Lab\backup-08\pg10-4-base13-install-20261203T191602Z`; все 12 installed targets совпали с [canonical manifest](../../V20_TradingSystem_M15/V20-08/pg10-2-release-manifest.json). POSTFLIGHT и отдельно разрешённый ARM завершены `ARM_PASS_LIVE_CONTROL_PASS_3_OF_3`; CC Refresh ARMED/PASS/HEALTHY 3/3. Точные identities, evidence и границы — [CC STATUS](../STATUS.md) и [V20 STATUS](../../V20_TradingSystem_M15/STATUS.md). Прежняя точка PG10.7 на этом срезе — 03.12.2026, точный ARM timestamp тогда UNKNOWN.

**HISTORICAL SOURCE/INSTALLED pointer, PG10.3.7 02.12.2026:** MAIN #633 `8a78e694f05f3a4fe385cfa34f4bee7c63d58087`; фактический V20 PG10.3 BASE+12 installation PASS сохранён. CC-only race fix exporter `ce373412c1f569ff96c7f3b6ad3d756f13d8ecb2` и manual adapter `fedb34f92ab94f2492510357d6a7a59091aeca6b` установлены из проверенного artifact; history `dc4fe4c95bac9eb3485e1c17684a95e80a93e7ae` не изменён. Backup `C:\Control Center\cc-observation-time-backup-20261202T112426Z`. Два Refresh при live cycles дали ARMED/PASS/HEALTHY 3/3, `CC02_INVALID_OBSERVATION=0`, Administrators owner и неизменный DACL. **CC INSTALLED/UI PASS**; точные timestamps/process/evidence — ниже и [STATUS](../STATUS.md).

**HISTORICAL SOURCE/INSTALLED pointer, PG10.3.1 02.12.2026:** MAIN #629 `e83538fa983be51a959bbe597b224b9015b8701e`; фактический V20 PG10.3 BASE+12 installation PASS сохранён. CC-only NEW exporter `acdd3749848decf1abc9f1dd6690f05b8d69cfa8` и manual adapter `0a19b6ea840edeb2664ff3e67011d0ea3e1a3f07` установлены из проверенного artifact; backup `C:\Control Center\cc-snapshot-owner-backup-20261202T051403Z`. Два Refresh в работающей browser session дали HALTED/HEALTHY/RUNNING 3/3, `NOT_CONNECTED=0`, Administrators owner и неизменный DACL. **CC INSTALLED/UI PASS**; точные timestamps/process/evidence — ниже и [STATUS](../STATUS.md).

**HISTORICAL SOURCE/INSTALLED pointer, PG10.6.4:** MAIN #625 `3114709689e5067dd87e63c3cc6acf6ae71deaad`; фактический Intel NEW 11/11 соответствует [release manifest](../../V20_TradingSystem_M15/V20-08/pg10-2-release-manifest.json). ARM 3/3 — `2026-11-28T21:52:42.438847Z`; CC-07 START EXECUTED 3/3, Refresh PASS, durable NONE/FINAM FLAT на послетустановочном срезе, RECOVERY_CLEAR. Исторические SOURCE pins ниже сохранены. Точные installed identities, backups и runtime/autostart — ниже в этом документе; эксплуатационный snapshot — [STATUS](../STATUS.md).

### Фактическая установка и UI acceptance — PG10.3.7

- **Package/backup:** artifact `pg10-2-release-46866721251-1`, ZIP SHA256 `4489ad66883901580c58eaee2e2908942a35b54dbbd1462f4cc04c03ee168dc0` полностью сверен с MAIN. BackupRoot `C:\Control Center\cc-observation-time-backup-20261202T112426Z`, owner Administrators, backup manifest SHA256 `756e778fad4703c7ac27357b8abf5e959a400355cc033340f9521d11260d0927`; OLD 2/2 и исходные security descriptors сохранены.
- **Install/process:** установлены только `deployment/v20_live_export.py` `ce373412c1f569ff96c7f3b6ad3d756f13d8ecb2` / SHA256 `4996880616299e0d7a7f99a178af68451122fe8896e475cfc097f21cc383d6af` и `cc/v20_manual_export.py` `fedb34f92ab94f2492510357d6a7a59091aeca6b` / SHA256 `052419beb3b9cf1ab5848ceaaa26056a30b610eca9f6cf81c4c9fb09b58ac908`. NEW 2/2 проверены до запуска, history `dc4fe4c95bac9eb3485e1c17684a95e80a93e7ae` не изменён. Прежние CC 10472/10400 остановлены, новый venv parent 2716→runtime child 3420 запущен существующим launcher, health `200 ok`.
- **Два Refresh:** 14:27:25 МСК / `observed_at=2026-12-02T11:27:24.713591+00:00` и 14:28:23 МСК / `observed_at=2026-12-02T11:28:23.106321+00:00`. Оба без `CC02_INVALID_OBSERVATION` и других ошибок публикации: Shallow/OBV/Inside `ARMED · ЦИКЛ PASS`, heartbeat `HEALTHY`, Task `RUNNING`, kill switch `ARMED`; snapshots owner `BUILTIN\Administrators`, DACL неизменен.
- **Журнал/evidence:** Shallow цикл 140853 (14:27:50), OBV 137816 (14:28:21), Inside 144785 (14:28:22), все `PASS / WAIT_NEXT_M15_OPEN` после раскрытия секций. Скриншот `ui-acceptance-second-refresh.png` SHA256 `2659a01ebf41533b643a6efbe6fc3ea14faaa79ffd41188be4acb469e9d6eaca`; `acceptance.json` SHA256 `03ef9ebe280b966f1961dca6f5598e7bf7ce0e8b26554fec436838c457161506` в BackupRoot. Rollback NOT_RUN. V20 runtime, FINAM, SQLite, Tasks, стратегии, kill switches, ARM и исходные журналы не изменялись; роботы не останавливались. Development CI, исторический CC-03 и повторная приёмка V20 не проводились.

### Фактические installed identities — PG10.6.2 / PG10.6.3

| Target | Git blob | Raw SHA256 |
|---|---|---|
| `v20_runtime/finam_live.py` | `98037310ee5238f035ae174285a2f244cc1aeffd` | `12c5027e064d0872544fa41e29860cc24470ff8954ddda9a5bc53f8b5e4a708b` |
| `v20_runtime/finam_execution.py` | `7f963423aa0e957d4eb5408aa1b77143c270b688` | `3c819629a47f890d9b41bbfbab36ea381f7dcd709df1bc1ab385add2ad811b80` |
| `v20-08-live-launch.ps1` | `3f017a7e697a9a9b1907bee0757cee77d33d466d` | `cb1725a1a52f689794830b842ead0122136c4022f0229047f97a66b592c4aa81` |
| `v20-08-live-operator.ps1` | `83cc20df33abadf0895bb42bf9508de8ab45c08e` | `36ab87c4ea26aa95309818933546b7293b59a10d540591b7dd145206de566ef7` |
| `ControlCenter/v20_app.py` | `2b941f54848dbd6509eae555b5e63cdbc4376ee1` | `92a34b3f1963f98c15bf39d541da774abc1cf103d4eb68ab731a4a705b413d69` |
| `ControlCenter/v20_admin_control.py` | `b38df1cf94250d17bba97ac57483e4ab7117f0e0` | `9e78d0d570251465551a8f7039fceba49ffec9c1ec23cc7fef2b1176cf7fe518` |
| `ControlCenter/cc/v20_contract.py` | `680a3c4b6344738f07b78aa5d6d361dcdca3d9e2` | `017c999ff3d86e9791142420a74a949309bed70f88bd27eaf4af796d8c1bd874` |
| `ControlCenter/cc/v20_manual_export.py` | `d1c248d634ebf8feba8b114255be6ec99c6840f5` | `7c2eb0cc4fb64540a3f62aea9790f6d64a89a3e24129838985661f484168e1b4` |
| `ControlCenter/deployment/v20_live_export.py` | `7e5a10e75cc1fc9a970b7b996b59f40aa7b89203` | `2a34f46fb2f9401afc04be27d83797e54851f67d64e90d67669d733e95b47e9d` |
| `ControlCenter/deployment/v20_jsonl_history.py` | `a4357a44c950db61ab889fe996e35982a4c62e2d` | `ba5ee4940c5cb8919e9d50d609a32967f9b610c011d3c4e630a8cb6260edcaf7` |
| `ControlCenter/controller/cc07-v20-operator.ps1` | `27f16169c819bd06e267394215ba04a1dd7bd73c` | `105c226b9a7f788a6890cd54b2ebce4c7cf774c4496bff583048fccc7648c757` |

Installer tool (не installation target): `993d4d262b9c40e8c00f261bf316abb190691384`, SHA256 `c8f85dea1114e2bc7a4f71693816cb14275d6848389deb7d6cec38d9b3644daa`. Final package `pg10-2-release-46191938726-1`, ZIP `7844cd444e071b49e364479644d26415c5d9519cc39a5dd41706644969960fcb`; предыдущие accepted installed hashes остаются в manifest для rollback/provenance.

**PG10.2 coordinated SOURCE candidate, PR #618:** кодовый checkpoint `05078a26d9b65b4e04b71b3e9b614d580cd519f6`; окончательный PR HEAD и CI фиксируются в STATUS отдельно. Candidate pins: UI `2b941f54848dbd6509eae555b5e63cdbc4376ee1`, admin `2b6c8c8b628d7270bc6271c663c42ae9d54b5ee0`, controller `27f16169c819bd06e267394215ba04a1dd7bd73c`, exporter `60cdac39845f85ecb63f45aca217d35975d5841e`, history `a4357a44c950db61ab889fe996e35982a4c62e2d`, manual exporter `6daa04103a89f7001e6b21f7eb9e278185d668ab`; V20 operator `83cc20df33abadf0895bb42bf9508de8ab45c08e`, launcher `3f017a7e697a9a9b1907bee0757cee77d33d466d`. DERIVED и ordered patches — [release manifest](../../V20_TradingSystem_M15/V20-08/pg10-2-release-manifest.json). Candidate НЕ INSTALLED, LIVE UNKNOWN; #602 `cc/v20_contract.py=680a3c4b…` включён в package, физическая установка не выполнялась.

**PG10.3 SOURCE candidate, 01.12.2026, НЕ INSTALLED:** BASE+12 live `bbfe328ad4022efba9ce1a95a8b8b5dfcbcbded5`, execution `40ebb639cb012700e5d347ceb74fb6e2404c9607`, R070 `4cffa8bb8dae684bb89e3f296fad24dc03042fdb`; patch №12 `d8590b3cd2ab3b6d153167d3f60b403b82bee5e7`, launcher `1f5394203aab6c7c23f7dac95dc1ede99c871f25`, admin `7d324a3fdec616e6050aed3a7d3b5c24ee9f9c8f`, controller `62635924eafce66313f1020ecf1258c23c3e44f4`, contract `9453c1856ce5b80475c3c83c66c8648df8f8b436`, manual `9aeb2238191c07ede2790cf43d5dc4bc6ec38c1b`, exporter `cb2fabea9f2e90d3198e9c306268db0df7d8251e`, history `f4d67dca701e476b121b9b0bad8c14f221de3668`; package 26 files, локальный SHA256 `36157f4b76dcd0db51c61dc55bf698cedbe31c8bc42146bdec46b2030419c98d` до CI artifact сверки. Эти pins не заменяют фактические installed identities выше. Инцидентный экспорт и выбранный CC-first → естественный FLAT → существующий FLAT-only installer — [data/tests](V20_DATA_SECURITY_TESTS.md) и [CC-08](V20_CC08_OPERATIONS.md); merge/install/restart/ARM/reconcile не выполнялись.

**PG10.3.1 CC-only SOURCE candidate, [PR #629](https://github.com/alkospacer123/market-pattern-discovery/pull/629), НЕ INSTALLED:** HEAD `2525fd74c010dd74f3e27e733250fe5fb059d04c`; exporter `acdd3749848decf1abc9f1dd6690f05b8d69cfa8` / raw SHA256 `def541fbee6387c20b210f555b29d3ed1131371483e6edc04e6fce2e935cdd08`, manual adapter `0a19b6ea840edeb2664ff3e67011d0ea3e1a3f07` / raw SHA256 `1d71c3899f64b27adcd5646e89f6571d7b3b5367d03f163e00da6383daa15073`; release manifest SHA256 `2f6ee5009b41348bf73fc551ae1e3a2fae43fc41b89694a02eb2615f12dc5bb0`. Прежние installed `cb2fabea9f2e90d3198e9c306268db0df7d8251e` и `9aeb2238191c07ede2790cf43d5dc4bc6ec38c1b` сохранены accepted OLD. До `os.replace` назначается Administrators owner с сохранением DACL/token privileges; receiver/policy/V20 не изменены. Native temporary publish/receiver/repeat/fail-closed regression PASS локально; exact-head CI/artifact — описание #629. Фактический V20 install PASS сохранён; на датированном candidate-срезе CC acceptance PARTIAL. Фактический CC INSTALLED/UI PASS 02.12 и маршрут — в разделах ниже.

**PG10.3.1 INSTALLED/UI PASS, 02.12.2026:** владелец разрешил CC-only install/restart; MAIN `e83538fa983be51a959bbe597b224b9015b8701e`, package SHA256 `c319a561a943e635d4a5bc42eb4b4b82b09e556954e7b9cdafe17ad4d5184aeb` сверен с MAIN. Backup manifest `608da260ee479a1e8e642e14a48c522318334ab80d9d4a1b1285c17295ee2c99`; OLD 2/2 сохранены. NEW 2/2 установлены атомарно с исходными security descriptors. Прежние CC 6752/6648 остановлены, новый venv parent 10860→runtime child 12216 запущен существующим launcher, health `200 ok`. Refresh 1: 08:18:24 МСК / `observed_at=2026-12-02T05:18:22.249124+00:00`; Refresh 2: 08:19:28 МСК / `observed_at=2026-12-02T05:19:25.653804+00:00`. Оба показали Shallow/OBV/Inside `HALTED`, heartbeat `HEALTHY`, `RUNNING/HALTED`, `NOT_CONNECTED=0`; snapshots owner Administrators, DACL неизменен. Скриншот `ui-acceptance-second-refresh.png` SHA256 `dd1d0d152bccd14b122737fca0a57b6d8b807b54d8c0543e57d73136af76c8b5`, `acceptance.json` SHA256 `c1b90ea6c8c1033f217321e2a91c28e46a2a5ade513f289f700bd9109852f541` в BackupRoot. V20/robot Tasks/FINAM/SQLite/switches/durable HALT не изменялись, ARM не выполнялся.

### PG10.3.1 CC-only install/rollback route — INSTALLED/UI PASS 02.12; rollback NOT_RUN

02.12 владелец разрешил merge/install/restart; install и оба Refresh завершены PASS по этому маршруту. Ниже процедура сохранена для аудита и возможного forward recovery; **rollback не выполнялся**. All-three installer не использовать: V20/FINAM/SQLite/Task operations не требуются и не разрешаются для этого CC-only обновления.

| Target под `C:\Control Center\v20-preview-d80f2446` | OLD installed Git blob / raw SHA256 | NEW installed Git blob / raw SHA256 |
|---|---|---|
| `deployment/v20_live_export.py` | `cb2fabea9f2e90d3198e9c306268db0df7d8251e` / `84f4b037a2eac79be85e40d5cf12af39a735d455c6e51833f534151fa3d0ad97` | `acdd3749848decf1abc9f1dd6690f05b8d69cfa8` / `def541fbee6387c20b210f555b29d3ed1131371483e6edc04e6fce2e935cdd08` |
| `cc/v20_manual_export.py` | `9aeb2238191c07ede2790cf43d5dc4bc6ec38c1b` / `695f356c21a8ceda5a0881bd473cc05071184be6eb650ebd7ff4cbc170033a54` | `0a19b6ea840edeb2664ff3e67011d0ea3e1a3f07` / `1d71c3899f64b27adcd5646e89f6571d7b3b5367d03f163e00da6383daa15073` |

1. До записей получить отдельные merge/install/restart разрешения. Использовать только exact-head CI artifact, чьи run ID и SHA256 фактически записаны в описании #629; при их отсутствии/несовпадении — STOP. Проверить обе NEW source identities и обе фактические OLD installed identities по raw bytes, admin, отсутствие reparse и сохранность ACL. UNKNOWN/mismatch не исправлять догадкой.
2. Создать новый admin-owned, ранее не существовавший `C:\Control Center\cc-snapshot-owner-backup-<UTC>`; не перезаписывать прежние backups. Сохранить точную OLD-пару, OLD/NEW identities, manifest/package SHA256, точный PR HEAD и исходное CC process state. Проверить backup побайтово до target writes. Snapshots, `data/`, CC-07 requests/releases/audits и V20 журналы в backup/restore не включать.
3. Остановить только identity-verified CC parent/child по существующему process contract; не останавливать и не запускать robot Tasks. Установить ровно две NEW files через temp+fsync+atomic replace с сохранением trusted target DACL/owner. После записи проверить обе NEW raw identities до запуска. Не менять launcher, venv/dependencies, policy/receiver/ACL и другие CC files.
4. При ошибке, неизвестном результате или mixed OLD/NEW паре панель не запускать и запись не повторять вслепую. Проверить backup, атомарно восстановить обе OLD files, повторно проверить OLD raw identities и только затем использовать разрешённый CC start. Любая неизвестная целевая версия — STOP для независимого сравнения, а не повторная установка.
5. Если панель исходно работала, запустить только её существующим `C:\Control Center\cc-panel-launch.ps1`. Проверить venv parent→runtime child, новый PID loopback listener 8502, HTTP health и NEW source pins. HTTP 200 сам по себе не является acceptance.
6. Нажать «Обновить данные» один раз: Shallow/OBV/Inside должны быть приняты существующим receiver и корректно отображены со свежими heartbeat; snapshots должны иметь owner `BUILTIN\Administrators` при неизменном DACL. Выполнить второй Refresh для repeat-publication и повторного receiver acceptance 3/3. Только после этого CC PARTIAL можно закрыть фактическим PASS. Не выполнять START/STOP/RESTART/RECOVER, ARM или durable-HALT-clear для приёмки.
7. Откат разрешён только отдельно: остановить только CC, проверить точный backup и текущие NEW bytes, атомарно восстановить обе OLD files, проверить OLD identities и запустить CC только если она исходно работала. Проверить process/health/OLD pins; snapshots и журналы не откатывать. Rollback восстанавливает прежний код **вместе с известным ownership defect** и не является CC acceptance PASS; устранение требует forward install исправленной пары.
8. Если после установки возникли новые неизвестные CC recovery journals/release history или смешанное состояние, не удалять их и не откатывать автоматически. Сначала независимая READONLY-сверка; V20 durable state/SQLite/intents не входят в CC-only rollback никогда.

## PG10.6 — фактическая установка, reboot, autostart и LIVE приёмка

- Coordinated install PG10.5.2: BackupRoot `C:\V20Lab\backup-08\pg10-2-install-20261128T184546Z`, transaction `7e34ea4a6449459296a4beb56ad223e8=COMPLETED`, 11 backup records; SQLite snapshots 3/3 `C:\V20Lab\backup-08\v20-live-20261128T185727Z`, DPAPI excluded. Последующие CC-only backups: `cc-autostart-backup-20261128T193506Z`, `cc-refresh-backup-20261128T203323Z`, `cc07-release-owner-backup-20261128T214440Z` под `C:\Control Center`. Исходные backup/transaction hashes не изменялись.
- Reboot подтверждён сменой boot 24.11.2026 08:56:11 → 28.11.2026 22:19:25 МСК; контрольный boot 28.11.2026 22:44:05 МСК. V20 Tasks Boot+Logon восстановились Running/HALTED, позднее ARMED 3/3. Журналы сохранены prefix-hash проверками, transaction COMPLETED.
- CC после первого reboot не имел автозапуска. Добавлен reusable launcher/Task ниже; контрольная перезагрузка владельца подтвердила автоматический venv parent→runtime child, один loopback listener и health 200 без ручного запуска.
- Refresh STALE root cause: base Python `-I -B` исключал script directory, sibling history import был недоступен. PR #624 заменил fallback на явный `runpy` pinned sibling и обновил BLOB pin; PG10.5.4C production Refresh PASS, HALTED/HEALTHY/RUNNING 3/3 до ARM.
- CC-07 FAILED_UNKNOWN до stock ARM был вызван недоверенным owner нового release. Typed recovery сохранил history; PR #625 исправил per-release Administrators owner без изменения DACL/глобальных ACL. PG10.6.2 installed trust PASS 4/4; PG10.6.3 START EXECUTED/ARMED 3/3, RECOVERY_CLEAR.
- **LIVE checkpoint:** ARM 3/3 `2026-11-28T21:52:42.438847Z` / `29.11.2026 00:52:42.438847 МСК`; Tasks Running, Heartbeat HEALTHY, свежие PASS cycles, durable NONE, FINAM GET-only FLAT 3/3 на момент приёмки. Владелец лично подтвердил кнопки CC. Это датированный срез, не постоянный broker/SLTP proof.

### Фактический `C:\Control Center\cc-panel-launch.ps1`

SHA256 `10d6d799ee55cc53fbae04eedf9ba6e408a152a8ab5f4bc61e042f5e404b9dd3`. Ручной ярлык `C:\Users\Public\Desktop\v20 control center - admin.lnk` сохранён с Run as administrator и аргументами `-noprofile -noexit -executionpolicy bypass -file "c:\control center\cc-panel-launch.ps1"`.

```powershell
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$p='C:\Control Center\v20-preview-d80f2446'
$py='C:\Control Center\venv\Scripts\python.exe'
$base='C:\Control Center\runtime\python312\python.exe'
$arguments=@('-I','-B','-m','streamlit','run','v20_app.py','--server.address=127.0.0.1','--server.port=8502','--server.enableCORS=true','--server.enableXsrfProtection=true','--server.headless=true')
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
function cc-listener{
    $listeners=@(Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8502 -State Listen -ErrorAction SilentlyContinue)
    if($listeners.Count -eq 0){return $null}
    need ($listeners.Count -eq 1) 'CC_8502_MULTIPLE_LISTENERS'
    $listener=$listeners[0]
    $process=Get-CimInstance Win32_Process -Filter ('ProcessId='+$listener.OwningProcess)
    $parent=Get-CimInstance Win32_Process -Filter ('ProcessId='+$process.ParentProcessId)
    $identity=($process.ExecutablePath -ceq $py -or ($process.ExecutablePath -ceq $base -and $parent.ExecutablePath -ceq $py))
    need ($identity -and $process.CommandLine -match '(?i)streamlit\s+run\s+(?:\S+\s+)*v20_app\.py' -and
          $process.CommandLine -match '(?i)--server\.port(?:=|\s+)8502(?:\s|$)') 'CC_8502_FOREIGN_LISTENER'
    return $listener
}
if($null -ne (cc-listener)){Write-Output 'cc_panel_already_running';exit 0}
$mutex=[Threading.Mutex]::new($false,'Global\ControlCenter_V20_Panel_Launcher')
$held=$false
try{
    try{$held=$mutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$held=$true}
    if(-not $held){Write-Output 'cc_panel_launcher_already_active';exit 0}
    if($null -ne (cc-listener)){Write-Output 'cc_panel_already_running';exit 0}
    Push-Location -LiteralPath $p
    try{
        & $py @arguments
        $code=$LASTEXITCODE
        Write-Output ('streamlit_exit='+$code)
        if($code -ne 0){exit $code}
    }finally{Pop-Location}
}finally{
    if($held){$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
```

### Воспроизводимый CC autostart и откат

Task `ControlCenter-V20-Autostart`: trigger AtLogOn `URIU-PC\alkos`, Interactive, RunLevel Highest, MultipleInstances IgnoreNew, ExecutionTimeLimit PT0S, StartWhenAvailable=true, battery restrictions off. Рабочая директория — panel; пароль не сохраняется. Exported XML без публикации SID находится в `cc-autostart-backup-20261128T193506Z`.

```powershell
$action=New-ScheduledTaskAction -Execute 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -Argument '-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "C:\Control Center\cc-panel-launch.ps1"' -WorkingDirectory 'C:\Control Center\v20-preview-d80f2446'
$trigger=New-ScheduledTaskTrigger -AtLogOn -User 'URIU-PC\alkos'
$principal=New-ScheduledTaskPrincipal -UserId 'URIU-PC\alkos' -LogonType Interactive -RunLevel Highest
$settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$task=New-ScheduledTask -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'V20 Control Center accepted venv autostart at alkos logon; desktop shortcut retained'
Register-ScheduledTask -TaskName 'ControlCenter-V20-Autostart' -TaskPath '\' -InputObject $task
```

Перед изменением launcher сохраняются original+atomic original и shortcut; Task XML экспортируется. Откат: удалить только `ControlCenter-V20-Autostart`, восстановить `cc-panel-launch.original.ps1`; ярлык не менялся. Не применять эту конфигурацию к Tasks роботов. При восстановлении проверить launcher SHA256, venv lock/origins, single listener, process tree, health и `cc_panel_already_running` при повторном вызове.

## Архитектурные границы
- **MAIN:** действующий V20 Streamlit entrypoint `ControlCenter/v20_app.py`. Три робота `v20-shallow`, `v20-obv`, `v20-inside` и вкладки «Главная / Журнал / Управление». `ControlCenter/app.py` — исторический CC-03/H1/M15 на 8501, **не** этот UI.
- **INSTALLED UI path (PG10.6.2 historical acceptance, current identities in STATUS):** `C:\Control Center\v20-preview-d80f2446\v20_app.py`, accepted venv, `http://127.0.0.1:8502`; NEW 11/11 по таблице выше. Runtime/launcher/autostart и rollback evidence — разделы PG10.6 и «Воспроизводимый CC autostart и откат» выше. Отметка `NOT_RUN` в [CC-08](V20_CC08_OPERATIONS.md) относится к историческому предпусковому плану; фактические reboot и приёмка PG10.5–PG10.6 зафиксированы здесь и в [JOURNAL](../JOURNAL.md).
- **LIVE:** Task/switch/cycle из V20, отдельно FINAM positions/orders/SLTP. MAIN и HTTP 200 не доказывают брокерскую защиту.

## Путь данных при ручном refresh
`v20_app.py` (только явная кнопка) → `cc.manual_gate.export_gate` → `cc.v20_manual_export.refresh_once` (проверяет Git blob экспортёра и запускает фиксированный Python с `--publish`) → `deployment/v20_live_export.py` (stock V20 check, локальные `live-m15.jsonl` и switch, очищенный CC-owned JSON; без FINAM API, order, Task mutation) → `cc.v20_receiver.acquire` (отдельно утверждённая NTFS policy/ACL/root-ID, schema/digest/TTL) → UI. При `NOT_CONNECTED` может применяться исторический `cc.v20_staging.acquire_staging`. Отсутствие источника не превращать в HEALTHY.

Синтетический пример policy в Git **не является** действующей Intel policy. Кнопка обновления — READONLY, её timestamp означает попытку, а не новое брокерское наблюдение. Исторические CC-05 FINAM-квитанции не читаются как актуальные broker facts.

## Путь оператора
`v20_app.py` → `v20_admin_control.py` → установленный pinned `controller/cc07-v20-operator.ps1` → только штатный V20 operator/check/readonly, Windows Task gate и CC-owned журнал `data/control-audit/v20-control.jsonl`. PAUSE — одно нажатие, остальные команды требуют второго подтверждения. [Контракт и отказы](V20_CC07_COMMAND_CONTRACT.md).

**Отдельный альтернативный путь:** `v20_command_channel.py` + `controller/cc07_command_worker.py` — staged inbox/gateway с другим PIN и набором действий (в частности, без RECOVER). `v20_app.py` **не импортирует** эти компоненты. Их текущая установка на Intel **NOT_VERIFIED**, не включать второй канал рядом с admin adapter.

## Исторический SOURCE audit 22.11.2026 — код и Git blob SHA

| Назначение | Путь под `ControlCenter/` | Git blob |
|---|---|---|
| V20 UI | `v20_app.py` | `9b9b0f0cf3cba4fbe3203286f793a5a0f8ec5e6c` |
| Admin adapter | `v20_admin_control.py` | `ef2fa2cd6b0ddfefc920548995274f123c5884bf` |
| Pinned CC-07 operator | `controller/cc07-v20-operator.ps1` | `10de325be0335733a248c412943f39d45bd93c62` |
| Manual export adapter | `cc/v20_manual_export.py` | `5cc12214843f070db9220c1c00a16a199738cc95` |
| One-shot exporter | `deployment/v20_live_export.py` | `969d9cef2832b5b8ec243ef275de5e63c4e820a2` |
| Receiver/policy | `cc/v20_receiver.py` | `6661b746a19b58b4f810fbda2dc04e4809bcd518` |
| Contract/TTL | `cc/v20_contract.py` | `365065026de1031cdb888798a4419458523dcb20` |
| Old staging fallback | `cc/v20_staging.py` | `b91aae83326fa9498a35168bdc52f3bd79adac4c` |
| Preview-only policy | `controller/v20_live_policy.py` | `178f2b767bc0311460214dc19766ca2201898cbf` |
| Staged worker | `controller/cc07_command_worker.py` | `8ac883f48f79f8b2b5e7b90abd57e13d5cd9b942` |

**Только датированное INSTALLED свидетельство 20.11:** controller и adapter совпадали с приведёнными SHA; V20 launcher Git blob был `e1de4aad7a98cdc84768c1811131c3ad079d7d90`. Сверка сегодняшнего V20 launcher/модулей **NOT_VERIFIED**; восстановимость полного V20 — отдельная ответственность V20.

Далее: [CC-07](V20_CC07_COMMAND_CONTRACT.md) → [CC-08](V20_CC08_OPERATIONS.md) → [телеметрия, security, CI](V20_DATA_SECURITY_TESTS.md) → [реестр](V20_DOCUMENT_REGISTER_20261122.md) → [Kimi exam](V20_KIMI_EXAM.md).

## Critical Operations Contract

Для READONLY и операторского контуров применяй [единый контракт](../../recovery/CRITICAL_OPERATIONS_CONTRACT.md), раздел `COC-CC-*`. Сверяй UI, adapter response, controller proof, Task/switch/audit и broker truth раздельно. Request correlation, MAIN UI и offline-кандидаты не считать установленными без отдельного INSTALLED evidence.
