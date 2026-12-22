# TRL — фактический статус roadmap

## 22.12.2026 · первый TRL-01 запланирован на 1–5 января 2027 года

**DOCS_ONLY / PENDING_GATE / NO_NEW_CALCULATIONS.** Решения владельца от 14–15.12 перенесены в [регламент](OPERATING_CYCLE.md), [профильный Roadmap](TRL_Roadmap_1_1.md), [календарь](reports/TRL-CALENDAR-2027.md) и [формы](reports/PERIODIC_REPORT_TEMPLATE.md). [Решение о сроках 16.12](journal/2026-12-16-trl-schedule.md) · [Журнал 15.12](journal/2026-12-15-trl-cycle.md) · [предыдущая сверка 11.12](journal/2026-12-11-documentation-alignment.md).

- **Сейчас.** Программа принята в [#688](https://github.com/alkospacer123/market-pattern-discovery/pull/688), календарь — в [#697](https://github.com/alkospacer123/market-pattern-discovery/pull/697). [Подготовка передачи Kimi и план Evolution от 22.12](journal/2026-12-22-trl-handoff.md). До старта сверить MAIN, рабочую ветку или PR и их SHA по [README](README.md), затем проверить [статус восстановления](../recovery/STATUS.md).
- **Допуск.** PG10.7 → не менее семи последовательных подтверждённых безаварийных суток V20 3/3 → Independent Recovery → отдельное решение владельца о старте TRL. См. [общий Roadmap](../ROADMAP.md). Календарная дата или принятие документов этот порядок не заменяют. Никаких новых расчётов, смены параметров, установок и операций LIVE.
- **После допуска.** Начать с R1.1. Плановое окно всего TRL-01 — с 1-го по 5-е календарное число месяца по МСК с возможностью обоснованного продления. В декабре 2026 года отдельного цикла нет. В январском Evolution разобрать декабрь с учётом смены версий Protect3 и ручных закрытий. Оценить EXT2 как гипотезу, эталон сохраняет EXT2 OFF. Первый TRL-02 за I квартал войдёт в апрельский J5. Предварительные итоги 2027 года — в декабре, сверка и обзор IV квартала — в январе 2028 года.
- **Источники.** До теста проверить фактическое покрытие и версию котировок по [методологии](research/RESEARCH_METHODOLOGY.md). Для Evolution — [отчёты Финам](evolution/MANUAL_FINAM_MONTHLY_INPUT.md) и доступная [обезличенная история](reports/V20_READONLY_SOURCE_REQUIREMENTS.md). До подтверждения данных HOLD_DATA относится к зависимым выводам.
- **Преемственность.** Сохранять текущий этап, ID, версию, ссылки, ограничения и следующий шаг при изменении состояния. Решения по ходу работы — в [датированном журнале](journal/). Воспроизводимые пакеты и частные материалы остаются локально.

## Опорные решения и ограничения

[Программа 30.11](journal/2026-11-30-trl-program-2.md) уточнена 14–16.12. [Численные критерии и требования](research/RESEARCH_METHODOLOGY.md) сохранены. Новые тесты только C1 и ZERO LOOK-AHEAD. Ранее изученная история 2018–2026 не является чистой независимой выборкой.

[Ноябрьские итоги](reports/TRL-NOV-2026-FINAL-CLOSEOUT.md) и [разовая предпусковая Evolution](journal/2026-11-27-trl-knowledge-consolidation.md) закрыты аналитически. Сохранены 60/30/45, TP6 + Protect3 + HOLD5 без EXT2, Market NEXT_OPEN. Это исследовательский эталон, текущую установку проверяют в V20. Не повторять оптимизацию распределения на прежних данных без нового основания. [R100](reports/TRL-2027-RESEARCH-DIRECTIONS-R100.md) остаётся REJECT_CURRENT_BASELINE. ID R099 зарезервирован, исходный протокол не подтверждён.

[Полный срез предыдущего STATUS](https://github.com/alkospacer123/market-pattern-discovery/blob/c4307459e8e6f986e74824992c6744b201198265/TradingResearchLab/STATUS.md) сохраняет решения с 31.10, прежние графики, историю PR, контрольные SHA, ограничения воспроизведения и закрытые задачи. Для проверки конкретных результатов использовать [реестр](reports/TRL-RESEARCH-REGISTRY-2026-11-22.md) и первоисточники.

## Срез локальной среды на 02.12.2026

**WORKSPACE_READY / PARTIAL_RECOVERY / P0_ORIGINALS_AVAILABLE / NO_NEW_REPLAY / LIVE_UNCHANGED.** Владелец принял организацию среды, независимое ревью GPT поддержало результат. Постоянный рабочий корень — `C:\TradingResearchLab`; первоисточники фактического состояния — локальные `README.md` и `HANDOFF.md` в этом каталоге. Структура, роли GitHub/локальной среды/внешнего SSD и порядок работы Kimi Code закреплены в [Start Here](reports/TRL-NOV-2026-KIMI-START-HERE.md); результат зафиксирован в [журнале](journal/2026-12-02-permanent-workspace.md).

- Созданы `Data`, `Research`, `Evolution`, `Archive`, `Tools`, `Temp`; завершённые исследования сохраняются в `Archive/Completed`. Канонический неизменный Bundle — `C:\TradingResearchLab\Archive\Recovery_20261202\Bundle`.
- Восстановлены **32 отдельных ZIP, 7 других оригинальных файлов и 69 текстовых отчётов**; штатная проверка дала **123/123, `BUNDLE_PASS`**. Внешний ZIP: `C:\TradingResearchLab\Archive\Recovery_20261202\TRL_Artifact_Recovery_20261202.zip`, SHA256 `01f9a8fceb4d4a0cf49a81060eb3c58e6a136711b6f86d3e3aa69a9751be4ea3`.
- R060, R086, R087 и R097 физически доступны на Intel и совпали с историческими SHA256. R060 хранится внутри R097 как `source_R060.zip`, без отдельной копии.
- На дату этого среза зафиксированы `PARTIAL_RECOVERY`, пустой `Data`, невыполненные SSD backup и GitHub snapshot. Новый replay не проводился; V20, Control Center, LIVE, FINAM, Windows и исторические каталоги не изменялись. Готовность среды не отменяет `PENDING_GATE` и условия запуска новых исследований из раздела о первом TRL-01 выше.
