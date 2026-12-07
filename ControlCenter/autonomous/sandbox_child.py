"""Stdlib-only child entrypoint; execute one bounded JSON request without a shell."""
import json
from pathlib import Path
import subprocess
import sys
import threading


def _pump(stream, path, process, overflow):
    remaining = 1024 * 1024
    with Path(path).open("wb") as output:
        while True:
            chunk = stream.read(65536)
            if not chunk:
                return
            if remaining:
                data = chunk[:remaining]
                output.write(data)
                remaining -= len(data)
            if not remaining and not overflow[0]:
                overflow[0] = True
                process.kill()


def main():
    if len(sys.argv) != 2:
        return 2
    try:
        request_path = Path(sys.argv[1])
        raw = request_path.read_bytes()
        if not 0 < len(raw) <= 131072:
            return 2
        request = json.loads(raw)
        if (set(request) != {"executable", "arguments", "stdout", "stderr"}
                or type(request["executable"]) is not str
                or type(request["arguments"]) is not list
                or any(type(item) is not str for item in request["arguments"])
                or type(request["stdout"]) is not str or type(request["stderr"]) is not str):
            return 2
        process = subprocess.Popen([request["executable"], *request["arguments"],
            ], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        process.stdin.close()
        overflow = [False]
        with Path(request["stdout"]).open("ab") as output:
            output.write(b"SANDBOX_CHILD_START\n")
            output.flush()
        threads = [threading.Thread(target=_pump, args=(process.stdout, request["stdout"], process, overflow), daemon=True),
                   threading.Thread(target=_pump, args=(process.stderr, request["stderr"], process, overflow), daemon=True)]
        for thread in threads:
            thread.start()
        result = process.wait()
        for thread in threads:
            thread.join(timeout=2)
        if overflow[0] or any(thread.is_alive() for thread in threads):
            return 125
        return result
    except Exception as error:
        try:
            with Path(sys.argv[1]).with_name("child-error.txt").open("wb") as stream:
                stream.write(("SANDBOX_CHILD_ERROR=" + type(error).__name__ + "\n").encode("ascii"))
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
