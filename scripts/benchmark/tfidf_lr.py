"""Baseline TF-IDF + Logistic Regression cho 4 bài toán, 3 mức ngữ cảnh. Chạy trên CPU.

Chạy từ thư mục gốc repo, sau scripts/benchmark/chuan_bi.py:
    python scripts/benchmark/tfidf_lr.py                              # 4 bài toán × 3 mức ngữ cảnh
    python scripts/benchmark/tfidf_lr.py --nhiem-vu toxicity --ngu-canh bl

Đặc trưng: bình luận dùng n-gram từ (1–2) và n-gram ký tự trong từ (2–5, bắt teencode và emoji); bình luận cha và bài đăng (khi
có trong mức ngữ cảnh) dùng n-gram từ (1–2) với bộ từ vựng riêng, để mô hình phân biệt chữ của bình luận với chữ của ngữ cảnh.
Mức ngữ cảnh: bl (chỉ bình luận), bl_cha (+ bình luận cha), bl_cha_bai (+ bình luận cha + bài đăng).
C của Logistic Regression chọn trong {8; 32; 128} theo macro-F1 trên val (nhãn LLM); không dùng tập test để chọn.
Ghi dự đoán cho gold480 và test vào data/benchmark/du_doan/tfidf_lr__<bài toán>__<ngữ cảnh>__<tập>.csv.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "llm"))
import chung  # noqa: E402
import do_luong  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
DATA = chung.ROOT / "data" / "benchmark"
NHIEM_VU = ["toxicity", "topic", "stance", "emotion_1"]
NGU_CANH = ["bl", "bl_cha", "bl_cha_bai"]
C_THU = [8.0, 32.0, 128.0]
CAT = 1500  # cắt bài đăng và bình luận cha như lúc gán nhãn


def doc(ten):
    d = pd.read_csv(DATA / f"{ten}.csv", dtype=str, keep_default_na=False)
    for c in ("parent", "post"):
        d[c] = d[c].str.slice(0, CAT)
    return d


def dac_trung(ngu_canh):
    vs = [("text", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=200_000, sublinear_tf=True,
                                   token_pattern=r"(?u)\b\w+\b")),
          ("text", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3, max_features=300_000, sublinear_tf=True))]
    if ngu_canh in ("bl_cha", "bl_cha_bai"):
        vs.append(("parent", TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=100_000, sublinear_tf=True,
                                             token_pattern=r"(?u)\b\w+\b")))
    if ngu_canh == "bl_cha_bai":
        vs.append(("post", TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=100_000, sublinear_tf=True,
                                           token_pattern=r"(?u)\b\w+\b")))
    return vs


def chay(nhiem_vu, ngu_canh, train, val, cac_tap):
    t0 = time.time()
    vs = dac_trung(ngu_canh)
    Xtr = hstack([v.fit_transform(train[c]) for c, v in vs]).tocsr()

    def bien_doi(d):
        return hstack([v.transform(d[c]) for c, v in vs]).tocsr()

    Xva = bien_doi(val)
    nhan = chung.HUONG[nhiem_vu]
    tot, chon = None, None
    diem_val = {}
    for C in C_THU:
        m = LogisticRegression(C=C, max_iter=2000)
        m.fit(Xtr, train[nhiem_vu])
        s = do_luong.diem(val[nhiem_vu], m.predict(Xva), nhan)
        diem_val[str(C)] = {"macro_f1": s["macro_f1"], "weighted_f1": s["weighted_f1"]}
        if tot is None or s["macro_f1"] > tot:
            tot, chon = s["macro_f1"], m
    out = DATA / "du_doan"
    out.mkdir(exist_ok=True)
    for ten, d in cac_tap.items():
        pd.DataFrame({"comment_uid": d.comment_uid, "du_doan": chon.predict(bien_doi(d))}).to_csv(
            out / f"tfidf_lr__{nhiem_vu}__{ngu_canh}__{ten}.csv", index=False, encoding="utf-8")
    info = {"mo_hinh": "tfidf_lr", "nhiem_vu": nhiem_vu, "ngu_canh": ngu_canh, "C": chon.C, "val": diem_val,
            "so_dac_trung": int(Xtr.shape[1]), "giay": round(time.time() - t0)}
    (out / f"tfidf_lr__{nhiem_vu}__{ngu_canh}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{nhiem_vu:10s} {ngu_canh:11s} C = {chon.C}: val macro-F1 {tot:.3f} ({info['giay']} giây, {Xtr.shape[1]:,} đặc trưng)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--nhiem-vu", nargs="+", default=NHIEM_VU, choices=NHIEM_VU)
    ap.add_argument("--ngu-canh", nargs="+", default=NGU_CANH, choices=NGU_CANH)
    ap.add_argument("--gioi-han", type=int, help="chỉ dùng N câu train đầu (chạy thử)")
    args = ap.parse_args()
    train, val = doc("train"), doc("val")
    if args.gioi_han:
        train = train.sample(args.gioi_han, random_state=0)
    cac_tap = {"gold480": doc("gold480"), "test": doc("test")}
    np.random.seed(0)
    for h in args.nhiem_vu:
        for c in args.ngu_canh:
            chay(h, c, train, val, cac_tap)


if __name__ == "__main__":
    main()
