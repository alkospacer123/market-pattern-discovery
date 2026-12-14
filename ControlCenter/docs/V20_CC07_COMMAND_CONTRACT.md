# CC-07 · команды панели CC-09

**14.12.2026 · [Текущий состав CC](../STATUS.md).** Панель и управление — CC-09. Два файла мониторинга и почты — CC-10. Даты и результаты проверок указаны в [журнале](../JOURNAL.md).

Установка сохраняет ранее не подтверждённые результаты. Запись с FAILED_UNKNOWN не закрывается при обновлении или перезапуске панели. Ограничение сохраняется для соответствующего робота. Снятие ограничения не входит в проверку установки.

CC-10 не менял операции CC-07. Для реального действия нужно отдельное решение владельца. Сводка и уведомление о сбое не разрешают команду. При неизвестном результате сначала сверить задачу, переключатель и журнал, при необходимости — данные брокера через согласованный READONLY-порядок.

## Действия оператора

| Кнопка | Когда нужна | Что считается успехом |
| --- | --- | --- |
| ПАУЗА | Одно нажатие для плановой паузы | HALTED подтверждён. Штатный процесс продолжает сопровождение. Повтор уже подтверждённой паузы не отправляет stop. |
| СБРОС | После технического сбоя или неизвестного результата, с подтверждением | Проверен HALTED конкретного робота. Отдельно показано, осталась задача Running или стала Ready. |
| СТАРТ | Подтверждение запуска или возобновления | Штатный start V20 и контрольное чтение Running, ARMED и допустимого свежего цикла. |

После ПАУЗЫ нажать СТАРТ. При Ready и HALTED также доступен прямой СТАРТ. СБРОС нужен, например, если задача Ready при ARMED. При уже работающей исправной задаче повторный start обрабатывает штатный V20 без второго процесса. Старые stop/restart/recover отсутствуют в интерфейсе. Их идентификаторы сохранены для совместимости и истории.

## Что именно делает СБРОС

1. Сверяет выбранного робота, полномочия, отпечатки кода и штатный check. Старый heartbeat остановленной задачи сам по себе допустим. Отсутствие доверенного ответа о задаче или переключателе оставляет результат неподтверждённым.
2. При ARMED один раз вызывает штатный stop V20, запрещающий новые входы. При HALTED пропускает этот шаг. Исправную задачу не завершает. Для зависшей Running требуется подтверждение отсутствия позиций и активных заявок до обработки и повторно после HALTED. В каждом ответе требуется по одному значению числа позиций и активных заявок, оба равны нулю. Только если повторный check всё ещё показывает зависание, допустима остановка этой задачи. СБРОС никогда не вызывает start, restart или recover.
3. Сверяет итог, сохраняет историю. При прерванной отправке дополнительно проверяет отсутствие продолжающейся команды и FINAM FLAT. Только доказанный результат позволяет закрыть старое намерение этого робота. Исход старого действия остаётся неизвестным. Автоматического повтора нет. При проверке оставшихся процессов допускается один штатный процесс выбранного робота с точными аргументами зарегистрированной задачи в режиме run. Оставшаяся управляющая команда или второй совпадающий процесс не позволяют закрыть прежний запрос.

СТАРТ из Ready или после распознанного отказа использует отдельное подтверждение FLAT и штатный допуск V20. Для обычной паузы работающего процесса сохранена штатная проверка V20 без дополнительного требования пустого счёта от CC. СБРОС не стирает `execution_halt`, позиции, заявки, защиту и журнал. Отказ торгового ядра требует разбора в V20.

## Одновременность и восстановление

Связка `v20_app.py` → `v20_admin_control.py` → `controller/cc07-v20-operator.ps1`. При подтверждении сверяются робот и действие. У каждого запроса собственный файл `cc07-requests/<id>.release.json` для действий, требующих допуска. Поддержано чтение прежнего общего файла. Блокировки исполнения сохраняются на время команды, незавершённая запись OBV не блокирует операции Shallow и Inside. Если привязку записи установить нельзя, её не закрывают наугад.

Отказ до исполнения подтверждается кодом контроллера с идентификатором запроса. При таймауте, неоднозначной записи или неполном ответе после отправки не повторять действие. Сначала обновить показания и сверить журнал. При недостаточных доказательствах не удалять записи вручную.

---

## Прежний контракт CC-07 с пятью действиями

> Исторический раздел. Прежние схемы управления, включение агента и инструкции по установке не применяются к CC-09. Даты и результаты относятся к указанным версиям.

**CODE AUTHORITY:** `v20_app.py` → `v20_admin_control.py` → `controller/cc07-v20-operator.ps1`. Исторический исходный срез 22.11: `0e569be6cb3c7cce1f7224e7f1fef6be38f6ba52`. Действующие source/installed identities — [STATUS](../STATUS.md) и [SOURCE map](V20_START_HERE_SOURCE_MAP.md); после BASE+16 #659 Git blobs controller `90a3fa9a1fc305859ba42bcc72bc5f9dfa4295ee`, admin `780523dcfa1fdfad509653088863f5a118e888f1`. Сверены в MAIN 11.12. Нового физического START/STOP/RECOVER не выполнялось. Документ НЕ разрешает живое управление. Историческая физическая приёмка — [CC-08](V20_CC08_OPERATIONS.md).

**BASE+15 accepted START contract (retained in BASE+16 #659, INSTALLED 09.12.2026):** START работающего Running/HALTED робота не требует FLAT только после успешной read-only reconciliation SQLite ↔ FINAM: каждая открытая позиция имеет точную active 100% SLTP (включая Protect3 successor), риск PASS, нет durable `execution_halt`, неизвестных или незавершённых операций; общий V20 lock сериализует worker/operator, а финальные durable-HALT и switch-generation rechecks отклоняют concurrent changes. START из Ready, STOP, RESTART и RECOVER сохраняют прежний FINAM FLAT-gate; установка и rollback не изменены. Никакого автоматического ARM нет.

**PG10.2 accepted contract, historical PR #618:** новые pins перечислены в [SOURCE map](V20_START_HERE_SOURCE_MAP.md) и release manifest. `HALTED` — только запрет новых входов; свежие `PASS/PENDING` означают локальный worker cycle, не FINAM protection. Три Protect3-кода (`R070_PROTECT3_REPLACED_NEEDS_NEXT_BROKER_CHECK`, `PROTECT3_QUOTE_UNVERIFIED_KEEP_OLD_STOP`, `PROTECT3_QUOTE_GET_FAILED_KEEP_OLD_STOP`) классифицируются `PENDING`, не `PASS`; неизвестный код остаётся блокирующим. Controller принимает HALTED+PASS/PENDING для корректных preflight/postflight без ослабления FLAT/SID/SHA/release/durable-HALT gates.

Адаптер создаёт `data/private/cc07-requests/<request_id>.jsonl` с checkpoints `prepared/release_created/dispatched/finished`; crash/timeout/`FAILED_UNKNOWN` сохраняет active release и блокирует новые команды как `RECOVERY_REQUIRED`. После независимой READONLY-сверки Task/switch/audit/FINAM positions/orders/SLTP оператор может вызвать `resolve_recovery` с точной фразой `cc07 resolve <robot> <action> <request_id>`: release перемещается в `cc07-release-history`, журнал сохраняется, исходная команда НЕ повторяется и ARM не создаётся. Неизвестные V20 intents не удаляются.

**PG10.6 INSTALLED addendum:** request `5015d14dab5b4f7da31c0ef122873efe` завершён typed `RECONCILED_NO_RETRY` после независимой сверки отсутствия audit `began`/stock action; START не повторялся. Подтверждённая причина — owner нового release не соответствовал SYSTEM/Administrators. В `v20_admin_control.py=b38df1cf…f0e0` owner назначается только для нового release с сохранением DACL и восстановлением process-token privilege; START/STOP/RESTART/RECOVER isolated trust PASS 4/4. PG10.6.3 START EXECUTED 3/3 с новыми request IDs, RECOVERY_CLEAR. Исторические UNKNOWN остаются в audit/JOURNAL и не переименовываются в PASS.

## Команда → подтверждение → эффект по коду

| Команда | UI | Требуемая логика stock/PS |
|---|---|---|
| PAUSE | Одно нажатие (адаптер генерирует точную фразу) | Штатный V20 `stop`: HALT новых входов, worker не отключается |
| START | Второе «Подтвердить» | V20 `start`, для Running/HALTED — protected-position reconciliation без обязательного FLAT; проверка итогового ARMED |
| STOP | Второе подтверждение | V20 `stop` (HALT) → **повторный FINAM FLAT** → `Stop-ScheduledTask` → Task не Running |
| RESTART | Второе подтверждение | Stock V20 `restart`, FLAT-gate и итоговый ARMED |
| RECOVER / ВОССТАНОВИТЬ | Второе подтверждение | Только проверенный HALTED/FAIL; stock `start`, без очистки V20 durable HALT/журнала |

Панель не вызывает operator при загрузке, переключении вкладок или одном лишь открытии диалога подтверждения. Admin adapter запускает фиксированный PowerShell в `-mode execute` с exact confirmation `cc07 <action> <robot> <request_id>` через STDIN. Для четырёх действий, кроме PAUSE, создаёт однократный private `cc.v20.release.v1` с identity, SID и временем до 90 секунд; PowerShell независимо проверяет фразу и release.

## Защита до выполнения
1. Admin adapter: Windows `URIU-PC`, административный контекст, pinned operator blob `10de325be0335733a248c412943f39d45bd93c62`, установленная private gateway-policy с `approved=false` (одновременный второй channel не допущен). `admin_ready` — только read-only readiness.
2. PowerShell: PIN собственного и stock operator, allowlist **точных** Git blobs V20 launcher (включая установленный ранее `e1de4aad7a98cdc84768c1811131c3ad079d7d90`), отсутствие reparse, trusted ownership/ACL; actor SID должен совпасть с principal SID Windows Task. Mismatch → отказ, не отключать SHA/pins.
3. Stock `-mode check`: строгое READONLY banner, согласованные Task/switch/cycle/age/code. Для Running обычный предел свежести 90 c, для `MOEX_CLOSED_PROTECTED_MONITOR` — 180 c. Есть строго описанные исключения для HALTED/Ready; неизвестное состояние не заменять «готово».
4. Для STOP, RESTART, RECOVER и START из Ready stock launcher `-mode readonly` должен подтвердить `positions=0` и `active_orders=0`. Для Running/HALTED START вместо FLAT применяется строгая protected-position reconciliation по addendum BASE+15. Это preflight внутри V20, а не независимая внешняя проверка брокера. Для STOP повторить FINAM FLAT **после HALT и до остановки Task**. При отсутствии proof отказ.
5. Один global mutex; проверка уникального request ID относительно audit, лимит размера журнала, защищённое append-only `C:\Control Center\data\control-audit\v20-control.jsonl` (`cc.v20.audit.v1`). Phases `began` / `finished` и при инциденте `unknown_outcome_reconcile_manually`.
6. После stock action — ограниченное наблюдение `-mode check` с максимум 12 попытками (оно **не повторяет** команду). Отсутствие однозначного postflight → неизвестный результат.

## Когда RECOVER обязан отказать

`recover` принимает только Running/Ready с HALTED switch, ожидаемым частичным stock health (`HEALTH_PARTIAL`, exit 1), типизированным cycle HALTED/FAIL и проверенным кодом. Для HALTED допустим ожидаемый `HALTED_NO_NEW_ENTRIES`; для FAIL — строгий `HALT_/FAULT_/FINAM_…`. Для Running/HALTED нужен свежий cycle не старше 90 с. Дополнительно: FINAM FLAT, PIN/SID/ACL/release, а сам V20 **не должен отвергнуть** re-ARM из-за durable execution_halt. Если switch уже ARMED, неверный/старый код или нет FLAT — `REFUSED`. Исторический `cc07_recovery_switch_not_halted` означает корректный защитный отказ, НЕ успешный RECOVER в настоящем инциденте.

## Результат и ручная реакция

| Исход UI/адаптера | Интерпретация |
|---|---|
| `EXECUTED` / `ALREADY_HALTED` | Подтверждён локальный результат, брокерские SLTP/позиции по нему не подтверждены |
| `REFUSED_PREFLIGHT` | Отказ до подтверждённого исполнения; устранять источник, не обходить защиту |
| `FAILED_UNKNOWN` / «Результат не подтверждён» | **НЕ ПОВТОРЯТЬ.** Отдельно проверить Task/switch, `v20-control.jsonl`, FINAM positions/orders/SLTP доступной разрешённой READONLY-процедурой |

После dispatch неполный stdout, timeout или ошибка дают `FAILED_UNKNOWN`, а не PASS. Не тестировать START/PAUSE/STOP/RESTART/RECOVER на реальных роботах ради документации.

**Не путать** с альтернативным `v20_command_channel.py`/`cc07_command_worker.py` (другой PIN, transport, нет RECOVER): текущий `v20_app.py` этот channel не импортирует. Реальная установка gateway **NOT_VERIFIED**; переключение на него требует отдельного проекта/приёмки.

## Связь с Critical Operations Contract

При аудите команд используй [COC-CC-*](../../recovery/CRITICAL_OPERATIONS_CONTRACT.md) как conformance checklist, а точные gates и коды бери из текущего SOURCE. Различай внутренний RECOVER proof refusal и итоговую классификацию адаптера; не каждый wrapper preflight refusal становится `REFUSED_PREFLIGHT`. `FAILED_UNKNOWN` запрещает повтор регламентом, но не доказывает технический interlock. Матрица не авторизует dispatch.
