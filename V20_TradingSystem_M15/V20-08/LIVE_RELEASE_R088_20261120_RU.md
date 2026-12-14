# V20 LIVE — R088, замороженный контракт и исторический релизный срез 20.11.2026

**Статус источника:** замороженный торговый контракт R088 и датированные свидетельства релизов. Разделы об установке 20.11 и последующие candidate-addenda описывают свои исторические checkpoints, а не текущую установленную сборку. Актуальные installed identities, backups и LIVE-срезы — [STATUS](../STATUS.md) и [JOURNAL](../JOURNAL.md); действующий ordered patch stack и canonical identities — [release manifest](pg10-2-release-manifest.json). Старые README, PR и отчёты с надписями LIVE OFF / TIME3 / EXT2 являются историей предыдущих этапов; не считать их текущими настройками. **GitHub Merge не меняет Intel.**

## 1. Подтверждённое состояние Intel

- 20.11.2026 владелец вручную закрыл IMOEXF SHORT Shallow; установщик повторно подтвердил FINAM GET-only FLAT (0 позиций / 0 активных заявок) для Shallow, OBV и Inside.
- **Общий релиз PREPOST + Protect3 установлен 3/3 — PASS**, физический вывод: `V20_ALL3_PREPOST_PROTECT3_FIX=PASS_3_RUNNING_HALTED_FRESH_CYCLES`, `V20_INSIDE_USD_ORPHAN=CANCELLED_NO_BROKER_POST`, `V20_ALL3_NO_NEW_ORDERS_NO_AUTO_ARM=YES`.
- На момент этого подтверждения рабочие процессы Running, **Kill Switch HALTED 3/3**. Владелец намерен восстановить ARMED через Control Center; **результат ARMED/PASS после установки здесь пока не получен**. Не утверждать обратного.
- Резервная копия SQLite всех трёх: `C:\V20Lab\backup-08\v20-live-20261120T085851Z`.
- Резервная копия предыдущего кода и launcher: `C:\V20Lab\backup-08\prepost-all3-20261119-20261120T085827Z`.

> **Документационное уточнение 22.11.2026:** подтверждённая установка ниже — **исторический срез 20.11**, не текущая автоматическая диагностика LIVE. Девять patch-файлов затрагивают **оба** исходника `finam_live.py` и `finam_execution.py` (№7 — оба файла), хотя основной завершающий инцидентный установщик заменял `finam_live.py` поверх уже подготовленного R088 execution. Полную карту Git base / patched / installed, точные 9 blob SHA и ограничения см. [R088 ARCHITECTURE & SAFETY](../R088_ARCHITECTURE_AND_SAFETY_20261122.md); безопасные offline проверки — [R088 EXAM](../R088_OFFLINE_EXAM_20261122.md). Данное уточнение не является изменением релиза или подтверждением нового ARMED.

## 2. Производственная сборка и воспроизведение

| Артефакт | Git blob SHA-1, подтверждённый Windows CI и/или Intel |
|---|---|
| Установленный `finam_live.py` | `5d30270d3936fb52f58a61aa3abbf070d7df6b57` |
| Установленный `finam_execution.py` | `0fc4c454d55f37e4e87fd74e3370cbc1ad83b53f` |
| Исходный live-модуль перед PREPOST + Protect3 | `54ae8e1262482f4ecc80d202c6e9063cf0d6e402` |
| PREPOST patch | `0b6b23e46b1e63a0afafe88d91cec52d7e19efb9` |
| Protect3 python -m identity patch | `56f03cf0be39a357c2e22ba0ecd5bdc0861e7589` |
| Проверенный и исполненный установщик | `8370564b0332c1cfc908ce2cdaec293897acdba9` |
| Windows CI, оба фикса + installer | Run `44705275684`: SUCCESS |

**ВАЖНО для нового ИИ:** в Git сохраняется *базовый* `V20_TradingSystem_M15/v20_runtime/finam_live.py` и патчи релиза, а **не** заменённый прямым коммитом production-модуль. Не сравнивать один файл из `main` с Intel без учёта patch stack; не выполнять повторную установку ради синхронизации Git.

Точный порядок наложения patch stack на базовый `finam_live.py` (Git blob `b80fb9eb135f7cdcb4c78337e2b808c4d7135195`) указан и проверяется в `.github/workflows/v20-08-live-windows.yml`, шаг **R088 all-robots pre-POST orphan recovery (offline only)**. Последовательно:
1. `r070-tp6-one-shot-candidate.patch`
2. `r070-protect3-flat-cleanup-candidate.patch`
3. `r070-protect3-broker-id-readonly-candidate.patch`
4. `r070-protect3-live-trigger-candidate.patch`
5. `r070-protect3-night-monitor-candidate.patch`
6. `r070-finam-get-incomplete-read-candidate.patch`
7. `r088-hold5-after-r070-combined-candidate.patch`
8. `r088-inside-prepost-orphan-20261119.patch` (весь V20, название историческое)
9. `r088-protect3-main-identity-20261120.patch`

Нет патча EXT2 в этом production stack. В качестве свидетельства безопасности именно установленной версии использовать также успешный вывод установщика Intel; офлайн CI не заменяет LIVE-проверку.

## 3. Замороженные правила и ограничения

- Роботы: **V20-Shallow, V20-OBV, V20-Inside**, три раздельных счёта FINAM; инструменты N4: USDRUBF, CNYRUBF, GLDRUBF, IMOEXF.
- **M15, NEXT_OPEN, сессия 10:00–18:00 МСК, первоначальный SL 2×ATR14 Wilder, риск 1,5% на вход и лимит риска 6%, TP6R, Protect3 (+3R на завершённой M15 → SL +1R не ранее следующей M15), HOLD5** — пять *наблюдаемых торговых сессий*, включая вход; принудительный выход на Open шестой наблюдаемой сессии.
- **EXT2 в LIVE отключён.** Сохраняется только как отдельно исследованный/подготовленный кандидат.
- Капитал **60/30/45 тыс. ₽** — утверждённая модель распределения; фактические остатки счетов/переводы средств устанавливаются только по FINAM, не по исследовательской модели. Не инициировать перевод.
- Один робот — один счёт; 100%-SLTP, контроль ГО/тика, Kill Switch, идемпотентность заявок и FINAM reconcile обязательны. Не менять стратегии, сигналы, риски или правила без отдельного решения владельца.

## 4. Инциденты и границы исправлений

- **Inside, 19.11:** после CNY SHORT 20 в 13:45 МСК остался PRE-POST USD SHORT 1 intent без брокерской заявки. Подтверждено отсутствие POST у FINAM; после обновления intent закрыт `CANCELLED` без заявки и повторного входа. При неизвестном POST — HALT сохраняется.
- **Shallow, 20.11:** IMOEXF SHORT 3, цена входа 2449,5; SL 2467,0, TP6 2344,5, trigger +3R 2397,0, Protect3 +1R SL 2432,0. Реальный перенос **не состоялся**, исходная SLTP оставалась активна. Исправлена доказанная причина `R070_PROTECT3_LIVE_TRANSPORT_IDENTITY_INVALID`: двойная загрузка `finam_live.py` под `__main__` и canonical name. В 07:00 МСК был также `R070_PROTECT3_M15_OR_FILL_UNVERIFIED`; **его внутреннее условие не установлено**, не утверждать, что оно устранено. Не обходить проверки входа/M15/финального стопа.
- После установки и восстановления ARMED Protect3 на **новой реальной сделке ещё не подтверждён**. Не создавать искусственные сделки для проверки.

## 5. GitHub и операторский порядок для Kimi

Основная цепочка истории: **PR #567 → #574 → #575** (комментарии PR содержат хронологию, а этот паспорт сохраняет датированный срез). `main` — базовый код и воспроизводимые патчи; физический Intel — источник факта установленной версии/FINAM. Если есть расхождение, **не считать ни Git `main`, ни старый отчёт автоматическим доказательством LIVE**.

Операторский скрипт: `c:\v20lab\pretrade-08\live-08\v20-08-live-operator.ps1`; Control Center: `http://127.0.0.1:8502`. Физический статус проверять `check` и FINAM GET-only, не выводить статус из PR. При неизвестной заявке/позиции не отправлять повторный POST. Для `start` нужны отдельное разрешение и [проверки текущего оператора](../R088_ARCHITECTURE_AND_SAFETY_20261122.md#поставка-и-восстановление-pg102). Сам по себе FLAT полномочий не даёт.

*Эта запись фиксирует состояние по последнему предоставленному выводу от 20.11.2026; более поздний LIVE статус требует нового свидетельства.*


## PG10.2 candidate addendum — 28.11.2026

Merge #617 принят на MAIN `568b339a1bb3ebc3f025d74762ae66c344278be9`; PG10.1 принят владельцем в выполненном scope и не повторяется. PR #618 готовит, но НЕ устанавливает единый V20/CC package: BASE+11 включает #601 и F3 margin fix, #602 входит в CC files. DERIVED/SHA/ordered patches, launcher/deps, backup и code-only rollback проверяются по [manifest](pg10-2-release-manifest.json) и [architecture addendum](../R088_ARCHITECTURE_AND_SAFETY_20261122.md). Историческое installed состояние 20.11 выше не переписано; candidate INSTALLED=NO, текущие Tasks/FINAM/SLTP/LIVE=UNKNOWN, ARM не выполнялся.


## PG10.3 candidate addendum — 01.12.2026

Подготавливается единый V20+CC SOURCE candidate по доказанному инциденту 01.12: узкий post-cancel ACK `DISABLED` verifier, durable-only HALT reconciliation/adopt точной ручной защиты и публикация 49-символьного Inside FAULT в CC. Торговая модель R088 и H1 не изменяются. Новый ordered patch №12 и обновлённый R070 module включены в [release manifest](pg10-2-release-manifest.json); DERIVED identities и технические границы — [architecture addendum](../R088_ARCHITECTURE_AND_SAFETY_20261122.md).

Контрольный ручной SLTP Inside `96977563` на историческом срезе 19:11 МСК не является состоянием будущей установки. Перед любым reconcile требуется новый FINAM GET-only срез. Боевой SQLite/restart/ARM/reconcile в подготовке не выполняются. Процедуры открытых защищённых позиций, остановка при UNKNOWN и текущий FLAT-only installer gate описаны в [CC-08](../../ControlCenter/docs/V20_CC08_OPERATIONS.md). Merge/install требуют отдельного решения владельца; LIVE PASS не заявляется.

Финальная самопроверка PR дополнительно устранила блокировку no-active cleanup при HALT, ownership для непустого operator client ID, незавершённое освобождение резерва после crash между marker и `_close_flat()`, а также cancel в гонке, когда активный SLTP появлялся в повторном snapshot. DERIVED regressions 7/7 PASS покрывают empty/nonempty client ID, VALUE/PERCENT adopt, идемпотентные повторные циклы, естественный FLAT не-adopted IMOEXF и запрет broker writes. Это mock/offline результат, не LIVE PASS.

Повторное независимое review HEAD `24b9623521c9c7e6909bc7bd18e159fe2cebdbb4` подтвердило ещё два дефекта. P1: общий guard перехватывал ожидаемый `UNKNOWN_POST_REQUIRE_BROKER_RECONCILIATION` штатного ENTRY до initial SLTP. Теперь исключение действует только для текущего ACK/PARTIAL_FILL/FILL entry с broker ID и account-bound submission checkpoint; строгие order/fill/position/quantity проверки и последующий активный 100% read-back обязательны. P2: frozen-exit cleanup игнорировал активную REGULAR в повторном snapshot. Теперь любая активная non-SLTP заявка инструмента даёт WAIT без marker/cancel/reserve release; SLTP-race guard сохранён.

Обязательный DERIVED release harness исполняет **14/14 PASS**, включая полный ENTRY→ACK→FILL→один initial SLTP→active 100% read-back→checkpoint clear, reopen SQLite после ACK/FILL без повторного ENTRY, настоящий HALT, missing-stop read-back, REGULAR active→WAIT→CANCELLED/FLAT→однократный cleanup, FILLED-position и GET-failure отказы. R088 и BASE version не изменены; это не LIVE PASS.

Выбранный будущий маршрут — CC-first, естественное закрытие существующими брокерскими SLTP, свежий FINAM FLAT/0 active 3/3, затем существующий installer без ослабления gates. Сохранённые Inside ledger mismatch и durable HALT не требуют ручной правки SQLite: установленный BASE+12 выполняет штатный cleanup и однократное освобождение резервов. Ретроактивный adopt закрытой позиции и переписывание R070 истории не производятся. Установка с открытыми позициями остаётся невозможной для этого package; protected-position installer не создаётся.
