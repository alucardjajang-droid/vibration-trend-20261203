"""Vibration trend classification and onset estimation.

Reads one JSON line {"timestamps": [...], "values": [...]} from the single
.in file in MAKEFUN_INPUT_DIR (default /input) and writes one JSON line
{"label": ..., "onset_time": ...} to the matching .out file in
MAKEFUN_OUTPUT_DIR (default /output).

Method (stdlib only, deterministic, O(n)):
  1. Drop low "floor" readings logged during inactive periods (values below
     25% of the overall median).
  2. Rules A/B: fewer than 15 active readings, or an active span under
     14 days, means insufficient_data.
  3. Summarise the series with window medians (robust to glitches, cycles
     and recurring operating levels). The baseline is the median of the
     first two windows; a departure must exceed the baseline by the larger
     of 15% and twice the baseline spread.
  4. Find the onset as the first sustained elevation of a 5-point rolling
     median (a run of at least 4 elevated readings spanning at least 2
     days); brief restart transients fail the run test and are skipped.
     A second pass re-estimates the baseline from the pure pre-onset period
     so gradual rises are located accurately.
  5. Rule C: a departure seen only in the last 2-5 readings is
     insufficient_data. Confirmed changes need >=6 readings before onset
     spanning >=10 days and >=7 at/after onset spanning >=14 days.
  6. Shape: if the post-onset peak recovers more than halfway back toward
     the baseline it is a spike_recovery; else if the level takes over a
     quarter of the series span to climb from 20% to 80% of its final
     rise it is a sustained_rise; otherwise it is a step_stable.
"""
import json
import os
import statistics

MEDIAN = statistics.median


def classify(t, v):
    """Return (label, onset_time or None) for one series."""
    # 1. floor removal
    m = MEDIAN(v)
    if m <= 0:
        m = max(v) if v else 1.0
    thr = 0.25 * m
    act = [(ti, vi) for ti, vi in zip(t, v) if vi >= thr]
    at = [a[0] for a in act]
    # 2. rules A and B
    if len(act) < 15:
        return "insufficient_data", None
    if at[-1] - at[0] < 14:
        return "insufficient_data", None
    ct = at
    cv = [a[1] for a in act]
    # 3. window medians
    k = min(10, max(4, len(act) // 5))
    wins = []
    per = len(act) // k
    for w in range(k):
        s = w * per
        e = (w + 1) * per if w < k - 1 else len(act)
        seg = act[s:e]
        wins.append((MEDIAN([x[0] for x in seg]), MEDIAN([x[1] for x in seg])))
    lev = [w[1] for w in wins]
    # 4. baseline + spread-aware departure threshold (first two windows only,
    # so an early change cannot inflate the baseline spread)
    early = lev[:2]
    base = MEDIAN(early)
    spread = max(early) - min(early)
    dep_thr = base + max(0.15 * base, 2.0 * spread)
    late = MEDIAN(lev[-2:])
    # 5-point rolling median (robust smoothed level)
    roll = []
    for i in range(len(act)):
        lo = max(0, i - 2)
        hi = min(len(act), i + 3)
        roll.append(MEDIAN([act[j][1] for j in range(lo, hi)]))
    peak = max(max(lev), max(roll))
    # 5. no departure? check for a small tail departure (rule C)
    if peak < dep_thr:
        tail_run = 0
        for i in range(len(act) - 1, -1, -1):
            if cv[i] > dep_thr:
                tail_run += 1
            else:
                break
        if 2 <= tail_run <= 5:
            return "insufficient_data", None
        return "no_change", None
    # 6. onset: first rolling-median crossing confirmed by an elevated run
    # (at least 4 readings spanning at least 2 days); a run reaching the
    # end with 2-5 readings is a tail departure (rule C)
    onset_idx = None
    for i in range(len(act)):
        if roll[i] > dep_thr:
            run = 0
            for j in range(i, len(act)):
                if roll[j] > dep_thr:
                    run += 1
                else:
                    break
            if run >= 4:
                run_span = ct[min(i + run - 1, len(act) - 1)] - ct[i]
                if run_span >= 2.0:
                    onset_idx = i
                    break
                if i + run >= len(act) and 2 <= run <= 5:
                    return "insufficient_data", None
            else:
                if i + run >= len(act) and 2 <= run <= 5:
                    return "insufficient_data", None
    if onset_idx is None:
        return "no_change", None
    onset = ct[0] if onset_idx == 0 else 0.5 * (ct[onset_idx - 1] + ct[onset_idx])
    # 6b. two-pass refinement: re-estimate the baseline from the pure
    # pre-onset period, then re-detect the crossing (gradual rises cross
    # a spread-inflated threshold late)
    try:
        pre_cut = onset - 5.0
        pre_vals = [cv[i] for i in range(len(act)) if ct[i] < pre_cut]
        if len(pre_vals) >= 6:
            b2 = MEDIAN(pre_vals)
            pw = []
            pp = max(1, len(pre_vals) // 3)
            for w in range(3):
                seg = pre_vals[w * pp:(w + 1) * pp] if w < 2 else pre_vals[2 * pp:]
                if seg:
                    pw.append(MEDIAN(seg))
            sp2 = (max(pw) - min(pw)) if len(pw) > 1 else 0.0
            thr2 = b2 + max(0.15 * b2, 2.0 * sp2)
            if thr2 < dep_thr:
                for i in range(len(act)):
                    if roll[i] > thr2:
                        run = 0
                        for j in range(i, len(act)):
                            if roll[j] > thr2:
                                run += 1
                            else:
                                break
                        if run >= 4:
                            rs = ct[min(i + run - 1, len(act) - 1)] - ct[i]
                            if rs >= 2.0:
                                onset_idx = i
                                onset = ct[0] if i == 0 else 0.5 * (ct[i - 1] + ct[i])
                                break
    except Exception:
        pass
    # 7. rule C: departure only at the very end, 2-5 elevated readings,
    # tail under 7 days
    pre_act = [x for x in at if x < onset]
    first_elev = ct[onset_idx]
    if pre_act:
        mid = 0.5 * (pre_act[-1] + first_elev)
        tail_days = at[-1] - mid
        elev = [cv[i] for i in range(onset_idx, len(act)) if cv[i] > dep_thr]
        if 2 <= len(elev) <= 5 and tail_days < 7:
            return "insufficient_data", None
    # 8. confirmation requirements
    pre = [x for x in at if x < onset]
    post = [x for x in at if x >= onset]
    if len(pre) < 6 or (pre[-1] - pre[0] if len(pre) > 1 else 0) < 10:
        return "insufficient_data", None
    if len(post) < 7 or (post[-1] - post[0] if len(post) > 1 else 0) < 14:
        return "insufficient_data", None
    # 9. shape: spike vs step vs rise (peak measured after onset only)
    peak_post = max(roll[onset_idx:]) if onset_idx < len(roll) else peak
    if peak_post > base * 1.3:
        rec = (peak_post - late) / (peak_post - base) if peak_post > base else 0
        if rec > 0.5:
            return "spike_recovery", onset
    lo_lev = base + 0.2 * (late - base)
    hi_lev = base + 0.8 * (late - base)
    t_lo = None
    t_hi = None
    for i in range(onset_idx, len(act)):
        if t_lo is None and roll[i] > lo_lev:
            t_lo = ct[i]
        if t_lo is not None and roll[i] > hi_lev:
            t_hi = ct[i]
            break
    span = at[-1] - at[0]
    if t_lo is not None and t_hi is not None and span > 0:
        if (t_hi - t_lo) > 0.25 * span:
            return "sustained_rise", onset
    post_c = [(ct[i], cv[i]) for i in range(onset_idx, len(act))]
    m = len(post_c)
    if m >= 8:
        h = m // 2
        l1 = MEDIAN([x[1] for x in post_c[:h]])
        l2 = MEDIAN([x[1] for x in post_c[h:]])
        t1 = MEDIAN([x[0] for x in post_c[:h]])
        t2 = MEDIAN([x[0] for x in post_c[h:]])
        if t2 > t1 and l1 > 0 and (l2 - l1) / l1 > 0.20:
            return "sustained_rise", onset
    return "step_stable", onset


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
    for name in names:
        stem = name[:-3]
        with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
            data = json.loads(fh.read())
        label, onset = classify(data["timestamps"], data["values"])
        out = {"label": label, "onset_time": onset}
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, stem + ".out"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps(out) + "\n")


if __name__ == "__main__":
    main()
