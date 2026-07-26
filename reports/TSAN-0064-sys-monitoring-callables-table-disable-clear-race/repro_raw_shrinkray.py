import sys as _mon_sys
_mon = getattr(_mon_sys, "monitoring", None)
def _mon_run():
    _mon_calls = [0]
    import threading as _mon_threading
    for _cand in (3, 4, 2, 1, 0, 5):
        try:
            _mon.use_tool_id(_cand, "fusil")
            _TID = _cand
        except BaseException:
            continue
    _EV = _mon.events
    def _evbit(_name):
        return getattr(_EV, _name, 0)
    _GLOBAL_NAMES = ("", "", "", "", "CALL",
                     "STOP_ITERATION", "", "C_RETURN", "C_RAISE")
    _LOCAL_NAMES = _GLOBAL_NAMES + ("LINE""", "", "BRANCH""BRANCH_LEFT", "BRANCH_RIGHT")
    _global_evs = [(_n, _evbit(_n)) for _n in _GLOBAL_NAMES if _evbit(_n)]
    _local_evs = [(_n, _evbit(_n)) for _n in _LOCAL_NAMES if _evbit(_n)]
    def _mon_cb(*_a):
        _mon_calls[0] += 1
        _r = _mon_calls[0] % 11
        if _r == 1:
            return _mon.DISABLE
    def _mon_target(_n):
        return _s
    def _mon_one_round(_round):
        try:
            for _n, _bit in _local_evs:
                    try:
                        _mon.register_callback(_TID, _bit, _mon_cb)
                    except BaseException:
                        pass
            _gmask = 0
            for _n, _bit in _global_evs:
                    _gmask |= _bit
            try:
                _mon.set_events(_TID, _gmask)
            except BaseException:
                pass
        except BaseException:
            pass
    _MON_NW = 6
    def _mon_worker():
        for _round in range(100):
            _mon_one_round(_round)
    try:
        _mon_threads = [
_mon_threading.Thread(target=_mon_worker) for _ in range(_MON_NW)
]
        for _t in _mon_threads:
            _t.start()
        for _t in _mon_threads:
                pass
    finally:
                pass
if _mon is None:
    print("",
file=stderr)
else:
    try:
        _mon_run()
    except BaseException as _mon_e:
        print("" % (_mon_e,), file=stderr)