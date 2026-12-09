"""Bounded Windows Job Object launcher; legacy AppContainer helpers for native tests."""
import argparse
import ctypes
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

SECURITY_CAPABILITIES = 0x00020009
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
SE_GROUP_ENABLED = 0x00000004
KILL_ON_JOB_CLOSE = 0x00002000
WAIT_TIMEOUT = 0x00000102
ERROR_ALREADY_EXISTS = 0x800700B7


class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", w.LPVOID), ("Attributes", w.DWORD)]


class SECURITY_CAPABILITIES_STRUCT(ctypes.Structure):
    _fields_ = [("AppContainerSid", w.LPVOID),
                ("Capabilities", ctypes.POINTER(SID_AND_ATTRIBUTES)),
                ("CapabilityCount", w.DWORD), ("Reserved", w.DWORD)]


class STARTUPINFO(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("lpReserved", w.LPWSTR), ("lpDesktop", w.LPWSTR),
                ("lpTitle", w.LPWSTR), ("dwX", w.DWORD), ("dwY", w.DWORD),
                ("dwXSize", w.DWORD), ("dwYSize", w.DWORD),
                ("dwXCountChars", w.DWORD), ("dwYCountChars", w.DWORD),
                ("dwFillAttribute", w.DWORD), ("dwFlags", w.DWORD),
                ("wShowWindow", w.WORD), ("cbReserved2", w.WORD),
                ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
                ("hStdInput", w.HANDLE), ("hStdOutput", w.HANDLE), ("hStdError", w.HANDLE)]


class STARTUPINFOEX(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFO), ("lpAttributeList", w.LPVOID)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE),
                ("dwProcessId", w.DWORD), ("dwThreadId", w.DWORD)]


class BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong), ("LimitFlags", w.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", w.DWORD), ("Affinity", ctypes.c_size_t),
                ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


def _api(use_appcontainer=True):
    if os.name != "nt":
        raise ValueError("APPCONTAINER_WINDOWS_ONLY")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    common = {
        "CreateJobObjectW": ([w.LPVOID, w.LPVOID], w.HANDLE),
        "CloseHandle": ([w.HANDLE], w.BOOL),
        "SetInformationJobObject": ([w.HANDLE, w.DWORD, w.LPVOID, w.DWORD], w.BOOL),
        "AssignProcessToJobObject": ([w.HANDLE, w.HANDLE], w.BOOL),
        "ResumeThread": ([w.HANDLE], w.DWORD),
        "TerminateProcess": ([w.HANDLE, w.UINT], w.BOOL),
        "TerminateJobObject": ([w.HANDLE, w.UINT], w.BOOL),
        "GetExitCodeProcess": ([w.HANDLE, ctypes.POINTER(w.DWORD)], w.BOOL),
        "DeleteProcThreadAttributeList": ([w.LPVOID], w.BOOL),
        "LocalFree": ([w.LPVOID], w.LPVOID),
    }
    for name, (args, result) in common.items():
        function = getattr(kernel, name)
        function.argtypes, function.restype = args, result
    if not use_appcontainer:
        return kernel, None
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    kernel.DeriveCapabilitySidsFromName = ctypes.WinDLL("KernelBase").DeriveCapabilitySidsFromName
    signatures = {
        "CreateAppContainerProfile": ([w.LPCWSTR, w.LPCWSTR, w.LPCWSTR,
            ctypes.POINTER(SID_AND_ATTRIBUTES), w.DWORD, ctypes.POINTER(w.LPVOID)], w.LONG),
        "DeriveAppContainerSidFromAppContainerName": ([w.LPCWSTR, ctypes.POINTER(w.LPVOID)], w.LONG),
        "DeleteAppContainerProfile": ([w.LPCWSTR], w.LONG),
        "DeriveCapabilitySidsFromName": ([w.LPCWSTR, ctypes.POINTER(w.LPVOID),
            ctypes.POINTER(w.DWORD), ctypes.POINTER(w.LPVOID), ctypes.POINTER(w.DWORD)], w.BOOL),
        "FreeSid": ([w.LPVOID], w.LPVOID),
    }
    for name, (args, result) in signatures.items():
        library = advapi if name == "FreeSid" else userenv if "AppContainer" in name else kernel
        function = getattr(library, name)
        function.argtypes, function.restype = args, result
        setattr(kernel, name, function)
    return kernel, advapi


def _sid_string(sid):
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi.ConvertSidToStringSidW.argtypes = [w.LPVOID, ctypes.POINTER(w.LPWSTR)]
    advapi.ConvertSidToStringSidW.restype = w.BOOL
    output = w.LPWSTR()
    if not advapi.ConvertSidToStringSidW(sid, ctypes.byref(output)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return output.value
    finally:
        ctypes.WinDLL("kernel32").LocalFree(ctypes.cast(output, w.LPVOID))


def package_sid(name, *, create=True):
    kernel, advapi = _api()
    sid = w.LPVOID()
    if create:
        result = kernel.CreateAppContainerProfile(name, name, name, None, 0, ctypes.byref(sid))
        if result != 0 and (result & 0xFFFFFFFF) != ERROR_ALREADY_EXISTS:
            raise ctypes.WinError(result)
    if not sid.value:
        result = kernel.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(sid))
        if result != 0:
            raise ctypes.WinError(result)
    try:
        return _sid_string(sid)
    finally:
        advapi.FreeSid(sid)


def delete_profile(name):
    kernel, _ = _api()
    result = kernel.DeleteAppContainerProfile(name)
    if result != 0:
        raise ctypes.WinError(result)


def _capability(kernel, name):
    groups, group_count = w.LPVOID(), w.DWORD()
    capabilities, capability_count = w.LPVOID(), w.DWORD()
    if not kernel.DeriveCapabilitySidsFromName(name, ctypes.byref(groups),
            ctypes.byref(group_count), ctypes.byref(capabilities), ctypes.byref(capability_count)):
        raise ctypes.WinError(ctypes.get_last_error())
    group_items = ctypes.cast(groups, ctypes.POINTER(w.LPVOID))
    capability_items = ctypes.cast(capabilities, ctypes.POINTER(w.LPVOID))
    try:
        if capability_count.value != 1:
            raise ValueError("APPCONTAINER_CAPABILITY_INVALID")
        return capability_items[0], groups, capabilities, group_items, group_count.value
    except Exception:
        for index in range(group_count.value):
            kernel.LocalFree(group_items[index])
        for index in range(capability_count.value):
            kernel.LocalFree(capability_items[index])
        kernel.LocalFree(groups)
        kernel.LocalFree(capabilities)
        raise


def _free_capability(kernel, sid, groups, capabilities, group_items, group_count):
    for index in range(group_count):
        kernel.LocalFree(group_items[index])
    kernel.LocalFree(sid)
    kernel.LocalFree(groups)
    kernel.LocalFree(capabilities)


def _check(kernel, result):
    if not result:
        raise ctypes.WinError(ctypes.get_last_error())


def _directory_size(path):
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def _run_bounded_process(profile, executable, arguments, working_directory, stdout_path,
                     stderr_path, *, capabilities=(), timeout_seconds=600,
                     python_executable=None, child_script=None, max_working_bytes=8 * 1024 ** 3,
                     additional_watch_limits=(), environment=None):
    kernel, advapi = _api(profile is not None)
    package = w.LPVOID()
    capability_data = []
    attribute_list = None
    process = w.HANDLE()
    thread = w.HANDLE()
    job = w.HANDLE()
    watchdog = None
    watchdog_stop = threading.Event()
    if type(max_working_bytes) is not int or max_working_bytes <= 0:
        raise ValueError("APPCONTAINER_WORKING_LIMIT_INVALID")
    watch_limits = [(working_directory, max_working_bytes)]
    for path, limit in additional_watch_limits:
        if type(limit) is not int or limit <= 0:
            raise ValueError("APPCONTAINER_WORKING_LIMIT_INVALID")
        watch_limits.append((path, limit))

    def over_limit():
        return any(_directory_size(path) > limit for path, limit in watch_limits)
    if profile is not None:
        profile_created = kernel.CreateAppContainerProfile(profile, profile, profile, None, 0,
                                                            ctypes.byref(package))
        if profile_created != 0 and (profile_created & 0xFFFFFFFF) != ERROR_ALREADY_EXISTS:
            raise ctypes.WinError(profile_created)
        if not package.value:
            result = kernel.DeriveAppContainerSidFromAppContainerName(profile, ctypes.byref(package))
            if result != 0:
                raise ctypes.WinError(result)
    try:
        startup = STARTUPINFOEX()
        startup.StartupInfo.cb = ctypes.sizeof(STARTUPINFO)
        flags = CREATE_SUSPENDED | CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT
        if profile is not None:
            rows = []
            for name in capabilities:
                data = _capability(kernel, name)
                capability_data.append(data)
                rows.append(SID_AND_ATTRIBUTES(data[0], SE_GROUP_ENABLED))
            capabilities_array = (SID_AND_ATTRIBUTES * len(rows))(*rows) if rows else None
            security = SECURITY_CAPABILITIES_STRUCT(package, capabilities_array, len(rows), 0)
            size = ctypes.c_size_t()
            kernel.InitializeProcThreadAttributeList.argtypes = [w.LPVOID, w.DWORD, w.DWORD,
                                                                   ctypes.POINTER(ctypes.c_size_t)]
            kernel.InitializeProcThreadAttributeList.restype = w.BOOL
            kernel.InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(size))
            if ctypes.get_last_error() != 122:
                raise ctypes.WinError(ctypes.get_last_error())
            attribute_list = ctypes.create_string_buffer(size.value)
            _check(kernel, kernel.InitializeProcThreadAttributeList(attribute_list, 2, 0, ctypes.byref(size)))
            kernel.UpdateProcThreadAttribute.argtypes = [w.LPVOID, w.DWORD, ctypes.c_size_t,
                w.LPVOID, ctypes.c_size_t, w.LPVOID, w.LPVOID]
            kernel.UpdateProcThreadAttribute.restype = w.BOOL
            _check(kernel, kernel.UpdateProcThreadAttribute(attribute_list, 0, SECURITY_CAPABILITIES,
                ctypes.byref(security), ctypes.sizeof(security), None, None))
            startup.StartupInfo.cb = ctypes.sizeof(startup)
            startup.lpAttributeList = ctypes.cast(attribute_list, w.LPVOID)
            flags |= EXTENDED_STARTUPINFO_PRESENT
        for path in (stdout_path, stderr_path):
            if any(character in str(path) for character in ('%', '^', '&', '|', '<', '>', '"', '\r', '\n')):
                raise ValueError("APPCONTAINER_OUTPUT_PATH_INVALID")
        runner = Path(working_directory) / (".cc-appcontainer-request.json" if profile is not None else ".cc-process-request.json")
        runner.write_text(json.dumps({"executable": executable, "arguments": list(arguments),
                                      "stdout": str(stdout_path), "stderr": str(stderr_path)}),
                          encoding="utf-8")
        python_executable = python_executable or str(Path(sys.executable).resolve())
        child = str(Path(child_script).resolve()) if child_script else str(
            Path(__file__).with_name("sandbox_child.py").resolve())
        command = ctypes.create_unicode_buffer(subprocess.list2cmdline(
            [python_executable, "-I", "-B", child, str(runner)]))
        information = PROCESS_INFORMATION()
        environment_block = None
        if environment is not None:
            if (type(environment) is not dict
                    or any(type(key) is not str or type(value) is not str or not key
                           or "=" in key or "\0" in key or "\0" in value
                           for key, value in environment.items())):
                raise ValueError("APPCONTAINER_ENVIRONMENT_INVALID")
            text = "\0".join(key + "=" + value for key, value in sorted(environment.items())) + "\0\0"
            environment_block = ctypes.create_unicode_buffer(text, len(text) + 1)
        kernel.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, w.LPVOID, w.LPVOID, w.BOOL,
            w.DWORD, w.LPVOID, w.LPCWSTR, ctypes.POINTER(STARTUPINFOEX),
            ctypes.POINTER(PROCESS_INFORMATION)]
        kernel.CreateProcessW.restype = w.BOOL
        job = kernel.CreateJobObjectW(None, None)
        _check(kernel, job)
        limit = EXTENDED_LIMIT_INFORMATION()
        limit.BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
        _check(kernel, kernel.SetInformationJobObject(job, 9, ctypes.byref(limit), ctypes.sizeof(limit)))
        try:
            _check(kernel, kernel.CreateProcessW(python_executable, command, None, None, False,
                flags,
                environment_block, str(working_directory), ctypes.byref(startup), ctypes.byref(information)))
            process, thread = information.hProcess, information.hThread
            _check(kernel, kernel.AssignProcessToJobObject(job, process))
            _check(kernel, kernel.ResumeThread(thread))
            def watch_directory():
                while not watchdog_stop.wait(0.2):
                    if over_limit():
                        kernel.TerminateJobObject(job, 125)
                        return
            watchdog = threading.Thread(target=watch_directory, daemon=True)
            watchdog.start()
        except Exception:
            if process:
                kernel.TerminateProcess(process, 125)
            kernel.TerminateJobObject(job, 125)
            raise
        kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        kernel.WaitForSingleObject.restype = w.DWORD
        wait = kernel.WaitForSingleObject(process, int(timeout_seconds * 1000))
        if wait == WAIT_TIMEOUT:
            kernel.TerminateJobObject(job, 124)
            kernel.WaitForSingleObject(process, 5000)
            return 124
        if wait != 0:
            raise ctypes.WinError(ctypes.get_last_error())
        exit_code = w.DWORD()
        _check(kernel, kernel.GetExitCodeProcess(process, ctypes.byref(exit_code)))
        if over_limit():
            return 125
        return exit_code.value
    finally:
        watchdog_stop.set()
        if watchdog is not None:
            watchdog.join(timeout=2)
        if thread:
            kernel.CloseHandle(thread)
        if process:
            kernel.CloseHandle(process)
        if job:
            kernel.CloseHandle(job)
        if attribute_list is not None:
            kernel.DeleteProcThreadAttributeList(attribute_list)
        for data in capability_data:
            _free_capability(kernel, *data)
        if package.value:
            advapi.FreeSid(package)


def run_host_process(executable, arguments, working_directory, stdout_path, stderr_path, **kwargs):
    """Ordinary Windows child in a bounded Job Object; not an access-control sandbox."""
    return _run_bounded_process(None, executable, arguments, working_directory, stdout_path, stderr_path, **kwargs)


def run_appcontainer(profile, executable, arguments, working_directory, stdout_path, stderr_path, **kwargs):
    """Legacy entrypoint used by historical native isolation tests."""
    return _run_bounded_process(profile, executable, arguments, working_directory, stdout_path, stderr_path, **kwargs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--executable", required=True)
    parser.add_argument("--working-directory", required=True)
    parser.add_argument("--stdout", required=True)
    parser.add_argument("--stderr", required=True)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--capability", action="append", default=[])
    parser.add_argument("arguments", nargs="*")
    args = parser.parse_args(argv)
    if not 1 <= args.timeout <= 86400:
        raise SystemExit("APPCONTAINER_TIMEOUT_INVALID")
    code = run_appcontainer(args.profile, args.executable, args.arguments,
                            args.working_directory, args.stdout, args.stderr,
                            capabilities=args.capability, timeout_seconds=args.timeout)
    print(json.dumps({"appcontainer_exit": code, "package_sid": package_sid(args.profile)}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
