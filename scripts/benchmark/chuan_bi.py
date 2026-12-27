"""Chuẩn bị dữ liệu cho các mô hình baseline: data/benchmark/{train,val,test,gold480}.csv.

Chạy từ thư mục gốc repo:
    python scripts/benchmark/chuan_bi.py

Thiết kế (chốt 15/12/2026, trước khi huấn luyện):
- Bốn bài toán phân loại đơn nhãn: toxicity (nhãn cuối, sau lượt kiểm tra lại), topic, stance, emotion_1 (cảm xúc chính).
- train: split train, chỉ nhãn LLM (bỏ 480 câu gold), bỏ câu có cờ cross_split_duplicate và câu có văn bản trùng một câu của
  tập test người gán. val: split val, nhãn LLM, bỏ câu trùng văn bản tập test; chỉ dùng để chọn epoch / tham số.
- test: 1.000 câu tập test người gán (data/gan_nhan/tap_test/mau.csv). File này CHỈ có đầu vào, không có nhãn: nhãn người gán
  nằm ở data/gan_nhan/tap_test/test_gold.csv và chỉ được ghép khi chấm (scripts/benchmark/danh_gia.py), nên gói Kaggle không có
  nhãn của tập test. Không dùng tập test để chọn tham số.
- gold480: 480 câu gold (nhãn người), chỉ để xem tạm trong lúc chờ tập test. Các câu gold thuộc bài đăng của split train (các
  bình luận khác cùng bài đăng có trong train), nên kết quả trên gold480 lạc quan hơn và không báo trong paper như kết quả chính.
- Đầu vào mỗi dòng: text (bình luận), parent (bình luận cha, rỗng nếu là bình luận gốc), post (bài đăng), post_uid.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent / "llm"))
import chung  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
ROOT = chung.ROOT
OUT = ROOT / "data" / "benchmark"
TONG_HOP_CSV = ROOT / "data" / "tong_hop" / "du_lieu_4_huong.csv"
TAP_TEST = ROOT / "data" / "gan_nhan" / "tap_test" / "mau.csv"
NHIEM_VU = ["toxicity", "topic", "stance", "emotion_1"]
COT = ["comment_uid", "post_uid", "text", "parent", "post"]


def dau_vao(d):
    return d.rename(columns={"text_public": "text", "parent_text": "parent", "post_text": "post"})


def main():
    th = pd.read_csv(TONG_HOP_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    tt_uid = pd.read_csv(TAP_TEST, dtype=str).comment_uid
    tt = th.set_index("comment_uid").loc[tt_uid].reset_index()
    van_ban_test = set(tt.text_public.str.strip().str.lower())
    trung_test = th.text_public.str.strip().str.lower().isin(van_ban_test)
    llm = th.nguon_nhan == "llm"
    train = th[(th.split == "train") & llm & (th.cross_split_duplicate != "True") & ~trung_test]
    val = th[(th.split == "val") & llm & ~trung_test]
    gold = th[th.nguon_nhan.str.startswith("gold")]
    assert len(gold) == 480, len(gold)
    assert not set(train.comment_uid) & set(tt.comment_uid) and not set(val.comment_uid) & set(tt.comment_uid)
    assert not set(train.post_uid) & set(tt.post_uid), "tập test phải không chung bài đăng với train"
    OUT.mkdir(parents=True, exist_ok=True)
    for ten, d, nhan in [("train", train, True), ("val", val, True), ("gold480", gold, True), ("test", tt, False)]:
        x = dau_vao(d)[COT + (NHIEM_VU if nhan else [])]
        x.to_csv(OUT / f"{ten}.csv", index=False, encoding="utf-8")
        print(f"{ten:8s} {len(x):>6,} câu, {x.post_uid.nunique():>5,} bài đăng" + ("" if nhan else " (không có nhãn)"))
    bo = (th.split == "train") & llm
    print(f"train: bỏ {int((bo & (th.cross_split_duplicate == 'True')).sum()):,} câu trùng giữa các tập và "
          f"{int((bo & trung_test & (th.cross_split_duplicate != 'True')).sum()):,} câu trùng văn bản tập test")
    for h in NHIEM_VU:
        print(f"  {h:10s} train: {train[h].value_counts(normalize=True).round(3).to_dict()}")
    print(f"Đã ghi {OUT}")


if __name__ == "__main__":
    main()
