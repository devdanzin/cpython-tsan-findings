"""Candidate repro: structseq_new_impl reads a shared list's items unlocked (PySequence_Fast_GET_ITEM)
racing another thread's list resize -> the TSAN-0013 shared-list-non-atomic-read class, reached via a
C struct-sequence constructor (pwd.struct_passwd)."""
import pwd
import threading

base = [b"name", b"x", 1000, 1000, b"gecos", b"/home", b"/bin/sh"]  # struct_passwd needs 7
shared = list(base)

N = 400000


def reader():
    for _ in range(N):
        try:
            pwd.struct_passwd(shared)
        except Exception:
            pass


def mutator():
    for _ in range(N):
        shared.append(0)   # grow ob_item (may realloc, freeing the old array)
        try:
            shared.pop()   # back to 7 so the reader can proceed
        except Exception:
            pass


def main():
    ts = [threading.Thread(target=reader) for _ in range(4)]
    ts += [threading.Thread(target=mutator) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()


if __name__ == "__main__":
    main()
