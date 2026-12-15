# Kimi Code — Windows source workspace, safety gates and operator handoff

**FULL_PARITY_OWNER_ADMITTED 27.11.2026 — действующая политика:** B1/B2 приняты владельцем в ограниченном scope: Code designated checkout и READONLY task, manual approve/deny, остановка inert background task, operator-confirmed reconnect. Mobile UI stop/revoke/unknown-outcome и OS isolation не доказаны; не считать sandbox directory security boundary. [Roadmap](../../ROADMAP.md) · [KDR](KIMI_DEFECTS_AND_REMEDIATION_REGISTER.md). Старые stages/exam/subscription checkpoints ниже исторические, не очередь повторных заданий. Критические действия требуют собственных полномочий; одинаковые правила для GPT/Kimi.
**Историческое решение владельца 26.11.2026 — рабочие роли Kimi до уточнения 27.11.** Актуальный выбор среды — [AGENTS](../../AGENTS.md) и [HANDOFF](EXAM_AND_HANDOFF.md). Kimi Chat — основное общение, знания, обсуждение, аналитика и планирование; Kimi Code — основной технический исполнитель (Intel, V20, Control Center, TRL, GitHub, Python, PowerShell, тестирование, удалённая работа и Recovery); Kimi Work — резерв по необходимости, без параллельной адаптации и дублирования заданий. Владелец лично отмечает более стабильную удалённую работу Code с телефона; это не независимый тест и не полный допуск. B1/B2 выполняются через Code. Действующие полномочия и LIVE safety неизменны. [Действующий Roadmap](../../ROADMAP.md). Датированные исторические сведения ниже сохраняются; резервный Work проверяется только при фактической необходимости.

## Действующая политика штатных рабочих областей — решение владельца 27.11.2026

Kimi самостоятельно выполняет обычные разрешённые инженерные шаги без нового согласования каждого шага: Chat для аналитики/READONLY и подготовки задания, Code для всех штатных технических изменений и GitHub-записей в согласованной среде по обязательному routing gate AGENTS, Work только по отдельному решению. Категории Git-записи и конкурентный контроль — по общему HANDOFF. Это не разрешение на доступ к production, изменение прав/сети/секретов, запуск тестов вне согласованной изоляции или запись в установленный runtime. Backup установленной системы, deploy, управление процессами, FINAM и ARM/HALT требуют собственных разрешений и COC gates; Merge отдельно.

Владелец подтвердил создание двух рабочих проектов Kimi Code: V20 — `C:\V20Lab`, Control Center — `C:\Control Center`. V20 `pwd` и чтение резервных знаний подтверждены по отчёту Code; отдельный CC проект подтвердил фактический каталог `C:\Control Center` и READONLY чтение `cc/__init__.py`, `cc/ui.py` (отчёт владельца/Code, без запуска, записи и FINAM). TRL — постоянный исследовательский проект с локальным корнем `C:\TradingResearchLab` на Intel и документацией `TradingResearchLab/` в GitHub (решение владельца 02.12.2026); фактическая структура и порядок закреплены в [TRL Start Here](../../TradingResearchLab/reports/TRL-NOV-2026-KIMI-START-HERE.md). `C:\TradingSystemLab` и `C:\IntradayLab` — исторические H1/M15 системы, не TRL. По READONLY инвентаризации зависимость трёх действующих проектов от отдельных установленных H1/M15 приложений не выявлена в проверенном scope; их библиотеки/исходные данные сохраняются. Решение владельца: оставить оба исторических каталога без изменений, не проводить дополнительные проверки, перенос, удаление или архивирование ради адаптации. Не подключать их как штатные проекты Code. При необходимости доступа к историческим данным — отдельная адресная задача и разрешение. Выбор рабочей папки не доказывает техническую изоляцию Windows.

Учебный checkout не обновлять. Его инвентаризация завершена по отчёту Code: tracked/untracked/ignored/stash 0, 3375/3375 unreachable commits покрыты актуальными GitHub refs; исчерпывающая tree/blob сверка не завершена. Сохранение и чтение резервного комплекта `C:\TradingSystemsRecovery\C3_final_candidate_45962701886.zip` подтверждены владельцем/Code; это датированный knowledge fallback, не полный repository backup или Cold Restore. Удаление учебной копии остаётся отдельным решением владельца после оценки остаточной неопределённости Git-объектов.

Цель — Kimi Code самостоятельно выполняет согласованные инженерные задачи на Intel вместо ручного выполнения владельцем PowerShell/Python, без перестройки действующих систем. `C:\KimiSandbox\market-pattern-discovery` — временный учебный checkout, кандидат на вывод из эксплуатации; не обязательная постоянная копия и не граница доступа Windows. Сохранять без обновления до отдельного решения об удалении и проверки сохранности уникальной работы; штатная работа от него не зависит. Для каждой задачи определять host, фактический рабочий каталог, source identity, разрешённые операции и пределы доступа.

- SOURCE: актуальный MAIN или явно pinned ref через разрешённый GitHub/локальные Git-объекты. При разработке — отдельная ветка и проверяемая рабочая копия по необходимости; одну правку не разрабатывать дважды. Не считать production Git-worktree и не выполнять там `git pull`.
- V20 `C:\V20Lab` и Control Center `C:\Control Center`: существующие установленные системы остаются на месте. По согласованной задаче — самостоятельная работа, чтение разрешённых несекретных файлов и диагностика; backup, запись установленных файлов, deploy, управление процессами и ARM/HALT только после отдельного согласования и проверок COC, включая backup/rollback и фактическую сверку. Kimi исполняет согласованную установку сам, не правит работающий runtime без протокола обновления.
- TRL: использовать постоянную базу `C:\TradingResearchLab` в согласованной программе и безопасном контуре. Порядок чтения, проверки Bundle и обязательного сохранения воспроизводимых пакетов всех будущих исследований, включая отрицательные результаты, задаются [TRL Start Here](../../TradingResearchLab/reports/TRL-NOV-2026-KIMI-START-HERE.md) и локальным `C:\TradingResearchLab\README.md`. Не считать исторические H1/M15 каталоги автоматически разрешёнными средами исполнения. Сохранять зависимости, исследования и provenance. Исполняемые тесты и установка зависимостей требуют отдельно согласованного изолированного исполнителя.
- Историческая проверка C3.3.5 (выполнена в заявленном scope, не повторять): READONLY инвентаризация учебного каталога (включая untracked/ignored, stash, локальные refs и неопубликованные коммиты), проверка актуального GitHub и профильных маршрутов, проверка существования известных рабочих каталогов без чтения production-содержимого. Не читать секреты. Не удалять/перемещать файлы, не менять Windows/production, не запускать проектный код. При неизвестной сохранности — BLOCKED. До удаления доказать сохранность уникальной работы, истории и доступность безопасного fallback всех трёх проектов; отдельное разрешение владельца на удаление обязательно.
- C3.4: 27.11 владелец закрыл все 11 KDR в принятом scope; [итоговая матрица](KIMI_DEFECTS_AND_REMEDIATION_REGISTER.md). READONLY workspaces и knowledge fallback проверены по отчётам. OS isolation/remote unknown/non-GPT lifecycle не доказаны, обязательные проверки перед зависимыми операциями сохранены. Новых экзаменов KDR нет; FULL_PARITY_OWNER_ADMITTED утверждён владельцем 27.11.2026. Не расширять доступ, пока не выполнены соответствующие gates. С 10.12.2026 владелец утвердил Never Ask (Auto); он не заменяет COC и отдельные разрешения на критические операции и не даёт автоматического LIVE-допуска.

## 10.12.2026 — D2: трёхуровневые инструкции и Never Ask (Auto)

Владелец утвердил Never Ask (Auto), единый [канонический global AGENTS](KIMI_CODE_GLOBAL_AGENTS.md) и локальные профильные AGENTS на Intel. Auto не предоставляет дополнительных полномочий и не отменяет COC, отдельные разрешения на критические операции, запрет blind retry или operation-specific gates.

1. Глобальный слой: канонический `recovery/kimi/KIMI_CODE_GLOBAL_AGENTS.md`; ручная байт-идентичная копия — `C:\Users\alkos\.kimi-code\AGENTS.md`.
2. Локальный профильный слой: три AGENTS ниже. Они задают назначение, среду и маршруты к актуальному GitHub MAIN, не дублируя параметры и паспорта.
3. Репозиторный слой: корневой/профильные AGENTS, COC, STATUS/JOURNAL и предметные контракты на согласованном snapshot.

Kimi Chat instructions и Memory Space недоступны Kimi Code автоматически. Ручной Code использует локальные профили и канонический GitHub. Autonomous Control Center имеет фактический cwd в каталоге инцидента, использует репозиторий `source/` относительно cwd и корневые инструкции `source/AGENTS.md`; после `cd source` применяются пути от корня репозитория. Агент использует только зафиксированный upstream MAIN, не переразрешает moving MAIN и не выполняет самостоятельные GitHub-операции. Global AGENTS размещается только отдельной разрешённой операцией в `C:\Control Center\data\engineering\home\kimi\AGENTS.md`; существующий отличающийся target не перезаписывать, после копирования сверить SHA256 с каноническим файлом. Установка autonomous source-изменений также отдельна.

**Актуализация 11.12.2026:** после этого исходного checkpoint #665 MERGED и INSTALLED. По подтверждению владельца 10.12 установлены worker, runbook, autonomous global AGENTS (SHA256 `ae1044beabafaac97458a87e2e3c54a65e3b5a8c4bd486922f8b2fe034bbc08e`); штатная физическая проверка exit 0 / approved=true / 11/11 PASS и последующая активация PASS, email=true, agent=true. `KIMI_CODE_HOME` указывает на каталог autonomous AGENTS. Наличие файлов и smoke не доказывают автоматическое фактическое следование global AGENTS: отдельный D3 и новый естественный инженерный инцидент остаются NOT_VERIFIED. См. [CC STATUS](../../ControlCenter/STATUS.md), [CC operational guide](../../ControlCenter/docs/V20_AUTONOMOUS_MONITORING.md). Не повторять provisioning, установку или smoke без новой объективной причины.

### Точный текст `C:\V20Lab\AGENTS.md`

```markdown
# V20Lab — локальный профиль Kimi Code

V20 — ACTIVE торговая система. `C:\V20Lab` — установленная среда Intel, не Git-root, не исходная рабочая копия и не OS sandbox. Не редактируй runtime и не запускай проектный код здесь ради разработки. Изменения готовь в отдельной ветке/рабочей копии от проверенного MAIN; deploy, процессы, FINAM, ARM/HALT и торговые действия требуют отдельных разрешений и COC gates.

Перед содержательной задачей разреши актуальный MAIN `alkospacer123/market-pattern-discovery` в полный commit и прочитай на согласованном snapshot:

1. [Общий AGENTS](https://github.com/alkospacer123/market-pattern-discovery/blob/main/AGENTS.md).
2. [V20 STATUS](https://github.com/alkospacer123/market-pattern-discovery/blob/main/V20_TradingSystem_M15/STATUS.md), затем только релевантные последние записи [JOURNAL](https://github.com/alkospacer123/market-pattern-discovery/blob/main/V20_TradingSystem_M15/JOURNAL.md).
3. [Профильный V20 AGENTS](https://github.com/alkospacer123/market-pattern-discovery/blob/main/V20_TradingSystem_M15/AGENTS.md) и [паспорт](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/PROJECT_PASSPORT_V20.md).
4. [Start Here](https://github.com/alkospacer123/market-pattern-discovery/blob/main/V20_TradingSystem_M15/KIMI_START_HERE_R088.md) и предметные release/architecture документы только по задаче.
5. Для критических операций — [COC](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/CRITICAL_OPERATIONS_CONTRACT.md), особенно применимые `COC-V20-*`.

[Навигатор Kimi](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/kimi/V20.md) помогает найти источники, но не заменяет их. Не копируй параметры, installed/LIVE состояние или технические правила в этот файл.

Этот профиль дополняет глобальный `KIMI_CODE_GLOBAL_AGENTS.md`. Never Ask не расширяет полномочия; FULL_PARITY_OWNER_ADMITTED и все профильные контракты сохраняются.
```

### Точный текст `C:\Control Center\AGENTS.md`

```markdown
# Control Center — локальный профиль Kimi Code

Control Center — ACTIVE операторская панель V20, не торговый алгоритм. `C:\Control Center` — установленная среда Intel, не Git-root, не исходная рабочая копия и не OS sandbox. Не редактируй установленные файлы и не запускай проектный код здесь ради разработки. Изменения готовь в отдельной ветке/рабочей копии от проверенного MAIN; CC-07, Tasks, deploy, FINAM, ARM/HALT и операторские действия требуют отдельных разрешений и COC gates.

Перед содержательной задачей разреши актуальный MAIN `alkospacer123/market-pattern-discovery` в полный commit и прочитай на согласованном snapshot:

1. [Общий AGENTS](https://github.com/alkospacer123/market-pattern-discovery/blob/main/AGENTS.md).
2. [CC STATUS](https://github.com/alkospacer123/market-pattern-discovery/blob/main/ControlCenter/STATUS.md), затем только релевантные последние записи [JOURNAL](https://github.com/alkospacer123/market-pattern-discovery/blob/main/ControlCenter/JOURNAL.md).
3. [Паспорт Control Center](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/PROJECT_PASSPORT_CONTROL_CENTER.md) и [Start Here / SOURCE MAP](https://github.com/alkospacer123/market-pattern-discovery/blob/main/ControlCenter/docs/V20_START_HERE_SOURCE_MAP.md).
4. По задаче — [CC-07](https://github.com/alkospacer123/market-pattern-discovery/blob/main/ControlCenter/docs/V20_CC07_COMMAND_CONTRACT.md), [CC-08](https://github.com/alkospacer123/market-pattern-discovery/blob/main/ControlCenter/docs/V20_CC08_OPERATIONS.md) и [data/security/tests](https://github.com/alkospacer123/market-pattern-discovery/blob/main/ControlCenter/docs/V20_DATA_SECURITY_TESTS.md).
5. Для критических операций — [COC](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/CRITICAL_OPERATIONS_CONTRACT.md), особенно применимые `COC-CC-*`.

Для autonomous-задач используй [действующий runbook и границы](https://github.com/alkospacer123/market-pattern-discovery/blob/main/ControlCenter/docs/V20_AUTONOMOUS_MONITORING.md). Фактический cwd — каталог инцидента; репозиторий — `source/` относительно cwd, корневые инструкции — `source/AGENTS.md`. После `cd source` используй пути от корня репозитория. Агент работает только на зафиксированном upstream MAIN и не переразрешает moving MAIN; самостоятельные GitHub-операции запрещены. Установка autonomous-изменений и размещение его global AGENTS выполняются только по отдельному разрешению владельца.

[Навигатор Kimi](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/kimi/CONTROL_CENTER.md) не заменяет первоисточники. Не копируй параметры, installed/LIVE состояние или технические правила в этот файл.

Этот профиль дополняет глобальный `KIMI_CODE_GLOBAL_AGENTS.md`. Never Ask не расширяет полномочия; FULL_PARITY_OWNER_ADMITTED и все профильные контракты сохраняются.
```

### Точный текст `C:\TradingResearchLab\AGENTS.md`

```markdown
# TradingResearchLab — локальный профиль Kimi Code

TRL — RESEARCH, не LIVE. `C:\TradingResearchLab` — постоянная исследовательская среда Intel, не Git-root и не OS sandbox. Сохраняй оригиналы, provenance и воспроизводимые пакеты всех новых исследований, включая отрицательные и неполные результаты. Не изменяй V20, FINAM или другие внешние области без отдельного разрешения.

Сначала прочитай локальные `C:\TradingResearchLab\README.md` и `C:\TradingResearchLab\HANDOFF.md`. Затем разреши актуальный MAIN `alkospacer123/market-pattern-discovery` в полный commit и прочитай на согласованном snapshot:

1. [Общий AGENTS](https://github.com/alkospacer123/market-pattern-discovery/blob/main/AGENTS.md) и [профильный TRL AGENTS](https://github.com/alkospacer123/market-pattern-discovery/blob/main/TradingResearchLab/AGENTS.md).
2. [TRL STATUS](https://github.com/alkospacer123/market-pattern-discovery/blob/main/TradingResearchLab/STATUS.md), затем только релевантные записи [journal](https://github.com/alkospacer123/market-pattern-discovery/tree/main/TradingResearchLab/journal).
3. [Паспорт TRL](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/PROJECT_PASSPORT_TRL.md) и [Start Here](https://github.com/alkospacer123/market-pattern-discovery/blob/main/TradingResearchLab/reports/TRL-NOV-2026-KIMI-START-HERE.md).
4. Для исследований — [Research Methodology](https://github.com/alkospacer123/market-pattern-discovery/blob/main/TradingResearchLab/research/RESEARCH_METHODOLOGY.md) и [Operating Cycle](https://github.com/alkospacer123/market-pattern-discovery/blob/main/TradingResearchLab/OPERATING_CYCLE.md); используй предметные формы только по задаче.
5. Для критических операций — [COC](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/CRITICAL_OPERATIONS_CONTRACT.md), особенно применимые `COC-TRL-*`.

[Навигатор Kimi](https://github.com/alkospacer123/market-pattern-discovery/blob/main/recovery/kimi/TRL.md) не заменяет первоисточники. Не копируй исследовательские параметры, результаты или методологию в этот файл.

Этот профиль дополняет глобальный `KIMI_CODE_GLOBAL_AGENTS.md`. Never Ask не расширяет полномочия; FULL_PARITY_OWNER_ADMITTED и все профильные контракты сохраняются.
```

## GitHub и актуальные правила публикации

На 15.12.2026 репозиторий публичный. Для [main](https://api.github.com/repos/alkospacer123/market-pattern-discovery/branches/main) действует [Protect main](https://api.github.com/repos/alkospacer123/market-pattern-discovery/rulesets/24745505) с обязательными PR и проверкой Main Admission, ограничениями удаления и force-push. Перед публикацией сверять фактическую видимость, доступ и правила по [общему AGENTS](../../AGENTS.md#github--доступ-и-публикация). Частные материалы сохранять локально.

## Исторический срез 02.12.2026 — GitHub Private Free и доступ после удаления PAT

- Владелец перевёл `alkospacer123/market-pattern-discovery` в **Private** на тарифе **GitHub Free**. Старый PAT `market-pattern-codex` удалён владельцем. Новые PAT без доказанной необходимости не создавать; штатно использовать уже авторизованный доступ без чтения или раскрытия credentials.
- Авторизованное чтение GPT, Kimi Chat и Kimi Code подтверждено владельцем. После удаления PAT GPT повторно подтвердил чтение и `permissions.push=true` (сообщение владельца). Kimi Code непосредственно выполнил чтение через Git/GitHub CLI и API: `private=true`, `permissions.push=true`; контрольный MAIN — `73f033c3b7addb82b62ce631a72bf7e7f562de80`. Фактическая запись Kimi Code после удаления PAT проверяется non-force push этого документационного кандидата, сверкой remote HEAD и exact-head CI; результат фиксируется в Draft PR без дополнительного commit только ради метаданных.
- На дату среза 02.12 GitHub API для repository rulesets и branch protection возвращал HTTP 403. В режиме Private Free серверная защита `Protect main` тогда была недоступна. Отдельная ветка, Draft PR, обязательный CI, доказательная приёмка по COC, отдельное согласование Merge, запрет прямой записи и force-push в `main` сохраняются как обязательные процедурные требования.
- По сообщению владельца бюджеты дополнительных расходов — **$0**, Usage blocked, уведомления включены. Оптимизация CI отменена: не ограничивать инженерную работу, не сокращать тесты и не менять workflows ради экономии. Изменение видимости не разрешает публикацию секретов или приватных данных и не меняет COC, runtime/LIVE gates. Полный независимый Recovery остаётся отдельной задачей.

## 28.11.2026 — настроенная инженерная среда Intel и контрольная публикация

- Общий проект Kimi Code `Trading Systems — GitHub` создан по подтверждению владельца. Инженерная копия: `C:\TradingSystemsSource\market-pattern-discovery`; это source workspace, не OS sandbox и не установленный runtime. Целевая ветка PR #617: `docs/post-g9-evolution-prelaunch-20261127`; `origin` — `https://github.com/alkospacer123/market-pattern-discovery.git`.
- Непосредственно проверено из Kimi Code на Intel: GitHub CLI `2.106.0`, исполняемый файл `C:\Program Files\GitHub CLI\gh.exe` (в текущей Git Bash вызывается по полному пути); активная авторизация `alkospacer123`, credentials хранятся в Windows keyring. GitHub API сообщает `push=true` для репозитория; прав для разрешённого документного push достаточно. Токены и credentials не читались и не публиковались.
- Исходный preflight: MAIN `a3aa48fee59b0a077794cccc5ae3eef33d62a6c5`. Локальный HEAD `cb66f5a3e8d95c7b4c3b41afd7397e6a53bc0882` отставал от уже опубликованного `d806b298f15ea68877142c0895155b587026935a`; после `fetch` выполнен только fast-forward текущей ветки, без смены ветки или переписывания истории. На срезе `d806b298f15ea68877142c0895155b587026935a` локальный и GitHub HEAD совпадают, рабочая копия чистая; CI PR #617 — **2 passed, 14 skipped** (CC docs run 46069968313, Main Admission run 46069968294).
- До первой документной публикации состояние `PUSH_NOT_TESTED`. Её проверкой служит только фактический non-force push разрешённого docs-only commit в #617 с последующей сверкой local/remote HEAD, чистой рабочей копии и exact-head CI. Настройка не разрешает Merge, изменения кода/workflow, установленных систем или LIVE. KDR-012 остаётся закрытым.

- Последующий фактический результат: `PUSH_PASS`. Non-force push `f79b6d0e7bac435daa315a60dd52ca604b49f1fb` выполнен из Intel в существующую ветку #617; local/remote HEAD совпали, рабочая копия чистая. Exact-head CI — **2 passed, 14 skipped**: CC docs run 46071912293 SUCCESS, Main Admission run 46071911688 SUCCESS. Следующий точечный commit только документирует это подтверждение; итоговый CI его HEAD фиксируется в PR после завершения.

Датированные разделы ниже — история подготовки и принятых evidence; не текущие требования к обязательному checkout, подписке или повторному экзамену. Действующие safety gates сохранены.

## G6.4 / G6.5 documentation checkpoint — 25.11.2026; G6.5.1 correction

**Current SOURCE BASE:** `market-pattern-discovery/main@e05bbd24db88f127a52f0ff1b7282d7c6919cd81`.

**Corrected G6.5 attribution (`OPERATOR_CONFIRMED`):** `CLIENT_ENVIRONMENT=KIMI_CHAT`; `EXECUTION_CONTEXT=AGENT_TOOL_ENABLED_CHAT`; `KIMI_WORK=NOT_USED`; `KIMI_CODE=NOT_USED`; `GITHUB_PLUGIN_ACCESS=READ_WRITE_PASS`; `LOCAL_WINDOWS_ACCESS=NOT_PERFORMED`; `OFFLINE_EXECUTOR=NOT_CONFIRMED`; `LIVE=UNKNOWN`. GitHub READONLY and the authorized branch/commit/Draft-PR writes were performed in Kimi Chat through the available GitHub plugin, not through Kimi Work or Kimi Code.

**Separate G6.4 boundary:** G6.4 remains **COMPLETE within its declared source-only scope** as accepted by the operator, but `G6.4_CLIENT_ENVIRONMENT=UNKNOWN`; the G6.5 attribution must not be retroactively applied to G6.4. The operator reports independent GPT verification of **19/19 Git blob SHA MATCH** and correct Control Center documentation hierarchy; for Kimi this remains `REPORTED_ONLY`, not a repeated independent 19-blob check.

This evidence does **not** establish Kimi Code Desktop access to either Windows checkout, local HEAD/clean state, technical execution isolation or permission boundaries. Full `CODE_EXAM_PASS` and `HANDOFF_PASS` remain **NOT CONFIRMED**; `COLD_RESTORE=NOT_TESTED`. No Intel, reserve-PC, FINAM, production-path, secret or long-term-memory action was performed or authorized.

**ENVIRONMENT_ATTRIBUTION_ERROR:** Agent tools were incorrectly equated with Kimi Work, producing an incorrect environment in the documentation and HANDOFF. Detected by the operator and GPT. The correction separately records client, execution context, actual tools and permissions. Never infer environment solely from Skills, plugins or sandbox. Status: `CORRECTION_PENDING_GPT_REVIEW`. Per the operator-relayed GPT decision, G6.5 is `PARTIALLY_ACCEPTED` with `MERGE_HOLD` pending this correction.

G6.5.1 preserves the original commit and adds one corrective commit to existing Draft PR #598. Repeated GPT non-author review and the operator's final decision remain mandatory. The 23.11 status, paths, SHA and valid historical Work/Code references below are preserved as their original dated baseline. See [exam and handoff](EXAM_AND_HANDOFF.md), [Phase-II index](README.md) and [Roadmap](../../ROADMAP.md).


**Status (2026-11-23): SOURCE_CHECKOUT_PASS_OPERATOR_OUTPUT / KIMI_EXAMS_NOT_RUN / OFFLINE_EXECUTOR_NOT_READY / LIVE_UNKNOWN.** The operator supplied Windows PowerShell output confirming the checkout and clean source tree. This document is not evidence of Kimi tool access, actual Windows isolation, tests, installed release or LIVE state. Approved source baseline for preparation: `market-pattern-discovery/main@1413273a1a312802a0ced7a06a4eb73f050d2ec3`; always recheck the actual HEAD when work begins.

## 1. Single source and workspace — historical onboarding baseline

- Canonical approved **source**: `alkospacer123/market-pattern-discovery` / `main` with commit and blob SHA evidence. `main` is not the production installation.
- **Historical onboarding source checkout on Intel Windows (superseded by C3.3.5 policy above)**: `C:\KimiSandbox\market-pattern-discovery` (NTFS). One checked-out repository containing the three logical knowledge projects: `V20_TradingSystem_M15/`, `ControlCenter/`, `TradingResearchLab/`; retain `TradingSystemLab/`, `IntradayLab/`, `audit_only/` as verified dependencies, plus `recovery/`, `.github/` and root instructions. Sparse checkout is acceptable; *missing paths are not evidence that Git history was deleted*.
- Temporary `D:\KimiSandbox\market-pattern-discovery` was removed by the operator; `D:` is external Expansion/exFAT, not the permanent Kimi workspace. Do not recreate it. **Do not treat a removable SSD as a sandbox or use Recovery media for agent experimentation.**
- Production `C:\V20Lab`, `C:\Control Center`, `C:\TradingSystemLab`, `C:\IntradayLab` (and any FINAM/DPAPI/account configuration) are **not** Kimi Code working trees. Do not use `git pull`, package installation, tests, diagnostics or cleanup inside these directories as part of onboarding.
- A folder on `C:` is a **working-copy boundary**, not an OS privilege or execution boundary. With the same Windows account Kimi tools may access other paths unless separately restricted.

## 2. Phase-II permission gates

**Before subscription:** GitHub source/documents verified; Kimi Code authenticated under the same account and `Always Ask` selected, per operator. Kimi OAuth application found, with broad repository scope. OAuth authorization does **not** prove actual Kimi Work/Code tool reads. Windows operator command confirmed `C:` checkout HEAD `1413273a1a312802a0ced7a06a4eb73f050d2ec3`, required files and clean worktree; Kimi Code opening the workspace and all tests remain **NOT TESTED**.

**Stage A — historical source exam:** Read repository files, inspect Git SHA/history, classify active versus historical and missing artifacts. Do not assume Kimi Chat projects, Work plugins and Code share instructions automatically. Three logical projects have different passports. During onboarding Kimi Code started in the designated training checkout; the C3.3.5 policy above supersedes this workspace requirement. GitHub changes use a task branch; require approval for writes, PR, merge.

**Stage B — offline execution exam:** Tests that execute arbitrary project code or install dependencies require a separate, genuinely isolated executor (e.g. approved GitHub-hosted Actions with no broker secrets or a separately configured disposable VM). No initial execution of unreviewed scripts on production Intel, even inside `C:\KimiSandbox`. Capture commands, stdout/stderr, exit codes, versions, source commit and diff. Network/broker operations prohibited for tests. If isolation or data is absent: `BLOCKED`, not `PASS`.

**Stage C — post-exam expansion:** After three-project Chat/Code exams and verified GPT↔Kimi Draft-PR handoff, the operator may separately authorize read-only access to necessary production *non-secret* source/config/diagnostic material for parity checks. Each access needs purpose, path allowlist, mode, evidence and expiry/closure. Production edit, process control, deployment, real FINAM orders/SLTP and ARM/HALT are **not** automatically unlocked by exam success; they need their own reviewed live-operation protocol and explicit operator authorization. The purpose is full agent competence with equivalent safety rules to GPT, not a permanent knowledge restriction.

## 3. GitHub write and review rules

- Kimi OAuth authorization may permit broad repository operations. В период Private Free 02.12 процедурные требования сохранялись и без серверной защиты. Перед записью сверяй [текущие правила](#github-и-актуальные-правила-публикации). Do not assume that OAuth scope alone enforces safe behavior. Do not bypass rules or auto-merge.
- Use a reviewed separate branch, Draft PR, source/base SHA, diff, test evidence, COC-compliant evidence-based acceptance and operator decision. Any unexpected change to LIVE files/processes is a stop condition.
- Never introduce FINAM tokens, DPAPI exports, account numbers, personal logs, private SQLite or secret environment variables into Git, Kimi attachments, the test executor or handoff.

## 4. Remote control, Computer Use and Browser Extension

- These are **optional future capabilities**, not permanently forbidden or automatically trusted. Retain the plugins; grant specific sessions only when needed. `Always Ask` in Kimi Code does not guarantee identical controls in Kimi Work.
- Remote inspection and Git/source work may be piloted from a phone with explicit approval, recorded scope and ability to stop. No unattended GUI clicks in real FINAM/Control Center sessions, no blind retry of unknown-result commands, no automatic ARM, trade or SLTP modification.
- Before extending remote control to production, separately test authentication, least privilege, audit trail, kill/deny paths, unknown-result fail-closed and an operator confirmation gate.

## 5. Acceptance and subscription decision

Historical evidence required to declare the onboarding `C_SOURCE_WORKSPACE_READY` (not a mandatory permanent workspace after transition):
1. `C:` is NTFS with adequate free space, working tree physically at `C:\KimiSandbox\market-pattern-discovery`.
2. `git rev-parse HEAD` matches the explicitly pinned commit or a newly approved exact base.
3. `git status --porcelain` is empty, required root instructions, V20, CC, TRL and shared dependencies are present.
4. No scripts, FINAM calls, real tasks or changes to production paths were invoked.
5. Kimi Code `Always Ask` confirmed. For Kimi Work, verify per-action manual approvals **if the installed version supports them**; otherwise leave PC/browser automation ungranted for LIVE. Any Remote Control/Computer Use mode is not silently authorized for LIVE.

**Subscription gate:** Monthly Kimi Pro is a one-month capacity/quality experiment before deciding annual Pro versus annual Max. Subscription may be purchased after preparatory acceptance, **without** conflating payment with sandbox execution permission. Actual GitHub plug-in proof, creation of third Chat project, examinations and isolated runtime tests begin only after payment.

**Evidence/status vocabulary:** `PREPARED` / `SOURCE_READ_PASS` / `OFFLINE_TEST_PASS` / `CHAT_EXAM_PASS` / `CODE_EXAM_PASS` / `HANDOFF_PASS` / `LIVE_UNKNOWN` / `COLD_RESTORE_NOT_TESTED`. Never infer latter stages from earlier ones.

References: [root AGENTS](../../AGENTS.md) · [documentation authority](../DOCUMENTATION_AUTHORITY_2026-11-22.md) · [three project passports](../README.md) · [Kimi exam and handoff](EXAM_AND_HANDOFF.md) · [Roadmap](../../ROADMAP.md).

## 6. Owner decision — separate reserve Windows PC, 25.11.2026

Owner selects a separate existing Windows computer for engineering and reports no personal data there; Kimi Code installation in progress. This supersedes planning for a VM on production Intel; no Hyper-V, Windows Sandbox, reboot or ACL change on Intel required by this decision. Intel designated checkout remains source-only under existing policy; production remains untouched. Proposed independent working copy on reserve PC: `C:\KimiSandbox\market-pattern-discovery` (same path does not mean same host); identify the actual computer before every task, do not run reserve setup on `URIU-PC`. Use accepted MAIN pinned to `e05bbd24db88f127a52f0ff1b7282d7c6919cd81` after re-resolving HEAD, separate task branch for changes, no overwrite/reset of existing directory. Keep Code `Always Ask`; use ordinary non-admin session. No blanket production access or GitHub write grants. Absence of personal data is owner-reported, not proof of absence of production routes/credentials/shared folders or technical isolation. Avoid unnecessary restrictions on ordinary source work, but separately verify I0–I4 before executable tests, including no production mounts/credentials, controlled transfer and verifiable default-deny network boundary for the test process. A minimal option is owner-mediated offline test execution on the reserve PC after source/dependency staging and verified disconnection, with Kimi online only for preparation/review and sanitized results transferred after execution; do not assume Kimi itself functions offline. No attempt to access real production/FINAM/DPAPI to prove denial. First useful task: V20 synthetic Protect3 HALTED/non-ARMED regression coverage and side-effect budget, source-only preparation before I0–I4 pass; no runtime claims, no production patch or Merge. Existing mandatory gates remain; no new broad exam. Status `RESERVE_WINDOWS_PC_SELECTED_OWNER_APPROVED / RUNNER_NOT_YET_VERIFIED`.

## 7. Checkpoint 26.11.2026

Owner accepted separate reserve PC for offline tests; no repeat broad setup exam or changes to Intel. #601/#602/#603/#604 accepted in source scope. See [Block A acceptance](BLOCK_A_ACCEPTANCE_20261126.md). Section 6 is dated historical planning; actual reserve PC test boundaries, denied production egress and any operational Intel access remain operation-specific gates. B requires separately authorized read-only identity and useful controlled operations; no automatic LIVE permission. Current MAIN must be re-resolved. Kimi Pro already activated per owner; historical subscription plan above is not a new purchase instruction.
