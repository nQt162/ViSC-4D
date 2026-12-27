"""Fine-tune PhoBERT hoặc ViSoBERT cho một bài toán và một mức ngữ cảnh, dự đoán gold480 và test. Chạy trên GPU (Kaggle T4).

Chạy từ thư mục gốc repo (hoặc thư mục đã giải nén gói Kaggle), sau scripts/benchmark/chuan_bi.py:
    python scripts/benchmark/huan_luyen.py --mo-hinh visobert --nhiem-vu toxicity --ngu-canh bl_cha_bai
    python scripts/benchmark/huan_luyen.py --mo-hinh phobert --chi-tach-tu       # tách từ trước (PhoBERT cần), lưu để dùng lại
    python scripts/benchmark/huan_luyen.py --mo-hinh visobert --nhiem-vu stance --ngu-canh bl --gioi-han 2000 --epochs 1   # thử

Thiết kế (chốt 15/12/2026, trước khi chạy):
- Mô hình: PhoBERT = vinai/phobert-base-v2 (cần tách từ tiếng Việt; mô hình gated, cần HF token), ViSoBERT = uitnlp/visobert
  (huấn luyện trước trên mạng xã hội tiếng Việt, không cần tách từ).
- Đầu vào: cặp câu (bình luận, ngữ cảnh). Mức ngữ cảnh: bl (chỉ bình luận), bl_cha (+ bình luận cha), bl_cha_bai (+ bình luận cha
  và bài đăng, nối bằng token phân tách). Tối đa 256 token; quá dài thì cắt phần dài hơn trước (thường là bài đăng).
- Huấn luyện trên nhãn LLM của train, cross-entropy không trọng số lớp, AdamW, lr 2e-5, batch 32, 2 epoch, warmup 6%, seed 42;
  chọn epoch có macro-F1 (bỏ unk) cao nhất trên val (nhãn LLM). Không dùng tập test để chọn.
- Ghi dự đoán vào data/benchmark/du_doan/<mô hình>__<bài toán>__<ngữ cảnh>__<tập>.csv và thông tin lần chạy vào .json.
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import do_luong  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
ROOT = HERE.parent.parent
DATA = ROOT / "data" / "benchmark"
NHAN = {  # giống scripts/llm/chung.py (không import để gói Kaggle gọn)
    "toxicity": ["clean", "profane", "attack", "unk"],
    "topic": ["academics", "facilities", "administration", "student_life", "unk"],
    "stance": ["support", "oppose", "suggest", "none", "unk"],
    "emotion_1": ["joy", "sadness", "anger", "fear", "surprise", "neutral", "unk"],
}
MO_HINH = {"phobert": "vinai/phobert-base-v2", "visobert": "uitnlp/visobert"}
CAN_TACH_TU = {"phobert"}
CAT = 1500  # cắt bài đăng và bình luận cha như lúc gán nhãn
TAP = ["train", "val", "gold480", "test"]


def doc(ten):
    d = pd.read_csv(DATA / f"{ten}.csv", dtype=str, keep_default_na=False)
    for c in ("parent", "post"):
        d[c] = d[c].str.slice(0, CAT)
    return d


# ---------------------------------------------------------------- tách từ cho PhoBERT
def bo_tach_tu():
    """VnCoreNLP (RDRSegmenter, khuyến nghị của PhoBERT) nếu có py_vncorenlp và Java; nếu không thì underthesea."""
    if shutil.which("java"):
        try:
            import py_vncorenlp
            d = str(Path.home() / "vncorenlp")
            Path(d).mkdir(exist_ok=True)
            if not (Path(d) / "VnCoreNLP-1.2.jar").exists():
                py_vncorenlp.download_model(save_dir=d)
            seg = py_vncorenlp.VnCoreNLP(annotators=["wseg"], save_dir=d)
            return "vncorenlp", lambda s: " ".join(seg.word_segment(s)) if s.strip() else s
        except Exception as e:  # noqa: BLE001
            print("Không dùng được VnCoreNLP, chuyển sang underthesea:", e)
    from underthesea import word_tokenize
    return "underthesea", lambda s: word_tokenize(s, format="text") if s.strip() else s


def tach_tu_tat_ca():
    """Tách từ mọi chuỗi (bình luận, bình luận cha, bài đăng) của mọi tập một lần, lưu data/benchmark/tach_tu/<tập>.csv."""
    out = DATA / "tach_tu"
    out.mkdir(exist_ok=True)
    ten, f = bo_tach_tu()
    cache = {}
    for tap in TAP:
        dich = out / f"{tap}.csv"
        if dich.exists():
            print(f"{dich.name} đã có, bỏ qua")
            continue
        d = doc(tap)
        t0 = time.time()
        for c in ("text", "parent", "post"):
            moi = [s for s in d[c].unique() if s not in cache]
            for i, s in enumerate(moi):
                cache[s] = f(s)
                if i and i % 20000 == 0:
                    print(f"  {tap}.{c}: {i:,}/{len(moi):,} chuỗi")
            d[c] = d[c].map(cache)
        d[["comment_uid", "text", "parent", "post"]].to_csv(dich, index=False, encoding="utf-8")
        print(f"Đã tách từ {tap} ({len(d):,} câu) bằng {ten} trong {time.time() - t0:.0f} giây")
    (out / "bo_tach_tu.txt").write_text(ten, encoding="utf-8")


def doc_tach_tu(ten, d):
    t = pd.read_csv(DATA / "tach_tu" / f"{ten}.csv", dtype=str, keep_default_na=False).set_index("comment_uid")
    d = d.copy()
    for c in ("text", "parent", "post"):
        d[c] = t.loc[d.comment_uid, c].values
    return d


# ---------------------------------------------------------------- huấn luyện
def cap_cau(d, ngu_canh, sep):
    if ngu_canh == "bl":
        return d.text.tolist(), None
    if ngu_canh == "bl_cha":
        return d.text.tolist(), d.parent.tolist()
    return d.text.tolist(), [f"{p} {sep} {q}" if p else q for p, q in zip(d.parent, d.post)]


class BoDuLieu:
    def __init__(self, enc, nhan=None):
        self.enc, self.nhan = enc, nhan

    def __len__(self):
        return len(self.enc["input_ids"])

    def __getitem__(self, i):
        x = {k: v[i] for k, v in self.enc.items()}
        if self.nhan is not None:
            x["labels"] = int(self.nhan[i])
        return x


def huan_luyen(args):
    import torch
    from transformers import (AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding, Trainer,
                              TrainingArguments, set_seed)
    set_seed(args.seed)
    ten_hf = args.mo_hinh_hf or MO_HINH[args.mo_hinh]
    nhan = NHAN[args.nhiem_vu]
    id_cua = {lab: i for i, lab in enumerate(nhan)}
    tap = {t: doc(t) for t in TAP}
    if args.gioi_han:
        tap["train"] = tap["train"].sample(min(args.gioi_han, len(tap["train"])), random_state=args.seed)
        tap["val"] = tap["val"].sample(min(args.gioi_han // 4, len(tap["val"])), random_state=args.seed)
    tach = "khong"
    if args.mo_hinh in CAN_TACH_TU and not args.mo_hinh_hf:
        if not (DATA / "tach_tu" / "train.csv").exists():
            raise SystemExit("PhoBERT cần tách từ trước: chạy --mo-hinh phobert --chi-tach-tu")
        tap = {t: doc_tach_tu(t, d) for t, d in tap.items()}
        tach = (DATA / "tach_tu" / "bo_tach_tu.txt").read_text(encoding="utf-8").strip()
    tok = AutoTokenizer.from_pretrained(ten_hf)
    from transformers import AutoConfig
    vi_tri = getattr(AutoConfig.from_pretrained(ten_hf), "max_position_embeddings", 514)
    max_len = min(args.max_len, vi_tri - 2)  # RoBERTa dành 2 vị trí đầu (PhoBERT: 258 → 256)
    if max_len < args.max_len:
        print(f"Mô hình chỉ nhận {vi_tri} vị trí: dùng max_len {max_len}")

    def ma_hoa(d):
        a, b = cap_cau(d, args.ngu_canh, tok.sep_token)
        return tok(a, b, truncation="longest_first", max_length=max_len)

    ds = {t: BoDuLieu(ma_hoa(d), d[args.nhiem_vu].map(id_cua).values if t in ("train", "val") else None)
          for t, d in tap.items()}
    model = AutoModelForSequenceClassification.from_pretrained(
        ten_hf, num_labels=len(nhan), id2label=dict(enumerate(nhan)), label2id=id_cua)
    n_gpu = max(torch.cuda.device_count(), 1)
    buoc = math.ceil(len(ds["train"]) / (args.bs * n_gpu)) * args.epochs
    tam = Path(args.thu_muc_tam) / f"{args.mo_hinh}__{args.nhiem_vu}__{args.ngu_canh}"

    def chi_so(p):
        du_doan = np.asarray(p.predictions).argmax(-1)
        y = [nhan[i] for i in p.label_ids]
        return {"macro_f1": do_luong.diem(y, [nhan[i] for i in du_doan], nhan)["macro_f1"]}

    ta = TrainingArguments(
        output_dir=str(tam), eval_strategy="epoch", save_strategy="epoch", load_best_model_at_end=True,
        metric_for_best_model="macro_f1", greater_is_better=True, save_total_limit=1, num_train_epochs=args.epochs,
        learning_rate=args.lr, per_device_train_batch_size=args.bs, per_device_eval_batch_size=args.bs * 2,
        warmup_steps=int(0.06 * buoc), weight_decay=0.01, fp16=torch.cuda.is_available(), logging_steps=200,
        report_to="none", seed=args.seed, dataloader_num_workers=2)
    tr = Trainer(model=model, args=ta, train_dataset=ds["train"], eval_dataset=ds["val"],
                 data_collator=DataCollatorWithPadding(tok), compute_metrics=chi_so)
    t0 = time.time()
    tr.train()
    val = tr.evaluate()
    out = DATA / "du_doan"
    out.mkdir(exist_ok=True)
    ten = f"{args.mo_hinh}__{args.nhiem_vu}__{args.ngu_canh}" + ("__thu" if args.gioi_han else "")
    for t in ("gold480", "test"):
        p = np.asarray(tr.predict(ds[t]).predictions).argmax(-1)
        pd.DataFrame({"comment_uid": tap[t].comment_uid, "du_doan": [nhan[i] for i in p]}).to_csv(
            out / f"{ten}__{t}.csv", index=False, encoding="utf-8")
    info = {"mo_hinh": args.mo_hinh, "ten_hf": ten_hf, "nhiem_vu": args.nhiem_vu, "ngu_canh": args.ngu_canh,
            "tach_tu": tach, "so_cau_train": len(ds["train"]), "epochs": args.epochs, "lr": args.lr, "bs": args.bs,
            "max_len": max_len, "seed": args.seed, "n_gpu": n_gpu, "val_macro_f1": round(float(val["eval_macro_f1"]), 4),
            "giay": round(time.time() - t0)}
    (out / f"{ten}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(tam, ignore_errors=True)
    print(f"{ten}: val macro-F1 {info['val_macro_f1']:.3f}, {info['giay']} giây")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    ap.add_argument("--mo-hinh", choices=sorted(MO_HINH), required=True)
    ap.add_argument("--mo-hinh-hf", help="tên mô hình Hugging Face thay cho mặc định (chỉ để chạy thử, ví dụ một mô hình tí hon)")
    ap.add_argument("--nhiem-vu", choices=sorted(NHAN))
    ap.add_argument("--ngu-canh", choices=["bl", "bl_cha", "bl_cha_bai"], default="bl_cha_bai")
    ap.add_argument("--chi-tach-tu", action="store_true", help="chỉ tách từ mọi tập (cho PhoBERT) rồi dừng")
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--gioi-han", type=int, help="chỉ dùng N câu train (và N/4 câu val) để chạy thử; tên file thêm __thu")
    ap.add_argument("--thu-muc-tam", default="/tmp/viscbench" if sys.platform != "win32" else str(ROOT / "data" / "benchmark" / "tam"))
    args = ap.parse_args()
    if args.chi_tach_tu:
        tach_tu_tat_ca()
        return
    if not args.nhiem_vu:
        raise SystemExit("Cần --nhiem-vu")
    print("GPU:", subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout.strip() if shutil.which("nvidia-smi") else "không có")
    huan_luyen(args)


if __name__ == "__main__":
    main()
