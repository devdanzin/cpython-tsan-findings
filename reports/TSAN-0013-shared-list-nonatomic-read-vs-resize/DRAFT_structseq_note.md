# Draft note — structseq_new_impl reader face of the shared-list non-atomic-read race (TSAN-0013 class)

*Framing per the catalog's existing guidance: this is the reader-side residual of the KNOWN list-race
class (#129069, writes fixed by #131882) governed by the merged #142519 contract (list item reads must
use the atomic load). Not a novel "lists race" — a specific C reader that skipped the documented atomic
accessor. Post as a comment on the shared-list-reader tracking issue, or as a small standalone issue if
none fits. Maintainer go-ahead before posting.*

---

`Objects/structseq.c:structseq_new_impl` is another reader that accesses a shared `list`'s items without
the atomic load the list writer publishes with. When a C struct-sequence constructor (e.g.
`pwd.struct_passwd`, and any `PyStructSequence`) is passed a `list`, `structseq_new_impl` does:

```c
arg = PySequence_Fast(arg, "...");           /* for a list, returns the SAME object, no copy */
...
for (i = 0; i < n_unnamed_fields ...; i++)
    v = PySequence_Fast_GET_ITEM(arg, i);    /* structseq.c:234 — plain ob_item[i] read, no lock */
```

with **no `Py_BEGIN_CRITICAL_SECTION(arg)`**. Another thread appending to that same list runs
`list_resize` (`Objects/listobject.c:165`), which publishes the new `ob_item` with an atomic release
store (`_Py_atomic_store_ptr_release`). The plain read in `structseq_new_impl` races that store — the
same acquire/release mismatch as the `Py_SIZE` / `b''.join` / `marshal` reader faces already discussed
for the shared-list class; on the resize path it is a use-after-free of the freed `ob_item` array.

Minimal reproducer (free-threaded debug build, `PYTHON_GIL=0`) — aborts with a TSan data race every run:

```python
import pwd, threading

base = [b"name", b"x", 1000, 1000, b"gecos", b"/home", b"/bin/sh"]  # struct_passwd wants 7
shared = list(base)

def reader():
    for _ in range(400000):
        try: pwd.struct_passwd(shared)
        except Exception: pass

def mutator():
    for _ in range(400000):
        shared.append(0); shared.pop()   # grow/shrink ob_item -> list_resize

ts = [threading.Thread(target=reader) for _ in range(4)] + \
     [threading.Thread(target=mutator) for _ in range(4)]
for t in ts: t.start()
for t in ts: t.join()
```

```
WARNING: ThreadSanitizer: data race
  Atomic write of size 8 ... list_resize (Objects/listobject.c:165) <- _PyList_AppendTakeRef
  Previous read of size 8 ... structseq_new_impl (Objects/structseq.c:234)
SUMMARY: ThreadSanitizer: data race ... in _Py_atomic_store_ptr_release
```

Fix is the same shape as the other reader faces: have `structseq_new_impl` read the list items through
the atomic accessor (`_PyList_GetItemRef` / a critical section on `arg`) rather than
`PySequence_Fast_GET_ITEM`'s plain `ob_item[i]`.

*Found with [fusil](https://github.com/devdanzin/fusil)'s `--tsan` mode; reduced + verified by hand on a
free-threaded debug build of `main` (3.16.0a0, heads/main:a1d580430c8).*
