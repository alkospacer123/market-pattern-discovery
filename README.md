# Trading Systems — V20 / Control Center / Trading Research Lab

Общий репозиторий торговых роботов, операторской панели и исследовательской лаборатории. Результаты исследований не меняют работающую систему автоматически.

## Проекты — начинать здесь

Выбери проект. В **STATUS** найди последнюю подтверждённую точку и ограничения, в журнале — относящиеся к задаче решения. Карта источников подскажет, где искать код и инструкции.

| Проект | Назначение | Состояние и история | Рабочие документы |
| --- | --- | --- | --- |
| [V20](V20_TradingSystem_M15/) | Торговые роботы Shallow, OBV и Inside | [STATUS](V20_TradingSystem_M15/STATUS.md) · [Журнал](V20_TradingSystem_M15/JOURNAL.md) | [Карта источников](V20_TradingSystem_M15/KIMI_START_HERE_R088.md) · [Паспорт](recovery/PROJECT_PASSPORT_V20.md) |
| [Control Center](ControlCenter/) | Панель оператора, сводки и ALERT с заданием для ручной передачи | [STATUS](ControlCenter/STATUS.md) · [Журнал](ControlCenter/JOURNAL.md) | [Карта источников](ControlCenter/docs/V20_START_HERE_SOURCE_MAP.md) · [Мониторинг](ControlCenter/docs/V20_AUTONOMOUS_MONITORING.md) · [Паспорт](recovery/PROJECT_PASSPORT_CONTROL_CENTER.md) |
| [Trading Research Lab](TradingResearchLab/) | Исследования, развитие стратегий и учёт результатов | [STATUS](TradingResearchLab/STATUS.md) · [Журнал](TradingResearchLab/journal/) | [Регламент](TradingResearchLab/OPERATING_CYCLE.md) · [Календарь](TradingResearchLab/reports/TRL-CALENDAR-2027.md) · [Паспорт](recovery/PROJECT_PASSPORT_TRL.md) |

**Общий план и восстановление:** [Roadmap](ROADMAP.md) · [Текущий статус](recovery/STATUS.md) · [Журнал](recovery/JOURNAL.md) · [База знаний](recovery/README.md).

## GitHub и Kimi

Основной партнёр — Kimi. Kimi Chat анализирует источники без изменений и готовит [задание для Kimi Code](AGENTS.md#задание-для-kimi-code). Kimi Code выполняет разрешённую техническую работу. GPT — резерв по решению владельца. За одну и ту же правку отвечает один исполнитель.

Перед работой проверь актуальный `main` и рабочую ветку или PR. Применяй [общие и профильные правила](AGENTS.md), включая [порядок ведения STATUS и JOURNAL](AGENTS.md#преемственность-работы-gpt--kimi). [Навигаторы Kimi](recovery/kimi/README.md) и [профили Windows](recovery/kimi/WINDOWS_WORKSPACE_AND_ACCESS.md) поясняют, какие инструкции доступны в каждой среде.

## Критические ограничения

- `main` показывает принятый код. Установку подтверждают файлы на Intel, состояние LIVE — свежая проверка. Слияние PR не запускает установку или торговлю.
- Применяй [контракт критических операций](recovery/CRITICAL_OPERATIONS_CONTRACT.md). Владелец отдельно разрешает Merge, удаление, установку, управление процессами, изменение риска, торговлю, операции с FINAM и перевод средств. Не публикуй секреты, данные счетов, частные журналы или базы SQLite.
- В исследованиях исключай использование будущих данных (ZERO LOOK-AHEAD). [Методология TRL](TradingResearchLab/research/RESEARCH_METHODOLOGY.md) определяет правила проверки, а [статус TRL](TradingResearchLab/STATUS.md) — допуск к началу работ.

## Исторические комплексы — сохранять до доказательства ненужности

V20 использует `TradingSystemLab/stage8_robot` и `IntradayLab/core`. Каталог `audit_only/` нужен для воспроизведения исследований H1. Это зависимости и история, а не дополнительные LIVE-проекты. См. [карту зависимостей](recovery/LEGACY_DEPENDENCIES_AND_RETENTION.md) и [историю очистки](recovery/README.md#история-и-доказательства).

[Данные](https://github.com/alkospacer123/market-pattern-data) и [дополнительный архив](https://github.com/alkospacer123/market-pattern-archive) хранятся отдельно. Ни один репозиторий не заменяет [независимую копию и проверку восстановления с нуля](ROADMAP.md#iii-независимый-recovery).
