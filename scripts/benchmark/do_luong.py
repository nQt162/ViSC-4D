"""Chỉ số dùng chung cho tập test người gán, ablation và baseline.

- diem(): accuracy, Cohen κ, macro-F1, weighted-F1, precision / recall / F1 từng nhãn; tùy chọn khoảng tin cậy 95% bằng bootstrap
  theo cụm (bài đăng), vì các bình luận cùng một bài đăng không độc lập.
- Quy ước chốt trước khi chấm (15/12/2026): macro-F1 tính trên các nhãn có nghĩa của mỗi hướng, **bỏ unk** (unk là "không quyết
  định được", rất hiếm và không phải lớp cần học); weighted-F1 tính trên mọi nhãn có trong nhãn đúng, kể cả unk. F1 từng nhãn báo
  cho mọi nhãn. Nhãn không có câu nào ở cả hai bên được tính F1 = 0 trong macro-F1 (zero_division = 0).
- krippendorff_alpha(): α cho dữ liệu mỗi đơn vị có đúng hai người gán; mặc định khoảng cách định danh, masi() cho tập nhãn.
"""
import numpy as np
from sklearn.metrics import cohen_kappa_score, f1_score, precision_recall_fscore_support


def masi(a, b):
    """Khoảng cách MASI (Passonneau 2006) giữa hai tập nhãn: 1 − Jaccard × hệ số đơn điệu."""
    a, b = set(a), set(b)
    if not a and not b:
        return 0.0
    j = len(a & b) / len(a | b)
    m = 1 if a == b else 2 / 3 if (a <= b or b <= a) else 1 / 3 if a & b else 0
    return 1 - j * m


def krippendorff_alpha(a, b, dist=None):
    """α = 1 − D_o / D_e với hai giá trị mỗi đơn vị (a[i], b[i]). D_o: khoảng cách trung bình trong đơn vị;
    D_e: khoảng cách trung bình giữa mọi cặp giá trị (có thứ tự, khác vị trí) của toàn bộ các giá trị gộp lại."""
    if dist is None:
        dist = lambda x, y: float(x != y)  # noqa: E731
    n_u = len(a)
    if n_u == 0:
        return float("nan")
    d_o = sum(dist(x, y) for x, y in zip(a, b)) / n_u
    vals = list(a) + list(b)
    uniq, counts = {}, {}
    for v in vals:
        k = v if not isinstance(v, (set, list)) else frozenset(v)
        uniq[k] = v
        counts[k] = counts.get(k, 0) + 1
    keys = list(counts)
    n = len(vals)
    tot = sum(counts[p] * counts[q] * dist(uniq[p], uniq[q]) for p in keys for q in keys if p != q)
    d_e = tot / (n * (n - 1))
    return float("nan") if d_e == 0 else 1 - d_o / d_e


def bootstrap_cum(fn, nhom, B=1000, seed=0):
    """Khoảng tin cậy 95% (phân vị 2,5 và 97,5) của fn(chỉ số các phần tử) khi lấy lại các cụm `nhom` có hoàn lại."""
    nhom = np.asarray(nhom)
    cum = {}
    for i, g in enumerate(nhom):
        cum.setdefault(g, []).append(i)
    ds = list(cum.values())
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(B):
        idx = [i for k in rng.integers(0, len(ds), len(ds)) for i in ds[k]]
        v = fn(idx)
        if v == v:  # bỏ nan
            vals.append(v)
    if not vals:
        return None, None
    return round(float(np.percentile(vals, 2.5)), 3), round(float(np.percentile(vals, 97.5)), 3)


def _macro(y, p, nhan):
    return f1_score(y, p, labels=[x for x in nhan if x != "unk"], average="macro", zero_division=0)


def diem(y_true, y_pred, nhan, nhom=None, ci=False, B=1000, seed=0):
    y, p = np.asarray(y_true, dtype=object), np.asarray(y_pred, dtype=object)
    out = {"n": int(len(y))}
    if len(y) == 0:
        return out | {"accuracy": float("nan"), "kappa": float("nan"), "macro_f1": float("nan"), "weighted_f1": float("nan")}
    out["accuracy"] = round(float((y == p).mean()), 4)
    out["kappa"] = round(float(cohen_kappa_score(y, p)), 4) if len(set(y) | set(p)) > 1 else float("nan")
    out["macro_f1"] = round(float(_macro(y, p, nhan)), 4)
    out["weighted_f1"] = round(float(f1_score(y, p, labels=sorted(set(y)), average="weighted", zero_division=0)), 4)
    pr, rc, f1, sp = precision_recall_fscore_support(y, p, labels=nhan, zero_division=0)
    out["theo_nhan"] = {lab: {"p": round(float(a), 3), "r": round(float(b), 3), "f1": round(float(c), 3), "n": int(d),
                              "du_doan": int((p == lab).sum())} for lab, a, b, c, d in zip(nhan, pr, rc, f1, sp)}
    if ci:
        g = nhom if nhom is not None else np.arange(len(y))
        for ten, fn in [("accuracy", lambda i: float((y[i] == p[i]).mean())),
                        ("kappa", lambda i: float(cohen_kappa_score(y[i], p[i])) if len(set(y[i]) | set(p[i])) > 1 else float("nan")),
                        ("macro_f1", lambda i: float(_macro(y[i], p[i], nhan)))]:
            out[f"{ten}_lo"], out[f"{ten}_hi"] = bootstrap_cum(fn, g, B, seed)
    return out
