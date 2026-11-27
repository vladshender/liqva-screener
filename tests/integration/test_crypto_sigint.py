"""Production CLI signal regressions, bounded in children with terminate/kill/reap."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


CHILD = r"""
import hashlib
import json
from pathlib import Path
import signal
import sqlite3
import sys
import threading
import time
import zipfile

import duckdb
import liqva.crypto_ingest as module
from liqva.domain.v2 import MarketType

mode, base = sys.argv[1], Path(sys.argv[2])
base.mkdir(parents=True, exist_ok=True)

def report(**values):
    print(json.dumps(values), flush=True)

def arguments(inbox, name, checksum, root):
    sys.argv = ['crypto_ingest', 'ingest', '--source-root', str(inbox), '--file', name,
                '--sha256', checksum, '--symbol', 'BTCUSDT', '--market', 'spot',
                '--period', '2025-01', '--variant', 'no-header', '--output-root', str(root)]

previous_handler = signal.getsignal(signal.SIGINT)

if mode == 'writer':
    with module.writer_root(base / 'v2'):
        report(writer_acquired=True)
    sys.exit(0)

if mode == 'handler':
    def locked_ingest(source, root, *, control):
        with control.lock:
            report(entered_control_lock=True)
            handler = signal.getsignal(signal.SIGINT)
            assert callable(handler)
            signal.raise_signal(signal.SIGINT)
            signal.raise_signal(signal.SIGINT)
            report(returned_from_handler=True)
        assert control.is_cancelled()
        try:
            control.check()
        except ValueError as error:
            assert str(error) == 'ingest_cancelled'
        else:
            raise AssertionError('signal request not visible to check')
        return {'handler_returned': True}
    module.ingest = locked_ingest
    arguments(base, 'unused.zip', '0' * 64, base / 'unused')
    module.main()
elif mode in ('native_signal', 'native_programmatic', 'native_main_signal'):
    def native_ingest(source, root, *, control):
        native = duckdb.connect(config={'threads': 1, 'memory_limit': '128MiB',
                                       'max_temp_directory_size': '0B'})
        native.execute('SET enable_progress_bar=true')
        native.execute('SET enable_progress_bar_print=false')
        done = threading.Event()
        failures = []
        with control.lock:
            control.native = native
        def query():
            try:
                native.execute('SELECT sum(i) FROM range(1000000000000) t(i)')
            except duckdb.InterruptException:
                failures.append('interrupted')
            finally:
                done.set()
        def request():
            deadline = time.monotonic() + 5
            while native.query_progress() < 0:
                assert time.monotonic() < deadline, 'query never entered native work'
                time.sleep(0.001)
            if mode == 'native_programmatic':
                control.cancel()
                control.cancel()
            else:
                signal.raise_signal(signal.SIGINT)
                signal.raise_signal(signal.SIGINT)
            if mode != 'native_main_signal':
                assert control.cancelled.wait(5), 'dispatcher never interrupted native work'
        if mode == 'native_main_signal':
            trigger = threading.Thread(target=request, daemon=True)
            trigger.start()
            query()  # real main-thread DuckDB query, signal requested from another thread
            trigger.join(5)
            assert not trigger.is_alive()
        else:
            worker = threading.Thread(target=query, daemon=True)
            worker.start()
            try:
                request()  # production handler executes on main Python thread
                assert done.wait(5), 'active query did not stop'
            finally:
                control.cancel()
                worker.join(5)
            assert not worker.is_alive()
        with control.lock:
            control.native = None
            native.close()
        control.cancel()
        control.cancel()  # cleared lifetime pointer prevents interrupting a closed connection
        assert failures == ['interrupted'], failures
        assert control.is_cancelled()
        return {'native_interrupted': True, 'mode': mode}
    module.ingest = native_ingest
    arguments(base, 'unused.zip', '0' * 64, base / 'unused')
    module.main()
else:
    inbox = base / 'inbox'
    inbox.mkdir()
    def archive(name, day, event):
        path = inbox / name
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('trades.csv', f'{event},123.00000001,0.1,1,2,{day},false,True\n')
        return module.ArchiveSource(inbox, name, module.file_hash(path), 'BTCUSDT',
                                    MarketType.SPOT, '2025-01', 'no-header')
    initial = archive('first.zip', 1735689600007000, 1)
    root = base / 'v2'
    module.ingest(initial, root)
    with sqlite3.connect(root / 'crypto-v2.sqlite3') as db:
        before = module.snapshot(db, initial.series.id)
    hashes = {p['path']: module.file_hash(root / p['path']) for p in before['partitions'].values()}
    incoming = archive('second.zip', 1735776000007000, 2)
    original_connect, original_ingest = module.duckdb.connect, module.ingest
    controls, closed, unsafe_calls = [], [], []
    class ClosingConnection:
        def __init__(self, native):
            self.native = native
            self.closing = False
            self.closed = False
        def __getattr__(self, name):
            return getattr(self.native, name)
        def interrupt(self):
            if self.closing or self.closed:
                unsafe_calls.append('interrupt overlapped close or used closed connection')
                return
            return self.native.interrupt()
        def close(self):
            control = controls[0]
            assert not control.lock.acquire(blocking=False), 'native close must own lifetime lock'
            try:
                with module.writer_root(root):
                    raise AssertionError('writer lock released before native close')
            except ValueError as error:
                assert str(error) == 'writer_busy'
            self.closing = True
            report(entered_native_close=True)
            signal.raise_signal(signal.SIGINT)
            signal.raise_signal(signal.SIGINT)
            self.native.close()
            self.closed = True
            self.closing = False
            closed.append(True)
            report(returned_from_native_close=True)
    def connect(*args, **kwargs):
        return ClosingConnection(original_connect(*args, **kwargs))
    def run(source, output, *, control):
        controls.append(control)
        def hook(point):
            if mode == 'close_cleanup' and point == 'parsed':
                control.cancel()
                control.check()  # exercise the finally-close path as well as validated-close
        return original_ingest(source, output, control=control, hook=hook)
    module.duckdb.connect, module.ingest = connect, run
    arguments(inbox, incoming.file, incoming.sha256, root)
    try:
        module.main()
    except ValueError as error:
        assert str(error) == 'ingest_cancelled', error
    else:
        raise AssertionError('cancelled ingest succeeded')
    assert closed == [True]
    assert unsafe_calls == []
    with sqlite3.connect(root / 'crypto-v2.sqlite3') as db:
        assert module.snapshot(db, initial.series.id) == before
        assert db.execute('SELECT state FROM jobs ORDER BY rowid DESC LIMIT 1').fetchone() == ('cancelled',)
        assert db.execute('SELECT count(*) FROM revisions').fetchone() == (1,)
    assert all(module.file_hash(root / p) == h for p, h in hashes.items())
    assert not list(root.glob('stage-*'))
    report(active_snapshot_preserved=True, terminal_state='cancelled', native_closed_once=True)

assert signal.getsignal(signal.SIGINT) == previous_handler
assert not any(t.name == 'crypto-sigint' for t in threading.enumerate())
report(handler_restored=True, dispatcher_reaped=True, mode=mode)
"""


def child(mode: str, root: Path, *, timeout: float = 20) -> subprocess.CompletedProcess[str]:
    project = Path(__file__).resolve().parents[2]
    env = {**os.environ, "PYTHONPATH": str(project / "backend"), "PYTHONUTF8": "1"}
    process = subprocess.Popen(
        [sys.executable, "-B", "-c", CHILD, mode, str(root)],
        cwd=project,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            stdout, stderr = process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate(timeout=3)
        pytest.fail(f"child {mode} timed out; terminated/killed and reaped: {stdout!r} {stderr!r}")
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=3)
    return subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)


@pytest.mark.parametrize(
    "mode",
    [
        "handler",
        "close_validate",
        "close_cleanup",
        "native_signal",
        "native_programmatic",
        "native_main_signal",
    ],
)
def test_production_sigint_cancellation_in_bounded_child(tmp_path: Path, mode: str) -> None:
    result = child(mode, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    messages = [json.loads(line) for line in result.stdout.splitlines()]
    assert messages[-1] == {"handler_restored": True, "dispatcher_reaped": True, "mode": mode}
    if mode.startswith("close_"):
        assert any(m.get("active_snapshot_preserved") for m in messages)
        # The previous child has exited and been reaped before the next process obtains the root.
        successor = child("writer", tmp_path)
        assert successor.returncode == 0, successor.stdout + successor.stderr
        assert json.loads(successor.stdout) == {"writer_acquired": True}
