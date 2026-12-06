"""Stdlib-only child entrypoint; execute one bounded JSON request without a shell."""
import json
from pathlib import Path
import subprocess
import sys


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
        with Path(request["stdout"]).open("wb") as output, Path(request["stderr"]).open("wb") as error:
            output.write(b"SANDBOX_CHILD_START\n")
            output.flush()
            result = subprocess.run([request["executable"], *request["arguments"]],
                                    input=b"", stdout=output, stderr=error,
                                    check=False)
        return result.returncode
    except Exception as error:
        try:
            with Path(sys.argv[1]).with_name("child-error.txt").open("wb") as stream:
                stream.write(("SANDBOX_CHILD_ERROR=" + type(error).__name__ + "\n").encode("ascii"))
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
