# CC-08 — действующий V20 Control Center: операторская приёмка и обслуживание

**SOURCE update 22.11.2026:** MAIN `0e569be6cb3c7cce1f7224e7f1fef6be38f6ba52`; [START HERE](V20_START_HERE_SOURCE_MAP.md), [контракт CC-07](V20_CC07_COMMAND_CONTRACT.md), [телеметрия/security/CI](V20_DATA_SECURITY_TESTS.md), [реестр](V20_DOCUMENT_REGISTER_20261122.md). Физическая приёмка в этом документе датирована 20.11; текущее состояние роботов и FINAM **UNKNOWN** без новой независимой проверки.

**Срез доказательств: 20.11.2026, источник — сообщения оператора Intel и GitHub PR #568.** Эта запись не заменяет текущие проверки Windows Task, kill switch, FINAM или брокерских защит.

## Рабочий интерфейс и безопасность

- `C:\Control Center\v20-preview-d80f2446\v20_app.py`, `http://127.0.0.1:8502`. Три робота: **v20-shallow, v20-obv, v20-inside**; вкладки **Главная / Журнал / Управление**. READONLY refresh не инициирует управление. Состояние Task/kill switch и свежесть относятся только к моменту конкретного наблюдения.
- Действующий набор кнопок: **START, PAUSE, STOP, RESTART, ВОССТАНОВИТЬ** для каждого робота. Команды отдельно подтверждаются, кроме PAUSE (одно нажатие); защищённый CC-07 проверяет SID/Task, SHA скриптов, ограничения исходного V20, approval, журнал и FINAM FLAT там, где требуется. Кнопки **не являются отключённым макетом**, как в архивной приёмке 24.10.
- **Никогда не повторять** START/STOP/RESTART/RECOVER при сообщении «Результат не подтверждён»: сначала независимый Task/kill switch check, FINAM position/order evidence и CC-07 `v20-control.jsonl`. Внутреннюю аварийную блокировку V20 не обходить. Не выключать работающего робота ради искусственного теста.
- Поле `HEALTHY` в локальном статусе не является доказательством FINAM FLAT, действующего стопа или безопасной брокерской позиции. Исторический FINAM READONLY-снимок не выдавать за текущую сверку.

## Подтверждённые события и ограничения приёмки

| Дата / источник | Подтверждено | Не доказано |
|---|---|---|
| 28.10, физическое наблюдение владельца (история ниже в Roadmap) | Shallow STOP→START; отдельный RESTART Shallow; START/PAUSE наблюдались на трёх роботах | Универсальная успешность RESTART/STOP каждого робота и все брокерские аварийные сценарии |
| 09–10.11, Intel установка и READONLY | CC-07 с RECOVER: 12/12 PREVIEW, 3/3 защитных отказа RECOVER при ARMED; Inside `Running/ARMED/PASS/healthy=True` после инцидента | Успешное восстановление при подтверждённом реальном HALT |
| 20.11, PowerShell Intel `cc07_safe_install_20261120_v3.ps1` | `cc07_install=pass`; после установки `cc07_install_status=already_current`; оператор: «кнопки работают» | Не подтверждено, какие именно кнопки дополнительно были нажаты 20.11 |
| 20.11, GitHub CI [#44711373064](https://github.com/alkospacer123/market-pattern-discovery/actions/runs/44711373064) | `completed/success` для PR #568 `b9da21b3b5e530460ed54100add999fa5afcf131`; 757 PASS, 15 SKIPPED | CI не означает физическую LIVE-проверку FINAM или сделок |

Точные Git blob установленных файлов: `controller/cc07-v20-operator.ps1=10de325be0335733a248c412943f39d45bd93c62`; `v20_admin_control.py=ef2fa2cd6b0ddfefc920548995274f123c5884bf`. Launcher V20 на Intel: `e1de4aad7a98cdc84768c1811131c3ad079d7d90`, проверены оба закреплённых SHA модулей. Установщик изменил **только** Control Center (`cc07_only_controlcenter_files_changed=yes`, `cc07_no_v20_task_no_finam_no_arm=yes`). Backup: `C:\Users\alkos\downloads\cc07-verified-install-20261120-125138\backup`.

## Обслуживание после обновления V20

1. Проверить установленный launcher/operator **только чтением** и сверить точные Git blob с разрешёнными CC-07 pins. **Не ослаблять проверку SHA.** Любая неизвестная версия — блокировка до независимого сравнения исходников и тестов.
2. Изменять только `ControlCenter/` в отдельном Draft PR, хранить резервную копию, требовать Windows CI SUCCESS **для точного head**; проверка установленной версии не запускает роботов. После разрешённой установки проверить `-mode check` (`already_current`) и штатный UI.
3. PREVIEW изолирован от исполнения. Реальные START/STOP/RESTART/RECOVER выполнять только по отдельному операторскому решению и после необходимых актуальных broker/Task/kill-switch доказательств. Не применять единый сценарий к каждому роботу ради формальной приёмки.
4. Если UI отказал по `cc07_script_hash_mismatch`, не подменять неизвестный код или SHA. Если `FAILED_UNKNOWN`, выполнять ручную сверку; автоматического retry нет.
5. Для передачи Kimi: этот PR содержит Control Center, **не** установленный V20 код. GitHub пока не выдаёт точные blob `e1de4aad…`, `0fc4c454…` и `5d30270d…`; полноценный recovery/restore-test и включение этих версий — задачи отдельных ответственных проектов. PR #568 **MERGED 20.11.2026** (merge `66093575312010ea2ecd92b5cddef063f1340488`); этот GitHub Merge не доказывает новую физическую установку или LIVE. Требуется отдельная проверка Intel для любой будущей версии.

## Открытая приёмка

- Подтвердить STOP/RESTART и успешный RECOVER на естественных, безопасных сценариях, если они возникнут; не создавать аварии и сделки искусственно.
- Независимо удостоверять FINAM состояния только утверждённой READONLY-процедурой. Не обещать, что local heartbeat подтверждает брокерские стопы.
- После документационного коммита проверить manifest, CI и отсутствие изменений вне `ControlCenter/`; затем отдельное решение о Merge, **без автоматического ARM**.

## PG10.2 — подготовленный coordinated package, recovery и rotation (SOURCE candidate)

PR #618 содержит единый offline package для трёх V20 и CC; физическая установка в рамках подготовки НЕ выполнялась. [Manifest](../../V20_TradingSystem_M15/V20-08/pg10-2-release-manifest.json) различает raw SHA256, raw Git blob и Git-filtered blob; canonical package profile — `core.autocrlf=false;LF`. Installer не скачивает файлы и не меняет Python/dependencies.

1. До отдельно разрешённой установки проверить exact PR HEAD/CI, распаковать package в admin-owned disposable staging и выполнить только чтение: `pg10-2-all3-cc-install.ps1 -mode check -PackageRoot <package>`. `check` сверяет bytes и installed identities, но не доказывает FINAM/LIVE.
2. Установка требует отдельного разрешения, все три HALTED и свежий FINAM FLAT 3/3, новый пустой backup path. `-mode install` проверяет SQLite backup и весь backup до target writes, создаёт durable `transaction.json` с release/backup identities, `coherent_before` и исходным CC running state, блокирует CC command mutex и прекращает новые операторские действия. V20 workers и CC останавливаются; каждый target заменяется через temp+fsync+atomic replace/move. CC запускается только если он работал до установки. PASS требует нового Python process с точным runtime/args, нового PID listener `127.0.0.1:8502`, HTTP health и new source pins — запись файлов сама по себе не `CC_RUNNING_PASS`. Автоматического ARM нет.
3. Парный `-mode rollback -PackageRoot <package> -BackupRoot <backup>` допускается только для `COMPLETED` transaction и при отсутствии новых recovery journals/release history и rotated live/audit archives. Иначе rollback технически запрещён; forward recovery — `-mode install` с той же проверенной transaction/BackupRoot и стабильным transaction ID, чтобы завершить новый release без перезаписи backup. Новый backup создаётся только для независимой установки без существующей transaction. Журналы/counters/request IDs/SQLite/unknown intents не удаляются и не объединяются.
4. Прерванная установка использует `-mode recover -PackageRoot <package> -BackupRoot <backup>` для восстановления прежней версии либо `-mode install` с тем же BackupRoot для forward recovery. Повторный install не создаёт новый GUID и не повторяет SQLite/file backup: transaction ID и исходное `cc_was_running` сохраняются. Перед восстановлением заново проверяются transaction, весь backup, release binding, admin, HALTED, quiescence и каждый target: только точные backup-old либо package-new raw bytes. Неизвестные/disappeared bytes не перезаписываются; restore тоже атомарен. После получения согласованной NEW пары до запуска workers повторно выполняется штатный FINAM FLAT gate. Для восстановления прежней версии получаются backup identities, V20 Running+HALTED и CC process/listener/health с backup source IDs. Смешанная launcher/runtime пара не используется для FINAM proof. При `MIXED` сначала выполняется отдельно разрешённая внешняя FINAM READONLY-сверка, затем передаётся `-RecoveryPhrase 'PG10_2_EXTERNAL_FINAM_READONLY_FLAT_CONFIRMED <transaction-id>'`; без неё записей нет. Это явная аттестация внешней проверки, не внутренний FINAM PASS и не обход gate. Некогерентная recovery point не восстанавливается: требуется forward install.
5. После crash/reboot/power loss/timeout не повторять последнюю команду. Сопоставить request ID, `cc07-requests`, control audit, active release, Task/switch и FINAM positions/orders/SLTP. Только после независимой сверки применяется typed `resolve_recovery` из CC-07; он архивирует release и не выполняет исходную операцию. Startup Task/Ready/Running сам по себе не разрешает ARM и не доказывает защиту.
6. JSONL rotation — отдельная явная maintenance-операция, не side effect `check`, UI, installer или Task. `deployment/v20_jsonl_history.py <active.jsonl> [--robot <id>]` атомарно переименовывает active segment в `archive/` с count/first/last/SHA256 в имени и создаёт новый active. `--verify-archives` проверяет bytes. Неизвестный/повреждённый archive, overlap или rotation во время snapshot дают fail-closed отказ; архивы не удалять. Реальную rotation производственных журналов выполнять только по отдельной операторской процедуре.

Оставшиеся запреты: никаких искусственных LIVE аварий, FINAM writes, автоматического ARM, очистки durable HALT или повторения unknown command. Результаты exact-head CI и остаточные UNKNOWN — профильные STATUS/JOURNAL.

### Последующая проверка после перезагрузки Intel — NOT_RUN

Физическая перезагрузка в PG10.2 не выполняется. После отдельно разрешённой будущей перезагрузки оператор выполняет только наблюдение до любых команд:

1. Сверить startup Tasks всех трёх: точные launcher/robot/working-directory/SID, фактический Running/Ready/Unknown и отсутствие незапланированных mutations. Task startup не является ARM или broker-health proof.
2. Проверить сохранность kill switches и durable state/identity без очистки `execution_halt`, intents или unknown writes; восстановление выполняется только существующим GET-only recognition. Не повторять заявки и команды.
3. Проверить CC runtime/process args, source pins и loopback listener 8502. Если CC не восстановился, использовать согласованный stop/start path, не подменять HEALTHY записью файлов. Не отправлять операторские команды для проверки.
4. Сверить active+archive JSONL, request IDs, release/audit evidence и монотонные счётчики; не удалять, не объединять и не ротировать журналы ради проверки.
5. Убедиться, что ни один робот не был самовольно ARM. Только затем отдельно разрешённая FINAM READONLY-сверка positions/orders/fills/SLTP; несогласованные/unknown данные остаются UNKNOWN и эскалируются без повторных writes.

## PG10.6 — фактическая установка, reboot, autostart и LIVE приёмка

- Coordinated install PG10.5.2: BackupRoot `C:\V20Lab\backup-08\pg10-2-install-20261128T184546Z`, transaction `7e34ea4a6449459296a4beb56ad223e8=COMPLETED`, 11 backup records; SQLite snapshots 3/3 `C:\V20Lab\backup-08\v20-live-20261128T185727Z`, DPAPI excluded. Последующие CC-only backups: `cc-autostart-backup-20261128T193506Z`, `cc-refresh-backup-20261128T203323Z`, `cc07-release-owner-backup-20261128T214440Z` под `C:\Control Center`. Исходные backup/transaction hashes не изменялись.
- Reboot подтверждён сменой boot 24.11.2026 08:56:11 → 28.11.2026 22:19:25 МСК; контрольный boot 28.11.2026 22:44:05 МСК. V20 Tasks Boot+Logon восстановились Running/HALTED, позднее ARMED 3/3. Журналы сохранены prefix-hash проверками, transaction COMPLETED.
- CC после первого reboot не имел автозапуска. Добавлен reusable launcher/Task ниже; контрольная перезагрузка владельца подтвердила автоматический venv parent→runtime child, один loopback listener и health 200 без ручного запуска.
- Refresh STALE root cause: base Python `-I -B` исключал script directory, sibling history import был недоступен. PR #624 заменил fallback на явный `runpy` pinned sibling и обновил BLOB pin; PG10.5.4C production Refresh PASS, HALTED/HEALTHY/RUNNING 3/3 до ARM.
- CC-07 FAILED_UNKNOWN до stock ARM был вызван недоверенным owner нового release. Typed recovery сохранил history; PR #625 исправил per-release Administrators owner без изменения DACL/глобальных ACL. PG10.6.2 installed trust PASS 4/4; PG10.6.3 START EXECUTED/ARMED 3/3, RECOVERY_CLEAR.
- **LIVE checkpoint:** ARM 3/3 `2026-11-28T21:52:42.438847Z` / `29.11.2026 00:52:42.438847 МСК`; Tasks Running, Heartbeat HEALTHY, свежие PASS cycles, durable NONE, FINAM GET-only FLAT 3/3 на момент приёмки. Владелец лично подтвердил кнопки CC. Это датированный срез, не постоянный broker/SLTP proof.

### Фактический `C:\Control Center\cc-panel-launch.ps1`

SHA256 `10d6d799ee55cc53fbae04eedf9ba6e408a152a8ab5f4bc61e042f5e404b9dd3`. Ручной ярлык `C:\Users\Public\Desktop\v20 control center - admin.lnk` сохранён с Run as administrator и аргументами `-noprofile -noexit -executionpolicy bypass -file "c:\control center\cc-panel-launch.ps1"`.

```powershell
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$p='C:\Control Center\v20-preview-d80f2446'
$py='C:\Control Center\venv\Scripts\python.exe'
$base='C:\Control Center\runtime\python312\python.exe'
$arguments=@('-I','-B','-m','streamlit','run','v20_app.py','--server.address=127.0.0.1','--server.port=8502','--server.enableCORS=true','--server.enableXsrfProtection=true','--server.headless=true')
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
function cc-listener{
    $listeners=@(Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8502 -State Listen -ErrorAction SilentlyContinue)
    if($listeners.Count -eq 0){return $null}
    need ($listeners.Count -eq 1) 'CC_8502_MULTIPLE_LISTENERS'
    $listener=$listeners[0]
    $process=Get-CimInstance Win32_Process -Filter ('ProcessId='+$listener.OwningProcess)
    $parent=Get-CimInstance Win32_Process -Filter ('ProcessId='+$process.ParentProcessId)
    $identity=($process.ExecutablePath -ceq $py -or ($process.ExecutablePath -ceq $base -and $parent.ExecutablePath -ceq $py))
    need ($identity -and $process.CommandLine -match '(?i)streamlit\s+run\s+(?:\S+\s+)*v20_app\.py' -and
          $process.CommandLine -match '(?i)--server\.port(?:=|\s+)8502(?:\s|$)') 'CC_8502_FOREIGN_LISTENER'
    return $listener
}
if($null -ne (cc-listener)){Write-Output 'cc_panel_already_running';exit 0}
$mutex=[Threading.Mutex]::new($false,'Global\ControlCenter_V20_Panel_Launcher')
$held=$false
try{
    try{$held=$mutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$held=$true}
    if(-not $held){Write-Output 'cc_panel_launcher_already_active';exit 0}
    if($null -ne (cc-listener)){Write-Output 'cc_panel_already_running';exit 0}
    Push-Location -LiteralPath $p
    try{
        & $py @arguments
        $code=$LASTEXITCODE
        Write-Output ('streamlit_exit='+$code)
        if($code -ne 0){exit $code}
    }finally{Pop-Location}
}finally{
    if($held){$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
```

### Воспроизводимый CC autostart и откат

Task `ControlCenter-V20-Autostart`: trigger AtLogOn `URIU-PC\alkos`, Interactive, RunLevel Highest, MultipleInstances IgnoreNew, ExecutionTimeLimit PT0S, StartWhenAvailable=true, battery restrictions off. Рабочая директория — panel; пароль не сохраняется. Exported XML без публикации SID находится в `cc-autostart-backup-20261128T193506Z`.

```powershell
$action=New-ScheduledTaskAction -Execute 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -Argument '-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "C:\Control Center\cc-panel-launch.ps1"' -WorkingDirectory 'C:\Control Center\v20-preview-d80f2446'
$trigger=New-ScheduledTaskTrigger -AtLogOn -User 'URIU-PC\alkos'
$principal=New-ScheduledTaskPrincipal -UserId 'URIU-PC\alkos' -LogonType Interactive -RunLevel Highest
$settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$task=New-ScheduledTask -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'V20 Control Center accepted venv autostart at alkos logon; desktop shortcut retained'
Register-ScheduledTask -TaskName 'ControlCenter-V20-Autostart' -TaskPath '\' -InputObject $task
```

Перед изменением launcher сохраняются original+atomic original и shortcut; Task XML экспортируется. Откат: удалить только `ControlCenter-V20-Autostart`, восстановить `cc-panel-launch.original.ps1`; ярлык не менялся. Не применять эту конфигурацию к Tasks роботов. При восстановлении проверить launcher SHA256, venv lock/origins, single listener, process tree, health и `cc_panel_already_running` при повторном вызове.

## Архив: исходная OFFLINE-приёмка 24–25 октября 2026

Нижеследующие записи оставлены без удаления для воспроизводимости истории. Они описывают **тогдашний** STAGING, не работу текущей панели.

---

# CC-08 — V20 Control Center: журнал приёмки и обслуживание (OFFLINE)

Состояние на 24.10.2026. Только проект `ControlCenter/`, панель `127.0.0.1:8502`; старый H1 Streamlit 8501, торговые проекты и роботы не затронуты. Это не LIVE-пуск, не проверка ордеров/позиций FINAM и не право управлять Windows Tasks.

## Реестр доказательств

| Часть | Источник доказательства | Фактически принято | Не доказано |
|---|---|---|---|
| CC-03 | Intel preview `8502` (24.10) | Отдельный экран, старый 8501 сохранён | Боевой runtime V20 |
| CC-04 | Intel ручной READONLY-check (24.10 15:14 МСК) | 3/3 STAGING, LIVE OFF, Windows Tasks DISABLED, workers=0 по доступным процессам | Heartbeat, kill switch, reconciliation |
| CC-05 | Intel `cc05_install=pass`, FINAM historical (24.10 15:49 МСК) | 3/3 обезличенных исторических READONLY PASS от 24.10 09:07:32 МСК | Финансы/позиции/заявки *сейчас* |
| Компактный UI / Журнал | Intel `cc_compact_install=pass`, снимки (24.10 16:20 и 21:57 МСК) | Главная компактная, три раскрытых блока Журнала и историческая FINAM-маркировка физически проверены | Актуальные LIVE-события / брокерские остатки не подтверждены |
| CC-06 | CI #40115884660 SUCCESS, Intel offline-команда (24.10) | 12/12 отказов, Windows Tasks `unchanged_disabled_3_of_3`, FINAM не вызывался | Исполнение команд |
| CC-07 OFFLINE UI | CI #40117395472 SUCCESS, Intel `cc07_disabled_ui_install=pass`, снимок (24.10 21:51 МСК) | 3 × 4 *отключённые* кнопки на вкладке «Управление» | Управление задачами, разрешение LIVE |

Исходник рабочей панели CC-07: `9bb7e2ba5bc1f9fe2a423700ee1af829c558ee2e`; этот SHA применён только к `v20_app.py` на Intel preview 8502. GitHub PR #568 Draft, не merged. Отчёты и даты — **точечные наблюдения**, не непрерывный мониторинг.

## Что оператор должен видеть

- Главная: отдельно Shallow / OBV / Inside; статус + Heartbeat + Windows Task + Kill switch, последняя ошибка только при наличии. STAGING · LIVE OFF **не HEALTHY**.
- Журнал: отдельные раскрывающиеся блоки; **до десяти последних завершённых циклов** каждого робота (новые сверху), причина и результат, а также диагностика. Исторический FINAM READONLY **с рабочего экрана удалён**; справка хранится в этом offline-документе. Отсутствие событий не равняется нулю реальных торгов.
- Управление: 12 отключённых кнопок START / PAUSE / STOP / RESTART, без обработчиков. Пока нет отдельного разрешения, это **макет интерфейса**, не контроллер реальных роботов.
- Единственный действующий элемент — ручная кнопка «Обновить данные». Навигация вкладок, повторный rerun Streamlit и открытие экрана сами не должны опрашивать торговые источники.

## Свежесть данных

- Метка «Последняя проверка» — момент **попытки ручного обновления панели**. `—` до первого клика новой сессии — ожидаемо. Эта метка не означает успешное чтение.
- Heartbeat принимает `HEALTHY` только при подтверждённой свежести; просроченный свыше 300 секунд подтверждённый heartbeat — `UNHEALTHY`; при отсутствии проверенного источника — **НЕТ ДАННЫХ**, не `UNHEALTHY` и не `HEALTHY`.
- Историческая FINAM-квитанция наблюдалась **24.10.2026 09:07:32 МСК**. Она оставлена как архивное доказательство CC-05 и больше **не читается и не выводится из Streamlit** при ручном refresh. Старый PASS не подтверждает деньги, позиции или стопы сейчас.
- Windows Task `DISABLED` и workers `0` подтверждались для конкретных выполненных операторских проверок, не выдавать их за постоянную телеметрию.

## Минимальная реакция на инциденты

| Симптом | Реакция без торговых действий |
|---|---|
| STAGING · LIVE OFF / DISABLED | Нормальное состояние до запуска V20. Не включать Task из панели |
| НЕТ ДАННЫХ по Heartbeat или Kill switch | Не трактовать как HEALTHY или FAIL; нажать ручное «Обновить данные» и проверить отметку источника |
| STALE/UNHEALTHY при известном источнике | Оставить статус «не подтверждено», изучить Журнал и провести штатный отдельный readonly `check`; **не** перезапускать Task автоматически |
| Финансовая квитанция только историческая или источник недоступен | Не показывать текущие деньги/позиции; для актуальных брокерских данных нужна отдельная авторизованная READONLY-проверка, не Streamlit |
| Отсутствие доступа, SID mismatch, ACL/manifest mismatch | Остановить внедрение и диагностировать идентичность и источник; не повышать права панели для обхода |
| UI 8502 не открывается/искажён | Сохранить логи и установленную резервную копию; не изменять 8501 и торговые проекты; восстановление UI только отдельной операторской процедурой |
| Кнопки управления внезапно активны | Остановить приёмку новой сборки; такой UI не является CC-07 OFFLINE-approved; не нажимать команды |

## Поддержка без изменения торговых задач

1. При каждом обновлении кода проверять фактический `main`, точный SHA Draft PR и SUCCESS Windows CI **именно этого SHA**; сверять хеш каждого устанавливаемого файла с манифестом.
2. Менять только файл/настройки новой preview-панели 8502 после резервного копирования. Не затрагивать `TradingSystemLab`, `IntradayLab`, `V20_TradingSystem_M15`, FINAM, Windows Tasks, панель 8501.
3. Физическая приёмка: убедиться в трёх независимых карточках, режиме ручного refresh, раскрывающемся Журнале и 12 **отключённых** кнопках. Фиксировать дату наблюдения и SHA установленного UI; не утверждать о LIVE без реальных доказательств.
4. Исторические резервные копии UI: `C:\Control Center\cc05-install-1ac589d2\backup`, `C:\Control Center\cc05-compact-ef66aa99\backup`, `C:\Control Center\cc07-disabled-ui-9bb7e2ba\backup` (точные пути подтверждены выводами установщиков).

## Открытые условия до финального CC-08 и реального CC-07

- **PASS: содержимое раскрытых секций Журнала на Intel** подтверждено двумя скриншотами 24.10.2026 21:57 МСК, включая время ручного обновления 21:57:30 МСК. Проверка не подтверждает текущий broker state или торговые события.
- Повторная физическая инспекция разделов после любого будущего изменения UI, сохранение локальных операторских журналов и актуальная проверка свежести источников.
- Реальный контроллер задач / права / audit trail / семантика PAUSE не созданы и не приняты. Существующий V20-07 `start/restart` отказывает при LIVE OFF; команда `pause` не поддерживается. Дальнейшая торговая авторизация вне текущей OFFLINE-приёмки.

**CC-08 статус: Draft offline-документация.** Не маркировать как финальный PASS до отдельной проверки актуальности и пользовательской приёмки.

## CC-08: отдельная физическая приёмка раскрытого Журнала (24.10.2026, 21:57 МСК)

- Оператор передал **два скриншота** реальной панели `127.0.0.1:8502`: вкладка «Журнал», все три раскрытых секции Shallow, OBV, Inside. На втором изображении подтверждена отметка `Последняя проверка: 24.10.2026 21:57:30 МСК` — это лишь время *ручного запроса панели*, а не обновления FINAM.
- В каждой секции: `STAGING · LIVE OFF`; «Подтверждённых событий пока нет»; `Worker: 0`; «Исполнение заблокировано»; `Reconciliation: НЕТ ДАННЫХ`; «Последняя ошибка: НЕТ ДАННЫХ».
- Во всех трёх секциях корректно сохранено время исходного FINAM READONLY-наблюдения **24.10.2026 09:07:32 МСК** и текст: «Деньги PASS на момент проверки; текущий статус брокера неизвестен». Исторический PASS не выдаётся за обновлённое состояние брокера.
- **CC-08 JOURNAL DISPLAY PHYSICAL PASS**: перенос деталей из компактной Главной, раскрытие трёх независимых секций и историческая маркировка проверены. **Не проверены** полнота будущих LIVE-циклов, реальные инциденты, состояния исполнения и автоматический журнал торгов: источники находятся в STAGING.
- Внешний CC-08 offline operational playbook и CI документирования остаются отдельными критериями. **Полный CC-08 / LIVE-operations PASS не объявлять** по этим двум скриншотам.

## CC-08: согласованное упрощение рабочего Журнала (24.10.2026; Draft до CI и Intel)

- По решению владельца исторический `FINAM READONLY` и строка `Деньги PASS` исключены из рабочего Журнала. Панель `v20_app.py` больше **не импортирует и не вызывает `cc.v20_finam.acquire`** даже при ручном обновлении. Сам CC-05 модуль проверки и обезличенный архив остаются в `ControlCenter` для доказательств и могут проверяться отдельно от интерфейса, не потребляя торговых токенов.
- Журнал остаётся по трём независимым роботам и отображает только полученные подтверждённые события. Контракт `cc.v20.readonly.v1` строго принимает не более десяти отсортированных по времени `events` с полями `at,cycle,result,code`; UI показывает их **новейшими сверху**. Это не подтверждает, что V20 уже публикует полную ленту последних десяти циклов: V20 пока STAGING, действующий источник событий отсутствует. Дополнить источник **только отдельной авторизованной будущей разработкой V20**; менять frozen V20 сейчас запрещено.
- Исходная физическая приёмка Журнала от 24.10.2026 21:57 МСК относится к **предыдущему** UI. Повторная физическая приёмка FINAM-free интерфейса **PASS** (24.10.2026 22:22 МСК); сохранены оба этапа исторического доказательства, но отчёт FINAM не используется в текущем рабочем Журнале.
- Содержимое баланса и денежные суммы наблюдаются в FINAM-терминале, а не в Control Center. Остаются технические статусы Windows Task, heartbeat, отсутствие событий и причины ошибок.

## CC-08: результат обновлённого Журнала без FINAM (24.10.2026, 22:22 МСК)

- Установленный на Intel `v20_app.py` соответствует `0d180922c12deb2612b99bab4b23ef9f99dbba53`; native Windows CI #40124087130 **SUCCESS**. Операторский вывод `cc08_journal_install=pass`, `cc08_finam_ui=removed_no_read`, `cc08_controls=12_disabled`, backup `C:\control center\cc08-journal-0d180922\backup`.
- Скриншот пользователя, адрес `127.0.0.1:8502`, 24.10.2026 22:22 МСК: Shallow, OBV, Inside — три раскрытые секции, все `STAGING · LIVE OFF`, `Worker: 0`, исполнение заблокировано; нет подтверждённых событий, Reconciliation и последняя ошибка `НЕТ ДАННЫХ`; строк `FINAM READONLY` и `Деньги PASS` нет. Метка попытки ручного обновления **22:22:22 МСК** не подтверждает новые циклы.
- **FINAM-FREE JOURNAL OFFLINE UI PHYSICAL PASS**. Модуль проверки исторического отчёта CC-05 и документация архива не удалены, UI его не читает. Контракт до 10 событий на робота проверен тестами, но отсутствие runtime publisher V20 означает, что реальные последние 10 циклов ещё не подтверждены. Полный CC-08 LIVE/incident-operations acceptance остаётся открытым.

## Итоговая проверка OFFLINE-обслуживания (25.10.2026)

Аудит Draft PR #568 по исходному exact head `6573f0a0484ac6a67a6549bcd947e37d497b6413`: GitHub `main` оставался `6f352acfac7ebdfabba73e143c4dfea3a6e48507`, Windows CI #40125233302 **SUCCESS**, весь diff (19 файлов) внутри `ControlCenter/`. Защищённые TradingSystemLab, IntradayLab, V20_TradingSystem_M15, стратегии, конфигурации, роботы, результаты и Windows Tasks не менялись. Физические доказательства CC-03–CC-08 приведены выше, включая три раскрытых FINAM-free журнала и 12 отключённых кнопок.

**Итог CC-08 OFFLINE: PLAYBOOK/ЖУРНАЛ ПРИНЯТЫ.** Правила отклонения неизвестного источника, TTL=300 секунд, неизменяемой исторической FINAM-квитанции, ручного refresh, процедур восстановления UI и отрицательных тестов определены. Это документирование существующих проверок, **не тест реальных LIVE-инцидентов**. Ни один текст ниже не является разрешением включать робот или Tasks.

Перед будущей LIVE-приёмкой отдельно требуется подтвердить: (1) approved CC-02 policy и отдельно принятый CC-owned read-only publisher V20, экспортирующий именно последние 10 завершённых циклов; (2) свежесть heartbeat и независимую диагностику kill switch / ошибки / инцидента; (3) явно авторизованный контроллер управления с журналом действий, разделением прав, согласованным PAUSE; (4) восстановление после отказа на реальном runtime. До этого `CC-02/06/07/08 LIVE` остаются **не приняты**, UI строго STAGING; GitHub PR #568 Draft и не объединён.
