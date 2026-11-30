# TRL — начинать здесь: актуальные знания для Kimi

## 27.11.2026 — действующий вход

Начинай с [STATUS](../STATUS.md), релевантных датированных записей журнала по ссылкам из STATUS (например, [запись 27.11](../journal/2026-11-27-trl-knowledge-consolidation.md)), общего/профильного AGENTS, [методологии](../research/RESEARCH_METHODOLOGY.md) и применимого COC. Далее только необходимые источники по задаче; dated pins и старые exam-статусы ниже — исторические. R100: [отклонённый baseline](TRL-2027-RESEARCH-DIRECTIONS-R100.md), [research record](../research/TRL_R_2026_100_USDRUBF_FIRST_LAST_MOMENTUM.md), [ID provenance](../research/TRL-R100-ID-PROVENANCE.md). С 26.11 новые расчёты только C1; старые C2/C4 frozen. TRL 2.0 от 30.11: [Operating Cycle](../OPERATING_CYCLE.md) определяет последовательные Research/Evolution/Journal, [методология](../research/RESEARCH_METHODOLOGY.md) — критерии. Отдельной программы трёх направлений нет. Старт PENDING_GATE, условный ориентир 20.12 — в STATUS. Старые блоки ниже исторические. Роль Kimi Code определяется FULL_PARITY_OWNER_ADMITTED и отдельными разрешениями на операции, не старым NOT_TESTED. Нет новых replay, LIVE или повторного экзамена.
## Контрольный вход для двух ИИ — технический аудит 22.11.2026

**Точка отсчёта:** exact проверенный `main=0e569be6cb3c7cce1f7224e7f1fef6be38f6ba52` (датированный pin, **не** вечный HEAD). **Порядок полномочий:** [общий AGENTS](https://github.com/alkospacer123/market-pattern-discovery/blob/main/AGENTS.md) → [Documentation Authority](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/DOCUMENTATION_AUTHORITY_2026-11-22.md) → [паспорт TRL](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/PROJECT_PASSPORT_TRL.md) → [TRL AGENTS](../AGENTS.md) → этот Start Here → [Closeout](TRL-NOV-2026-FINAL-CLOSEOUT.md). Корневые документы и recovery не изменяются из TRL.

**Текущие материалы для работы Kimi — не перепутать роли:**

| Задача | Каноническая ссылка | Правило чтения |
|---|---|---|
| **TRL START HERE / authority** | Этот документ + [README](../README.md) + [STATUS](../STATUS.md) | Датированные старые блоки ниже не становятся новым решением |
| **RESEARCH METHODOLOGY** | [Правила исследования](../research/RESEARCH_METHODOLOGY.md), [операционный цикл](../OPERATING_CYCLE.md) | ZERO LOOK-AHEAD, GO/costs, 2018–2026 compromised, true OOS только если реально untouched |
| **RESEARCH REGISTRY** | [R040–R098 с Git blob, исходниками и ограничениями](TRL-RESEARCH-REGISTRY-2026-11-22.md) | Статус Markdown не равен clean replay |
| **SOURCE & ARTIFACT MANIFEST** | [Исходные архивы, проверенные SHA и недостающие оригиналы](TRL-NOV-2026-ARTIFACT-MANIFEST.md) | Бинарные ZIP/XLSX локально подтверждены; **нет в GitHub** |
| **APPROVED DECISIONS** | [Ноябрьский Closeout](TRL-NOV-2026-FINAL-CLOSEOUT.md) | Владелец выбрал **60/30/45**, а не исторического Net/PF лидера 75/30/30 |
| **NEGATIVE RESEARCH** | [Отклонённые исследования и диагностические гипотезы](TRL-NEGATIVE-RESEARCH-INDEX-2026-11-22.md) | Не удалять/не подбирать заново по тому же 2018–2026 |
| **EVOLUTION CONTRACT** | [READONLY источники V20](V20_READONLY_SOURCE_REQUIREMENTS.md), [ручные отчёты FINAM](../evolution/MANUAL_FINAM_MONTHLY_INPUT.md) | Три отдельных счёта; реальные Net/PF только по верифицированным обезличенным данным |
| **ROADMAP & CALENDAR** | [Roadmap 1.1](../TRL_Roadmap_1_1.md), [календарь 2027](TRL-CALENDAR-2027.md), [декабрьская передача](TRL-DEC-2026-HANDOFF.md) | Начало нового исследования только в декабре; сейчас документационный аудит |
| **DOCUMENT STATUS** | [Полный каталог 169 Git файлов](TRL-DOCUMENT-STATUS-CATALOG-2026-11-22.md) | CURRENT/HISTORICAL/RESEARCH/SOURCE_EVIDENCE/SUPERSEDED |
| **KIMI EXAM** | [Формализованный экзамен Kimi Chat и Kimi Code](TRL-KIMI-EXAM-2026-11-22.md) | До реальных логов и оценок `NOT_TESTED`; Chat ≠ Code |
| **AUDIT** | [Технический отчёт 22.11](TRL-AUDIT-2026-11-22.md) | Пробелы, SHA, offline checks и Draft PR; **не Merge** |

**Пять неэквивалентных объектов:** (1) испытанные исследовательские варианты; (2) 75/30/30 — исторический лидер R097 по Net/PF; (3) **60/30/45** — окончательно выбранная владельцем исследовательская сборка; (4) физически INSTALLED версия на Intel — **UNKNOWN для TRL**; (5) фактическая LIVE работа и P&L — **UNKNOWN без отдельной свежей READONLY сверки**. Нельзя автоматически переносить цифры между ними.

**Воспроизводимость:** исходные R060/R097 ZIP и ряд XLSX доступны и SHA-verified в локальном исследовательском окружении, но **не** доступны из одного этого GitHub дерева. Перенос прав/байтов Kimi Code не выполнен. R087 новый TXT/ZIP и STS pinned dependencies остаются пробелом. **В этом аудите не был выполнен полный backtest; результаты R097 не пересчитывались и не оптимизировались.**



**Срез:** 20.11.2026. **Область:** только Trading Research Lab. Это индекс для помощника, **не разрешение управлять LIVE**.

## 1. Источники истины в правильном порядке

1. [Финальное решение владельца / ноябрьский closeout](TRL-NOV-2026-FINAL-CLOSEOUT.md) — **имеет приоритет** над более ранними исследовательскими гипотезами.
2. [R097: полный исторический cash-replay капиталов](../evolution/TRL-R097-FULL-CAPITAL-2023-2026.md) и [R098: условный научный выбор до решения владельца](../evolution/TRL-R098-CONDITIONAL-ALLOCATION-20261119.md). **R098 нельзя читать как действующее решение**: окончательный выбор владельца в closeout переопределил рекомендации, но не цифры.
3. [R089: оригинальный полный отчёт](../evolution/TRL-R089-HOLD5-WITHOUT-EXT2-ORIGINAL-20261118.md), [краткий контроль R089](../evolution/TRL-R089-HOLD5-WITHOUT-EXT2-DIGEST-20261118.md) и [R086: сравнение горизонтов удержания](../evolution/TRL-R086-HOLD5-SESSION-SWEEP-20261118.md).
4. [Дневник ноября](../journal/2026-11-19-november-closeout.md) и [передача декабря](TRL-DEC-2026-HANDOFF.md).
5. [Артефакты, SHA и отсутствующие в репозитории исходные бинарники](TRL-NOV-2026-ARTIFACT-MANIFEST.md).
6. [Операционный календарь](../TRL_Roadmap_1_1.md) и [текущий STATUS](../STATUS.md) — доступны в **main**, [PR #570](https://github.com/alkospacer123/market-pattern-discovery/pull/570) объединён.

## 2. Сохранённая целевая исследовательская сборка

**V20 Shallow / OBV / Inside = 60/30/45** из 135 000 ₽ = веса **4:2:3** (44,44% / 22,22% / 33,33%); три независимых счёта, N4 USDRUBF/CNYRUBF/GLDRUBF/IMOEXF, M15. **TP6 + Protect3 + HOLD5 без EXT2**. Market NEXT_OPEN, начальный SL 2×ATR14 M15, риск 1,5%/сделка и 6%/счёт, входы на выходных OFF. HOLD5 означает пять **наблюдаемых сессий**, первая — сессия входа, принудительный выход на первом доступном Open **шестой** наблюдаемой сессии.

**Важное различие:** это утверждённая *исследовательская целевая конфигурация и распределение капитала*, а не свидетельство того, что код уже введён в LIVE. Проверку фактически установленного состояния выполняет отдельный проект сопровождения.

## 3. Что не перепутать

- R097 показал, что **75/30/30 исторически выигрывает по Net и PF** во всех 12 основных сценариях; владелец выбрал **60/30/45** из-за компромисса по DD, устойчивости месячных результатов и более сбалансированной экспозиции. Не заявлять, что 60/30/45 лидирует по каждой метрике.
- [R090–R096 — промежуточный архив гипотез по капиталу](../evolution/archive-2026-11/README.md). В R090–R096 встречаются неполные модели и непрошедший исходный lot parity: не использовать их PF/Net вместо полного теста R097.
- Исследования STS R039–R055 и старые рекомендации Shallow+Inside / EXT2 ON — **исторические**, не замена итогов ноября. Не удалять отрицательные исследования.
- При банке от 5 до 10 млн ₽ сотни/тысячи лотов CNY/GLD, рассчитанные по историческим OHLCV, **не подтверждены реальным стаканом**. Нет TRUE OOS. 2025 PF < 1,7 на всех сравниваемых крупных банках.
- Эталон **43/45** прибыльных месяцев относится к **135 тыс. ₽**; при увеличении банка и изменении допуска сигналов — **42/45** у 60/30/45 в R097. Не масштабировать торговые P&L арифметически.
- Финансы **реальной** торговли V20 — `HOLD_DATA` до подтверждённых обезличенных отчётов FINAM, не смешивать с историческим replay.
- Никаких изменений GitHub веток V20, production, заявок, токенов, LIVE-работников или брокерских счетов из TRL.

## 4. Следующий исследовательский цикл

**Декабрь 2026:** новые стратегии/публикации/форумы/технологии, анализ READONLY результатов V20 при получении брокерских отчётов, формирование приоритетов первого исследовательского квартала 2027. Ноябрьские распределения по тем же данным **не оптимизировать повторно** без новых доказательств.

**Статус источников после Merge (20.11.2026):** исследовательская цепочка **#570 → #572 → #573 → #576 успешно объединена с `main`** (Squash Merge). Контроль выполнен по реальным PR и наличию файлов в основной ветке. Recovery PR #571 и кодовые V20 PR #574–#575 **не объединялись в рамках TRL**. Отсутствующие в GitHub бинарные ZIP/XLSX остаются отдельной зависимостью для полного воспроизведения; не считать текстовую документацию достаточной для запуска backtest.

## Critical Operations Contract

Для новых Research/Evolution/Reproduction задач применяй [COC-TRL-*](../../recovery/CRITICAL_OPERATIONS_CONTRACT.md) вместе с frozen protocol и первичными отчётами. `REPRODUCIBLE_VERIFIED` ограничен фактическим replay scope и не доказывает source-byte identity недоступного оригинального R097 engine. Research decision, implementation approval, INSTALLED и LIVE остаются раздельными.
