"""V20 operator-only Streamlit entrypoint. The legacy Intel app.py is unchanged."""
from datetime import datetime, timedelta, timezone
import streamlit as st
from cc.manual_gate import export_gate
from cc.v20_contract import ROBOTS, LABELS, TTL, unconnected, age, heartbeat_health
from cc.v20_receiver import acquire
from cc.v20_staging import acquire_staging
from cc.v20_manual_export import refresh_once
from v20_admin_control import admin_ready, confirmation, submit

MSK = timezone(timedelta(hours=3))
PAGES = ("Главная", "Журнал", "Управление")

st.set_page_config(page_title="V20 · Control Center", page_icon="◈", layout="wide",
                   initial_sidebar_state="collapsed")
header, actions = st.columns([5, 1], vertical_alignment="center")
with header:
    st.title("V20 · Control Center")
    st.caption("Shallow · OBV · Inside | один проект, три независимых робота")
with actions:
    refresh = st.button("Обновить данные", key="v20-manual-refresh",
                        use_container_width=True)
    last_check_view = st.empty()
tabs = st.tabs(PAGES)


def show_time(at):
    return at.astimezone(MSK).strftime("%d.%m.%Y %H:%M:%S МСК") if at else "—"


def healthy_label(report):
    status = report["status"]
    return {"HEALTHY": "HEALTHY", "HALTED": "HALTED", "FAULT": "FAULT",
            "UNKNOWN": "UNKNOWN", "STALE": "STALE",
            "NOT_CONNECTED": "НЕ ПОДКЛЮЧЁН", "STAGING": "STAGING · LIVE OFF"}.get(status, "UNKNOWN")


def confirmed_armed_cycle(report, now):
    """Display-only proof: fresh local ARMED cycle, not broker HEALTHY."""
    last = report.get("events", ())[-1:]
    return (
        report["status"] == "UNKNOWN" and report.get("reason") == "LOCAL_REPORT"
        and report.get("engine_state") == "UNKNOWN"
        and report.get("status_reason") in ("SOURCE_ENGINE_STATE", "LOCAL_EXPOSURE_DATA_MISSING")
        and report.get("task_state") == "RUNNING"
        and report.get("kill_switch") == "ARMED"
        and heartbeat_health(report, now) == "HEALTHY" and bool(last)
        and last[0]["result"] in ("PASS", "PENDING")
        and last[0]["cycle"] == report.get("cycle")
    )


def confirmed_halted_cycle(report, now):
    """A paused robot may still have a fresh protective worker cycle."""
    last = report.get("events", ())[-1:]
    return (
        report["status"] == "HALTED" and report.get("reason") == "LOCAL_REPORT"
        and report.get("engine_state") == "HALTED"
        and report.get("task_state") == "RUNNING"
        and report.get("kill_switch") == "HALTED"
        and heartbeat_health(report, now) == "HEALTHY" and bool(last)
        and last[0]["result"] in ("PASS", "PENDING")
        and last[0]["cycle"] == report.get("cycle")
    )


def overview(snapshots, now):
    """Only operator health signals. Trading details belong in FINAM."""
    for robot in ROBOTS:
        report = snapshots[robot]
        status = report["status"]
        status_reason = report.get("status_reason", "UNKNOWN")
        current = status in ("HEALTHY", "HALTED", "FAULT")
        pulse = heartbeat_health(report, now)
        # CC-02 intentionally reports UNKNOWN for ARMED without independent
        # FINAM reconciliation. A fresh validated LOCAL_REPORT still proves
        # the observed Task/switch and the latest local worker cycle only.
        last = report.get("events", ())[-1:]
        armed_cycle = confirmed_armed_cycle(report, now)
        halted_cycle = confirmed_halted_cycle(report, now)
        observed = report.get("observed_at")
        stopped = (report.get("reason") == "LOCAL_REPORT" and status != "STALE"
                   and observed is not None and 0 <= (now - observed).total_seconds() <= TTL
                   and report.get("task_state") == "READY")
        with st.container(border=True):
            left, right = st.columns([2, 3])
            with left:
                st.subheader(LABELS[robot])
                if status == "HEALTHY":
                    st.success(healthy_label(report))
                elif armed_cycle:
                    st.info("ARMED · ЦИКЛ " + last[0]["result"])
                elif halted_cycle:
                    st.warning("HALTED · ЦИКЛ " + last[0]["result"])
                elif status == "FAULT":
                    st.error(healthy_label(report))
                elif status in ("STALE", "HALTED"):
                    st.warning(healthy_label(report))
                else:
                    st.info(healthy_label(report))
            with right:
                st.markdown("**Heartbeat:** " + {
                    "HEALTHY": "🟢 HEALTHY",
                    "STALE": "🔴 UNHEALTHY",
                    "UNKNOWN": "⚪ НЕТ ДАННЫХ",
                }[pulse])
                if status_reason == "LOCAL_POSITION_WITHOUT_STOPS":
                    st.error("Локальная позиция есть, защитные стопы отсутствуют. "
                             "Требуется авторизованная брокерская сверка; панель не подтверждает защиту FINAM.")
                elif status_reason == "LOCAL_EXPOSURE_DATA_MISSING":
                    st.caption("Локальные позиции и стопы: НЕТ ДАННЫХ — FLAT и защита не подтверждены.")
                elif status_reason == "LOCAL_EXPOSURE_CONTRADICTION":
                    st.warning("Локальные позиции и стопы противоречивы — FLAT и защита не подтверждены.")
                if status == "STAGING":
                    st.markdown("**Windows Task:** DISABLED · **Kill switch:** НЕТ ДАННЫХ")
                elif current or armed_cycle or stopped:
                    st.markdown("**Windows Task:** " + report["task_state"] +
                                " · **Kill switch:** " + report["kill_switch"])
                    if stopped and report["kill_switch"] == "ARMED":
                        st.error("Задача остановлена, входы разрешены. Выберите СБРОС, затем СТАРТ.")
                    elif stopped and report["kill_switch"] == "HALTED":
                        st.caption("Задача остановлена, входы запрещены. Для запуска выберите СТАРТ.")
                    elif armed_cycle:
                        st.caption("Подтверждён только локальный цикл. Позиции, заявки и SL/TP FINAM этим снимком не проверены.")
                    elif halted_cycle:
                        st.caption("HALTED запрещает новые входы; PASS/PENDING описывает только локальный цикл сопровождения, не защиту FINAM.")
                    error_code = report["last_error_code"]
                    if error_code not in ("NONE", "UNKNOWN"):
                        st.caption("Последняя ошибка: " + error_code)
                elif status == "STALE":
                    st.caption("Текущее состояние Task/защиты и ошибок не подтверждено")
                else:
                    if report.get("reason") == "OPERATOR_SID_MISMATCH":
                        st.caption("Проверка отклонена: SID панели не совпадает с владельцем V20 Task")
                    else:
                        st.caption("Состояние Windows Task и ошибок не подтверждено")
    with st.expander("Об источниках", expanded=False):
        st.caption("CC-04: по ручному запросу используются подтверждённые V20 READONLY-снимки или штатные operator-check V20-07. Проверки не запускают торговлю.")
        st.caption("STAGING · LIVE OFF означает лишь проверенную отключённую Windows Task и блокирующее действие на момент запроса. Не означает работоспособный runtime.")
        st.caption("HEALTHY допускается только при полных непротиворечивых локальных полях позиций/стопов; это не доказывает сделки, брокерские позиции или полное покрытие SLTP FINAM.")
        st.caption("Heartbeat: HEALTHY — свежий сигнал; UNHEALTHY — сигнал просрочен более чем на 5 минут; НЕТ ДАННЫХ — источник или подтверждённый heartbeat отсутствует.")
        st.caption("Heartbeat HEALTHY означает только свежий сигнал, а не разрешение торговли и не исправность всех компонентов.")
        st.caption("Дата рядом с кнопкой — время последней ручной проверки панелью, не обновления данных самого робота.")
        st.caption("Обновление данных — только READONLY. Команды отправляются отдельно на вкладке «Управление».")


def journal(snapshots, now):
    st.subheader("Последние циклы и диагностика")
    for robot in ROBOTS:
        report = snapshots[robot]
        with st.expander(LABELS[robot] + " · " +
                         ("ARMED" if confirmed_armed_cycle(report, now)
                          else "HALTED · ЦИКЛ " + report["events"][-1]["result"]
                          if confirmed_halted_cycle(report, now)
                          else healthy_label(report)), expanded=False):
            if report.get("reason") == "LOCAL_REPORT":
                st.caption("Источник V20 LIVE: реальные проходы live-m15.jsonl; не журнал сделок FINAM.")
            if report["events"]:
                # Show newest first; the source contract accepts up to ten worker attempts.
                recent = tuple(reversed(report["events"][-10:]))
                st.dataframe([{"Время": show_time(event["at"]),
                               "Цикл": event["cycle"], "Результат": event["result"],
                               "Причина": event["code"]} for event in recent],
                             hide_index=True, width="stretch")
            else:
                st.caption("Подтверждённых событий пока нет")
            if report["status"] == "STALE":
                st.caption("Исторические события · снимок STALE")
            if report["status"] == "STAGING":
                workers = "0" if report.get("workers_observed") == 0 else "НЕТ ДАННЫХ"
                st.caption("Staging: LIVE OFF · Worker: " + workers + " · Исполнение заблокировано")
                st.caption("Reconciliation: НЕТ ДАННЫХ · Последняя ошибка: НЕТ ДАННЫХ")


ACTIONS = {"start": "СТАРТ", "pause": "ПАУЗА", "reset": "СБРОС"}


def send_control(robot, action):
    answer = submit(robot, action, confirmation(robot, action))
    st.session_state["cc09-response"] = (robot, action, answer)


def controls():
    st.subheader("Управление")
    connected = st.session_state.get("cc07-admin-ready") is True
    if not connected:
        st.session_state.pop("cc09-confirm", None)
        st.info("Административный оператор пока не подтверждён. Нажмите «Обновить данные» для проверки.")
    else:
        st.caption("После паузы достаточно СТАРТА. После сбоя сначала проверьте результат СБРОСА.")
    for robot in ROBOTS:
        st.markdown("**" + LABELS[robot] + "**")
        local_id = robot.lower().replace("_", "-")
        for column, (action, label) in zip(st.columns(3), ACTIONS.items()):
            if column.button(label, key="cc07-" + robot.lower() + "-" + action,
                             disabled=not connected, use_container_width=True) and connected:
                st.session_state.pop("cc09-response", None)
                st.session_state.pop("cc09-confirm", None)
                if action == "pause":
                    send_control(local_id, action)
                else:
                    st.session_state["cc09-confirm"] = (local_id, action)

    pending = st.session_state.get("cc09-confirm")
    if connected and pending:
        robot, action = pending
        name = LABELS[robot.upper().replace("-", "_")]
        st.warning(name + (" — разрешить новые входы и запустить или продолжить работу?"
                           if action == "start" else
                           " — запретить новые входы и восстановить управление? "
                           "Зависший процесс может быть остановлен после проверки отсутствия позиций и заявок. "
                           "При сбое Protect3 V20 проверит исполнение исходного TP/SL. "
                           "Сопровождение других позиций может возобновиться до СТАРТА."))
        yes, no = st.columns(2)
        key = robot + "-" + action
        confirmed = yes.button("Подтвердить " + ACTIONS[action], key="cc09-yes-" + key,
                               type="primary", use_container_width=True)
        if no.button("Отмена", key="cc09-no-" + key, use_container_width=True):
            st.session_state.pop("cc09-confirm", None)
        elif confirmed:
            st.session_state.pop("cc09-confirm", None)
            send_control(robot, action)

    receipt = st.session_state.get("cc09-response")
    if not receipt:
        return
    robot, action, answer = receipt
    prefix = LABELS[robot.upper().replace("-", "_")] + " · " + ACTIONS[action] + " — "
    decision = answer["decision"]
    code = answer.get("code", "")
    if str(answer.get("phase", "")).startswith("FLAT_RECOVERY_"):
        st.error(prefix + "результат recovery неизвестен. Не повторяйте СТАРТ или СБРОС. "
                 "Требуется независимая сверка attempt receipt, marker и истории.")
    elif answer.get("phase") == "P3_REVIEW":
        st.error(prefix + "исход СБРОСА Protect3 неизвестен. Не повторяйте команду. "
                 "Сверьте задачу, переключатель, журнал и защиту в FINAM.")
    elif decision == "EXECUTED" and answer.get("protect3"):
        st.success(prefix + "V20 подтвердил исполнение исходного TP/SL. Задача выполняется. "
                   "Новые входы запрещены до отдельного СТАРТА. Сопровождение позиций возможно.")
    elif code.startswith("cc07_p3_"):
        reason = {
            "cc07_p3_case_changed": "случай изменился после подтверждения",
            "cc07_p3_release": "одноразовый допуск недействителен",
            "cc07_p3_release_expired": "время действия допуска истекло",
            "cc07_p3_worker": "не подтверждена версия работающего процесса",
            "cc07_p3_info": "V20 не подтвердил единственный случай восстановления",
            "cc07_p3_state": "нужна работающая задача с запретом входов и подтверждённым сбоем Protect3",
            "cc07_p3_time": "нет свежих данных цикла",
            "cc07_p3_changed": "состояние изменилось во время проверки",
            "cc07_p3_reconcile": "осталась неподтверждённая команда",
            "cc07_p3_terminal_unverified": "полное исполнение исходного TP/SL не подтверждено",
            "cc07_p3_account_unverified": "защита оставшихся позиций не подтверждена",
            "cc07_p3_exit_volume_or_time": "объём или время исполнения не совпадают",
            "cc07_p3_cancel_finality_unknown": "случай или подтверждение изменились",
            "cc07_p3_postflight": "нет нового штатного цикла с запретом входов",
            "cc07_p3_result": "ответ V20 неполный или противоречивый",
        }.get(code, "проверка V20 не пройдена")
        status = "Результат неизвестен." if decision == "FAILED_UNKNOWN" else "Команда отклонена."
        st.error(prefix + "Protect3, " + reason + " (" + code + "). " + status +
                 " Не повторяйте команду. Сверьте задачу, переключатель, журнал и защиту в FINAM.")
    elif decision == "EXECUTED":
        if action == "reset":
            state = "Задача остановлена." if answer["state"] == "READY_HALTED" else "Задача выполняется."
            st.success(prefix + "новые входы запрещены. " + state +
                       " До СТАРТА проверьте причину остановки и состояние защиты.")
        elif action == "start":
            st.success(prefix + "процесс работает, новые входы разрешены (ARMED).")
        else:
            st.success(prefix + "новые входы запрещены, задача выполняется.")
    elif decision == "ALREADY_HALTED":
        st.info(prefix + "новые входы уже запрещены.")
    elif decision == "BUSY":
        st.info(prefix + "другая команда выполняется. Дождитесь её завершения.")
    elif decision == "FAILED_UNKNOWN":
        st.error(prefix + "результат не подтверждён. Не повторяйте команду. Обновите показания.")
    elif decision == "RECOVERY_REQUIRED":
        if action == "reset" or answer.get("phase") == "DURABLE_STATE_UNTRUSTED":
            st.error(prefix + "не удалось проверить историю команд. Автоматический повтор исключён.")
        else:
            st.warning(prefix + "предыдущее действие не подтверждено. Выберите СБРОС для этого робота.")
    else:
        reasons = {
            "cc07_stopped_switch_not_halted": "процесс остановлен при разрешённых входах. Выберите СБРОС.",
            "cc07_broker_flat_not_proven": "не подтверждено отсутствие открытых позиций и заявок у брокера.",
            "cc07_cycle_stale": "нет свежего рабочего цикла. Проверьте показания и выберите СБРОС.",
            "cc07_task_not_running": "процесс не работает. Проверьте состояние задачи.",
            "cc07_command_in_progress": "предыдущая команда ещё выполняется.",
            "cc07_script_hash_mismatch": "версия установленного компонента не совпадает с проверенной.",
            "cc07_reset_task_unknown": "не удалось подтвердить состояние задачи.",
            "cc07_stopped_cycle_untrusted": "последний цикл остановленного робота не распознан.",
            "cc07_reset_stock_untrusted": "ответ робота неполный или противоречивый.",
        }
        st.error(prefix + reasons.get(answer.get("code"), "проверка перед исполнением не пройдена. Обновите показания."))


def main():
    now = datetime.now(timezone.utc)
    if refresh:
        # Single explicit user refresh; no background gateway polling.
        st.session_state["cc07-admin-ready"] = admin_ready()
        st.session_state.pop("cc09-confirm", None)
        st.session_state.pop("cc09-response", None)
        try:
            with export_gate() as acquired:
                if acquired:
                    st.session_state["v20-source-refresh"] = refresh_once()
                    primary = acquire(datetime.now(timezone.utc))
                    if any(primary[robot]["status"] == "NOT_CONNECTED" for robot in ROBOTS):
                        staging = acquire_staging(datetime.now(timezone.utc))
                        st.session_state["v20-snapshots"] = {
                            robot: primary[robot] if primary[robot]["status"] != "NOT_CONNECTED"
                            else staging[robot] for robot in ROBOTS}
                    else:
                        st.session_state["v20-snapshots"] = primary
                else:
                    st.session_state["v20-snapshots"] = {
                        robot: unconnected(robot, "MANUAL_REFRESH_BUSY") for robot in ROBOTS}
        except Exception:
            st.session_state["v20-snapshots"] = {
                robot: unconnected(robot, "READONLY_UNAVAILABLE") for robot in ROBOTS}
        # Time of a completed manual attempt; a failed source remains NOT_CONNECTED.
        st.session_state["v20-last-checked-at"] = datetime.now(timezone.utc)
    # Always age against a clock taken AFTER manual acquisition, not before.
    now = datetime.now(timezone.utc)
    checked = st.session_state.get("v20-last-checked-at")
    last_check_view.caption("Последняя проверка: " + show_time(checked))
    if checked is not None and st.session_state.get("v20-source-refresh") not in (
        None, "READONLY_EXPORT_PASS", "PUBLISHER_UNAVAILABLE"):
        st.caption("Публикация источника: " + st.session_state["v20-source-refresh"])
    previous = st.session_state.get("v20-snapshots")
    snapshots = {}
    for robot in ROBOTS:
        report = previous[robot] if previous is not None and robot in previous else unconnected(robot)
        snapshots[robot] = age(report, now)
    if previous is not None:
        st.session_state["v20-snapshots"] = snapshots
    with tabs[0]:
        overview(snapshots, now)
    with tabs[1]:
        journal(snapshots, now)
    with tabs[2]:
        controls()


main()
