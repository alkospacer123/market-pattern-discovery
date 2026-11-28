# Control Center V20 — START HERE / SOURCE MAP

**27.11.2026: FULL_PARITY_OWNER_ADMITTED.** Допуск и границы — Roadmap/Recovery STATUS. Общие COC и разрешения на операции неизменны.

**Действующий маршрут 27.11.2026:** начни с [STATUS](../STATUS.md) и релевантного [JOURNAL](../JOURNAL.md), общего AGENTS/COC; ниже dated SOURCE map, проверяй актуальный ref/blob и #602 SOURCE fix отдельно от INSTALLED. Для задачи открывай только необходимые CC-07/CC-08/data-security документы. Kimi exam — историческое evidence, не повторять.
**HISTORICAL SOURCE audit: 22.11.2026.** Baseline MAIN `0e569be6cb3c7cce1f7224e7f1fef6be38f6ba52`. Это точка проверки GitHub, НЕ доказательство состояния Intel/FINAM. Сначала прочесть [AGENTS](../../AGENTS.md), [паспорт Control Center](../../recovery/PROJECT_PASSPORT_CONTROL_CENTER.md), [правила источников](../../recovery/DOCUMENTATION_AUTHORITY_2026-11-22.md), затем этот документ.

**CURRENT SOURCE/INSTALLED pointer, PG10.6.4:** MAIN #625 `3114709689e5067dd87e63c3cc6acf6ae71deaad`; фактический Intel NEW 11/11 соответствует [release manifest](../../V20_TradingSystem_M15/V20-08/pg10-2-release-manifest.json). ARM 3/3 — `2026-11-28T21:52:42.438847Z`; CC-07 START EXECUTED 3/3, Refresh PASS, durable NONE/FINAM FLAT на послетустановочном срезе, RECOVERY_CLEAR. Исторические SOURCE pins ниже сохранены. Точные installed identities, backups и runtime/autostart — [CC-08](V20_CC08_OPERATIONS.md); эксплуатационный snapshot — [STATUS](../STATUS.md).

### Фактические installed identities — PG10.6.2 / PG10.6.3

| Target | Git blob | Raw SHA256 |
|---|---|---|
| `v20_runtime/finam_live.py` | `98037310ee5238f035ae174285a2f244cc1aeffd` | `12c5027e064d0872544fa41e29860cc24470ff8954ddda9a5bc53f8b5e4a708b` |
| `v20_runtime/finam_execution.py` | `7f963423aa0e957d4eb5408aa1b77143c270b688` | `3c819629a47f890d9b41bbfbab36ea381f7dcd709df1bc1ab385add2ad811b80` |
| `v20-08-live-launch.ps1` | `3f017a7e697a9a9b1907bee0757cee77d33d466d` | `cb1725a1a52f689794830b842ead0122136c4022f0229047f97a66b592c4aa81` |
| `v20-08-live-operator.ps1` | `83cc20df33abadf0895bb42bf9508de8ab45c08e` | `36ab87c4ea26aa95309818933546b7293b59a10d540591b7dd145206de566ef7` |
| `ControlCenter/v20_app.py` | `2b941f54848dbd6509eae555b5e63cdbc4376ee1` | `92a34b3f1963f98c15bf39d541da774abc1cf103d4eb68ab731a4a705b413d69` |
| `ControlCenter/v20_admin_control.py` | `b38df1cf94250d17bba97ac57483e4ab7117f0e0` | `9e78d0d570251465551a8f7039fceba49ffec9c1ec23cc7fef2b1176cf7fe518` |
| `ControlCenter/cc/v20_contract.py` | `680a3c4b6344738f07b78aa5d6d361dcdca3d9e2` | `017c999ff3d86e9791142420a74a949309bed70f88bd27eaf4af796d8c1bd874` |
| `ControlCenter/cc/v20_manual_export.py` | `d1c248d634ebf8feba8b114255be6ec99c6840f5` | `7c2eb0cc4fb64540a3f62aea9790f6d64a89a3e24129838985661f484168e1b4` |
| `ControlCenter/deployment/v20_live_export.py` | `7e5a10e75cc1fc9a970b7b996b59f40aa7b89203` | `2a34f46fb2f9401afc04be27d83797e54851f67d64e90d67669d733e95b47e9d` |
| `ControlCenter/deployment/v20_jsonl_history.py` | `a4357a44c950db61ab889fe996e35982a4c62e2d` | `ba5ee4940c5cb8919e9d50d609a32967f9b610c011d3c4e630a8cb6260edcaf7` |
| `ControlCenter/controller/cc07-v20-operator.ps1` | `27f16169c819bd06e267394215ba04a1dd7bd73c` | `105c226b9a7f788a6890cd54b2ebce4c7cf774c4496bff583048fccc7648c757` |

Installer tool (не installation target): `993d4d262b9c40e8c00f261bf316abb190691384`, SHA256 `c8f85dea1114e2bc7a4f71693816cb14275d6848389deb7d6cec38d9b3644daa`. Final package `pg10-2-release-46191938726-1`, ZIP `7844cd444e071b49e364479644d26415c5d9519cc39a5dd41706644969960fcb`; предыдущие accepted installed hashes остаются в manifest для rollback/provenance.

**PG10.2 coordinated SOURCE candidate, PR #618:** кодовый checkpoint `05078a26d9b65b4e04b71b3e9b614d580cd519f6`; окончательный PR HEAD и CI фиксируются в STATUS отдельно. Candidate pins: UI `2b941f54848dbd6509eae555b5e63cdbc4376ee1`, admin `2b6c8c8b628d7270bc6271c663c42ae9d54b5ee0`, controller `27f16169c819bd06e267394215ba04a1dd7bd73c`, exporter `60cdac39845f85ecb63f45aca217d35975d5841e`, history `a4357a44c950db61ab889fe996e35982a4c62e2d`, manual exporter `6daa04103a89f7001e6b21f7eb9e278185d668ab`; V20 operator `83cc20df33abadf0895bb42bf9508de8ab45c08e`, launcher `3f017a7e697a9a9b1907bee0757cee77d33d466d`. DERIVED и ordered patches — [release manifest](../../V20_TradingSystem_M15/V20-08/pg10-2-release-manifest.json). Candidate НЕ INSTALLED, LIVE UNKNOWN; #602 `cc/v20_contract.py=680a3c4b…` включён в package, физическая установка не выполнялась.

## Архитектурные границы
- **MAIN:** действующий V20 Streamlit entrypoint `ControlCenter/v20_app.py`. Три робота `v20-shallow`, `v20-obv`, `v20-inside` и вкладки «Главная / Журнал / Управление». `ControlCenter/app.py` — исторический CC-03/H1/M15 на 8501, **не** этот UI.
- **INSTALLED (PG10.6.2):** `C:\Control Center\v20-preview-d80f2446\v20_app.py`, accepted venv, `http://127.0.0.1:8502`; NEW 11/11 по таблице выше. Runtime/launcher/autostart и rollback evidence — CC-08.
- **LIVE:** Task/switch/cycle из V20, отдельно FINAM positions/orders/SLTP. MAIN и HTTP 200 не доказывают брокерскую защиту.

## Путь данных при ручном refresh
`v20_app.py` (только явная кнопка) → `cc.manual_gate.export_gate` → `cc.v20_manual_export.refresh_once` (проверяет Git blob экспортёра и запускает фиксированный Python с `--publish`) → `deployment/v20_live_export.py` (stock V20 check, локальные `live-m15.jsonl` и switch, очищенный CC-owned JSON; без FINAM API, order, Task mutation) → `cc.v20_receiver.acquire` (отдельно утверждённая NTFS policy/ACL/root-ID, schema/digest/TTL) → UI. При `NOT_CONNECTED` может применяться исторический `cc.v20_staging.acquire_staging`. Отсутствие источника не превращать в HEALTHY.

Синтетический пример policy в Git **не является** действующей Intel policy. Кнопка обновления — READONLY, её timestamp означает попытку, а не новое брокерское наблюдение. Исторические CC-05 FINAM-квитанции не читаются как актуальные broker facts.

## Путь оператора
`v20_app.py` → `v20_admin_control.py` → установленный pinned `controller/cc07-v20-operator.ps1` → только штатный V20 operator/check/readonly, Windows Task gate и CC-owned журнал `data/control-audit/v20-control.jsonl`. PAUSE — одно нажатие, остальные команды требуют второго подтверждения. [Контракт и отказы](V20_CC07_COMMAND_CONTRACT.md).

**Отдельный альтернативный путь:** `v20_command_channel.py` + `controller/cc07_command_worker.py` — staged inbox/gateway с другим PIN и набором действий (в частности, без RECOVER). `v20_app.py` **не импортирует** эти компоненты. Их текущая установка на Intel **NOT_VERIFIED**, не включать второй канал рядом с admin adapter.

## Исторический SOURCE audit 22.11.2026 — код и Git blob SHA

| Назначение | Путь под `ControlCenter/` | Git blob |
|---|---|---|
| V20 UI | `v20_app.py` | `9b9b0f0cf3cba4fbe3203286f793a5a0f8ec5e6c` |
| Admin adapter | `v20_admin_control.py` | `ef2fa2cd6b0ddfefc920548995274f123c5884bf` |
| Pinned CC-07 operator | `controller/cc07-v20-operator.ps1` | `10de325be0335733a248c412943f39d45bd93c62` |
| Manual export adapter | `cc/v20_manual_export.py` | `5cc12214843f070db9220c1c00a16a199738cc95` |
| One-shot exporter | `deployment/v20_live_export.py` | `969d9cef2832b5b8ec243ef275de5e63c4e820a2` |
| Receiver/policy | `cc/v20_receiver.py` | `6661b746a19b58b4f810fbda2dc04e4809bcd518` |
| Contract/TTL | `cc/v20_contract.py` | `365065026de1031cdb888798a4419458523dcb20` |
| Old staging fallback | `cc/v20_staging.py` | `b91aae83326fa9498a35168bdc52f3bd79adac4c` |
| Preview-only policy | `controller/v20_live_policy.py` | `178f2b767bc0311460214dc19766ca2201898cbf` |
| Staged worker | `controller/cc07_command_worker.py` | `8ac883f48f79f8b2b5e7b90abd57e13d5cd9b942` |

**Только датированное INSTALLED свидетельство 20.11:** controller и adapter совпадали с приведёнными SHA; V20 launcher Git blob был `e1de4aad7a98cdc84768c1811131c3ad079d7d90`. Сверка сегодняшнего V20 launcher/модулей **NOT_VERIFIED**; восстановимость полного V20 — отдельная ответственность V20.

Далее: [CC-07](V20_CC07_COMMAND_CONTRACT.md) → [CC-08](V20_CC08_OPERATIONS.md) → [телеметрия, security, CI](V20_DATA_SECURITY_TESTS.md) → [реестр](V20_DOCUMENT_REGISTER_20261122.md) → [Kimi exam](V20_KIMI_EXAM.md).

## Critical Operations Contract

Для READONLY и операторского контуров применяй [единый контракт](../../recovery/CRITICAL_OPERATIONS_CONTRACT.md), раздел `COC-CC-*`. Сверяй UI, adapter response, controller proof, Task/switch/audit и broker truth раздельно. Request correlation, MAIN UI и offline-кандидаты не считать установленными без отдельного INSTALLED evidence.
