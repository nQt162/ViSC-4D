"""Kiểm tra mẫu ngẫu nhiên: 200 dòng nhãn LLM, mỗi người gán độc lập 50 câu (không thấy nhãn của bộ dữ liệu), so với nhãn cuối.

Chạy từ thư mục gốc repo:
    python scripts/llm/kiem_tra_mau.py tao     # chọn mẫu, ghi data/gan_nhan/kiem_tra_mau/kiem_tra_mau_<Tên>.xlsx (4 file × 50 câu)
                                               # và mau.csv (câu nào giao cho ai); không ghi đè mẫu đã có
    python scripts/llm/kiem_tra_mau.py cham    # đọc 4 file đã gán trong data/gan_nhan/kiem_tra_mau/, so với nhãn
                                               # trong data/tong_hop/du_lieu_4_huong.csv, ghi ket_qua_kiem_tra_mau.json
Mẫu lấy ngẫu nhiên đều (seed cố định) trong các dòng nhãn LLM, nên tỷ lệ trùng khớp ước lượng chất lượng nhãn trên phân bố thật
của dữ liệu. Báo tỷ lệ trùng khớp từng hướng với khoảng tin cậy Wilson 95% và Cohen κ. File gán không chứa nhãn của bộ dữ liệu;
người gán không mở du_lieu_4_huong khi đang gán và không bàn với nhau trước khi nộp.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).parent))
import chung  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
TONG_HOP_CSV = chung.ROOT / "data" / "tong_hop" / "du_lieu_4_huong.csv"
OUT = chung.ROOT / "data" / "gan_nhan" / "kiem_tra_mau"
NGUOI = ["Hao", "Sinh", "Trieu", "Long"]
SO_CAU, SEED, CAT = 200, 20261130, 1500
NHAN = ["toxicity", "topic", "stance", "emotion_1", "emotion_2"]
COT = ["stt", "comment_uid", "post_text", "parent_text", "text_public"] + NHAN + ["ghi_chu"]
H = ["toxicity", "topic", "stance", "emotion_1"]
HUONG_DAN = [
    ["Kiểm tra mẫu nhãn ViSC-4D", ""],
    ["Việc cần làm", "Gán 4 hướng cho 50 bình luận trong sheet gan_nhan, theo docs/Quy_chuan_gan_nhan_4_huong_NLP_N12_ban5.docx. "
                     "Đọc bài đăng và bình luận cha để hiểu ngữ cảnh, nhưng chỉ gán cho cột text_public. Chọn nhãn từ danh sách."],
    ["Độc lập", "Không mở data/tong_hop/du_lieu_4_huong.* hay kết quả của mô hình trong lúc gán, không bàn với người khác trước khi "
                "nộp. Kết quả dùng để ước lượng độ chính xác của nhãn trong bộ dữ liệu (paper mục 5.7), nên nhìn nhãn có sẵn sẽ làm "
                "sai kết quả."],
    ["Nhắc quy tắc", "toxicity: attack là lời xúc phạm, hạ thấp nhắm vào người hay nhóm người (kể cả trêu bạn có lời hạ thấp); từ "
                     "tục chỉ để nhấn mạnh hay chửi sự việc là profane. stance hướng tới việc của trường hoặc vấn đề đang bàn: chê "
                     "một cá nhân, cãi nhau với người đối thoại là none; chỉ bộc lộ cảm xúc là none. topic = unk thì stance chỉ được "
                     "là none hoặc unk. emotion mặc định neutral khi không có dấu hiệu rõ; emotion_2 là các cảm xúc phụ, cách nhau "
                     "bằng dấu ; (để trống nếu không có)."],
    ["Không chắc", "Vẫn chọn nhãn hợp lý nhất và ghi lý do vào ghi_chu; chỉ dùng unk khi đã đọc ngữ cảnh mà vẫn không chọn được."],
    ["Nộp", "Lưu file, gửi lại cho Triệu (đặt lại vào data/gan_nhan/kiem_tra_mau/, giữ nguyên tên file)."],
    ["Bảo mật", "Dữ liệu đã che nhưng chỉ chia sẻ trong nhóm qua kênh riêng."],
]


def cut(s):
    return s if len(s) <= CAT else s[:CAT].rstrip() + " […đã cắt]"


def da_dien(path):
    """Số dòng đã có nhãn trong một file gán (0 nếu chưa có file)."""
    if not path.exists():
        return 0
    d = pd.read_excel(path, sheet_name="gan_nhan", dtype=str).fillna("")
    return int((d[[c for c in NHAN + ["ghi_chu"] if c in d.columns]] != "").any(axis=1).sum())


def ghi_file(path, rows):
    wb = Workbook()
    hd = wb.active
    hd.title = "huong_dan"
    for r in HUONG_DAN:
        hd.append(r)
    hd.column_dimensions["A"].width, hd.column_dimensions["B"].width = 16, 120
    for r in hd.iter_rows():
        r[0].font = Font(bold=True)
        r[1].alignment = Alignment(wrap_text=True, vertical="top")
    hd["A1"].font = Font(bold=True, size=14)
    ws = wb.create_sheet("gan_nhan")
    ws.append(COT)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="305496")
    for i, r in enumerate(rows.itertuples(index=False), 1):
        ws.append([i, r.comment_uid] + [ILLEGAL_CHARACTERS_RE.sub("", cut(x)) for x in (r.post_text, r.parent_text)]
                  + [ILLEGAL_CHARACTERS_RE.sub("", r.text_public)] + [""] * (len(NHAN) + 1))
    rong = {"stt": 5, "comment_uid": 16, "post_text": 50, "parent_text": 40, "text_public": 60, "emotion_2": 16, "ghi_chu": 30}
    wrap = Alignment(wrap_text=True, vertical="top")
    for j, c in enumerate(COT, 1):
        col = get_column_letter(j)
        ws.column_dimensions[col].width = rong.get(c, 13)
        for o in ws[col][1:]:
            if isinstance(o.value, str):
                o.data_type = "s"  # giữ "=)))" là chữ, không thành công thức
            if c in ("post_text", "parent_text", "text_public"):
                o.alignment = wrap
            if c in NHAN + ["ghi_chu"]:
                o.fill = PatternFill("solid", fgColor="FFF2CC")
    for c in H:
        dv = DataValidation(type="list", formula1='"' + ",".join(chung.HUONG[c]) + '"', allow_blank=True)
        col = get_column_letter(COT.index(c) + 1)
        dv.add(f"{col}2:{col}{len(rows) + 1}")
        ws.add_data_validation(dv)
    ws.freeze_panes = "F2"
    wb.save(path)


def tao(args):
    mau = OUT / "mau.csv"
    if mau.exists() and not args.ghi_de:
        raise SystemExit(f"{mau} đã có: mẫu đã chọn, không chọn lại (thêm --ghi-de nếu thật sự muốn chọn lại khi chưa ai gán)")
    for t in NGUOI:
        n = da_dien(OUT / f"kiem_tra_mau_{t}.xlsx")
        if n:
            raise SystemExit(f"kiem_tra_mau_{t}.xlsx đã có {n} dòng được gán: không ghi đè")
    th = pd.read_csv(TONG_HOP_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    llm = th[th.nguon_nhan == "llm"]
    x = llm.sample(SO_CAU, random_state=SEED).reset_index(drop=True)
    x["nguoi"] = [NGUOI[i // (SO_CAU // len(NGUOI))] for i in range(SO_CAU)]
    OUT.mkdir(parents=True, exist_ok=True)
    for t in NGUOI:
        ghi_file(OUT / f"kiem_tra_mau_{t}.xlsx", x[x.nguoi == t])
    x[["comment_uid", "nguoi"]].to_csv(mau, index=False)
    print(f"Đã chọn {SO_CAU} câu (seed {SEED}) trong {len(llm):,} dòng nhãn LLM, {x.post_uid.nunique()} bài đăng; split "
          f"{x.split.value_counts().to_dict()}. Đã ghi {mau.relative_to(chung.ROOT)} và 4 file kiem_tra_mau_<Tên>.xlsx")


def wilson(k, n, z=1.96):
    if n == 0:
        return None, None
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(c - h, 3), round(c + h, 3)


def _chuan(v):
    return str(v).strip().lower()


def doc_da_gan():
    """Nhãn người (theo comment_uid) từ các file kiem_tra_mau_<Tên>.xlsx đã gán."""
    files = sorted(OUT.glob("kiem_tra_mau_*.xlsx"))
    out, sai = [], []
    for f in files:
        ten = f.stem.split("_")[-1]
        d = pd.read_excel(f, sheet_name="gan_nhan", dtype=str).fillna("")
        for r in d.itertuples(index=False):
            rec = {"comment_uid": r.comment_uid, "nguoi": ten}
            for h in H:
                v = _chuan(getattr(r, h))
                if v and v not in chung.HUONG[h]:
                    sai.append((ten, r.stt, h, v))
                    v = ""
                rec[h] = v
            e2 = [_chuan(e) for e in str(r.emotion_2).replace(",", ";").split(";") if _chuan(e)]
            rec["emotion_2"] = [e for e in e2 if e in chung.EMOTION_2 and e != rec["emotion_1"]]
            out.append(rec)
    return pd.DataFrame(out), sai, files


def cham(args):
    from sklearn.metrics import cohen_kappa_score as K
    ng, sai, files = doc_da_gan()
    if ng.empty:
        raise SystemExit(f"Chưa có file đã gán trong {OUT}")
    th = pd.read_csv(TONG_HOP_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig").set_index("comment_uid")
    mau = pd.read_csv(OUT / "mau.csv", dtype=str)
    ng = ng[ng.comment_uid.isin(set(mau.comment_uid))].set_index("comment_uid")
    bo = ng.index.difference(th.index)  # câu mẫu đã bị bỏ khỏi bộ dữ liệu sau khi gán (ví dụ còn sót tên)
    ng = ng.drop(bo)
    nh = th.loc[ng.index]
    bc = {"so_file": len(files), "so_cau_trong_mau": len(mau), "so_cau_bo_khoi_du_lieu": len(bo), "so_cau_cham": len(ng),
          "nhan_khong_hop_le": len(sai)}
    for h in H:
        co = ng[h] != ""
        a, b = ng.loc[co, h], nh.loc[co.index[co], h]
        k = int((a.values == b.values).sum())
        lo, hi = wilson(k, int(co.sum()))
        bc[h] = {"n": int(co.sum()), "trung": k, "ty_le": round(k / max(int(co.sum()), 1), 3), "lo": lo, "hi": hi,
                 "kappa": round(K(a, b), 3) if co.sum() > 1 else None,
                 "theo_nguoi": {t: round(float((a[ng.loc[co, "nguoi"] == t].values == b[ng.loc[co, "nguoi"] == t].values).mean()), 3)
                                for t in sorted(ng.nguoi.unique())},
                 "nhan_llm": b.value_counts().to_dict(), "nhan_nguoi": a.value_counts().to_dict(),
                 "theo_nhan": {lab: {"llm": int((b == lab).sum()), "nguoi": int((a == lab).sum()),
                                     "ca_hai": int(((a.values == lab) & (b.values == lab)).sum())} for lab in chung.HUONG[h]}}
    # cảm xúc: trùng nếu cảm xúc chính của bên này nằm trong tập cảm xúc của bên kia
    co = ng.emotion_1 != ""
    tap_llm = {u: {nh.at[u, "emotion_1"], *[e for e in nh.at[u, "emotion_2"].split(";") if e]} for u in ng.index[co]}
    tap_ng = {u: {ng.at[u, "emotion_1"], *ng.at[u, "emotion_2"]} for u in ng.index[co]}
    k = sum(nh.at[u, "emotion_1"] in tap_ng[u] or ng.at[u, "emotion_1"] in tap_llm[u] for u in ng.index[co])
    bc["emotion_giao"] = {"n": int(co.sum()), "trung": int(k), "ty_le": round(k / max(int(co.sum()), 1), 3),
                          **dict(zip(["lo", "hi"], wilson(int(k), int(co.sum()))))}
    # toxicity trước lượt kiểm tra lại (nhãn của lượt gán chính)
    co = ng.toxicity != ""
    goc = nh.toxicity_goc.where(nh.toxicity_goc != "", nh.toxicity).loc[co.index[co]]
    k = int((ng.loc[co, "toxicity"].values == goc.values).sum())
    bc["toxicity_truoc_kiem_tra"] = {"n": int(co.sum()), "trung": k, "ty_le": round(k / max(int(co.sum()), 1), 3),
                                     **dict(zip(["lo", "hi"], wilson(k, int(co.sum())))),
                                     "kappa": round(K(ng.loc[co, "toxicity"], goc), 3) if co.sum() > 1 else None}
    # nhãn hiếm: số câu mô hình gán, người gán, cả hai
    bc["nhan_hiem"] = {}
    for h, lab in [("toxicity", "attack"), ("toxicity", "profane"), ("stance", "oppose"), ("stance", "suggest"), ("stance", "support")]:
        co = ng[h] != ""
        a, b = ng.loc[co, h], nh.loc[co.index[co], h]
        bc["nhan_hiem"][lab] = {"llm": int((b == lab).sum()), "nguoi": int((a == lab).sum()),
                                "ca_hai": int(((a.values == lab) & (b.values == lab)).sum())}
    bc["nguoi_vi_pham_rang_buoc"] = int(((ng.topic == "unk") & ~ng.stance.isin(["none", "unk", ""])).sum())
    out = OUT / "ket_qua_kiem_tra_mau.json"
    out.write_text(json.dumps(bc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(files)} file, {len(ng)} câu được chấm ({len(bo)} câu mẫu đã bị bỏ khỏi bộ dữ liệu); nhãn không hợp lệ: {len(sai)} {sai[:10]}")
    for h in H + ["emotion_giao", "toxicity_truoc_kiem_tra"]:
        x = bc[h]
        print(f"  {h:24s} trùng {x['trung']}/{x['n']} = {x['ty_le']:.1%} (Wilson 95%: {x['lo']}–{x['hi']})"
              + (f", κ {x['kappa']}" if x.get("kappa") is not None else ""))
    print("  nhãn hiếm (LLM / người / cả hai):", {k: tuple(v.values()) for k, v in bc["nhan_hiem"].items()})
    print(f"Đã ghi {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    sub = ap.add_subparsers(dest="lenh", required=True)
    t = sub.add_parser("tao")
    t.add_argument("--ghi-de", action="store_true")
    sub.add_parser("cham")
    args = ap.parse_args()
    {"tao": tao, "cham": cham}[args.lenh](args)


if __name__ == "__main__":
    main()
