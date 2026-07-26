"""TSAN-0064 repro — sys.monitoring callables-table data race.

    Python/instrumentation.c:1225  call_instrumentation_vector
        Py_CLEAR(interp->monitoring_callables[tool][event]);   <-- WRITE, *no* StopTheWorld
    Python/instrumentation.c:979   call_one_instrument
        PyObject *instrument = interp->monitoring_callables[tool][event];  <-- borrowed READ

When a callback returns `sys.monitoring.DISABLE` for an event that cannot be disabled per-location
(e.g. C_RETURN), call_instrumentation_vector takes its error branch and CLEARS the callable slot to
"prevent infinite loop" -- but, unlike the two sibling branches immediately above it (:1211/:1216,
which both wrap their mutation in _PyEval_StopTheWorld/_PyEval_StartTheWorld), this Py_CLEAR runs
with the world running. Concurrent threads dispatching the same event read that slot borrowed at
:979, so the clear races the read (and drops the callback's last reference under a thread that is
about to call it).

Expect under a --with-thread-sanitizer free-threaded build:
    WARNING: ThreadSanitizer: data race
      Write ... call_instrumentation_vector Python/instrumentation.c:1225
      Previous read ... call_one_instrument Python/instrumentation.c:979
      Location is global '_PyRuntime'

Run: PYTHON_GIL=0 DEBUGINFOD_URLS= TSAN_OPTIONS=halt_on_error=0 \
     setarch -R <debug-ft-nojit-tsan>/python tsan0064_repro.py
"""

import sys
import threading

mon = sys.monitoring
TID = 3
# C_RETURN/C_RAISE cannot be disabled per-location -> returning DISABLE reaches the unguarded
# Py_CLEAR error branch; CALL keeps dispatch (the borrowed :979 read) busy on other threads.
EVENTS = (mon.events.CALL, mon.events.C_RETURN, mon.events.C_RAISE, mon.events.STOP_ITERATION)
NTHREADS = 6
ROUNDS = 100

calls = [0]


def cb(*args):
    calls[0] += 1
    if calls[0] % 11 == 1:
        return mon.DISABLE          # -> instrumentation.c:1225 unguarded Py_CLEAR
    return None


def worker():
    for _ in range(ROUNDS):
        for bit in EVENTS:
            try:
                mon.register_callback(TID, bit, cb)   # re-arm the slot the clear emptied
            except BaseException:
                pass
        mask = 0
        for bit in EVENTS:
            mask |= bit
        try:
            mon.set_events(TID, mask)                 # keep events live -> dispatch reads :979
        except BaseException:
            pass


def main():
    mon.use_tool_id(TID, "tsan0064")
    threads = [threading.Thread(target=worker) for _ in range(NTHREADS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for tid in range(6):
        try:
            mon.set_events(tid, 0)
        except BaseException:
            pass


if __name__ == "__main__":
    main()
    print("done")
