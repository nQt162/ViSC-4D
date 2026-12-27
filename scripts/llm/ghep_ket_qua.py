"""Theo dõi tiến độ các đợt gán, ghép kết quả thành một file nhãn cho toàn bộ dataset, tạo đợt bù cho câu thiếu hoặc lỗi.

Chạy từ thư mục gốc repo, sau khi giải nén các ket_qua_dot_XX.zip vào thư mục gốc repo (file vào data/llm/ket_qua/):
    python scripts/llm/ghep_ket_qua.py              # bảng tiến độ từng đợt và từng người
    python scripts/llm/ghep_ket_qua.py --dot-bu --nguoi-bu Trieu   # ghi data/llm/dot/dot_bu.csv (câu thiếu hoặc lỗi) và
                                                    # thêm dòng dot_bu vào phan_cong.csv; rồi đóng gói lại cho người đó
    python scripts/llm/ghep_ket_qua.py --ghi --bo-thieu   # ghi 2 file trong data/tong_hop/ (không có --bo-thieu thì dừng
                                                    # nếu còn câu chưa có nhãn; có thì bỏ các câu đó khỏi dữ liệu):
        du_lieu_4_huong.csv   toàn bộ dataset: văn bản đã che, bài đăng, bình luận cha, nhãn, nguồn gốc nhãn, cờ
        du_lieu_4_huong.xlsx  cùng nội dung, thêm sheet mo_ta_cot
Chỉ nhận kết quả đúng cấu hình đã khóa (prompt KHOA_SHA, mô hình KHOA_MODEL); kết quả khác cấu hình bị bỏ và báo ra.
480 câu gold lấy nhãn người (nguon_nhan = gold_vong1 / gold_vong2). Mỗi dòng ghi nguồn gốc nhãn: đợt, mô hình, phiên bản và
mã băm prompt, các lần hỏi lại hay hạ nhãn (da_sua), bằng chứng toxicity, lý do của mô hình.
Lượt kiểm tra lại (kiem_tra_lai.py): nếu đã có kết quả và file chấm cham_gold_*.json, nhãn của hướng được quyết định dùng
(toxicity) được thay bằng kết quả kiểm tra; nhãn cũ ghi ở cột toxicity_goc, phiên bản prompt kiểm tra ở cột kiem_tra_lai.
Các dòng trong data/tong_hop/bo_khoi_du_lieu.csv (comment_uid, ly_do; nhóm quyết định bỏ, ví dụ còn sót tên) bị bỏ khỏi dữ liệu.
"""
import argparse
import glob
import json
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).parent))
import chung  # noqa: E402
import kiem_tra_lai  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
DOT = chung.ROOT / "data" / "llm" / "dot"
KHOA_VERSION, KHOA_SHA, KHOA_MODEL = "ban5-en-tach-p3", "e4cc4216433b", "qwen3-14b"
MAU_KQ = f"vllm_{KHOA_MODEL}_mac-dinh_{KHOA_VERSION}_dot_*.jsonl"
NHAN = ["toxicity", "topic", "stance", "emotion_1", "emotion_2"]
COT_LLM = ["hard", "bang_chung", "da_sua", "vi_pham", "ly_do"]
TONG_HOP = chung.ROOT / "data" / "tong_hop"
# Danh sách dòng nhóm quyết định bỏ (comment_uid, ly_do), ví dụ câu còn sót tên phát hiện khi kiểm tra mẫu (04/12/2026).
# Chỉ chứa mã ngẫu nhiên và lý do; cách tìm các dòng này không lưu trong repo vì mẫu tìm chứa tên người.
BO_RIENG = TONG_HOP / "bo_khoi_du_lieu.csv"
COT_CO = ["data_status", "pii_types", "is_low_info", "is_spam_candidate", "post_is_ad_candidate", "parent_missing",
          "post_missing", "cross_split_duplicate"]
COT_TONG_HOP = (["comment_uid", "post_uid", "parent_uid", "comment_type", "split", "post_text", "parent_text", "text_public"]
                + NHAN + ["nguon_nhan", "toxicity_goc", "kiem_tra_lai", "hard", "bang_chung", "ly_do", "da_sua", "vi_pham",
                          "dot", "model", "prompt_version", "prompt_sha"] + COT_CO)
MO_TA_COT = {
    "comment_uid": "mã bình luận (ngẫu nhiên, không phải ID Facebook)",
    "post_uid": "mã bài đăng", "parent_uid": "mã bình luận cha (rỗng nếu là bình luận gốc)",
    "comment_type": "comment hoặc reply", "split": "train / val / test, chia theo bài đăng (70/15/15, seed 42)",
    "post_text": "bài đăng, đã che thông tin cá nhân", "parent_text": "bình luận cha, đã che",
    "text_public": "bình luận cần gán, đã che",
    "toxicity": "clean / profane / attack / unk", "topic": "academics / facilities / administration / student_life / unk",
    "stance": "support / oppose / suggest / none / unk", "emotion_1": "cảm xúc chính: joy, sadness, anger, fear, surprise, "
    "neutral, unk", "emotion_2": "các cảm xúc phụ, cách nhau bằng ;",
    "nguon_nhan": "gold_vong1 / gold_vong2 (người gán), llm (Qwen3-14B, prompt đã khóa)",
    "toxicity_goc": "nhãn toxicity của lượt gán chính, trước lượt kiểm tra lại; chỉ có ở dòng đã qua kiểm tra lại (lượt gán "
                    "chính cho attack), rỗng ở các dòng khác",
    "kiem_tra_lai": "phiên bản và mã băm prompt của lượt kiểm tra lại nếu toxicity của dòng đã được kiểm tra lại, rỗng nếu không",
    "hard": "mô hình tự đánh dấu câu khó ở lượt gán chính (True / False)",
    "bang_chung": "đoạn mô hình trích làm bằng chứng cho toxicity (dòng đã kiểm tra lại: bằng chứng của lượt kiểm tra, rỗng "
                  "nếu kết luận là clean)",
    "ly_do": "lý do mô hình đưa ra cho từng hướng (tiếng Anh); dòng đã kiểm tra lại có phần toxicity của lượt kiểm tra",
    "da_sua": "các lần hỏi lại hay hạ nhãn của script", "vi_pham": "vi phạm ràng buộc còn lại sau khi hỏi lại",
    "dot": "đợt gán", "model": "mô hình trả lời", "prompt_version": "phiên bản prompt", "prompt_sha": "mã băm prompt",
    "data_status": "trạng thái khi làm sạch", "pii_types": "loại thông tin cá nhân đã che trong dòng",
    "is_low_info": "cờ ít thông tin", "is_spam_candidate": "cờ nghi spam", "post_is_ad_candidate": "cờ bài đăng nghi quảng cáo",
    "parent_missing": "thiếu bình luận cha", "post_missing": "thiếu bài đăng",
    "cross_split_duplicate": "nội dung trùng một bình luận ở split khác (bỏ khỏi train khi huấn luyện)",
}
def doc_ket_qua():
    """{comment_uid: bản ghi}, ưu tiên bản ghi không lỗi mới nhất; và số dòng bị bỏ vì khác cấu hình."""
    best, sai = {}, 0
    files = sorted(glob.glob(str(chung.KET_QUA / MAU_KQ)))
    for f in files:
        dot = Path(f).stem.split("_mac-dinh_")[1].split("_", 1)[1]
        for line in open(f, encoding="utf-8"):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("prompt_sha") != KHOA_SHA or (r.get("model_tra_loi") and r["model_tra_loi"] != KHOA_MODEL):
                sai += 1
                continue
            r["dot"] = dot
            cu = best.get(r["comment_uid"])
            if cu is None or r["loi"] == "" or cu["loi"] != "":
                best[r["comment_uid"]] = r
    return best, sai, files


def _so(n):
    return f"{n:,}".replace(",", ".")


def _pt(r):
    return f"{r * 100:.1f}".replace(".", ",") + "%"


def _chuoi(v):
    if isinstance(v, list):
        return ";".join(map(str, v))
    return "" if v is None else str(v)


def doc_kiem_tra():
    """(kết quả kiểm tra lại không lỗi theo comment_uid, {hướng: có dùng}, nhãn phiên bản) hoặc None nếu chưa có kết quả."""
    _, ver, sha = kiem_tra_lai.load_prompt_kt()
    kt = kiem_tra_lai.doc_kt(kiem_tra_lai.KT / f"kt_{ver}_du_lieu.jsonl", sha)
    if kt.empty:
        return None
    cham = kiem_tra_lai.KT / f"cham_gold_{ver}.json"
    if not cham.exists():
        raise SystemExit("Có kết quả kiểm tra lại nhưng chưa chấm: chạy python scripts/llm/kiem_tra_lai.py cham trước")
    dung = json.loads(cham.read_text(encoding="utf-8"))["dung"]
    if dung.get("stance"):
        raise SystemExit("Quyết định dùng kết quả kiểm tra stance: chưa viết bước áp cho stance (cần thêm cột stance_goc)")
    return kt[kt.loi == ""].set_index("comment_uid"), dung, f"{ver} ({sha})"


def _thay_ly_do(ly_do, moi):
    """Thay phần 'toxicity: ...' trong ly_do (các hướng cách nhau bằng ' | ') bằng lý do của lượt kiểm tra lại."""
    phan = [p for p in ly_do.split(" | ") if not p.startswith("toxicity:")]
    return " | ".join([f"toxicity (kiểm tra lại): {moi}"] + phan)


def doc_bo_rieng():
    """{comment_uid: lý do} của các dòng nhóm quyết định bỏ khỏi bộ dữ liệu (BO_RIENG), rỗng nếu chưa có file."""
    if not BO_RIENG.exists():
        return {}
    bo = pd.read_csv(BO_RIENG, dtype=str, keep_default_na=False)
    return dict(zip(bo.comment_uid, bo.ly_do))


def dung_bang(best, kiem_tra):
    """masked.csv (đủ cột) ghép nhãn: gold lấy nhãn người, còn lại lấy nhãn LLM (áp lượt kiểm tra lại nếu có); bỏ các câu
    chưa có nhãn và các dòng trong BO_RIENG. Trả về (bảng, số câu chưa có nhãn, {lý do: số dòng bỏ riêng}, số dòng đã áp kiểm
    tra lại)."""
    m = pd.read_csv(chung.MASKED, dtype=str, keep_default_na=False)
    gold = chung.load_gold([1, 2]).set_index("comment_uid")
    kt, dung, nhan_kt = kiem_tra if kiem_tra else (pd.DataFrame(), {}, "")
    bo_rieng = doc_bo_rieng()
    if set(bo_rieng) & set(gold.index):
        raise SystemExit(f"{BO_RIENG} có câu gold: không bỏ gold theo cách này")
    rows, giu, ap, chua_gan, da_bo = [], [], 0, 0, {}
    for i, u in enumerate(m.comment_uid):
        if u in bo_rieng:
            da_bo[bo_rieng[u]] = da_bo.get(bo_rieng[u], 0) + 1
            continue
        if u in gold.index:
            rec = {h: gold.at[u, h] for h in NHAN} | {"nguon_nhan": f"gold_vong{gold.at[u, 'vong']}"}
        elif u in best and best[u]["loi"] == "":
            r = best[u]
            rec = {h: _chuoi(r[h]) for h in NHAN} | {k: _chuoi(r.get(k, "")) for k in COT_LLM} | {
                "nguon_nhan": "llm", "dot": r["dot"], "model": r["model_tra_loi"], "prompt_version": r["prompt_version"],
                "prompt_sha": r["prompt_sha"]}
            if dung.get("toxicity") and u in kt.index and kt.at[u, "toxicity_kt"]:
                x, moi = kt.at[u, "attack"], kt.at[u, "toxicity_kt"]
                rec |= {"toxicity_goc": rec["toxicity"], "toxicity": moi, "kiem_tra_lai": nhan_kt,
                        "bang_chung": x["bang_chung"] if moi in ("attack", "profane") else "",
                        "ly_do": _thay_ly_do(rec["ly_do"], x["ly_do"])}
                ap += 1
        else:
            chua_gan += 1
            continue
        rows.append(rec)
        giu.append(i)
    if sum(da_bo.values()) != len(bo_rieng):
        raise SystemExit(f"{BO_RIENG}: {len(bo_rieng) - sum(da_bo.values())} comment_uid không có trong masked.csv")
    df = pd.concat([m.iloc[giu].reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    for c in COT_TONG_HOP:
        if c not in df.columns:
            df[c] = ""
    return df[COT_TONG_HOP].fillna(""), chua_gan, da_bo, ap


def _o(ws, v, **kieu):
    """Ô ghi dạng chữ (không để "=)))" thành công thức), bỏ ký tự Excel không nhận."""
    c = WriteOnlyCell(ws, value=ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v)
    if isinstance(v, str):
        c.data_type = "s"
    for k, x in kieu.items():
        setattr(c, k, x)
    return c


DAM, NEN_DAU = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="305496")


def _bang_mo_ta(wb, tieu_de, dong):
    ws = wb.create_sheet(tieu_de)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 28, 110
    for d in dong:
        ws.append([_o(ws, x, font=Font(bold=True)) if i == 0 and len(d) > 1 else _o(ws, x) for i, x in enumerate(d)])


def ghi_tong_hop(df, path):
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("du_lieu")
    rong = {"post_text": 60, "parent_text": 45, "text_public": 60, "ly_do": 45, "bang_chung": 25, "kiem_tra_lai": 22}
    for i, c in enumerate(COT_TONG_HOP, 1):
        ws.column_dimensions[get_column_letter(i)].width = rong.get(c, 14)
    ws.freeze_panes = "B2"
    ws.append([_o(ws, c, font=DAM, fill=NEN_DAU) for c in COT_TONG_HOP])
    for row in df.itertuples(index=False):
        ws.append([_o(ws, v) for v in row])
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COT_TONG_HOP))}{len(df) + 1}"
    phan_bo = [["", ""], ["Phân bố nhãn (toàn bộ dòng)", ""]]
    for h in ["toxicity", "topic", "stance", "emotion_1"]:
        phan_bo.append([h, "; ".join(f"{k} {_so(v)} ({_pt(v / len(df))})" for k, v in df[h].value_counts().items())])
    phan_bo.append(["nguon_nhan", ", ".join(f"{k} {_so(v)}" for k, v in df.nguon_nhan.value_counts().items())])
    kt = df[df.kiem_tra_lai != ""]
    if len(kt):
        phan_bo.append(["kiểm tra lại toxicity", f"{_so(len(kt))} dòng: " + ", ".join(
            f"{k} {_so(v)}" for k, v in (kt.toxicity_goc + "→" + kt.toxicity).value_counts().items())])
    _bang_mo_ta(wb, "mo_ta_cot", [["Cột", "Ý nghĩa"]] + [[c, MO_TA_COT[c]] for c in COT_TONG_HOP] + phan_bo)
    wb.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    ap.add_argument("--ghi", action="store_true")
    ap.add_argument("--bo-thieu", action="store_true", help="với --ghi: bỏ các câu chưa có nhãn (mô hình lỗi) khỏi dữ liệu")
    ap.add_argument("--dot-bu", action="store_true")
    ap.add_argument("--nguoi-bu", default="Trieu", help="người chạy đợt bù (ghi vào phan_cong.csv)")
    args = ap.parse_args()

    pc = pd.read_csv(DOT / "phan_cong.csv", dtype=str)
    best, sai, files = doc_ket_qua()
    print(f"{len(files)} file kết quả trong {chung.KET_QUA}; {sai} dòng bị bỏ vì khác cấu hình đã khóa")
    rows, thieu = [], []
    for d in pc[pc["dot"] != "dot_bu"].itertuples():
        uids = pd.read_csv(DOT / f"{d.dot}.csv", dtype=str).comment_uid
        ok = sum(1 for u in uids if u in best and best[u]["loi"] == "")
        loi = sum(1 for u in uids if u in best and best[u]["loi"] != "")
        thieu += [u for u in uids if u not in best or best[u]["loi"] != ""]
        tt = "xong" if ok == len(uids) else ("chưa chạy" if ok + loi == 0 else "dở")
        rows.append({"dot": d.dot, "split": d.split, "nguoi": d.nguoi, "so_cau": len(uids), "co_nhan": ok, "loi": loi,
                     "chua_co": len(uids) - ok - loi, "trang_thai": tt})
    if (DOT / "dot_bu.csv").exists():
        bu = pd.read_csv(DOT / "dot_bu.csv", dtype=str).comment_uid
        ok = sum(1 for u in bu if u in best and best[u]["loi"] == "")
        nguoi_bu = ", ".join(pc[pc["dot"] == "dot_bu"].nguoi) or "?"
        rows.append({"dot": "dot_bu", "split": "trộn", "nguoi": nguoi_bu, "so_cau": len(bu), "co_nhan": ok, "loi": len(bu) - ok,
                     "chua_co": 0, "trang_thai": "xong" if ok == len(bu) else "dở"})
        thieu = [u for u in thieu if not (u in best and best[u]["loi"] == "")]
    tien_do = pd.DataFrame(rows)
    print(tien_do.to_string(index=False))
    print("\nTheo người:")
    print(tien_do[tien_do["dot"] != "dot_bu"].groupby("nguoi", sort=False)
          .agg(so_dot=("dot", "count"), xong=("trang_thai", lambda s: int((s == "xong").sum())), so_cau=("so_cau", "sum"),
               co_nhan=("co_nhan", "sum")).to_string())
    bi_chan = pd.read_csv(DOT / "bi_chan.csv", dtype=str) if (DOT / "bi_chan.csv").exists() else pd.DataFrame(columns=["comment_uid"])
    print(f"\nCâu thiếu hoặc lỗi: {len(thieu):,}; câu không gửi vì còn mẫu thông tin cá nhân (bi_chan.csv): {len(bi_chan)}")

    if args.dot_bu:
        if not thieu:
            print("Không có câu nào cần chạy bù.")
        else:
            m = chung.load_masked(("comment_uid", "post_uid", "split"))
            bu = m[m.comment_uid.isin(set(thieu))][["comment_uid", "post_uid", "split"]].sort_values("post_uid", kind="stable")
            bu.to_csv(DOT / "dot_bu.csv", index=False)
            pc = pd.concat([pc[pc["dot"] != "dot_bu"], pd.DataFrame([{
                "dot": "dot_bu", "split": "trộn", "so_cau": len(bu), "so_bai_dang": bu.post_uid.nunique(), "nguoi": args.nguoi_bu,
                "uoc_gio": round(len(bu) * 2.21 / 3600, 1)}])], ignore_index=True)
            pc.to_csv(DOT / "phan_cong.csv", index=False)
            print(f"Đã ghi {DOT / 'dot_bu.csv'} ({len(bu)} câu, {int((bu.split == 'test').sum())} câu test) và dòng dot_bu "
                  f"(người chạy {args.nguoi_bu}) trong phan_cong.csv. Tiếp: python scripts/llm/dong_goi_kaggle.py --nguoi "
                  f"{args.nguoi_bu}, tải gói mới lên dataset Kaggle của người đó (New Version), chạy notebook với DOT = \"dot_bu\".")

    if args.ghi:
        if thieu and not args.bo_thieu:
            raise SystemExit(f"Còn {len(thieu):,} câu chưa có nhãn: chạy bù trước, hoặc thêm --bo-thieu để bỏ các câu đó")
        kiem_tra = doc_kiem_tra()
        df, bo, bo_rieng, ap = dung_bang(best, kiem_tra)
        vp = df[(df.topic == "unk") & ~df.stance.isin(["none", "unk"])]
        TONG_HOP.mkdir(parents=True, exist_ok=True)
        csv = TONG_HOP / "du_lieu_4_huong.csv"
        df.to_csv(csv, index=False, encoding="utf-8-sig")  # có BOM để Excel đọc đúng tiếng Việt
        print(f"\nĐã ghi {csv}: {len(df):,} dòng (bỏ {bo} câu chưa có nhãn; bỏ theo {BO_RIENG.name}: {bo_rieng}); nguồn nhãn {df.nguon_nhan.value_counts().to_dict()}; "
              f"{len(vp)} dòng vi phạm ràng buộc topic = unk")
        if kiem_tra:
            x = df[df.kiem_tra_lai != ""]
            print(f"Lượt kiểm tra lại {kiem_tra[2]}: dùng {[h for h, d in kiem_tra[1].items() if d]}; áp cho {ap:,} dòng: "
                  f"{(x.toxicity_goc + '→' + x.toxicity).value_counts().to_dict()}")
        else:
            print("Chưa có kết quả lượt kiểm tra lại: dữ liệu chỉ có nhãn của lượt gán chính")
        ghi_tong_hop(df, TONG_HOP / "du_lieu_4_huong.xlsx")
        print(f"Đã ghi {TONG_HOP / 'du_lieu_4_huong.xlsx'}")
        llm = df[df.nguon_nhan == "llm"]
        for h in ["toxicity", "topic", "stance", "emotion_1"]:
            print(f"{h} (nhãn LLM): " + ", ".join(f"{k} {v:.1%}" for k, v in llm[h].value_counts(normalize=True).items()))


if __name__ == "__main__":
    main()
