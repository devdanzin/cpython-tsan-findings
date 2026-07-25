"""TSAN-0060 / cpython#153297 (func_set_qualname class): concurrent assignment to a
shared function object's __defaults__ (or __kwdefaults__ / __code__) double-frees the
replaced object -> _Py_NegativeRefcount abort on a free-threaded debug build.

The setters func_set_defaults (Objects/funcobject.c:776), func_set_kwdefaults (:819) and
func_set_code (:689) do a bare Py_XSETREF (read old + store new + Py_DECREF old) with NO
critical section, so two threads assigning the attribute both decref the same old object,
and a caller reading it in Python/ceval.c:initialize_locals races the free.

Run under the free-threaded build with PYTHON_GIL=0:
    PYTHON_GIL=0 .../debug-ft-nojit/python repro.py
Aborts ~every run (5/5) with:
    ./Include/refcount.h:520: _Py_NegativeRefcount: Assertion failed: object has negative ref count
    object refcount : 0
    object type name: tuple

Swap `__defaults__` -> `__kwdefaults__` (dict) or `__code__` for the other variants.
gh-153335 (the in-flight fix) does NOT cover __defaults__/__kwdefaults__/__annotate__.
"""

from threading import Thread


def shared_func(a=0, b=0):
    return a + b


def setter():
    for i in range(20000):
        try:
            shared_func.__defaults__ = (i, i)
        except Exception:
            pass


def reader():
    for _ in range(20000):
        try:
            shared_func()
        except Exception:
            pass


def main():
    threads = [Thread(target=setter) for _ in range(6)]
    threads += [Thread(target=reader) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
