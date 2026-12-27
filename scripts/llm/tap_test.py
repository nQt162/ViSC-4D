"""Tập test do người gán: 1.000 bình luận ngẫu nhiên của split test, mỗi câu 2 người gán độc lập, bất đồng thì người thứ ba phân xử.

Chạy từ thư mục gốc repo:
    python scripts/llm/tap_test.py tao               # chọn mẫu, ghi data/gan_nhan/tap_test/tap_test_<Tên>.xlsx (khoảng 500 câu mỗi
                                                     # người) và mau.csv (cặp gán, người phân xử); không ghi đè mẫu đã có
    python scripts/llm/tap_test.py cham              # đọc 4 file đã gán: tiến độ, đồng thuận giữa hai người (κ từng cặp,
                                                     # Krippendorff α, khoảng tin cậy bootstrap theo bài đăng)
    python scripts/llm/tap_test.py cham --phan-xu    # như trên, rồi ghi phan_xu_<Tên>.xlsx (câu có ô bất đồng) khi đã gán đủ
    python scripts/llm/tap_test.py chot              # đọc file phân xử, ghi nhãn cuối data/gan_nhan/tap_test/test_gold.csv
    python scripts/llm/tap_test.py danh_gia          # chấm nhãn của bộ dữ liệu (và các file --kq của LLM) trên test_gold.csv

Thiết kế (chốt 15/12/2026, trước khi gán):
- Mẫu: 1.000 câu lấy ngẫu nhiên đều (seed cố định) trong các dòng của split test trong data/tong_hop/du_lieu_4_huong.csv, bỏ các
  câu đã có trong kiểm tra mẫu 200 dòng. Split test chưa từng được dùng để chỉnh prompt hay quy chuẩn, và tách theo bài đăng nên
  không có bài đăng chung với tập train. Lấy cả câu có cờ (ít thông tin, nghi spam) để giữ phân bố thật; cờ vẫn có trong dữ liệu.
- Gán: mỗi câu giao cho một cặp trong 6 cặp của 4 người (xoay vòng), mỗi người khoảng 500 câu; người gán không thấy nhãn của bộ
  dữ liệu, không biết ai là người còn lại và không bàn với nhau trước khi nộp.
- Phân xử: câu có ít nhất một ô bất đồng (hoặc một bên để trống) do một trong hai người còn lại chốt, theo quy chuẩn bản 5; không
  dùng đề xuất của LLM. Ô hai người trùng nhau được giữ (`dong_y`), ô phân xử ghi `phan_xu`.
- Đồng thuận: tỷ lệ đồng ý, Cohen κ từng cặp, Krippendorff α (định danh) trên cả tập; cảm xúc thêm α với khoảng cách MASI trên tập
  cảm xúc {emotion_1} ∪ emotion_2. Khoảng tin cậy 95% bằng bootstrap theo bài đăng (các câu cùng bài đăng không độc lập).
"""
import argparse
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "benchmark"))
import chung  # noqa: E402
import do_luong  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
TONG_HOP_CSV = chung.ROOT / "data" / "tong_hop" / "du_lieu_4_huong.csv"
OUT = chung.ROOT / "data" / "gan_nhan" / "tap_test"
KIEM_TRA_MAU = chung.ROOT / "data" / "gan_nhan" / "kiem_tra_mau" / "mau.csv"
NGUOI = ["Hao", "Sinh", "Trieu", "Long"]
SO_CAU, SEED, CAT = 1000, 20261215, 1500
H = ["toxicity", "topic", "stance", "emotion_1"]
NHAN = H + ["emotion_2"]
COT = ["stt", "comment_uid", "post_text", "parent_text", "text_public"] + NHAN + ["kho", "ghi_chu"]
HUONG_DAN = [
    ["Tập test ViSC-4D (gán độc lập)", ""],
    ["Việc cần làm", "Gán 4 hướng cho mọi bình luận trong sheet gan_nhan, theo docs/Quy_chuan_gan_nhan_4_huong_NLP_N12_ban5.docx. "
                     "Đọc bài đăng và bình luận cha để hiểu ngữ cảnh, nhưng chỉ gán cho cột text_public. Chọn nhãn từ danh sách."],
    ["Vì sao quan trọng", "Đây là tập test độc lập của paper: dùng để chấm nhãn của bộ dữ liệu, chấm các mô hình baseline và đo đồng "
                          "thuận giữa người theo quy chuẩn bản 5. Mỗi câu có thêm một người khác gán độc lập."],
    ["Độc lập", "Không mở data/tong_hop/du_lieu_4_huong.* hay kết quả của mô hình trong lúc gán, không bàn với người khác trước khi "
                "nộp. Không cần biết ai gán cùng câu với mình."],
    ["Nhắc quy tắc", "toxicity: attack là lời xúc phạm, hạ thấp nhắm vào người hay nhóm người (kể cả trêu bạn có lời hạ thấp; bỏ "
                     "emoji cười đi mà câu vẫn hạ thấp ai thì là attack); từ tục chỉ để nhấn mạnh hay chửi sự việc, tổ chức là "
                     "profane. topic lấy theo ngữ cảnh: câu phản hồi lấy chủ đề của bình luận cha hoặc bài đăng. stance hướng tới "
                     "việc của trường hoặc vấn đề đang bàn: chê một cá nhân, cãi nhau với người đối thoại, chỉ bộc lộ cảm xúc là "
                     "none; topic = unk thì stance chỉ là none hoặc unk. emotion mặc định neutral khi không có dấu hiệu rõ; "
                     "emotion_2 là các cảm xúc phụ, cách nhau bằng dấu ; (để trống nếu không có)."],
    ["Không chắc", "Không để trống: vẫn chọn nhãn hợp lý nhất, đánh x ở cột kho và ghi lý do ngắn ở ghi_chu. Chỉ dùng unk khi đã "
                   "đọc ngữ cảnh mà vẫn không chọn được nhãn."],
    ["Nộp", "Lưu file, gửi lại cho Triệu (đặt vào data/gan_nhan/tap_test/, giữ nguyên tên file)."],
    ["Bảo mật", "Dữ liệu đã che nhưng chỉ chia sẻ trong nhóm qua kênh riêng."],
]
HUONG_DAN_PX = [
    ["Phân xử tập test ViSC-4D", ""],
    ["Việc cần làm", "Mỗi dòng là một câu mà hai người gán khác nhau ở ít nhất một hướng. Cột <hướng>_1 và <hướng>_2 là nhãn của hai "
                     "người (không ghi tên). Ô vàng ở cột <hướng>_chot là chỗ bất đồng: chọn nhãn đúng theo quy chuẩn bản 5 (có thể "
                     "khác cả hai). Ô đã điền sẵn là chỗ hai người trùng nhau, giữ nguyên."],
    ["Độc lập", "Không xem nhãn của bộ dữ liệu hay đề xuất của LLM. Ghi lý do ngắn ở ghi_chu_chot cho các ô khó."],
    ["Chỗ hay lệch", "Theo đúng quy chuẩn bản 5, nhất là ba chỗ người gán hay lệch nhau trong tập này: (1) emotion mặc định "
                     "neutral, chỉ gán cảm xúc khi có dấu hiệu rõ (emoji, tiếng cười, từ cảm thán, từ tả cảm xúc của chính người "
                     "viết); lời khen chê thuần túy là neutral. (2) stance chỉ là support, oppose, suggest khi có lời đánh giá, "
                     "hành động cụ thể, hoặc đồng tình, phản bác rõ về việc của trường hay vấn đề đang bàn; còn lại là none. "
                     "(3) toxicity unk chỉ khi đã đọc ngữ cảnh mà vẫn không biết câu có từ tục hay lời xúc phạm hay không; một "
                     "từ lạ hay viết tắt không rõ nghĩa không phải lời xúc phạm thì là clean."],
    ["Ô một bên để trống", "Nếu một cột _1 hoặc _2 để trống, người đó chưa gán ô ấy: chọn nhãn như với ô bất đồng."],
    ["Nộp", "Lưu file, gửi lại cho Triệu (đặt vào data/gan_nhan/tap_test/, giữ nguyên tên file)."],
]


def cut(s):
    return s if len(s) <= CAT else s[:CAT].rstrip() + " […đã cắt]"


def _sach(s):
    return ILLEGAL_CHARACTERS_RE.sub("", str(s))


def _bang(wb, ten, cot, rows, rong, vang, chon):
    """Ghi một sheet: cot là tên cột, rows là list các list, vang(i, c) cho biết ô nào tô vàng, chon {cột: danh sách nhãn}."""
    ws = wb.create_sheet(ten)
    ws.append(cot)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="305496")
    for r in rows:
        ws.append([_sach(x) for x in r])
    wrap = Alignment(wrap_text=True, vertical="top")
    for j, c in enumerate(cot, 1):
        col = get_column_letter(j)
        ws.column_dimensions[col].width = rong.get(c, 13)
        for i, o in enumerate(ws[col][1:]):
            if isinstance(o.value, str):
                o.data_type = "s"  # giữ "=)))" là chữ, không thành công thức
            if c in ("post_text", "parent_text", "text_public"):
                o.alignment = wrap
            if vang(i, c):
                o.fill = PatternFill("solid", fgColor="FFF2CC")
    for c, ds in chon.items():
        dv = DataValidation(type="list", formula1='"' + ",".join(ds) + '"', allow_blank=True)
        col = get_column_letter(cot.index(c) + 1)
        dv.add(f"{col}2:{col}{len(rows) + 1}")
        ws.add_data_validation(dv)
    ws.freeze_panes = "F2"
    return ws


def _huong_dan(wb, noi_dung):
    hd = wb.active
    hd.title = "huong_dan"
    for r in noi_dung:
        hd.append(r)
    hd.column_dimensions["A"].width, hd.column_dimensions["B"].width = 18, 120
    for r in hd.iter_rows():
        r[0].font = Font(bold=True)
        r[1].alignment = Alignment(wrap_text=True, vertical="top")
    hd["A1"].font = Font(bold=True, size=14)


RONG = {"stt": 5, "comment_uid": 16, "post_text": 50, "parent_text": 40, "text_public": 60, "emotion_2": 16, "kho": 6,
        "ghi_chu": 30}


def ghi_file_gan(path, x):
    wb = Workbook()
    _huong_dan(wb, HUONG_DAN)
    rows = [[i, r.comment_uid, cut(r.post_text), cut(r.parent_text), r.text_public] + [""] * (len(NHAN) + 2)
            for i, r in enumerate(x.itertuples(index=False), 1)]
    _bang(wb, "gan_nhan", COT, rows, RONG, lambda i, c: c in NHAN + ["kho", "ghi_chu"],
          {**{h: chung.HUONG[h] for h in H}, "kho": ["x"]})
    wb.save(path)


def da_dien(path):
    if not path.exists():
        return 0
    d = pd.read_excel(path, sheet_name="gan_nhan", dtype=str).fillna("")
    return int((d[[c for c in NHAN if c in d.columns]] != "").any(axis=1).sum())


def tao(args):
    mau_path = OUT / "mau.csv"
    if mau_path.exists() and not args.ghi_de:
        raise SystemExit(f"{mau_path} đã có: mẫu đã chọn, không chọn lại (thêm --ghi-de nếu thật sự muốn chọn lại khi chưa ai gán)")
    for t in NGUOI:
        for f in (OUT / f"tap_test_{t}.xlsx", OUT / f"tap_test_{t}_da_gan.xlsx"):
            n = da_dien(f)
            if n:
                raise SystemExit(f"{f.name} đã có {n} dòng được gán: không ghi đè")
    th = pd.read_csv(TONG_HOP_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    bo = set(pd.read_csv(KIEM_TRA_MAU, dtype=str).comment_uid) if KIEM_TRA_MAU.exists() else set()
    gold = set(chung.load_gold([1, 2]).comment_uid)
    pool = th[(th.split == "test") & (th.nguon_nhan == "llm") & ~th.comment_uid.isin(bo)]
    assert not set(pool.comment_uid) & gold, "split test không được có câu gold"
    x = pool.sample(SO_CAU, random_state=SEED).reset_index(drop=True)
    cap = list(itertools.combinations(NGUOI, 2))
    x["nguoi_1"] = [cap[i % len(cap)][0] for i in range(len(x))]
    x["nguoi_2"] = [cap[i % len(cap)][1] for i in range(len(x))]
    x["phan_xu"] = [[p for p in NGUOI if p not in cap[i % len(cap)]][(i // len(cap)) % 2] for i in range(len(x))]
    OUT.mkdir(parents=True, exist_ok=True)
    for k, t in enumerate(NGUOI):
        mine = x[(x.nguoi_1 == t) | (x.nguoi_2 == t)].sample(frac=1, random_state=SEED + k)  # thứ tự riêng cho từng người
        ghi_file_gan(OUT / f"tap_test_{t}.xlsx", mine)
    x[["comment_uid", "post_uid", "nguoi_1", "nguoi_2", "phan_xu"]].to_csv(mau_path, index=False)
    so = {t: int(((x.nguoi_1 == t) | (x.nguoi_2 == t)).sum()) for t in NGUOI}
    px = x.phan_xu.value_counts().to_dict()
    print(f"Đã chọn {len(x)} câu (seed {SEED}) trong {len(pool):,} dòng split test (đã bỏ {len(bo)} câu kiểm tra mẫu), "
          f"{x.post_uid.nunique()} bài đăng. Số câu mỗi người: {so}; phân xử dự kiến (nếu bất đồng): {px}.")
    print(f"Cờ trong mẫu: ít thông tin {int((x.is_low_info == 'True').sum())}, nghi spam {int((x.is_spam_candidate == 'True').sum())}, "
          f"phản hồi {int((x.comment_type == 'reply').sum())}. Đã ghi {mau_path} và 4 file tap_test_<Tên>.xlsx")


def _chuan(v):
    return str(v).strip().lower()


def doc_file_gan(path, ten):
    d = pd.read_excel(path, sheet_name="gan_nhan", dtype=str).fillna("")
    out, sai = [], []
    for r in d.itertuples(index=False):
        rec = {"comment_uid": r.comment_uid, "nguoi": ten, "kho": _chuan(getattr(r, "kho", "")) == "x",
               "ghi_chu": str(getattr(r, "ghi_chu", "")).strip()}
        for h in H:
            v = _chuan(getattr(r, h))
            if v and v not in chung.HUONG[h]:
                sai.append((ten, r.stt, h, v))
                v = ""
            rec[h] = v
        e2 = [_chuan(e) for e in str(r.emotion_2).replace(",", ";").split(";") if _chuan(e)]
        bad = [e for e in e2 if e not in chung.EMOTION_2]
        if bad:
            sai.append((ten, r.stt, "emotion_2", ";".join(bad)))
        rec["emotion_2"] = sorted({e for e in e2 if e in chung.EMOTION_2 and e != rec["emotion_1"]})
        if rec["emotion_1"] in ("neutral", "unk"):
            rec["emotion_2"] = []
        out.append(rec)
    return pd.DataFrame(out), sai


HAU_TO = ("_da_chot", "_da_gan")  # người gán hay lưu thêm hậu tố; bản có hậu tố được ưu tiên hơn file gốc


def chon_file(tien_to, t):
    for h in HAU_TO:
        f = OUT / f"{tien_to}_{t}{h}.xlsx"
        if f.exists():
            return f
    return OUT / f"{tien_to}_{t}.xlsx"


def file_gan(t):
    """File đã gán của một người: tap_test_<Tên>_da_chot / _da_gan.xlsx nếu có, không thì tap_test_<Tên>.xlsx."""
    return chon_file("tap_test", t)


def doc_cap():
    """Ghép nhãn của hai người cho mỗi câu: cột <h>_1, <h>_2 theo nguoi_1, nguoi_2 của mau.csv."""
    mau = pd.read_csv(OUT / "mau.csv", dtype=str)
    ng, sai = [], []
    for t in NGUOI:
        f = file_gan(t)
        if f.exists():
            d, s = doc_file_gan(f, t)
            ng.append(d)
            sai += s
    ng = pd.concat(ng, ignore_index=True) if ng else pd.DataFrame(columns=["comment_uid", "nguoi"])
    ng = ng[ng.comment_uid.isin(set(mau.comment_uid))]
    x = mau.copy()
    for k in ("1", "2"):
        sub = ng.rename(columns={c: f"{c}_{k}" for c in ng.columns if c not in ("comment_uid", "nguoi")})
        x = x.merge(sub.rename(columns={"nguoi": f"nguoi_{k}"}), on=["comment_uid", f"nguoi_{k}"], how="left")
    for k in ("1", "2"):
        for h in H:
            x[f"{h}_{k}"] = x[f"{h}_{k}"].fillna("")
        x[f"emotion_2_{k}"] = x[f"emotion_2_{k}"].apply(lambda v: v if isinstance(v, list) else [])
        x[f"kho_{k}"] = x[f"kho_{k}"].fillna(False).astype(bool)
        x[f"ghi_chu_{k}"] = x[f"ghi_chu_{k}"].fillna("")
    return x, sai


def tap_cam_xuc(e1, e2):
    return frozenset([e1, *e2]) if e1 else frozenset()


def dong_thuan(x):
    """Đồng thuận giữa hai người trên các ô cả hai đã gán."""
    from sklearn.metrics import cohen_kappa_score as K
    bc = {}
    for h in H:
        co = (x[f"{h}_1"] != "") & (x[f"{h}_2"] != "")
        a, b, g = x.loc[co, f"{h}_1"].tolist(), x.loc[co, f"{h}_2"].tolist(), x.loc[co, "post_uid"].tolist()
        if not a:
            continue
        theo_cap = {}
        for (p, q), d in x[co].groupby(["nguoi_1", "nguoi_2"]):
            if len(d) > 1:
                theo_cap[f"{p}-{q}"] = {"n": len(d), "dong_y": round(float((d[f"{h}_1"] == d[f"{h}_2"]).mean()), 3),
                                        "kappa": round(float(K(d[f"{h}_1"], d[f"{h}_2"])), 3)}
        alpha = do_luong.krippendorff_alpha(a, b)
        lo, hi = do_luong.bootstrap_cum(lambda i: do_luong.krippendorff_alpha([a[j] for j in i], [b[j] for j in i]), g)
        bc[h] = {"n": len(a), "dong_y": round(float(np.mean(np.array(a) == np.array(b))), 3),
                 "kappa": round(float(K(a, b)), 3), "alpha": round(alpha, 3), "alpha_lo": lo, "alpha_hi": hi,
                 "theo_cap": theo_cap}
    co = (x.emotion_1_1 != "") & (x.emotion_1_2 != "")
    a = [tap_cam_xuc(e, f) for e, f in zip(x.loc[co, "emotion_1_1"], x.loc[co, "emotion_2_1"])]
    b = [tap_cam_xuc(e, f) for e, f in zip(x.loc[co, "emotion_1_2"], x.loc[co, "emotion_2_2"])]
    g = x.loc[co, "post_uid"].tolist()
    if a:
        lo, hi = do_luong.bootstrap_cum(
            lambda i: do_luong.krippendorff_alpha([a[j] for j in i], [b[j] for j in i], do_luong.masi), g)
        bc["emotion_tap"] = {"n": len(a), "trung_ca_tap": round(float(np.mean([p == q for p, q in zip(a, b)])), 3),
                             "alpha_masi": round(do_luong.krippendorff_alpha(a, b, do_luong.masi), 3),
                             "alpha_lo": lo, "alpha_hi": hi}
    return bc


def bat_dong(r):
    """Các hướng cần phân xử ở một câu (bất đồng hoặc một bên để trống)."""
    out = [h for h in ["toxicity", "topic", "stance"] if r[f"{h}_1"] != r[f"{h}_2"] or not r[f"{h}_1"]]
    if r.emotion_1_1 != r.emotion_1_2 or set(r.emotion_2_1) != set(r.emotion_2_2) or not r.emotion_1_1:
        out.append("emotion")
    return out


COT_PX = (["stt", "comment_uid", "post_text", "parent_text", "text_public"]
          + [f"{h}_{k}" for h in ["toxicity", "topic", "stance"] for k in ("1", "2", "chot")]
          + ["emotion_1", "emotion_2", "emotion_1_chot", "emotion_2_chot", "ghi_chu_1", "ghi_chu_2", "ghi_chu_chot"])


def ghi_phan_xu(path, rows):
    wb = Workbook()
    _huong_dan(wb, HUONG_DAN_PX)
    data, vang = [], set()
    for i, (r, bd) in enumerate(rows, 1):
        hang = [i, r.comment_uid, cut(r.post_text), cut(r.parent_text), r.text_public]
        for h in ["toxicity", "topic", "stance"]:
            hang += [r[f"{h}_1"], r[f"{h}_2"], "" if h in bd else r[f"{h}_1"]]
            if h in bd:
                vang.add((i - 1, f"{h}_chot"))
        e1 = "; ".join([r.emotion_1_1, *r.emotion_2_1]) if r.emotion_1_1 else ""
        e2 = "; ".join([r.emotion_1_2, *r.emotion_2_2]) if r.emotion_1_2 else ""
        ok = "emotion" not in bd
        hang += [f"1: {e1}", f"2: {e2}", r.emotion_1_1 if ok else "", ";".join(r.emotion_2_1) if ok else "",
                 r.ghi_chu_1, r.ghi_chu_2, ""]
        if not ok:
            vang |= {(i - 1, "emotion_1_chot"), (i - 1, "emotion_2_chot")}
        data.append(hang)
    rong = {**RONG, "emotion_1": 22, "emotion_2": 22, "emotion_2_chot": 16, "ghi_chu_1": 24, "ghi_chu_2": 24, "ghi_chu_chot": 30}
    _bang(wb, "phan_xu", COT_PX, data, rong, lambda i, c: (i, c) in vang,
          {f"{h}_chot": chung.HUONG[h] for h in ["toxicity", "topic", "stance"]} | {"emotion_1_chot": chung.EMOTION})
    wb.save(path)


def cham(args):
    x, sai = doc_cap()
    du = {t: {"giao": int(((x.nguoi_1 == t) | (x.nguoi_2 == t)).sum()),
              "da_gan_du_4_huong": int((((x.nguoi_1 == t) & (x[[f"{h}_1" for h in H]] != "").all(axis=1))
                                        | ((x.nguoi_2 == t) & (x[[f"{h}_2" for h in H]] != "").all(axis=1))).sum())}
          for t in NGUOI}
    print("Tiến độ (câu đã gán đủ 4 hướng / được giao):", {t: f"{v['da_gan_du_4_huong']}/{v['giao']}" for t, v in du.items()})
    if sai:
        print(f"Nhãn không hợp lệ ({len(sai)} ô, coi như để trống): {sai[:15]}")
    bc = {"tien_do": du, "nhan_khong_hop_le": len(sai), "dong_thuan": dong_thuan(x)}
    for h, v in bc["dong_thuan"].items():
        if h == "emotion_tap":
            print(f"  cảm xúc (cả tập): trùng hẳn {v['trung_ca_tap']:.1%}, α MASI {v['alpha_masi']} "
                  f"(95%: {v['alpha_lo']}–{v['alpha_hi']}), n = {v['n']}")
        else:
            print(f"  {h:10s} n = {v['n']}: đồng ý {v['dong_y']:.1%}, κ {v['kappa']}, α {v['alpha']} "
                  f"(95%: {v['alpha_lo']}–{v['alpha_hi']})")
    bd = x.apply(bat_dong, axis=1)
    bc["so_cau_can_phan_xu"] = int((bd.str.len() > 0).sum())
    bc["o_can_phan_xu"] = {h: int(bd.apply(lambda v, h=h: h in v).sum()) for h in ["toxicity", "topic", "stance", "emotion"]}
    print(f"Câu cần phân xử: {bc['so_cau_can_phan_xu']} / {len(x)}; theo hướng: {bc['o_can_phan_xu']}")
    (OUT / "ket_qua_dong_thuan.json").write_text(json.dumps(bc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Đã ghi {OUT / 'ket_qua_dong_thuan.json'}")
    if not args.phan_xu:
        return
    thieu = {t: v["giao"] - v["da_gan_du_4_huong"] for t, v in du.items() if v["da_gan_du_4_huong"] < v["giao"]}
    if thieu and not args.chua_du:
        raise SystemExit(f"Chưa gán đủ, chưa tạo file phân xử: {thieu} (thêm --chua-du để tạo cho các câu đã đủ hai bên)")
    th = pd.read_csv(TONG_HOP_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig",
                     usecols=["comment_uid", "post_text", "parent_text", "text_public"]).set_index("comment_uid")
    x = x.join(th, on="comment_uid")
    # mặc định: chỉ câu cả hai bên đã gán đủ 4 hướng; với --chua-du: câu cả hai bên đã gán ít nhất một hướng (ô trống của một bên
    # được đưa vào phân xử như một ô bất đồng)
    if args.chua_du:
        du_hai_ben = (x[[f"{h}_1" for h in H]] != "").any(axis=1) & (x[[f"{h}_2" for h in H]] != "").any(axis=1)
    else:
        du_hai_ben = (x[[f"{h}_1" for h in H]] != "").all(axis=1) & (x[[f"{h}_2" for h in H]] != "").all(axis=1)
    for t in NGUOI:
        f = OUT / f"phan_xu_{t}.xlsx"
        if f.exists() and not args.ghi_de:
            # đã có người phân xử nếu có ô bất đồng (ô vàng) hoặc ghi_chu_chot đã được điền; ô đồng ý được điền sẵn nên không tính
            d = pd.read_excel(f, sheet_name="phan_xu", dtype=str).fillna("")
            bd = {r.comment_uid: bat_dong(r) for _, r in x[x.comment_uid.isin(set(d.comment_uid))].iterrows()}
            cot = {"toxicity": ["toxicity_chot"], "topic": ["topic_chot"], "stance": ["stance_chot"],
                   "emotion": ["emotion_1_chot", "emotion_2_chot"]}
            da_dien = any(r[c] != "" for _, r in d.iterrows() for h in bd.get(r.comment_uid, []) for c in cot[h]) \
                or (d.get("ghi_chu_chot", pd.Series(dtype=str)) != "").any()
            if da_dien:
                print(f"  {f.name} đã có ô phân xử được điền: không ghi đè (thêm --ghi-de nếu chắc chắn)")
                continue
        rows = [(r, bat_dong(r)) for _, r in x[(x.phan_xu == t) & du_hai_ben].iterrows()]
        rows = [(r, b) for r, b in rows if b]
        ghi_phan_xu(f, rows)
        print(f"  Đã ghi {f.name}: {len(rows)} câu cần {t} phân xử")


def chot(args):
    x, sai = doc_cap()
    pxs = []
    for t in NGUOI:
        f = chon_file("phan_xu", t)
        if f.exists():
            print(f"  đọc {f.name}")
            d = pd.read_excel(f, sheet_name="phan_xu", dtype=str).fillna("")
            d["nguoi_phan_xu"] = t
            pxs.append(d)
    px = pd.concat(pxs, ignore_index=True).set_index("comment_uid") if pxs else pd.DataFrame()
    out, loi = [], []
    for _, r in x.iterrows():
        bd = bat_dong(r)
        rec = {"comment_uid": r.comment_uid, "post_uid": r.post_uid, "kho": bool(r.kho_1 or r.kho_2)}
        p = px.loc[r.comment_uid] if r.comment_uid in px.index else None
        for h in ["toxicity", "topic", "stance"]:
            if h not in bd:
                rec[h], rec[f"{h}_cach_chot"] = r[f"{h}_1"], "dong_y"
                continue
            v = _chuan(p[f"{h}_chot"]) if p is not None else ""
            if v not in chung.HUONG[h]:
                loi.append((r.comment_uid, h, v or "chưa phân xử"))
                rec[h], rec[f"{h}_cach_chot"] = "", "chua_phan_xu"
                continue
            rec[h], rec[f"{h}_cach_chot"] = v, "phan_xu"
        if "emotion" not in bd:
            rec["emotion_1"], rec["emotion_2"], rec["emotion_cach_chot"] = r.emotion_1_1, ";".join(r.emotion_2_1), "dong_y"
        else:
            v = _chuan(p["emotion_1_chot"]) if p is not None else ""
            e2 = [_chuan(e) for e in str(p["emotion_2_chot"]).replace(",", ";").split(";") if _chuan(e)] if p is not None else []
            if v not in chung.EMOTION or any(e not in chung.EMOTION_2 for e in e2):
                loi.append((r.comment_uid, "emotion", v or "chưa phân xử"))
                rec["emotion_1"], rec["emotion_2"], rec["emotion_cach_chot"] = "", "", "chua_phan_xu"
                out.append(rec)
                continue
            e2 = [] if v in ("neutral", "unk") else sorted({e for e in e2 if e in chung.EMOTION_2 and e != v})
            rec["emotion_1"], rec["emotion_2"], rec["emotion_cach_chot"] = v, ";".join(e2), "phan_xu"
        out.append(rec)
    if loi and not args.tam:
        raise SystemExit(f"{len(loi)} ô chưa có nhãn chốt hợp lệ, chưa ghi test_gold.csv (thêm --tam để ghi bản tạm "
                         f"test_gold_tam.csv, các ô này để trống và bị bỏ khi chấm): {loi[:15]}")
    g = pd.DataFrame(out)
    vp = g[(g.topic == "unk") & ~g.stance.isin(["none", "unk", ""])]
    if len(vp):
        print(f"Cảnh báo: {len(vp)} câu vi phạm ràng buộc topic = unk → stance none/unk: {vp.comment_uid.tolist()[:10]}")
    ten = "test_gold_tam.csv" if args.tam else "test_gold.csv"
    if args.tam:
        print(f"BẢN TẠM: {len(loi)} ô chưa phân xử để trống: {loi}")
    g.to_csv(OUT / ten, index=False, encoding="utf-8")
    print(f"Đã ghi {OUT / ten}: {len(g)} câu; phân xử theo hướng: "
          f"{ {h: int((g[f'{h}_cach_chot'] == 'phan_xu').sum()) for h in ['toxicity', 'topic', 'stance', 'emotion']} }; "
          f"phân bố toxicity {g.toxicity.value_counts().to_dict()}, stance {g.stance.value_counts().to_dict()}")


def doc_kq_llm(path):
    """Nhãn của một file kết quả gan_nhan_llm.py (dòng cuối của mỗi câu, bỏ dòng lỗi)."""
    d = pd.read_json(path, lines=True, dtype=False).drop_duplicates("comment_uid", keep="last")
    d = d[d.loi.fillna("") == ""]
    return d.set_index("comment_uid")


def danh_gia(args):
    g = pd.read_csv(OUT / ("test_gold_tam.csv" if args.tam else "test_gold.csv"), dtype=str, keep_default_na=False)
    if args.tam:
        print("BẢN TẠM: chấm trên test_gold_tam.csv, bỏ các ô chưa phân xử")
    th = pd.read_csv(TONG_HOP_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig").set_index("comment_uid")
    nguon = {"bo_du_lieu": th.loc[g.comment_uid]}
    goc = th.loc[g.comment_uid, "toxicity_goc"]
    nguon["bo_du_lieu"] = nguon["bo_du_lieu"].assign(toxicity_truoc_kiem_tra=goc.where(goc != "", th.loc[g.comment_uid, "toxicity"]))
    for f in args.kq or []:
        nguon[Path(f).stem] = doc_kq_llm(f).reindex(g.comment_uid)
    bc = {"so_cau": len(g)}
    for ten, d in nguon.items():
        bc[ten] = {}
        cot = [("toxicity", "toxicity"), ("topic", "topic"), ("stance", "stance"), ("emotion_1", "emotion_1")]
        if ten == "bo_du_lieu":
            cot.insert(1, ("toxicity_truoc_kiem_tra", "toxicity"))
        for c, h in cot:
            du = d[c].fillna("").astype(str).values if c in d else np.array([""] * len(g))
            co = (du != "") & (g[h].values != "")
            bc[ten][c] = do_luong.diem(g[h].values[co], du[co], chung.HUONG[h], nhom=g.post_uid.values[co], ci=True)
            bc[ten][c]["thieu"] = int((~co).sum())
        print(f"{ten}:")
        for c, v in bc[ten].items():
            print(f"  {c:24s} n = {v['n']}: đúng {v['accuracy']:.1%}, κ {v['kappa']:.3f}, macro-F1 {v['macro_f1']:.3f} "
                  f"(95%: {v['macro_f1_lo']}–{v['macro_f1_hi']}), weighted-F1 {v['weighted_f1']:.3f}")
    out = OUT / ("ket_qua_danh_gia_nhan_tam.json" if args.tam else "ket_qua_danh_gia_nhan.json")
    out.write_text(json.dumps(bc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Đã ghi {out}")


def main():
    global OUT
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    ap.add_argument("--thu-muc", help=f"thư mục làm việc thay cho {OUT.relative_to(chung.ROOT)} (dùng khi chạy thử)")
    sub = ap.add_subparsers(dest="lenh", required=True)
    t = sub.add_parser("tao")
    t.add_argument("--ghi-de", action="store_true")
    c = sub.add_parser("cham")
    c.add_argument("--phan-xu", action="store_true", help="ghi file phân xử phan_xu_<Tên>.xlsx")
    c.add_argument("--chua-du", action="store_true",
                   help="tạo file phân xử dù còn ô trống: đưa cả câu có ô trống của một bên vào phân xử")
    c.add_argument("--ghi-de", action="store_true", help="ghi đè file phân xử đã có ô được điền")
    ch = sub.add_parser("chot")
    ch.add_argument("--tam", action="store_true", help="ghi bản tạm test_gold_tam.csv khi còn ô chưa phân xử (để trống)")
    d = sub.add_parser("danh_gia")
    d.add_argument("--kq", nargs="*", help="các file kết quả .jsonl của gan_nhan_llm.py cần chấm thêm (ví dụ các cấu hình ablation)")
    d.add_argument("--tam", action="store_true", help="chấm trên bản tạm test_gold_tam.csv")
    args = ap.parse_args()
    if args.thu_muc:
        OUT = Path(args.thu_muc)
    {"tao": tao, "cham": cham, "chot": chot, "danh_gia": danh_gia}[args.lenh](args)


if __name__ == "__main__":
    main()
