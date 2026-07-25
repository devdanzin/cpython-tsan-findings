import threading
buf = bytearray(64)
cell = [memoryview(buf)]
NT=8; ITERS=40000
def worker(w):
    for i in range(ITERS):
        mv = cell[0]
        try:
            if w % 2 == 0:
                mv.release(); cell[0] = memoryview(buf)
            else:
                _ = mv.readonly; _ = mv[0]
        except Exception: pass
ts=[threading.Thread(target=worker,args=(w,)) for w in range(NT)]
for t in ts: t.start()
for t in ts: t.join()
print("done-mv")
