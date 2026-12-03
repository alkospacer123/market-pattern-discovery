# V20 START HERE — GPT / Kimi Chat / Kimi Code (аудит 22.11.2026)

**27.11.2026: FULL_PARITY_OWNER_ADMITTED.** Допуск и границы — Roadmap/Recovery STATUS. Общие COC и разрешения на операции неизменны.

**SOURCE checkpoint 22.11.2026**: `market-pattern-discovery/main` = `0e569be6cb3c7cce1f7224e7f1fef6be38f6ba52` (Merge #591). Исторический срез сохранён. **Исторический PG10.6.4 checkpoint:** MAIN #625 `3114709689e5067dd87e63c3cc6acf6ae71deaad`; Intel NEW identities 11/11 и LIVE_ARMED_3_OF_3 от `2026-11-28T21:52:42.438847Z`. Действующие installed identities, backups и PG10.7 — [STATUS](STATUS.md) и [JOURNAL](JOURNAL.md); актуальный patch stack — [release manifest](V20-08/pg10-2-release-manifest.json), CC/recovery/autostart — [CC SOURCE MAP](../ControlCenter/docs/V20_START_HERE_SOURCE_MAP.md). Не переносить датированный LIVE срез на новое время без свежей сверки.

## Действующий рабочий маршрут — 27.11.2026

Начинай с [STATUS](STATUS.md), релевантного [JOURNAL](JOURNAL.md), общего/профильного AGENTS и применимого COC, заново разреши MAIN. Далее только необходимые release/паспорт, source map, test evidence и runbook. Полный перечень ниже — навигация, не обязательная загрузка всех документов каждый раз.

1. [Общий AGENTS](../AGENTS.md) → [реестр полномочий документации](../recovery/DOCUMENTATION_AUTHORITY_2026-11-22.md) → [паспорт V20](../recovery/PROJECT_PASSPORT_V20.md). Общие полномочия и границы.
2. [Проектный AGENTS](AGENTS.md) → [R088 LIVE release от 20.11](V20-08/LIVE_RELEASE_R088_20261120_RU.md). Выбранные правила, физическое **датированное** подтверждение, девять patch names и ограничения.
3. [R088 ARCHITECTURE / SOURCE MAP / RISK / SAFETY](R088_ARCHITECTURE_AND_SAFETY_20261122.md). Операционный код, два связанных Git Python-модуля, SQLite/H1/M15, предохранители, CC-07/CC-08.
4. [R088 TEST / REPRODUCIBILITY / EXAM](R088_OFFLINE_EXAM_20261122.md). Offline-only команды, датированные ожидаемые Git blob SHA и отрицательные тесты; исторический протокол экзамена, применять только нужные проверяемые тесты, не повторять квалификацию.
5. [Инвентаризация документации и находки](V20_DOCUMENTATION_AUDIT_20261122.md). Для каждого сохранённого Markdown — `CURRENT`, `HISTORICAL`, `RESEARCH`, `SOURCE_EVIDENCE`, `SUPERSEDED` или `UNKNOWN`. Исторические материалы не переписываются.
6. Только при конкретном вопросе: [операторский runbook V20-08.5](V20-08/RUNBOOK_08_5_RU.md), [исторический этапный Roadmap](docs/ROADMAP_DETAILED_RU.md), [исходный frozen-сигнальный SOURCE_MAP 22.10](V20-04/SOURCE_MAP.md) и датированные R070/R088 исследования. Старые названия `CURRENT`, `Draft`, `TIME3`, `EXT2 ON`, `LIVE OFF` в них **не** задают R088.

## Разделять состояния (строго)

| Состояние | Что доказывает | Чего НЕ доказывает |
| --- | --- | --- |
| `MAIN` | Принятый GitHub commit, его базовые файлы, патчи, документы | Что конкретный blob установлен на Intel |
| `SOURCE` | Исходные bytes на pinned ref | DERIVED/установку |
| `DERIVED` | Реальный результат ordered patches/build и provenance | Установку/LIVE |
| `INSTALLED` | Подтверждение локального SHA и результата установщика на определённую дату | Текущий ARMED, FINAM баланс, SLTP |
| `LIVE` | **Только свежая** сверка Tasks, kill switches, FINAM позиций/заявок/защит | Не выводится из CI, Git, истории PR или Streamlit heartbeat |
| `RESEARCH` | Описательная/offline проверка на использованной истории | Новый untouched TRUE OOS или торговый допуск |
| `ARCHIVE` | Сохранённый протокол/скрипт/SHA старого этапа | Текущая разрешённая модель или возможность автономного восстановления |

**Датированный LIVE checkpoint PG10.6.3:** `2026-11-28T21:52:42.438847Z` — START EXECUTED/ARMED/Tasks Running/Heartbeat HEALTHY 3/3, свежие PASS cycles, durable NONE, FINAM GET-only FLAT и RECOVERY_CLEAR. Это не постоянная телеметрия и не доказательство будущих брокерских SLTP; перед новыми операциями требуется свежая сверка.

## Утверждённое ядро, в одну строку

**Shallow + OBV + Inside / N4 / M15 / Market NEXT_OPEN / SL 2×ATR14 Wilder / риск 1,5% и номинальный cap 6% на счёт / распределение капитала 60/30/45 / TP6 / Protect3 (+3R → SL +1R после завершённой M15) / HOLD5 (выход на первом подтверждённом Open шестой наблюдаемой сессии) / EXT2 OFF / выходные: новые входы OFF.** Замороженные сигналы не менять. 60/30/45 — утверждённая модель распределения, не свидетельство текущих денежных остатков FINAM.

## Правило для двух Kimi

**Kimi Chat:** читать документацию, находить верные пути/SHA, отличать historical от LIVE, не объявлять статус без источника, не делать Git/LIVE-операций от лица оператора.

**Kimi Code:** основная инженерная среда, включая согласованные штатные рабочие области Intel по Windows policy; рабочий каталог не OS sandbox. Только разрешённые scope/runner/операции; offline tests на pinned disposable checkout, `git apply --check`, mock/unit без FINAM, logs/diff. Подключение не доказывает OS isolation и не разрешает production. Запись, Merge, deploy, ARM/HALT и LIVE — только по отдельным полномочиям и контракту.

**2025–2026 уже исследованы для V20/TRL и не являются untouched TRUE OOS**. Оценки PF из этого периода нельзя выдавать за независимую будущую валидацию. Защита ZERO LOOK-AHEAD остаётся обязательной.

## История GitHub (фактическая, не «Draft» по старому тексту)

PR [#567](https://github.com/alkospacer123/market-pattern-discovery/pull/567), [#574](https://github.com/alkospacer123/market-pattern-discovery/pull/574), [#575](https://github.com/alkospacer123/market-pattern-discovery/pull/575) — **MERGED**, последовательность сохранена; Stage I [#583](https://github.com/alkospacer123/market-pattern-discovery/pull/583), #585–#589, #591 — **MERGED**. [#590](https://github.com/alkospacer123/market-pattern-discovery/pull/590) — **CLOSED without Merge**, H1 audit-only dependency сохранена. Это история принятия источников, не разрешение торговать.

**Перед любыми последующими действиями заново прочитать `main`, перепроверить SHA и не переносить эти статусные выводы на новую дату без доказательств.**

## Critical Operations Contract — обязательный hazard-слой

После source map и R088 release читай [Critical Operations Contract](../recovery/CRITICAL_OPERATIONS_CONTRACT.md). Для ARMED/HALTED, Protect3 и HOLD5 используй его `COC-V20-*` IDs вместе с фактическим BASE + ordered patches. Контракт не заменяет DERIVED/INSTALLED/LIVE проверки и не разрешает операции. Single-trial и основной R088 LIVE path не смешивать.
