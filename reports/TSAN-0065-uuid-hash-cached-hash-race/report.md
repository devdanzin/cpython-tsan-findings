# Data race: `_uuid.UUID` reads and writes `cached_hash` non-atomically (`Uuid_hash`, `Modules/_uuidmodule.c`)

*The C implementation of* `_uuid.UUID` *(*`Uuid_hash`*,* `Modules/_uuidmodule.c`*) lazily caches its hash in a plain* `Py_hash_t cached_hash` *struct field with no atomic operations or locking. When multiple threads concurrently call* `hash()` *on a shared, freshly-created* `UUID` *object in a free-threaded build,* `Uuid_hash` *races on* `uuid->cached_hash` *(*`:1529` *read vs* `:1530` *write). Unlike* `str` *and* `bytes`*, which guard their cached hash with relaxed atomics under* `Py_GIL_DISABLED`*,* `_uuid.UUID` *uses plain loads and stores.*

## Summary

`Uuid_hash` lazily populates `uuid->cached_hash` (initialized to `-1` in `Uuid_new` at `:1034`) with plain C accesses:

```c
static Py_hash_t
Uuid_hash(PyObject *op)
{
    uuidobject *uuid = uuidobject_CAST(op);
    // UUIDs are very often used in dicts/sets, so it makes
    // sense to cache the computed hash (like we do for str).
    if (uuid->cached_hash == -1) {                                       /* :1529  plain READ */
        uuid->cached_hash = Py_HashBuffer(uuid->bytes, sizeof(uuid->bytes)); /* :1530  plain WRITE */
    }
    return uuid->cached_hash;                                            /* :1532  plain READ */
}
```

When two threads first hash the same `UUID` instance concurrently (for example, inserting or looking up shared `UUID` objects in a `dict` or `set`), one thread writes `uuid->cached_hash` at `:1530` while another reads it at `:1529` / `:1532`, triggering a ThreadSanitizer data race.

## Reproducer

```python
import sys
import threading
import uuid

NTHREADS = 4
COUNT = 500


def worker(uuids, barrier):
    barrier.wait()
    for u in uuids:
        hash(u)


def main():
    uuids = [uuid.UUID(int=i) for i in range(COUNT)]
    barrier = threading.Barrier(NTHREADS)
    threads = [
        threading.Thread(target=worker, args=(uuids, barrier))
        for _ in range(NTHREADS)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
    print("done")
```

Run (free-threaded + TSan build):

```sh
DEBUGINFOD_URLS= PYTHON_GIL=0 \
  TSAN_OPTIONS="halt_on_error=1:symbolize=1:exitcode=66:history_size=4" \
  setarch -R ./python repro.py
```

Deterministic: **5/5** runs exit **66** in ~1 s. `SUMMARY` reports `Modules/_uuidmodule.c:1529 in Uuid_hash` (read) racing `Modules/_uuidmodule.c:1530 in Uuid_hash` (previous write). Full TSan report in `tsan_report.txt`.

## Root cause

`uuidobject` stores `Py_hash_t cached_hash` and mutates it lazily inside `Uuid_hash()` without using atomic load/store helpers. Under the GIL only one thread executes `Uuid_hash()` at a time; in the free-threaded (`--disable-gil`) build, concurrent `hash()` calls on the same `UUID` object produce an unsynchronized read/write race on `uuid->cached_hash`. The comment on line 1528 explicitly cites `str` as the precedent, but omits the relaxed atomic accessors that `str` and `bytes` (`_PyBytes_GET_CACHED_HASH` / `_PyBytes_SET_CACHED_HASH`) use under `Py_GIL_DISABLED`.

## Impact / severity

**Low-to-moderate.** Strictly speaking this is a C11 data race (undefined behavior) on an immutable standard-library value type commonly shared across threads as dictionary/set keys. Because `Py_HashBuffer` computes a deterministic value from immutable `uuid->bytes`, memory corruption is unlikely on typical 64-bit targets, but it violates CPython's free-threading zero-TSan-race bar and fails under ThreadSanitizer. Free-threaded build only.

## Suggested fix

Use relaxed atomic load/store on `uuid->cached_hash` (matching `bytes_hash` in `Objects/bytesobject.c` and `_PyBytes_GET_CACHED_HASH` in `Include/internal/pycore_bytesobject.h`), returning the local `hash` variable rather than re-reading the struct field:

```c
static Py_hash_t
Uuid_hash(PyObject *op)
{
    uuidobject *uuid = uuidobject_CAST(op);
    Py_hash_t hash = _Py_atomic_load_ssize_relaxed(&uuid->cached_hash);
    if (hash == -1) {
        hash = Py_HashBuffer(uuid->bytes, sizeof(uuid->bytes));
        _Py_atomic_store_ssize_relaxed(&uuid->cached_hash, hash);
    }
    return hash;
}
```

## Notes

- Verified on CPython `3.16.0a2+dev` (`heads/main:f18fb837869`, `--disable-gil --with-pydebug --with-thread-sanitizer`, GCC 13.3.0).
- Found by ThreadSanitizer fuzzing (`fusil --tsan`, 200-session stdlib run, vehicle `uuid-warning_threadsanitizer_data_race-tsanNEW`).
- Signature emitted by `fusil/python/tsan_dedup.py`: `Modules/_uuidmodule.c:Uuid_hash | Modules/_uuidmodule.c:Uuid_hash`.
