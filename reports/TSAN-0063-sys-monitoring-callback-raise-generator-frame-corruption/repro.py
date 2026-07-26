"""Minimal repro — finding ①: a raising sys.monitoring PY_RETURN callback corrupts the eval
frame while a C function consumes a generator -> CPython aborts on an eval-loop integrity assert.

    Python/generated_cases.c.h:13772: Assertion `STACK_LEVEL() >= level' failed
    (sibling faces seen in the wild: `throwflag` @:5178, `!PyStackRef_IsNull(GETLOCAL(oparg))` @:9762)

Crash stack (identical to the fuzzer's fleet finds):
    _PyEval_EvalFrameDefault  (the aborting generator frame)
    gen_send_ex2 / gen_iternext            Objects/genobject.c
    list_extend_iter_lock_held             Objects/listobject.c
    PyUnicode_Join / sum / list(...)       (any C consumer that iterates the generator)

Essential ingredients (characterised by reduction):
  * sys.monitoring PY_RETURN events enabled, with a callback that RAISES (a non-callable callback,
    which raises TypeError when dispatched, triggers it identically).
  * a GENERATOR consumed by a C-level function (sum() / list() / str.join()). A materialised list
    or a plain (non-generator) call does NOT trigger it -- the generator-frame resume is the point
    where the instrumentation leaves the stack inconsistent.

NOT free-threading specific: deterministic (100%), single-threaded. Reproduces on a normal GIL
debug build (debug-gil-nojit), the free-threaded build (debug-ft-nojit), and under ASan. Needs a
Py_DEBUG build for the assertion (a release build silently runs on a corrupted frame).

Run:  <debug build>/python repro1_frame_corruption.py
"""
import sys

mon = sys.monitoring
TID = 3


def cb(*args):
    # any callback that raises while dispatched on the generator's PY_RETURN corrupts the frame
    raise ValueError("boom")


mon.use_tool_id(TID, "repro")
mon.register_callback(TID, mon.events.PY_RETURN, cb)
mon.set_events(TID, mon.events.PY_RETURN)

try:
    sum(x for x in range(3))          # C function iterating a GENERATOR under instrumentation
except BaseException:
    pass

print("no crash (unexpected on a Py_DEBUG build)")
