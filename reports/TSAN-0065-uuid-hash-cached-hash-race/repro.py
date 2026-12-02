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
