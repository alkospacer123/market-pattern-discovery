# 02.12.2026 — постоянная исследовательская среда TRL на Intel

**Статус:** `WORKSPACE_READY / OWNER_ACCEPTED / GPT_REVIEW_SUPPORTED / PARTIAL_RECOVERY / NO_NEW_REPLAY / DOCUMENTATION_ONLY`.

Исходный MAIN для документационного closeout: `cef8f42c224590a44dde82a86c6243cc92149b26`. Первоисточники результата — фактические локальные `C:\TradingResearchLab\HANDOFF.md` и `README.md`. Владелец принял постоянный рабочий каталог `C:\TradingResearchLab`; независимое ревью GPT поддержало организацию среды.

Созданы `Data`, `Research`, `Evolution`, `Archive`, `Tools` и `Temp`. Канонический recovery Bundle находится в `Archive/Recovery_20261202/Bundle`; внешний ZIP — `Archive/Recovery_20261202/TRL_Artifact_Recovery_20261202.zip`, SHA256 `01f9a8fceb4d4a0cf49a81060eb3c58e6a136711b6f86d3e3aa69a9751be4ea3`. Восстановлены 32 отдельных ZIP, 7 других оригинальных файлов и 69 текстовых отчётов; штатная проверка и корневой запускатель дали 123/123 `BUNDLE_PASS`.

R060, R086, R087 и R097 доступны на Intel и совпали с историческими SHA256. R060 сохранён внутри R097 как `source_R060.zip`, без отдельной копии. Локальные Markdown/TXT/CSV и XLSX прочитаны средствами Kimi Code; код исторических архивов не выполнялся.

GitHub закрепляет документацию, исходники, статусы и проверяемые ссылки; локальная среда хранит фактические данные, оригиналы, инструменты и воспроизводимые пакеты; внешний SSD предназначен для независимого backup/Recovery. Все будущие исследования, включая отрицательные и неполные результаты, обязательно сохраняются по локальному README с frozen protocol, SHA256 входов, кодом, конфигурацией, зависимостями, отчётом, ledger, журналом и `manifest.sha256`. Завершённые пакеты переносятся в `Archive/Completed` без последующей перезаписи.

Порядок Kimi Code и фактическая структура закреплены в [Start Here](../reports/TRL-NOV-2026-KIMI-START-HERE.md), текущий статус — [STATUS](../STATUS.md), Windows policy — [Windows workspace](../../recovery/kimi/WINDOWS_WORKSPACE_AND_ACCESS.md). Полный регламент не дублируется в этой записи.

Сохраняются `PARTIAL_RECOVERY`, пустой `Data`, невыполненные SSD backup и GitHub snapshot. Новый replay и новые исследования не запускались; `PENDING_GATE` и PG10.7 не изменены. V20, Control Center, LIVE, FINAM, Windows и исторические каталоги не изменялись. Фактические HEAD, unified diff и exact-head CI фиксируются в описании PR без дополнительного commit только ради метаданных; Merge требует независимого ревью GPT и отдельного разрешения владельца.
