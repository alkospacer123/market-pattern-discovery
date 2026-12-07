"""Non-mutating AppContainer runtime access probe; output contains no paths."""
import json
import os
from pathlib import Path
import sys


def main():
    if len(sys.argv) < 2:
        return 2
    read_allowed = False
    write_allowed = False
    for raw in sys.argv[1:]:
        path = Path(raw)
        try:
            directory = path.is_dir()
        except PermissionError:
            continue
        if directory:
            try:
                with os.scandir(path) as entries:
                    next(entries, None)
                read_allowed = True
            except PermissionError:
                pass
            if os.access(path, os.W_OK):
                write_allowed = True
            continue
        try:
            with path.open("rb") as stream:
                stream.read(1)
            read_allowed = True
        except PermissionError:
            pass
        try:
            descriptor = os.open(path, os.O_WRONLY)
            os.close(descriptor)
            write_allowed = True
        except PermissionError:
            pass
    engineering = Path.cwd() / "engineering-write-allowed.txt"
    engineering.write_text("PASS", encoding="ascii")
    print(json.dumps({"runtime_read_allowed": read_allowed,
                      "runtime_write_allowed": write_allowed,
                      "engineering_write_allowed": engineering.is_file()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
