"""Đóng gói dữ liệu và code baseline để huấn luyện PhoBERT / ViSoBERT trên Kaggle: data/benchmark/goi_baseline.zip.

Chạy từ thư mục gốc repo, sau scripts/benchmark/chuan_bi.py:
    python scripts/benchmark/dong_goi.py

Gói có scripts/benchmark/huan_luyen.py, do_luong.py và data/benchmark/{train,val,gold480,test}.csv (văn bản đã che). test.csv
không có nhãn: nhãn người gán của tập test không rời khỏi máy. Gói dừng nếu còn câu khớp mẫu thông tin cá nhân.
Tải lên Kaggle ở chế độ Private, xóa khi đã nhận đủ kết quả.
"""
import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent / "llm"))
import chung  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
ROOT = chung.ROOT
DATA = ROOT / "data" / "benchmark"
OUT = DATA / "goi_baseline.zip"
CODE = ["scripts/benchmark/huan_luyen.py", "scripts/benchmark/do_luong.py"]
TAP = ["train", "val", "gold480", "test"]


def main():
    tong, chan = 0, []
    for t in TAP:
        d = pd.read_csv(DATA / f"{t}.csv", dtype=str, keep_default_na=False)
        if t == "test":
            assert not {"toxicity", "topic", "stance", "emotion_1"} & set(d.columns), "test.csv không được có nhãn"
        uniq = {}
        for u, *texts in d[["comment_uid", "post", "parent", "text"]].itertuples(index=False):
            key = tuple(texts)
            if key not in uniq:
                uniq[key] = chung.con_thong_tin_ca_nhan(*texts)
            if uniq[key]:
                chan.append((t, u))
        tong += len(d)
    if chan:
        raise SystemExit(f"{len(chan)} câu còn khớp mẫu thông tin cá nhân, không đóng gói: {chan[:5]}")
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in CODE:
            z.write(ROOT / rel, rel)
        for t in TAP:
            z.write(DATA / f"{t}.csv", f"data/benchmark/{t}.csv")
        z.writestr("DOC_TRUOC.txt", (f"Gói baseline NLP_N12: {tong:,} dòng văn bản đã che (train, val: nhãn LLM; gold480: nhãn người; "
                                     "test: không có nhãn). Không chia sẻ ra ngoài nhóm; để dataset Kaggle ở chế độ Private và xóa "
                                     "khi xong.\n").encode("utf-8"))
    print(f"Đã ghi {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 2**20:.1f} MB): {tong:,} dòng, 0 câu bị chặn")
    for n in zipfile.ZipFile(OUT).namelist():
        print("  ", n)


if __name__ == "__main__":
    main()
