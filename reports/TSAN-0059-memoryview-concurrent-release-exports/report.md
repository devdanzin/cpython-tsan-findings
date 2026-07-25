# Crash: concurrent `memoryview.release()` underflows the non-atomic `mbuf->exports` counter (`_memory_release` abort) — known `#127716`

*`Objects/memoryobject.c` manages the shared managed-buffer export count `self->mbuf->exports` with plain, non-atomic accesses. Two threads calling `memoryview.release()` on views of the same buffer (or `release()` racing a read like `mv.readonly` / `mv[i]` / `hash(mv)`) race that counter: `_memory_release` (`memoryobject.c:1115`) decrements it non-atomically, so concurrent releases drive it below zero and the very next line's `assert(self->mbuf->exports > 0)` (`:1116`) aborts; a reader can also observe a half-released buffer. This is exactly what **cpython#127716** ("make memoryview thread safe in free-threading — especially concurrent releasing the memoryviews") tracks.*

_AI Disclaimer: drafted by Claude Code; reproducer created/run and backtrace captured by it, maintainer reviewed._

## Reproducer

`repro.py` — 8 threads on views of one shared `bytearray`, half `release()`+re-create, half read `readonly`/`[0]`:

```python
import threading
buf = bytearray(64)
cell = [memoryview(buf)]
NT=8; ITERS=40000
def worker(w):
    for i in range(ITERS):
        mv = cell[0]
        try:
            if w % 2 == 0: mv.release(); cell[0] = memoryview(buf)
            else: _ = mv.readonly; _ = mv[0]
        except Exception: pass
ts=[threading.Thread(target=worker,args=(w,)) for w in range(NT)]
for t in ts: t.start()
for t in ts: t.join()
```

**5/5** crash on both `debug-ft-nojit` and `debug-ft-nojit-asan`. The abort has two faces of the *same* race, depending on build/scheduling — which non-atomic export counter underflows first:

- **`debug-ft-nojit-asan`** → the memoryview's own counter: `Objects/memoryobject.c:1116: _memory_release: Assertion 'self->mbuf->exports > 0' failed.`
- **plain `debug-ft-nojit`** → the exporter bytearray's counter (double-decremented negative on the release path): `Objects/bytearrayobject.c:89: bytearray_releasebuffer: Assertion 'obj->ob_exports >= 0' failed.`

TSan (`debug-ft-nojit-tsan`): `data race … memory_readonly_get` / `_memory_release` / `mbuf_release`. (Re-verified 2026-07-25.)

## Disposition

Known / tracked upstream — **cpython#127716** (open, @kumaraditya303). A prior fix (#127412 / gh-127085) addressed one `exports` race; the release-side underflow is still open under #127716. Related memoryview faces: #149816 items (129) reentrant `__index__` released-buffer deref and (132, done) non-atomic exports in `memoryview.hex`. Distinct from TSAN-0055 (`memoryiter_next` double-DECREF). This repro corroborates #127716 — not a new filing.

## Suggested fix

Make `mbuf->exports` atomic (or take the managed buffer's critical section) across `release()` and the buffer read/acquire paths, per #127716.
