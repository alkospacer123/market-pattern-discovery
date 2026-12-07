import os
from pathlib import Path
import subprocess
import sys
import time

from cc.v20_file_gate import file_gate

CHILD = '''from cc.v20_file_gate import file_gate
import sys
with file_gate(sys.argv[1]) as acquired:
    print("ACQUIRED" if acquired else "BUSY", flush=True)
    sys.stdin.readline()
'''


def test_file_gate_blocks_parallel_owner_and_recovers_after_exit(tmp_path):
    lock = tmp_path / "worker.lock"
    child = subprocess.Popen([sys.executable, "-u", "-c", CHILD, str(lock)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, cwd=Path(__file__).parents[1])
    try:
        assert child.stdout.readline().strip() == "ACQUIRED"
        with file_gate(lock) as acquired:
            assert acquired is False
        child.terminate()
        child.wait(10)
        deadline = time.monotonic() + 2
        while True:
            with file_gate(lock) as acquired:
                if acquired:
                    break
            if time.monotonic() >= deadline:
                raise AssertionError("file gate did not recover after owner exit")
            time.sleep(0.01)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(10)
        child.stdin.close()
        child.stdout.close()
        child.stderr.close()


def test_file_gate_unlocks_same_byte_it_locked(tmp_path):
    lock = tmp_path / "worker.lock"
    with file_gate(lock) as acquired:
        assert acquired is True
    with file_gate(lock) as acquired:
        assert acquired is True
    assert lock.stat().st_size == 1
