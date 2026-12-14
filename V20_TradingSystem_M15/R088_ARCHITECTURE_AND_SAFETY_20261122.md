# V20 R088 — ARCHITECTURE / SOURCE MAP / STRATEGY & RISK / OPERATOR SAFETY

**Проверенный исходный срез:** `market-pattern-discovery/main@0e569be6cb3c7cce1f7224e7f1fef6be38f6ba52`, 22.11.2026. GitHub source/documentation audit ONLY. Не свидетельство о текущем Intel/FINAM. Основной [R088 release](V20-08/LIVE_RELEASE_R088_20261120_RU.md), [точка входа](KIMI_START_HERE_R088.md), [offline exam](R088_OFFLINE_EXAM_20261122.md).

**Действующая карта** — [поставка и восстановление PG10.2](#поставка-и-восстановление-pg102), [диагностика](KIMI_START_HERE_R088.md#диагностика-остановки), [STATUS](STATUS.md) и [JOURNAL](JOURNAL.md). Разделы 1–6 описывают срез 22.11, дополнения — состояние на свои даты. Для нового действия проверь применимый [COC](../recovery/CRITICAL_OPERATIONS_CONTRACT.md) и версию конкретной поставки.

## 1. Архитектура: что реально исполнялось на исходном срезе

```text
V20-08/v20-08-live-operator.ps1 (owner-scoped check/start/stop/restart/backup)
  → V20-08/v20-08-live-launch.ps1 (DPAPI + approved SHA + scope)
    → python -m V20_TradingSystem_M15.v20_runtime.finam_live
      ├─ V20LiveJournal: отдельный SQLite/состояние/lock каждого робота
      ├─ V20FinamReadAdapter: FINAM account, positions, orders, M15 GET
      ├─ V20LiveTransport: H1-based intents, entry, linked broker SLTP, one-shot exit
      ├─ frozen_adapter / offline_planner: Shallow, OBV, Inside signals unchanged
      ├─ account_risk: R15, cap 6%, cash/GO/биржевой тик
      ├─ r070_linked_sltp + tp6_protect3: TP6, +3R review, +1R broker stop
      └─ r088_hold5: sixth OBSERVED session open
  → robots/{shallow,obv,inside}/ (three independent accounts)
      ├─ state/v20-real-intents.sqlite3 (durable state/fills/intents, not in Git)
      ├─ safety/stage8-trading-kill-switch.json
      ├─ logs/live-m15.jsonl
      └─ secrets/ (DPAPI per SID, NEVER read or commit)
```

**`m15_runner.py` не LIVE исполнитель.** `V20_TradingSystem_M15/v20_runtime/m15_runner.py` (blob `41c17be3469fd371d0288db78914ecc492197464`) содержит отдельный OFFLINE/FakeBroker контур с историческим TIME3 `THIRD_OBSERVED_SESSION_EXIT`. Не подменять им `python -m ...finam_live`. Исторический V20-04 `SOURCE_MAP.md` — происхождение интерфейсов на дату 22.10, а не описание полной установленной R088.

## 2. Карта кода и доказательства

| Механизм | Source (Git `main`, base blob) | Дополняющий слой / offline тест |
|---|---|---|
| Три стратегии, completed M15, проверка причинной истории | `v20_runtime/frozen_adapter.py` `71d50f3f1227a00c8831e9a7f738dcf0d19ea49e` | `offline_planner.py`, `tests/test_frozen_n4_parity.py`, `test_frozen_adapter.py` |
| Реальные циклы, ownership, Kill Switch, ночной режим, no duplicate POST | `v20_runtime/finam_live.py` **BASE** `b80fb9eb135f7cdcb4c78337e2b808c4d7135195` | Патчи №3–6, 7–9; `test_r088_prepost_all3.py`, `test_r088_protect3_identity.py` |
| FINAM GET/M15, SQLite durable intents/fills, one-shot entry/exit | `v20_runtime/finam_execution.py` **BASE** `6b600451178b42bd4f8b2037995e7db3a9ad27c8` | Патчи №1–2, №7; `test_finam_execution.py`, `test_finam_journal.py`, `test_finam_frozen_exit.py` |
| Риск, ГО, tick grid, 1,5%/6% | `v20_runtime/account_risk.py` `50d0a924b0eccef45746c0111fa0df4803aed125` | `tests/test_account_risk.py`, H1 `stage8_robot.margin/risk/execution_grid` |
| TP6, Protect3 pure math/closed M15 | `v20_runtime/tp6_protect3.py` `a578cac629350f2c9fe3409121ac085c8a41eb63` | `r070_linked_sltp.py` `864d03d8fe467138adf73c6e6216a88fc81e8c21`; `test_tp6_protect3.py`, `test_r070_v20_protection_handoff.py` |
| HOLD5 observed-session counter / missed-open fail-closed | `v20_runtime/r088_hold5.py` `f0b9058707230299464f1f6fb5245653a022ec31` | Патч №7; `tests/test_r088_hold5_offline.py` |
| Windows Task / DPAPI / operator | `V20-08/v20-08-live-launch.ps1` `4e7498d2eacf0930d0ee1bbf6343883735f3aefb`; `v20-08-live-operator.ps1` `b06957ea7833daeda65296eb372890951860c008` | `.github/workflows/v20-08-live-windows.yml` (repo root) `889db248b943105dd598fbbe248d277a5e1b7e67`; операторский [runbook](V20-08/RUNBOOK_08_5_RU.md) |
| Фикс неоправданного HALT до FINAM POST | Patch №8 `r088-inside-prepost-orphan-20261119.patch` `0b6b23e46b1e63a0afafe88d91cec52d7e19efb9` | Общая проверка для всех трёх; при UNKNOWN POST сохраняется строгий HALT |
| Фикс двойной загрузки `python -m` | Patch №9 `r088-protect3-main-identity-20261120.patch` `56f03cf0be39a357c2e22ba0ecd5bdc0861e7589` | `test_r088_protect3_identity.py` проверяет класс в `__main__` vs canonical import |

Код **прямо импортирует** библиотеки `TradingSystemLab.stage8_robot` (FINAM API, broker state, risk/margin, SLTP, SQLite/H1) и `IntradayLab.core` (M15 бар/каузальность, прежде всего в offline коде). Удаление H1/M15 каталогов ради «чистоты» нарушает существующие зависимости. Самостоятельные H1/IntradayLab не должны активироваться.

## 3. MAIN base ≠ установленный production

**R088 production состоит из ДВУХ изменяемых при сборке модулей**, не одного `finam_live.py`. Исходные base blobs: `finam_live.py=b80fb9eb135f7cdcb4c78337e2b808c4d7135195`; `finam_execution.py=6b600451178b42bd4f8b2037995e7db3a9ad27c8`.

Девять `V20-08/*.patch` из [release manifest](V20-08/LIVE_RELEASE_R088_20261120_RU.md), в том же порядке, что и в Windows CI:

| № | Patch (Git blob SHA) | Файл, который меняет |
|---:|---|---|
| 1 | `r070-tp6-one-shot-candidate.patch` `c1947f59ab68884fd6543c40d64892d6a899f225` | execution |
| 2 | `r070-protect3-flat-cleanup-candidate.patch` `b7d3eb587e97d4012cc21a593f2d8b605e431611` | execution |
| 3 | `r070-protect3-broker-id-readonly-candidate.patch` `4d975f8d2d4b701b48205f9ad24c0d49e45c9c4e` | live |
| 4 | `r070-protect3-live-trigger-candidate.patch` `0e378d0197815556cdd99ac8e1d6c20d1c05a056` | live |
| 5 | `r070-protect3-night-monitor-candidate.patch` `05dffdaaaed6359b0a78116adac9364dd2bdcc34` | live |
| 6 | `r070-finam-get-incomplete-read-candidate.patch` `fabfa58e9d84553fe0c51833530cb90d89412e85` | live |
| 7 | `r088-hold5-after-r070-combined-candidate.patch` `0c73f8265a1c7f75a1bc8f4b849e5970fe274bc4` | **execution + live** |
| 8 | `r088-inside-prepost-orphan-20261119.patch` `0b6b23e46b1e63a0afafe88d91cec52d7e19efb9` | live (all three robots despite filename) |
| 9 | `r088-protect3-main-identity-20261120.patch` `56f03cf0be39a357c2e22ba0ecd5bdc0861e7589` | live |

Результат Windows CI #44705275684 **(20.11, SUCCESS)**: после первых семи `live=54ae8e1262482f4ecc80d202c6e9063cf0d6e402`, `execution=0fc4c454d55f37e4e87fd74e3370cbc1ad83b53f`. После девяти `live=5d30270d3936fb52f58a61aa3abbf070d7df6b57`, `execution` остаётся `0fc4c454…`. Шаги no-EXT2, PREPOST, Protect3 identity, HOLD5, compiler и installer syntax — PASS, временные патчи возвращены к базовым blobs. Этот **исторический CI** доказывает offline построение на своём Git ref, но новый checkout после документационных изменений повторно не проверялся.

**Датированное Intel свидетельство 20.11**: `V20_ALL3_PREPOST_PROTECT3_FIX=PASS_3_RUNNING_HALTED_FRESH_CYCLES`, подготовлены backup/rollback, workers Running / switches HALTED. Это **не** доказательство ARMED на 22.11 или исполнения Protect3 на следующей позиции. Текущий LIVE = `UNKNOWN`.

## 4. Замороженный STRATEGY & RISK CONTRACT

| Инвариант | Действующая модель (решение владельца) | Что нельзя делать |
|---|---|---|
| Strategy | Shallow Pullback / OBV Pressure / Inside Day Release | Менять сигнал/фильтр/индикатор; подменять Inside историческим V4 |
| Symbols | USDRUBF / CNYRUBF / GLDRUBF / IMOEXF (N4) | Добавлять инструмент/счёт |
| M15 / Market | completed M15 signal → NEXT_OPEN market, входное окно 10:15–17:15 МСК внутри сессии 10–18 | Delayed market POST после пропущенного Open |
| SL / TP | начальный SL=2×ATR14 Wilder M15; TP=+6R от **фактического VWAP fills**, tick rounding | Выставлять цель от планового Open или отменять stop без процедуры |
| Protect3 | +3R на завершённой M15; план +1R не раньше следующей; подтверждённая котировка и FINAM stop ownership | Считать intrabar touch доказательством переноса; обходить HALT при неизвестной отмене |
| HOLD5 | пять **наблюдаемых** торговых сессий включая вход; exit на первом подтверждённом Open шестой; пропущенная граница fail-closed | Считать календарные дни или закрывать задним числом при пропуске Open |
| Money | риск 1,5% на новую сделку, номинальный cap 6% на **каждый отдельный счёт**; GO/тик/доступные средства обязательны | Делать 6% «общим для трёх счетов», обходить margin guard |
| Portfolio | утверждённое распределение 60/30/45 тыс. ₽ | Считать банковские остатки известными или делать перевод в рамках документации |
| EXT2 | **OFF** в production patch stack | Автоматически подключать `ext2_r060.py`, `r088_ext2_live_source.py` |
| Weekend | новых входов Sat/Sun нет; существующие позиции/SLTP продолжают сопровождаться | Выключать брокерскую защиту на выходные |

`TIME3`, старые V20-04/V20-03 результаты, R070 с EXT2 ON и другие research-кандидаты — **историческая база**, не `MAIN` производственный контракт. 2025–2026 уже использованы для исследования, поэтому это не новый untouched TRUE OOS.

## 5. OPERATOR SAFETY (V20 / CC)

Разрешено в рамках GitHub-аудита: читать, сравнивать Git commit/blob SHA, строить только одноразовый **offline** стенд, анализировать synthetic/mock tests и документы. Нельзя выполнять команды из операционных скриптов на Intel, вызвать FINAM, получить DPAPI/token/account ID, читать приватный SQLite/JSONL, или управлять реальными Task/ARM/HALT/защитными заявками. Merge, deployment, финансовые операции — **только по отдельному разрешению владельца**.

При существующей позиции брокерское доказательство **100%-SLTP** важнее текстового HEALTHY. `HALTED` запрещает новые входы, но не является самостоятельным доказательством нулевой позиции. **UNKNOWN broker POST → никакого повторного POST**. PREPOST patch может закрыть только точно никогда не отправленный intent при отсутствии позиции/активной заявки и при доказательстве локального durable checkpoint. Protect3 cancel-first: нельзя объявить «безразрывная замена SLTP»; отмену старой и подтверждение новой нужно отдельно доказать по брокеру. Partial fills требуют actual VWAP, дозаполнения/переоценки и правильного coverage, не гипотетического расчёта.

**Control Center CC-07/CC-08:** [V20 CC-08 operations](../ControlCenter/docs/V20_CC08_OPERATIONS.md) (исторический blob `51781e013f68fc323a4740701ae84e066ef86926`; актуальная сверка 27.11.2026 на MAIN `be957ba60e6875cc68c54be7b27b77cdb039cc96`: `18be465651d3747abe99f669967e374cde616252`) и [CC README](../ControlCenter/README.md) (исторический blob `707080ee4daf1b2cf3a754c078a67e78f6612aae`; актуальный blob на том же ref `3c01b427b8b9a2bdaff9679dbafa32427428ed37`). V20 оператор находится в `c:\v20lab\pretrade-08\live-08\v20-08-live-operator.ps1`, Control Center по `http://127.0.0.1:8502`. CC-07 проверяет разрешения/соответствие SHA и использует отдельный approval/recover flow. В источниках есть датированное сообщение владельца о совместимости после обновления 20.11, но **нет** свежей независимой проверки этого аудита; `CC_COMPAT_LIVE=NOT VERIFIED`. Не запускать кнопки ради документационного теста.

## 6. KNOWN ISSUES / GAPS

- `R070_PROTECT3_LIVE_TRANSPORT_IDENTITY_INVALID` — объяснён двойной загрузкой `python -m`, patch №9 проверен offline; **реальный новый перенос стопа после фикса не наблюдался**.
- Более ранний `R070_PROTECT3_M15_OR_FILL_UNVERIFIED` 20.11 — **внутреннее условие UNKNOWN**, не утверждать, что patch №9 решает его.
- `PREPOST` Inside 19.11: «never sent» orphan отменён после GET-only и нового кода, факт из dated install. Для **неизвестного** POST остаётся HALT.
- Реальные SLTP partial-fill, reset/restart, broker cancel acknowledgment и переход Protect3 при разрыве связи **не доказаны этим GitHub-аудитом**; имеются только mock и прежняя операторская история.
- Текущие ARMED/Task/FINAM, позиции, остатки, фактическая 60/30/45, стопы, CC-07 recovery — **UNKNOWN / NOT VERIFIED**. Cold restore — отдельный этап III, не заявлять PASS.
- В R088 source/patch stack нет EXT2 ON, но исследовательские модули с «EXT2» внутри Git присутствуют сознательно. Наличие кода ≠ его импорт в installed main.


## PG10.2 SOURCE candidate addendum — 28.11.2026

PR #618 сохраняет BASE blobs и добавляет к девяти историческим patches №10 `r088-protect3-diagnostic-cause-20261126.patch` (#601) и №11 `pg10-2-protect3-margin-reflection-20261128.patch`. Canonical LF DERIVED: `finam_live.py=98037310ee5238f035ae174285a2f244cc1aeffd`, `finam_execution.py=7f963423aa0e957d4eb5408aa1b77143c270b688`; package launcher `3f017a7e697a9a9b1907bee0757cee77d33d466d`, operator `83cc20df33abadf0895bb42bf9508de8ab45c08e`. Полный ordered stack, raw SHA256/raw Git blob/filtered Git blob, CC pins и dependency statement — [manifest](V20-08/pg10-2-release-manifest.json). Exact release commit — внешняя аттестация финального PR HEAD, не самоссылка manifest.

F3 исправление не меняет `account_risk`: после Protect3 `prepare_entry` признаёт broker-reflected ГО только после `verify_r070_protect3_effective_stop` с текущими `reader/snapshot/now`, durable original fills/TP6/stop ownership, PROTECTED successor и единственным активным SLTP. Исходный `:stop` intent не перезаписывается; unknown/uncertain successor сохраняет консервативный резерв. F6 относит три Protect3 результата к PENDING, не PASS. HALTED остаётся отдельным permission state.

[Installer](V20-08/pg10-2-all3-cc-install.ps1) содержит check/install/rollback, но в подготовке не исполнялся. Install/rollback требуют отдельного разрешения, HALTED+FINAM FLAT 3/3 и backup; возвращают только Running+HALTED fresh cycles, никогда не ARM автоматически. Rollback код-only, SQLite/intents/unknown writes и журналы сохраняются. #601 и #602 входят в candidate package; INSTALLED/LIVE/реальный брокерский Protect3 после обновления остаются NOT_VERIFIED.


## PG10.3 SOURCE candidate addendum — 01.12.2026

Инцидент Inside 01.12 доказал три узких дефекта, не меняющих R088. FINAM вернул точный старый SLTP после cancel ACK как `DISABLED, active=false`; это документированный терминальный статус в `TradingSystemLab/stage8_robot/account_cleanliness.py`. Verifier Protect3 принимал только `CANCELLED/CANCELED` и остановил переход до нового POST. Patch №12 `pg10-3-protect3-halt-reconcile-20261201.patch` и обновлённый `r070_linked_sltp.py` принимают `DISABLED` только в этом post-ACK контексте при неизменной позиции, exact old ID/symbol/kind/side и отсутствии конфликтующих активных заявок. Omitted order, active=true, неверная сторона/объём и unknown read-back остаются HALT без blind POST.

DERIVED worker сначала выполняет GET-only наблюдение и durable-only flat cleanup брокерски закрытых позиций, затем ownership/protection checks. При настоящем аварийном durable `execution_halt` cancel-after-flat, initial protection POST, входы и exits запрещены. Единственное исключение — безопасное завершение уже начатого ENTRY с ожидаемым `UNKNOWN_POST_REQUIRE_BROKER_RECONCILIATION`: текущий entry должен иметь ACK/PARTIAL_FILL/FILL, broker order ID и собственный account-bound submission checkpoint; worker и transport независимо подтверждают order-linked fills, ownership, позицию и объём. Это не разрешает новый/повторный ENTRY, exit, cancel или Protect3 POST. Временный checkpoint очищается только существующим `observe_protected_entry()` после read-back активной 100% защиты; настоящий HALT не снимается.

No-active FLAT cleanup остаётся доступен, но transport повторно проверяет snapshot. Активная SLTP при HALT либо любая активная non-SLTP/REGULAR заявка инструмента при frozen-exit дают WAIT без cancel, marker write или освобождения резерва. Изменение позиции, FILLED REGULAR с новой позицией и ошибка/UNKNOWN повторного GET cleanup не разрешают. После CANCELLED/terminal и подтверждённого FLAT без активных заявок существующий cleanup допустим и идемпотентен.

Точный ручной SLTP может быть принят существующим transition record без брокерских writes; исходный model-derived `new_wire` сохраняется, фактический `operator_wire` поддерживает 100% PERCENT либо полный VALUE coverage. Ownership принятой защиты связывается по уже проверенному exact broker ID независимо от пустого или непустого operator client ID. Некорректный/неполный/конфликтующий SLTP не принимается.

При естественном FLAT ещё не принятого IMOEXF worker использует существующий no-active transport только для `flat_cleanup` и `_close_flat()` без ретроактивного adopt или изменения entry/fill/R070 истории. Уже существующий cleanup marker после crash позволяет ровно один раз завершить освобождение резерва; повторные циклы не перезаписывают marker/историю, а резерв открытой позиции сохраняется. Это делает выбранный CC-first → естественный FLAT → существующий FLAT-only installer технически возможным без нового установочного режима; открытые позиции по-прежнему не проходят gate. Процедура и условия STOP — [CC-08](../ControlCenter/docs/V20_CC08_OPERATIONS.md).

CC cycle-code contract согласован до 100 символов в history и receiver. Код `HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR` (49) остаётся неизменным, классифицируется `FAULT`, сохраняется в `last_error_code` и не блокирует общий snapshot. Известные `CC02_*` причины передаются wrapper как ограниченные литералы без произвольного stderr. Scheduler и fail-closed all-three collect не меняются.

Canonical LF DERIVED BASE+12: `finam_live.py=bbfe328ad4022efba9ce1a95a8b8b5dfcbcbded5`, `finam_execution.py=40ebb639cb012700e5d347ceb74fb6e2404c9607`; `r070_linked_sltp.py=4cffa8bb8dae684bb89e3f296fad24dc03042fdb`; patch №12 `d8590b3cd2ab3b6d153167d3f60b403b82bee5e7`. Полный package и CC pins — [manifest](V20-08/pg10-2-release-manifest.json). Сигналы, риск, капитал, TP6/Protect3/HOLD5 уровни, EXT2 OFF, H1 и IntradayLab не изменены. Это SOURCE/DERIVED candidate, не INSTALLED и не LIVE PASS. Будущий reconcile и установка — только по [CC-08 runbook](../ControlCenter/docs/V20_CC08_OPERATIONS.md) после отдельных разрешений владельца.


## PG10.4 SOURCE candidate addendum — 03.12.2026

**OBV overnight root cause and narrow Protect3 fix, NOT INSTALLED.** FINAM M15 для boundary `2026-12-03 07:00 МСК` содержит previous completed `2026-12-02 23:45 МСК` с OHLC `9822.3/9823.7/9790.0/9790.0`, Volume `1441`, и current witnessed Open `2026-12-03 07:00 МСК = 9818.5`. Бара `06:45` нет: интервал `23:45→07:00` является штатной границей торговых сессий. Frozen `broken()` возвращает `False` для такого перехода даты/session, то есть не классифицирует его как неизвестную M15-дыру. BASE+12 `review_r070_protect3_m15_boundary()` тем не менее требовал `last_open+15m==boundary` и создавал `R070_PROTECT3_COMPLETED_M15_NOT_ADJACENT`, после чего outer loop защёлкивал kill switch HALTED. Это не доказательство задержки FINAM или повреждения ряда.

`r070_linked_sltp.py` теперь возвращает `SESSION_BOUNDARY_NO_CHANGE` только для frozen-переходов: `23:45→07:00` на следующие сутки либо пятница→понедельник, а также уже документированных `18:30→19:00`, `18:30→19:15`, `13:45→14:15`. При этом stale OHLC не проверяется на +3R, старый SLTP сохраняется, и никакого cancel/POST нет. Любой другой разрыв, non-overlap, повреждённый или forming ряд по-прежнему вызывает `R070_PROTECT3_COMPLETED_M15_NOT_ADJACENT` и fail-closed HALT. После следующего нормального completed M15 существующий `prepare/plan/stage` путь без изменений выполняет +3R review, ARMED/permit/position/conflict/coverage checks, cancel ACK, verify, один POST и read-back. Нового retry-loop, parallel Protect3 или state machine нет. `finam_live.py`, `finam_execution.py`, launcher, сигналы, риск, TP6/Protect3/HOLD5 и EXT2 OFF не изменены.

Новые release identities: R070 raw SHA256 `a7facc0b37742291cf7aea4760d2f7e20e8ede72ffd65df20915ad6c182e1165`, raw/filtered Git blob `2837682bac29677f69e4fb51f11a7a2ce1c93206`; прежний installed `4cffa8bb8dae684bb89e3f296fad24dc03042fdb` сохранён accepted OLD. DERIVED live `bbfe328ad4022efba9ce1a95a8b8b5dfcbcbded5`, execution `40ebb639cb012700e5d347ceb74fb6e2404c9607` и launcher `1f5394203aab6c7c23f7dac95dc1ede99c871f25` неизменны. Package: 26 files, deterministic local ZIP SHA256 `e9000647ebd50338450f3c47e8e430e5a9cb385a0b60e04076678e7c19a06918` до exact-head CI artifact attestation.

Sanitized regression `test_r070_overnight_session.py` воспроизводит `07:00→09:45→10:00`: overnight no-change, precondition до 10:00, затем обычный +3R и ровно один replacement `SL=9802.8`, `TP=10025.3`, SL/TP `100%`, durable `PROTECTED`, read-back и отсутствие повторных writes. Отдельно проверены weekend, declared breaks, повреждённые/non-overlap gaps, отсутствие PENDING/writes при необъяснимом разрыве, другой HALT и отсутствие дубликатов при повторном boundary. DERIVED harness копирует реальный pinned frozen adapter и research dependencies во временное дерево, не подменяя их mock.

**Shallow HTTP 499:** в `2026-12-03 13:13:45 МСК` выполнялся `reader.snapshot()` — account/orders GET-only, не M15 entry boundary и не POST/cancel. Sanitized JSONL не различает, какой из двух GET вернул 499, поэтому точный subendpoint UNKNOWN; торгового unknown write outcome нет. FINAM API относит только `>=500` к `FinamServerError`, а `499` — к generic `FinamError`; snapshot retry разрешён лишь для `400/408`, outer transient whitelist его не покрывает. Немедленный fail-closed HALT корректен; кодовый фикс Shallow не требуется, нужен только отдельно разрешённый штатный recovery после preflight.

**FLAT-only install/recovery plan, NOT EXECUTED.** Перед любой будущей установкой заново подтвердить для Shallow/OBV/Inside: FINAM FLAT/0 active, Tasks Running и kill switches HALTED (Inside был остановлен владельцем вручную), `execution_halt=null`, отсутствие unresolved intents и риск-резервов, integrity/identity SQLite и установленный BASE+12. Принять exact-head CI artifact и новый R070 identity, создать штатный SQLite backup, выполнить существующий installer только после отдельного разрешения владельца; installer должен вернуть Running/HALTED без auto ARM. Затем READONLY postflight по всем трём: installed identities, свежие cycles, FINAM FLAT/0 active, durable HALT/reserves. Только после нового явного разрешения выполнить один stock `start -robot all` без restart уже Running Tasks и подтвердить ARMED 3/3, свежие cycles и FINAM FLAT/0 active. При mismatch/UNKNOWN — STOP без blind retry, broker writes, durable cleanup или ручного ARM.


## PG10.4.1 SOURCE candidate addendum — полный HALT remediation 03.12.2026

Предыдущий `4838dd3…` и artifact `e9000647…` считаются superseded. Сохранён узкий `SESSION_BOUNDARY_NO_CHANGE` из PG10.4. Добавлены две недостающие части независимого review.

**Deferred Protect3 window.** `prepare_r070_protect3_from_v20_readonly()` теперь проверяет существующее окно `10:00–18:00` до quote GET. При +3R вне окна возвращается `PROTECT3_REPLACE_WINDOW_PENDING_NO_CHANGE`, старый 100% SLTP и ARMED сохраняются, quote/cancel/POST/durable transition не выполняются. На следующем допустимом completed M15 тот же существующий review/plan/stage выполняет обычную замену. Остальные `R070_PROTECT3_PRECONDITIONS_UNVERIFIED` не подавляются: fills, position, old stop, ownership, price, permit и conflicts остаются fail-closed. Это не durable latch и не новая торговая семантика.

**GET-only FINAM HTTP 499.** Patch №13 `pg10-4-protect3-overnight-retry-20261203.patch` меняет только первичный `reader.snapshot()` в DERIVED `finam_live.py`: существующая ветка `400/408` расширена на `499`. `ARMED → FAULT_FINAM_SNAPSHOT_HTTP_499 → fresh full snapshot/reconciliation → normal cycle` не трогает kill switch. Частичный snapshot не используется, торговые действия до нового полного snapshot запрещены, действующие SLTP сохраняются. Persistent faults используют прежний 3-second cadence и остаются явными `FAULT`, без скрытого HEALTHY. POST/cancel/unknown write не получает transient reclassification и не повторяется. H1 FINAM API не изменён.

**Фактический DERIVED outer-loop evidence.** `test_pg10_4_derived_halt_recovery.py` инициализирует ARMED один раз в реальный synthetic kill-switch и использует настоящие `run()`, `_follow_existing()`, M15 reader, authorization и cancel-first transitions. Цепочка `07:00 → 09:45 → 10:00` заканчивается одним cancel и одним SLTP POST `SL=9802.8`, `TP=10025.3`, `100%/100%`, read-back и durable `PROTECTED`; повторный цикл не создаёт writes. Отдельно: account GET 499, orders GET 499 после успешного account GET, recovery без re-ARM, persistent bounded faults, HALTED без автоматического ARM, cancel/POST 499 с durable `PROTECT3_UNPROTECTED_OR_UNKNOWN` и no replay. Type-preserving doubles не подменяют `emergency_halt` или class identities.

**Release/CC compatibility.** DERIVED live `8dc980aa483846302dd5268672de33eb4d79a96c` / SHA256 `246d7b179a35c9a9b8cdce76f2337a6db59256870b6f81cb582deca8d4eb27d5`; R070 `20789c0c74878d2fcc9f28e0d53ea5b42f1190b1` / SHA256 `71ab8f5ae64122adb196abcc82571ce53e998c23022bf35aa2789beea8a4d0b5`; launcher `b4b9e2cb249075ef0e7a9b3923d6d510958f5295`; patch №13 `0ed3078a9733ab2812e31b60ca4091bee8fa4eb6`; installer `2299ce5fde7a06930786289eca4e0b4da66f30b4`. CC-07/Admin получили только необходимые V20 pin-compatibility updates `06757afeaccd7dc223b6bb5189d229cf452798f3` и `ec14b642369aa65a019558b812568562c574d89a`; их runtime-логика и UI не изменялись, installed BASE+12 сохранён accepted OLD. Package 27 files, локальный deterministic ZIP SHA256 `9126386da32f820072576399cb497b5b223d6ce6ee584c5d4e52a20aee85a73d` до exact-head CI.

**Единый FLAT-only install/rollback/ARM, NOT EXECUTED.** Перед будущей установкой обязательны FINAM FLAT/0 active 3/3, Tasks Running/HALTED 3/3, `execution_halt=null`, отсутствие unresolved intents и риск-резервов, SQLite integrity/account identity и installed BASE+12. Использовать один exact accepted artifact и существующий installer после отдельного разрешения владельца, со штатным backup и code-only rollback; installer принимает patches `1..13` и возвращает Running/HALTED без auto ARM. Postflight: identities, fresh cycles, FINAM FLAT/0 active и durable state. Затем отдельный один stock `start -robot all` без restart Running Tasks, ARMED 3/3 и фактический CC Refresh. После ARM реальные позиции проверяются на учёт и полную защиту, обязательный FLAT не требуется. При UNKNOWN или открытой неизвестной защите — STOP без blind retry и частичного ARM. Новая семисуточная точка фиксируется только после фактически успешного восстановления.


## PG10.4.2 SOURCE candidate addendum — coherent BASE+12 installed state 03.12.2026

`74cbd455…` и ZIP `9126386d…` считаются superseded. Исправлена только классификация installed state в `pg10-2-all3-cc-install.ps1` и его metadata/tests; принятый торговый код, DERIVED patches, launcher, live/execution/R070 и CC runtime не менялись.

`installed-identity` теперь различает `SHARED` исключительно data-driven из manifest: exact canonical NEW hash+SHA совпадает, и та же identity явно входит в accepted installed OLD metadata. Такой файл совместим с обеими coherent версиями, но произвольные NEW bytes никогда не становятся SHARED. `verify-installed(false)` принимает OLD/NEW/SHARED; `verify-installed(true)` принимает NEW/SHARED только после exact canonical hash+SHA validation. `identity-state` засчитывает SHARED и в OLD, и в NEW, не смешивая несовместимые launcher/live комбинации.

Фактический BASE+12: launcher `1f539420…` = OLD, live `bbfe328a…` = OLD, execution `40ebb639…` = SHARED. BASE+13: launcher `b4b9e2cb…` = NEW, live `8dc980aa…` = NEW, execution остаётся SHARED. `40ebb639…` добавлен в accepted installed OLD metadata явно как фактическая BASE+12 identity; это не общее разрешение для любого NEW файла.

Существующий `test_pg10_2_release.py` воспроизводит полный synthetic lifecycle: BASE+12 OLD → coherent backup/transaction → install NEW без external MIXED phrase → `verify-installed(true)=PASS` и `COMPLETED` → rollback без phrase → восстановлены исходные bytes и OLD → recover по тому же coherent backup. Negative witnesses: OLD launcher+NEW live=MIXED, NEW launcher+OLD live=MIXED, unknown execution=UNKNOWN/fail-closed, MIXED backup не является coherent recovery point, OLD/shared не заменяет exact NEW. Прерванные install/rollback guards не менялись.

Installer identity `65a125172285a452f7bd95c6654ad5e4572aac6d`, raw SHA256 `3e97de820c5ce013c7dd4c7207bb5a30134b3919105bfadda4fb299b29c2c403`. Package 27 files, локальный deterministic ZIP SHA256 `14f06dcea993c1108efbdb0a07b69b9ca329bc6b9e805c5129d81b0555b04da5` до exact-head CI. Merge/install/rollback/recover на LIVE, Tasks, ARM/HALT и FINAM writes не выполнялись.


## PG10.4.3 SOURCE candidate addendum — совместимая операционная история при rollback/recover 03.12.2026

Follow-up от MAIN `4c3cbe486273009286bd7bbfcd096c54799150dc`; прежний ZIP `14f06dcea993c1108efbdb0a07b69b9ca329bc6b9e805c5129d81b0555b04da5` superseded. Торговый BASE+13, DERIVED patches 1..13, launcher/live/execution/R070 и CC runtime не меняются.

**Причина ложной блокировки.** `assert-restore-compatible` считал любые CC07 request/release-history, control-audit/archive и V20 logs/archive несовместимыми с rollback/recover. Наличие истории не различало завершённые и незавершённые операции. При этом `restore-targets` восстанавливает только manifest install targets, а SQLite, durable state, requests, release history, active logs и archives не входят в restore set.

**Доказанная совместимость.** Между BASE+12 и BASE+13 `ControlCenter/v20_admin_control.py` и `controller/cc07-v20-operator.ps1` изменились только pins launcher/controller. Request/release schemas, `recovery_status()`, audit writer и `deployment/v20_jsonl_history.py` одинаковы. Patch №13 не меняет запись live-m15. Следовательно, завершённые записи и корректные архивы обеих дат сохраняют формат при возврате code bytes.

**Контракт.** Удалены blanket-запреты по наличию файлов. После `enter-command-quiescence` существующий `recovery_status()` обязан вернуть `RECOVERY_CLEAR`, а существующий `archives(verify=True)` — принять CC control-audit и все три V20 archive sets. Pending/interrupted/UNKNOWN/corrupt requests, invalid archives и прежние MIXED/UNKNOWN code states блокируют restore; используется существующий forward `-mode install` с той же transaction/BackupRoot. Rollback/recover не удаляет и не перезаписывает SQLite, durable state, журналы, архивы и command history; новые штатные HALTED cycles после запуска workers являются append-only эксплуатационной историей, не восстановлением старого содержимого.

**P2 review remediation.** Archive parser загружается из exact verified package copy, а не из optional installed `v20_jsonl_history.py` (`allow_absent=true`). Поэтому rollback может удалить NEW optional module, а последующий recover при его отсутствии продолжает READONLY validation. Отдельный OLD без module→NEW→rollback без module→recover без module regression завершился OLD/`verify-installed(false)=PASS`. Прежний HEAD `f22c8be1…` и ZIP `daaa9ba247c11a679d83b6645b8df6709fdc388942aa132a1b4a8482fe2feea0` superseded.

Существующий full-path synthetic harness подтверждает BASE+12→BASE+13→rollback→recover с preexisting и newly appended записями во всех категориях, byte-preservation SQLite/switches/request/release/audit/archives и fail-closed negative witnesses. Отдельные installer/release regressions **7/7 PASS** без повторного ручного запуска принятого торгового suite. Installer Git blob `d4a00e113c7366d4ac86bb279102b2b165351245`, raw SHA256 `1ac50805086ac9e0d9340607f9b41736bb49385645da885b144308d3d7162928`; package 27 files, локальный deterministic ZIP SHA256 `0c12b3fdf05409c65760a5a1a1be19c0b3d6acd2ebbe5bd1ba9685a420a508f3` до exact-head CI. Merge/install/rollback/recover на LIVE, Tasks, ARM/HALT и FINAM writes не выполнялись.


## PG10.4.4 SOURCE candidate addendum — backup-aware restore и финальная quiescence проверка 03.12.2026

Прежний HEAD `96d60cc3…` и ZIP `0c12b3fd…` superseded. Изменяются только installer, его manifest/regressions и документация; торговый BASE+13, patches 1..13 и CC runtime не меняются.

**Восстанавливаемые identities.** `assert-restore-compatible(backup)` использует verified backup records и отдельный manifest `restore_history_compatible_raw`: Admin BASE+12 `7d324a3fdec616e6050aed3a7d3b5c24ee9f9c8f` и BASE+13 `ec14b642369aa65a019558b812568562c574d89a`, Exporter `ce373412c1f569ff96c7f3b6ad3d756f13d8ecb2`, History `dc4fe4c95bac9eb3485e1c17684a95e80a93e7ae`. Весь accepted_installed_filtered не означает history compatibility. Historical Admin `ef2fa2cd…` не имеет `recovery_status()`, Exporter `969d9cef…` не поддерживает archive history: с историей restore отклоняется, без истории прежний code-only rollback/recover разрешён. History absent с archives отклоняется; без archives допускается существующий optional-absent restore. Parser загружается из verified package copy, но это не заменяет проверку восстанавливаемых identities.

**Финальная гонка закрыта.** Ранняя проверка выполняется под command mutex. После неё: `stop-cc → stop-all → final assert-restore-compatible(backup) → broker gate → restore-targets`. Это обнаруживает prepared/release, созданные CC submit до controller mutex между ранней проверкой и остановкой. При финальном отказе restore не вызывается, code/backup/transaction не изменяются, остановленный контур сохраняется fail-closed.

Existing full-path harness доказывает BASE+12/BASE+13 с preexisting/new history, historical Admin/Exporter с историей и без, optional archive matrix, injected final pending, byte-preservation и нулевой restore call при отказах. Отдельные installer/release regressions **7/7 PASS** без ручного повторения принятого торгового suite. Installer Git blob `ae94eac511116da5ca599035571cb94850f64235`, raw SHA256 `177ad119bd14ae3b7ad8df35be1357ff2637af576e8828ce926b4232441f02b1`; package 27 files, локальный deterministic ZIP SHA256 `8540a094fefd8d27350ea365737630c9d72fe0108cf989fe7124242671b58266` до exact-head CI. Merge/install/rollback/recover на LIVE, Tasks, ARM/HALT и FINAM writes не выполнялись.


## PG10.4.6 SOURCE candidate addendum — подтверждённый Friday→Saturday переход 05.12.2026

**Incident и ограничение frozen evidence.** Узкий FINAM GET-only для GLDRUBF boundary `2026-12-05 10:00 МСК` вернул current Open `10130.0`, последнюю completed-свечу `2026-12-04 23:45 МСК` и предыдущую `23:30 МСК`. Это воспроизводит `R070_PROTECT3_COMPLETED_M15_NOT_ADJACENT` на installed BASE+13. `known_m15_gap()` через `frozen_adapter.broken()` не является подтверждением биржевого календаря: `broken()` возвращает `False` при смене даты/session независимо от полноты внешнего calendar proof.

**Поиск существующего authority.** H1 `FinamAPI.schedule()` и `production_history.py` проверяют текущий торговый день для H1 history. В существующий R070 boundary call path такое расписание не передаётся; его использование потребовало бы нового GET и изменения архитектуры, а текущий response не подтверждает исторический Friday boundary. Offline EXT2 `_require_continuous_trading_sessions()` требует от caller отдельно подтверждённый `verified_open_days`, которого у данного R070 пути нет. Поэтому готовый применимый механизм отсутствует; новый календарный модуль не создаётся и `frozen_adapter` не меняется.

**Минимальный контракт.** `_documented_session_gap()` дополнительно принимает только переход с `days==1`, `previous.weekday()==Friday`, `current.weekday()==Saturday` и точной парой `23:45→10:00`. Существующий `known_m15_gap` остаётся дополнительным veto, но не служит положительным основанием. Другие weekdays, число суток, `09:45`, `10:15` и прочие неподтверждённые интервалы продолжают вызывать `NOT_ADJACENT`. Stale OHLC не оценивается на +3R; старый SLTP, ARMED/HALTED, permit, position/coverage, cancel-first, HOLD5 и durable gates не изменены.

**Доказательства.** До изменения фактический positive review и полный Saturday outer-loop падали на BASE+13; после изменения оба PASS. Outer-loop использует настоящие DERIVED `run()`, `_follow_existing()` и M15 reader: сохраняется ARMED, выполняется только bars GET, отсутствуют quote GET, cancel/POST и durable writes; итог — штатный `WEEKEND_NO_NEW_ENTRIES`. Отрицательные weekday/time/date witnesses остаются fail-closed. Локально DERIVED release **8/8 PASS**, nested incident **39/39**, связанные R070/M15 **57 PASS/4 historical staged skips**.

R070 candidate identity: raw Git blob `14ee4810ab031baef8a99b9d99cf078839274222`, raw SHA256 `e89e9af8d5904334103f6cbc1c337b5097a5f4e9d1d17e474953f5103e80c29d`; installed BASE+13 `20789c0c74878d2fcc9f28e0d53ea5b42f1190b1` сохранён accepted OLD. DERIVED live/execution, patches 1..13, launcher, installer и CC runtime не изменены. Это SOURCE candidate, не INSTALLED/LIVE result; Merge/install/restart/recovery/ARM/HALT/Tasks/FINAM writes не выполнялись и требуют отдельных решений.

## BASE+14 release designation и штатный установочный пакет — 05.12.2026

**MAIN и наследование.** Принятый PR #646 MERGED как `54589079e89828eb8bb656f1a7de9018c842eaeb`; accepted code HEAD `2e8a478bc34995b27b4a022a8d42808005b3b87e`, exact-head CI run `47507190274` PASS. Владелец назначил этому результату имя **BASE+14**. Это обозначение релиза, а не новый ordered patch: `ordered_patches` остаются строго `1..13`, patch №14 не создаётся. Предыдущий PG10.4.6 addendum сохраняется как история SOURCE-подготовки.

**Неизменная цепочка identities.** DERIVED live `8dc980aa483846302dd5268672de33eb4d79a96c`, execution `40ebb639cb012700e5d347ceb74fb6e2404c9607`, launcher `b4b9e2cb249075ef0e7a9b3923d6d510958f5295`; R070 BASE+14 `14ee4810ab031baef8a99b9d99cf078839274222` / raw SHA256 `e89e9af8d5904334103f6cbc1c337b5097a5f4e9d1d17e474953f5103e80c29d`, installed BASE+13 R070 `20789c0c74878d2fcc9f28e0d53ea5b42f1190b1` сохранён accepted OLD. Installer остаётся `ae94eac511116da5ca599035571cb94850f64235` / raw SHA256 `177ad119bd14ae3b7ad8df35be1357ff2637af576e8828ce926b4232441f02b1`; изменять его не потребовалось. Manifest и installer в follow-up ограничены документацией и не меняются.

**Пакет.** Использован уже собранный exact-head CI artifact `pg10-2-release-47507190274-1`, без повторной сборки или повторения принятого test suite. ZIP SHA256 `25b6dbf235583cb3f4591244117a3dbcad6131928996ad9d1849626521daa6e4` совпал с `SHA256SUMS.txt`; ZIP integrity PASS. Extracted package находится в `C:\V20Lab\pretrade-08\base14-release-47507190274\package`, содержит 27 файлов. Все raw SHA256/raw Git blob/filtered Git blob и порядок patches `1..13` сверены с внутренним manifest; его SHA256 `93a793e32c9dcaaada4e87dc8069bb8efbe0e7c29e3922d0698f0439915ca3bc`. Standalone evidence manifest имеет CRLF-форму того же JSON и совпадает после канонической LF нормализации.

**Следующие gates, NOT_RUN.** Владелец закроет OBV вручную. Только после его подтверждения выполняется свежий preflight: FINAM READONLY FLAT/0 active 3/3, отсутствие оставшихся заявок и остальные существующие Task/switch/SQLite/intent/reserve/identity/recovery gates. Установка с помощью этого же проверенного installer и последующий ARM требуют отдельных разрешений владельца. До этого FINAM preflight, install, restart/recovery, ARM/HALT, Tasks и FINAM writes не выполняются; фактический LIVE остаётся BASE+13.

## BASE+15 и BASE+16 — принятые технические изменения (08–09.12.2026)

- **BASE+15 ([PR #654](https://github.com/alkospacer123/market-pattern-discovery/pull/654)):** корректное отрицательное FINAM `available_cash` сохраняется в snapshot; в существующем sizing ёмкость становится нулевой, новые входы отклоняются штатным capacity refusal без HALT, сопровождение позиций сохраняется. Malformed finance и отрицательные ГО по-прежнему HALT. START уже Running/HALTED допускает защищённые позиции только после существующей согласованной SQLite↔FINAM reconciliation, проверки ownership, 100% SLTP/Protect3, риска, отсутствия durable HALT/unknown/unfinished operations и повторной проверки generation/durable state под общим lock. Для остановленного Task stock START требует FINAM FLAT/0 active до запуска; install, restart и recover сохраняют FLAT-only gates. Ordered patch stack — 1..14.
- **BASE+16 ([PR #659](https://github.com/alkospacer123/market-pattern-discovery/pull/659)):** общий launcher `V20-08/pg10-2-v20-08-live-launch.ps1` сохраняет фактический ненулевой exit code и доступные безопасные UTC/robot/HOLD/reason в отдельном `robots/{shallow,obv,inside}/logs/worker-exit.jsonl` (до 1 MiB на робота). Брокерские сырые данные, account ID и секреты не сохраняются; сбой записи не маскирует ненулевой exit. Это диагностика завершения, не автоматический restart и не устранение неизвестной ночной первопричины Inside. При внезапном прекращении самого launcher запись не гарантирована. DERIVED live/execution и patches 1..14 не изменены; CC pins согласованы.

Установка обеих версий зафиксирована в [JOURNAL](JOURNAL.md). Приёмка BASE+16 — [PR #660](https://github.com/alkospacer123/market-pattern-discovery/pull/660). Точные SHA, backup, CI и LIVE-срезы сохраняются там и в manifest, а не дублируются в этой карте. Замороженные сигналы, торговые параметры, риск, TP6/Protect3/HOLD5 и EXT2 OFF не изменены. Действующие gates и отдельные разрешения владельца сохраняются.

## BASE+17 — одновременное чтение и запись журнала циклов

В [PR #673](https://github.com/alkospacer123/market-pattern-discovery/pull/673) исправлен воспроизведённый на Intel конфликт доступа к файлу. Операторский скрипт открывает активный журнал для чтения с `FileShare.ReadWrite`. Пока оператор читает журнал, робот может дописывать события.

Для Shallow, OBV и Inside [патч 15](V20-08/pg10-7-base17-log-sharing-20261211.patch) использует одну функцию `_append_live_cycle_event` при успешном и аварийном завершении цикла. Если при открытии файла возникает `PermissionError`, функция делает до 20 повторных попыток с паузой 100 мс. Саму запись и торговый цикл она не повторяет. При исчерпании попыток или ошибке записи исключение передаётся дальше. Автоматический перезапуск не добавлен.

При остановке OBV 11.12 журнал `worker-exit.jsonl` зафиксировал `PermissionError` без пути к файлу. Связь того инцидента с воспроизведённым конфликтом остаётся гипотезой. Торговая логика R088, риск, SLTP и Kill Switch сохранены.

## Поставка и восстановление PG10.2

**Как найти исполняемую версию.** Сопоставь принятый commit, проверенный HEAD и ZIP с [манифестом](V20-08/pg10-2-release-manifest.json) этой поставки. Для BASE+17 используй все 15 записей `ordered_patches` в указанном порядке. Исторические названия ролей и номер BASE не задают число патчей. Для воспроизведения см. [сборку и тесты поставки](v20_runtime/tests/test_pg10_2_release.py) и [Windows CI](../.github/workflows/v20-08-live-windows.yml). Различай SHA256 байтов, Git blob и результат фильтрации по `hash_semantics`.

- В ZIP путь файла задаёт `package_path`. [Установщик](V20-08/pg10-2-all3-cc-install.ps1) определяет цель по `install` и `source_path`. В частности, [pg10-2-v20-08-live-launch.ps1](V20-08/pg10-2-v20-08-live-launch.ps1) попадает на Intel как `C:\V20Lab\pretrade-08\live-08\v20-08-live-launch.ps1`. Рядом находится [оператор](V20-08/v20-08-live-operator.ps1).
- Проверь действие Task, launcher, зависимости и запуск модуля `V20_TradingSystem_M15.v20_runtime.finam_live`. Сверяй экземпляры `finam_live.py`, `finam_execution.py`, `r070_linked_sltp.py` в `C:\V20Lab\pretrade-08\live-runtime-08\V20_TradingSystem_M15\v20_runtime` с поставкой. Файлы Git до сборки и файлы на диске сами по себе не доказывают, что загружено процессом.

**Выбор операции.** Для изменения установки нужны отдельное решение владельца, проверенные условия COC, точный пакет и совместимый план отката. Режимы изменения доступны на целевом Intel с правами администратора. Сначала проверь [ограничения транзакции в STATUS](STATUS.md). Для резервной копии от 11.12 штатное восстановление заблокировано.

1. `check` выполняй из проверенного пакета с корнем распаковки в `PackageRoot`. Он сверяет пакет, допустимые версии файлов, задачи и переключатели. Принимает известные старые и новые файлы. Обращения к FINAM нет.
2. Перед новой установкой проверь HALTED 3/3, отдельно FINAM READONLY FLAT по всем трём счетам, отсутствие активных заявок, незавершённых команд и неизвестных результатов. Подготовь новый `BackupRoot`. Не используй каталог предыдущей транзакции для новой установки. Штатный `install` создаёт резервные копии, заменяет файлы и возвращает процессы в Running/HALTED. Проверяй реальные результаты для V20 и CC.
3. При прерывании сохрани пакет, `transaction.json`, `backup.json` и копии. Определи последний выполненный шаг. Для согласованного продолжения вперёд используй тот же пакет и BackupRoot в режиме `install`. Для возврата к исходному коду после прерывания предназначен `recover`, после COMPLETED — `rollback`. Не повторяй команду вслепую.
4. Для обоих способов возврата обязательны `coherent_before=true`, совпадение пакета, копии и транзакции, известные файлы, HALTED, подтверждённый FLAT и совместимая история. Незавершённое разрешение CC в `cc07-requests` блокирует возврат. Не удаляй его вручную. Восстанавливается только код. SQLite, намерения, история разрешений и журналы сохраняются.
5. [#684](https://github.com/alkospacer123/market-pattern-discovery/pull/684) проверяет прежний launcher вместе с точной парой модулей, включая общие версии. Неизвестные файлы блокируют замену. При MIXED остановись до независимой внешней проверки FINAM READONLY FLAT для конкретной транзакции. Такое подтверждение не исправляет `coherent_before=false` и не разрешает обход ограничений.
6. После разрешённого изменения сверь файлы, реально запущенные процессы, свежие циклы, переключатели, состояние CC и необходимый READONLY-контроль брокера. Автоматического ARM нет. Для восстановления торговли нужны отдельные полномочия, проверка durable-состояния и брокерской защиты по COC-V20-RESTART, затем контроль после ARM.

**Команды оператора.** `stop` запрещает новые входы, оставляя worker работающим. Для `start` при остановленной задаче и для `restart` нужен подтверждённый FLAT без активных заявок. При работающей задаче в HALTED штатный ARM проверяет собственные условия BROKER_CLEAN или BROKER_PROTECTED. При открытой позиции сохрани управление и подтверди защиту 100% фактического объёма. Не заменяй проверку SLTP локальным `healthy=True`.
