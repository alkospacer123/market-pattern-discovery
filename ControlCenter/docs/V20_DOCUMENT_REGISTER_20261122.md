# Control Center · реестр документации

**14.12.2026 · [Текущий состав CC](../STATUS.md).** Панель и управление — CC-09. Два файла мониторинга и почты — CC-10. Даты и результаты проверок указаны в [журнале](../JOURNAL.md).

Рабочие документы CC-09 и CC-10 включают [статус](../STATUS.md), [хронологию](../JOURNAL.md), [README](../README.md), [карту источников](V20_START_HERE_SOURCE_MAP.md), [контракт кнопок](V20_CC07_COMMAND_CONTRACT.md), [поставку и откат](V20_CC08_OPERATIONS.md), [монитор](V20_AUTONOMOUS_MONITORING.md), [проверки](V20_DATA_SECURITY_TESTS.md) и [план](V20_CONTROL_CENTER_ROADMAP.md).

## Как отличить инструкции от материалов для справки

В `ControlCenter/` 38 Markdown-файлов. Рабочий комплект составляют девять документов выше и этот реестр. Остальные 28 перечислены ниже. Дата в имени реестра относится к его первой редакции.

- Основной вход для V20 — `v20_app.py` на порту 8502. Схемы, отчёты, снимки экрана и документы CC-02, CC-03 и H1 относятся к прежним проверкам. Не использовать их для установки, запуска или приёмки действующей панели.
- `autonomous/engineering_agent.md` сохраняется для совместимости поставки. Автоматический запуск диагностики исключён. [Монитор](V20_AUTONOMOUS_MONITORING.md) готовит задание для ручной передачи.
- `docs/V20_HEALTH_EXPOSURE_FIX_20261126.md` фиксирует историю исправления [#602](https://github.com/alkospacer123/market-pattern-discovery/pull/602). Принятый исходный код сам по себе не доказывает наличие защиты у брокера.
- `docs/V20_KIMI_EXAM.md` сохраняет условия раннего экзамена. В нём описана прежняя схема управления. Допуск и полномочия определяются [общими правилами](../../AGENTS.md) и [профильным паспортом](../../recovery/PROJECT_PASSPORT_CONTROL_CENTER.md).

### Остальные 25 материалов по ранним версиям

Пути отсчитываются от `ControlCenter/`. HISTORICAL и SUPERSEDED обозначают прежние механизмы, SOURCE_EVIDENCE — результаты на дату проверки, RESEARCH — предложение.

| Документ | Назначение |
|---|---|
| `docs/ACCEPTANCE_REPORT.md` | SOURCE_EVIDENCE: frozen acceptance |
| `docs/ARCHITECTURE.md` | HISTORICAL: H1/M15 8501 |
| `docs/CC02_INTEL_REAL_SOURCE_PREVIEW_20261027.md` | SOURCE_EVIDENCE: датированный V20 preview |
| `docs/CC03_ACCEPTANCE_REPORT.md` | SOURCE_EVIDENCE: CC03 |
| `docs/CC03_EXPORT_MAINTENANCE.md` | HISTORICAL: CC03 maintenance |
| `docs/CC03_FUTURE_TELEMETRY_SPEC.md` | RESEARCH: future proposal |
| `docs/CC03_INDEPENDENT_AUDIT_551.md` | SOURCE_EVIDENCE: independent audit |
| `docs/CC03_INTEL_INSTALLATION_PLAN.md` | HISTORICAL: H1 install plan |
| `docs/CC03_INTEL_PREFLIGHT_POLICIES.md` | SOURCE_EVIDENCE: historical preflight |
| `docs/CC03_INTEL_READONLY_PREFLIGHT_PACKAGE.md` | SOURCE_EVIDENCE: package |
| `docs/CC03_MANUAL_OS_INSTALLATION_READINESS.md` | SOURCE_EVIDENCE: NOT_EXECUTED |
| `docs/CC03_MANUAL_OS_SOURCE.md` | HISTORICAL: H1 OS-only |
| `docs/CC03_OS_ACCEPTANCE.md` | SOURCE_EVIDENCE: partial acceptance |
| `docs/CC03_PHYSICAL_ACCEPTANCE_PLAN.md` | HISTORICAL: CC03 plan |
| `docs/CC03_PYTHON312_BASE.md` | SOURCE_EVIDENCE: historical Python |
| `docs/CC03_SINGLE_CCPANEL_AUDIT.md` | SOURCE_EVIDENCE: ACL audit |
| `docs/CC03_SOURCE_AUTHORITY.md` | SOURCE_EVIDENCE: H1 source limits |
| `docs/CC03_STREAMLIT_REFRESH_558.md` | SOURCE_EVIDENCE: historical UI |
| `docs/CC03_WINDOWS_HOSTED_ACCEPTANCE.md` | SOURCE_EVIDENCE: historical CI |
| `docs/CC03_WINDOWS_OS_OBSERVER.md` | HISTORICAL: H1 observer |
| `docs/CC03_WINDOWS_SECURITY.md` | HISTORICAL: H1 security |
| `docs/H1_READONLY_SNAPSHOT_CONTRACT.md` | HISTORICAL: H1 schema |
| `docs/ROADMAP_STATUS.md` | SUPERSEDED для V20 / HISTORICAL для H1 |
| `docs/SECURITY_BOUNDARY.md` | SUPERSEDED для V20 / HISTORICAL для H1 |
| `docs/SOURCE_INVENTORY.md` | SOURCE_EVIDENCE: H1/M15 inventory |

В исходных отчётах сохранены две ссылки с известными ограничениями. В `docs/SOURCE_INVENTORY.md` отсутствует целевой документ M15 R20. В `docs/CC03_OS_ACCEPTANCE.md` указан несуществующий заголовок `next-physical-step-plan-only` в `CC03_WINDOWS_OS_OBSERVER.md`. Не подменять эти источники более поздними версиями. Для текущей работы использовать [карту V20](V20_START_HERE_SOURCE_MAP.md).

## Поиск прежней редакции

В конце восьми сокращённых документов есть постоянная ссылка на полный текст до сверки 15.12.2026. В автономной копии с полной историей Git доступна та же редакция. Например, для проверки прежнего порядка поставки можно прочитать файл без переключения рабочей ветки.

```sh
git show 754b6a886d80324b6a2269c15b8bab13ebfd08d5:ControlCenter/docs/V20_CC08_OPERATIONS.md
```

---

[Полная редакция до 15.12.2026](https://github.com/alkospacer123/market-pattern-discovery/blob/754b6a886d80324b6a2269c15b8bab13ebfd08d5/ControlCenter/docs/V20_DOCUMENT_REGISTER_20261122.md) · только для исторической сверки.
