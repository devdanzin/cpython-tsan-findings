# TSAN-0040 CRASH face (memory-safety), distinct from the value-benign length_hint cursor race.
#
# Several threads share ONE set iterator and advance it to exhaustion concurrently; on
# StopIteration the iterator is replaced. In setiter_iternext, the exhaustion path
#     si->si_set = NULL; Py_DECREF(so);
# runs OUTSIDE any per-iterator critical section (pre-#144357), so two threads sharing one
# iterator both take it and DOUBLE-DECREF the underlying set (so). The set's refcount is
# driven to zero while still referenced -> use-after-free: a later setiter_iternext derefs
# the freed set at `assert(PyAnySet_Check(so))` (Py_TYPE(so)) -> SEGV, or set_repr's element
# DECREF / GC validate_gc_objects catch the negative refcount.
#
# Crash faces (debug-ft-nojit-asan, PYTHON_GIL=0): 8/8
#   - SEGV in PyType_IsSubtype <- setiter_iternext (setobject.c: assert PyAnySet_Check(so))
#   - _Py_NegativeRefcount / validate_gc_objects "refcount too small"
#   - _Py_Dealloc <- Py_DECREF <- set_repr_lock_held (when the corrupted set is repr'd)
#
# Fixed by OPEN PR gh-144357: iternext moves the whole body under
# Py_BEGIN_CRITICAL_SECTION2(self, so) and, under Py_GIL_DISABLED, no longer does
# si_set=NULL / Py_DECREF(so) in iternext (sticky si_pos=-1; the set ref is dropped in dealloc).
# The PR adds test_length_hint_exhaust_race, essentially this pattern.
import threading

S = frozenset(range(33))
cell = [iter(S)]
NT = 8
ITERS = 200

def worker(wid):
    for _ in range(ITERS):
        it = cell[0]              # borrowed-through-a-shared-cell reference to the shared iterator
        try:
            for _ in range(4):
                next(it)          # concurrent setiter_iternext on ONE shared iterator
        except StopIteration:
            cell[0] = iter(S)     # replace on exhaustion -> constant exhaust/replace churn

ts = [threading.Thread(target=worker, args=(w,)) for w in range(NT)]
for t in ts: t.start()
for t in ts: t.join()
print("done")
