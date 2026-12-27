"""Chấm các file dự đoán của baseline và lập bảng kết quả.

Chạy từ thư mục gốc repo:
    python scripts/benchmark/danh_gia.py --tap test       # tập test người gán (cần data/gan_nhan/tap_test/test_gold.csv)
    python scripts/benchmark/danh_gia.py --tap gold480    # xem tạm trên 480 câu gold trong lúc chờ tập test (không báo trong paper)

Đọc mọi file data/benchmark/du_doan/<mô hình>__<bài toán>__<ngữ cảnh>__<tập>.csv, ghép nhãn người khi chấm, tính accuracy, κ,
macro-F1 (bỏ unk), weighted-F1 và F1 từng nhãn (scripts/benchmark/do_luong.py). Trên tập test có thêm khoảng tin cậy 95% bootstrap
theo bài đăng. Hai dòng tham chiếu: majority (luôn đoán nhãn phổ biến nhất của train) và, trên tập test, nhãn LLM của chính bộ dữ
liệu (mô hình gán nhãn, không phải mô hình downstream). Ghi data/benchmark/ket_qua_<tập>.json.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "llm"))
import chung  # noqa: E402
import do_luong  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
DATA = chung.ROOT / "data" / "benchmark"
TEST_GOLD = chung.ROOT / "data" / "gan_nhan" / "tap_test" / "test_gold.csv"
TONG_HOP_CSV = chung.ROOT / "data" / "tong_hop" / "du_lieu_4_huong.csv"
NHIEM_VU = ["toxicity", "topic", "stance", "emotion_1"]


def nhan_dung(tap, tam=False):
    if tap == "test":
        f = TEST_GOLD.with_name("test_gold_tam.csv") if tam else TEST_GOLD
        if not f.exists():
            raise SystemExit(f"Chưa có {f}: nhóm gán xong tập test rồi chạy scripts/llm/tap_test.py chot")
        return pd.read_csv(f, dtype=str, keep_default_na=False).set_index("comment_uid")
    return pd.read_csv(DATA / "gold480.csv", dtype=str, keep_default_na=False).set_index("comment_uid")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tap", choices=["test", "gold480"], default="test")
    ap.add_argument("--tam", action="store_true", help="tập test: chấm trên bản tạm test_gold_tam.csv (bỏ các ô chưa phân xử)")
    args = ap.parse_args()
    g = nhan_dung(args.tap, args.tam)
    ci = args.tap == "test"
    train = pd.read_csv(DATA / "train.csv", dtype=str, keep_default_na=False, usecols=NHIEM_VU)
    du_doan = {}
    for f in sorted((DATA / "du_doan").glob(f"*__{args.tap}.csv")):
        mo_hinh, nv, nc, _ = f.stem.split("__")
        d = pd.read_csv(f, dtype=str, keep_default_na=False).set_index("comment_uid")
        du_doan[(mo_hinh, nc, nv)] = d.du_doan.reindex(g.index).fillna("")
    for nv in NHIEM_VU:
        du_doan[("majority", "-", nv)] = pd.Series(train[nv].mode()[0], index=g.index)
    if args.tap == "test":
        th = pd.read_csv(TONG_HOP_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig").set_index("comment_uid")
        for nv in NHIEM_VU:
            du_doan[("nhan_llm_bo_du_lieu", "bl_cha_bai", nv)] = th.loc[g.index, nv]
    kq = {}
    for (mo_hinh, nc, nv), p in du_doan.items():
        co = (p != "") & (g[nv] != "")
        s = do_luong.diem(g.loc[co, nv].values, p[co].values, chung.HUONG[nv], nhom=g.loc[co, "post_uid"].values, ci=ci)
        kq.setdefault(f"{mo_hinh}|{nc}", {})[nv] = s | {"thieu": int((~co).sum())}
    out = DATA / f"ket_qua_{args.tap}{'_tam' if args.tam else ''}.json"
    out.write_text(json.dumps({"tap": args.tap, "so_cau": len(g), "ket_qua": kq}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Tập {args.tap}: {len(g)} câu. Macro-F1 (bỏ unk) / weighted-F1:")
    print(f"{'mô hình | ngữ cảnh':34s}" + "".join(f"{nv:>18s}" for nv in NHIEM_VU))
    for k in sorted(kq, key=lambda k: (k.split("|")[0] != "majority", k)):
        print(f"{k:34s}" + "".join(f"{kq[k][nv]['macro_f1']:>10.3f} /{kq[k][nv]['weighted_f1']:.3f}" if nv in kq[k] else f"{'':>18s}"
                                   for nv in NHIEM_VU))
    print(f"Đã ghi {out}")


if __name__ == "__main__":
    main()
