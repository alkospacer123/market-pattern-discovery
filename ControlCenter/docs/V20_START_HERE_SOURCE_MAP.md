# V20 · карта источников Control Center

[Установленные версии и ограничения](../STATUS.md) · [История проверок](../JOURNAL.md)

## С чего начать

Прочитать [общие инструкции](../../AGENTS.md), [STATUS](../STATUS.md), последнюю запись [JOURNAL](../JOURNAL.md) и [план](V20_CONTROL_CENTER_ROADMAP.md). Для эксплуатации использовать [команды](V20_CC07_COMMAND_CONTRACT.md) и [порядок приёмки](V20_CC08_OPERATIONS.md). Для разбора писем и времени опроса открыть [мониторинг](V20_AUTONOMOUS_MONITORING.md). Для передачи между исполнителями см. [профиль CC](../../recovery/kimi/CONTROL_CENTER.md).

| Вопрос | Источник в ControlCenter |
| --- | --- |
| Кнопки, подтверждение и сообщение о результате | `v20_app.py`, функции controls и send_control |
| Разделение по роботам, допуск и архив | `v20_admin_control.py`, функции _pending, submit и _dispatch |
| Действия и контрольное чтение | `controller/cc07-v20-operator.ps1`, функции proof, reset-preflight, reset-robot, settle |
| СБРОС Protect3 | `controller/cc07-v20-operator.ps1` — `p3-worker` сверяет процесс и launcher, `p3-info` запрашивает случай, `bind-p3` связывает его с допуском, `restore-p3` вызывает восстановление и проверяет результат |
| Задача, цикл, пауза, письмо | `cc/v20_monitor.py`, функции assess_report, process_assessment, process_cycle, incident_mail, daily_event |
| Сбор хронологии ALERT и обозначение пропусков | `v20_monitor.py`, функции _enrich_alerts и _diagnosis |
| Опрос, почтовая очередь и обслуживание | `v20_monitor.py`, функции run_once и confirm_planned_stop |
| Завершение прежнего Diagnostics без работы | `autonomous/engineering_agent.py`, функция main |

[Контракт CC-07](V20_CC07_COMMAND_CONTRACT.md) определяет условия СБРОСА. Проверку выхода по SL или TP и изменение состояния выполняет V20 через [патч PG10.8](../../V20_TradingSystem_M15/V20-08/pg10-8-protect3-reset.patch). CC не открывает SQLite. Для сверки поставки и отката см. [CC-08](V20_CC08_OPERATIONS.md#общий-пакет-v20-и-cc).

Установленное состояние сверяется с Intel отдельно. Идентификаторы прежних версий относятся к своим датам. Для любого изменения V20 передавать факты в профильный проект.

## Ручное обновление

Кнопка в [панели](../v20_app.py) запрашивает [блокировку](../cc/manual_gate.py). [Ручной экспорт](../cc/v20_manual_export.py) проверяет закреплённый файл и запускает [экспортёр](../deployment/v20_live_export.py). [Приёмник](../cc/v20_receiver.py) читает локальные снимки, [контракт](../cc/v20_contract.py) проверяет поля и свежесть. Для робота с NOT_CONNECTED панель может показать резервные сведения STAGING. Проверять источник каждой карточки отдельно.

Для команд использовать [контракт CC-07](V20_CC07_COMMAND_CONTRACT.md). Устаревший `app.py` на порту 8501 и альтернативный обработчик `cc07_command_worker.py` не входят в этот путь. Сведения о запуске и восстановлении панели указаны в [CC-08](V20_CC08_OPERATIONS.md).

---

[Полная редакция до 15.12.2026](https://github.com/alkospacer123/market-pattern-discovery/blob/754b6a886d80324b6a2269c15b8bab13ebfd08d5/ControlCenter/docs/V20_START_HERE_SOURCE_MAP.md) · только для исторической сверки.
