> **Рабочий маршрут V20.** Зафиксируй актуальный main и рабочий ref/PR. На согласованном срезе примени [общий AGENTS](../AGENTS.md) и этот профиль, прочитай [STATUS](STATUS.md) и только последние относящиеся к задаче записи [JOURNAL](JOURNAL.md). Для выбора источников используй [паспорт](../recovery/PROJECT_PASSPORT_V20.md) и [Start Here](KIMI_START_HERE_R088.md). Критические операции подчиняются COC.

# V20_TradingSystem_M15 — LIVE сопровождение и исследовательские ограничения

Для продолжения используй последнюю подтверждённую точку и открытые ограничения. При изменении фактов обнови STATUS на месте, значимый результат или остановку запиши один раз в JOURNAL по [общим правилам](../AGENTS.md#преемственность-работы-gpt--kimi). Состояние LIVE подтверждай свежей диагностикой.

Замороженные правила задаёт [контракт R088, §3](V20-08/LIVE_RELEASE_R088_20261120_RU.md). Для выбора версии сверяй [манифест поставки](V20-08/pg10-2-release-manifest.json) с подтверждённой установкой. Не объявляй CC или ARMED исправными без фактических свидетельств. Merge не даёт разрешения запускать торговлю.

## Исследовательские границы V20

1. Для проекта **V20_TradingSystem_M15** календарные 2025 и 2026 **не являются закрытым TRUE OOS**. Они входят вместе с 2018–2024 в доступную историю для **описательной READONLY-аналитики рыночной пригодности, raw-сигналов и ретроспективных причинных по времени карточек**. Для воспроизведения исторических исследований H1 и M15 сохраняются их собственные разбиения.
2. **ZERO LOOK-AHEAD остаётся обязательным.** В расчёте на дату T допускаются только свечи, сигналы и горизонты, полностью завершившиеся до T. При тестировании предупреждений за 2019 год недопустимо использовать ориентиры, рассчитанные из 2023–2026, как будто их знали в 2019-м. 2026 — неполный YTD по дате имеющегося архива; не интерполировать.
3. Все годы, использованные при исследовании показателей/порогов, считаются **исследовательской историей, а не независимым OOS-доказательством**. Не объявлять ранжирование/вердикты валидированными на этой же истории. Frozen V20 три стратегии, N4, M15, NEXT_OPEN, 2×ATR14 Wilder, TP6, Protect3, HOLD5 (выход на Open шестой наблюдаемой сессии), риск 1,5%/6%, EXT2 OFF и независимые FINAM-счета не изменять. Историческое TIME3 остаётся только эталоном предыдущих исследований.
4. Нет самовольной оптимизации стратегий или PF, включения новых фильтров, изменения H1/старой IntradayLab M15, торговых операций или включения LIVE без полномочий и подтверждённого FINAM состояния. Разрешено точечное сопровождение уже действующей V20 с резервной копией, единственной достаточной проверкой и откатом. Утверждённые 8 этапов и 24 подэтапа сохраняются в [истории разработки](docs/ROADMAP_DETAILED_RU.md). Текущая очередь сопровождения определяется [общим планом](../ROADMAP.md) и профильным STATUS.

## Critical Operations Contract

Перед анализом ENTRY, INITIAL_SLTP, Protect3, HOLD5, cancel-after-flat или reconciliation применяй [единый контракт](../recovery/CRITICAL_OPERATIONS_CONTRACT.md), особенно `COC-V20-*`. Восстанавливай фактический BASE→DERIVED path и собственные gates каждой операции. Не выводи разрешение или запрет из одного ARMED/HALTED, не смешивай switch HALTED с durable `execution_halt`; расхождение SOURCE и матрицы — `SOURCE_DRIFT`/STOP.

**Решение владельца 26.11.2026:** сохранить сигналы и R088 60/30/45 + TP6 + Protect3 + HOLD5, EXT2 OFF, Market NEXT_OPEN. После 1–2 месяцев фактической торговой статистики рассмотреть лимитные входы, без автоматической смены. Фактическая установка пакетов — по [STATUS](STATUS.md) и [JOURNAL](JOURNAL.md); любые новые пакеты Shallow/OBV/Inside требуют installed identities, SHA/pins, offline regressions, backup/rollback и отдельного разрешения на установку, READONLY postflight. Не менять торговую логику или ARM ради квалификации.

## Действующие дополнительные инженерные инварианты (27.11.2026)

- Восстанавливай launcher → entrypoint → BASE/DERIVED → imports/calls, проверяй единственность module/class identity (`__main__` vs canonical import). H1/M15 зависимости не удалять без доказательств.
- Проверяй завершённые M15, OHLCV, instrument/grid/timezone/gaps и свежую наблюдаемую broker boundary NEXT_OPEN; не подставляй историческую цену и не отправляй поздний вход. Gates новых входов не заменяют gates сопровождения.
- Partial fill: своевременная защита фактического объёма, linked SLTP только по полному order-linked evidence; не отменять stop ради VWAP. Protect3 ARMED/permit/release и прочие gates до cancel; возможный незащищённый интервал — STOP/эскалация по COC.
- SQLite snapshot штатным backup API, integrity/identity/schema, совместимость миграции/rollback; не копировать открытую БД как файл. Проверять crash windows вокруг durable transitions/внешних вызовов; Task Running/CC HEALTHY не доказывают broker protection.
- Исправление: достижимость целевого gate, BASE failure/DERIVED pass, positive/negative witnesses, reason/side-effect budget, fake broker/disposable runner без реальных endpoints/secrets. Одна достаточная проверка не равна одному тесту.
- Перед отдельно разрешённой установкой — все три робота, SHA/launcher/deps, backup/compatible rollback и broker preflight; после — ограниченный READONLY postflight, не пробная сделка/автоматический ARM.

- Для incident trace сопоставляй robot/account/instrument/side/qty/time: signal → reservation/quota → intent/pre-write checkpoint → broker order/fills → position/SLTP. Durable intent ≠ broker order; ACK ≠ fill; fill ≠ active SLTP. Не выводить отмену из исчезновения заявки без требуемого broker status.
- При изменении позиции заново проверяй effective stop coverage, не создавать избыточную защиту; cancel-after-flat только со свежим broker-flat proof и точным ownership. При Protect3 расчёт отдельно от writes, tick-aware и fresh executable quote по SOURCE; ACK/unknown cancel и unknown POST не равны PROTECTED. Не удалять временной gate ради мониторинга.
- Для durable state проверять account/robot binding и exclusive lock, schema/version; не исправлять несовместимое состояние догадкой. Rollback не удаляет неизвестные intents. Целевые regressions по риску: duplicate/missing fills, wrong/stale snapshots, repeated fees, margin reflection, unknown writes, missed boundaries, restart/dual import и rollback. Указывать фактически проверенные DERIVED, конфигурацию, commands/logs/exit/skips; не переносить тесты между SHA.

Полный NEVER_POSTED и GO/fees guard — COC-V20-ENTRY. Обязательны актуальный COC и профильные источники; прежний Skill — исторический материал. FULL_PARITY_OWNER_ADMITTED утверждён 27.11.2026; отдельные операционные разрешения сохраняются.
