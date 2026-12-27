"""Lượt kiểm tra lại các dòng mà bộ gán đã khóa (Qwen3-14B, ban5-en-tach-p3) cho attack hoặc oppose.

Trên gold, mô hình gán thừa hai nhãn này (khoảng một nửa câu attack, oppose là sai). Lượt này hỏi lại MỘT câu hẹp cho mỗi
nhãn nghi ngờ, bắt trích bằng chứng (prompt scripts/llm/prompt_kiem_tra/, kiem-tra-p1); không thay bộ prompt gán đã khóa,
nhãn cũ vẫn được giữ để ghi nguồn gốc. Câu attack hỏi: lời xúc phạm nhắm vào ai, trích nguyên văn (kết luận attack /
profane / clean). Câu oppose hỏi: đánh giá vấn đề gì của trường hay vấn đề đang bàn (oppose / suggest / support / none).

Chạy từ thư mục gốc repo:
    python scripts/llm/kiem_tra_lai.py chuan_bi                 # trên máy: data/llm/kiem_tra/goi_kiem_tra.zip để tải lên Kaggle
    python scripts/llm/kiem_tra_lai.py chay --nguon gold        # trên Kaggle (vLLM ở localhost:8000): khoảng 100 câu gold
    python scripts/llm/kiem_tra_lai.py chay --nguon du_lieu     # trên Kaggle: khoảng 18.600 câu, chạy lại để chạy tiếp
    python scripts/llm/kiem_tra_lai.py chay --nguon gold --gia-lap   # thử đường chạy trên máy, không gọi mô hình
    python scripts/llm/kiem_tra_lai.py cham                     # trên máy: so với gold, in quyết định dùng từng hướng
Quy tắc dùng kết quả, đặt trước khi chạy: dùng kết quả của một hướng (toxicity, stance) chỉ khi κ của hướng đó trên gold
vòng 2 tăng và trên gold vòng 1 không giảm quá 0,02 (bỏ câu gold trùng ví dụ trong mọi prompt). Gold vòng 1 chỉ chấm tổng hợp.
"""
import argparse
import hashlib
import io
import json
import re
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import chung  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):  # notebook Jupyter không có reconfigure
    sys.stdout.reconfigure(encoding="utf-8")
ROOT, HERE = chung.ROOT, chung.HERE
PROMPT_DIR = HERE / "prompt_kiem_tra"
KT = ROOT / "data" / "llm" / "kiem_tra"
TONG_HOP_CSV = ROOT / "data" / "tong_hop" / "du_lieu_4_huong.csv"
P3_GOLD = chung.KET_QUA / "vllm_qwen3-14b_mac-dinh_ban5-en-tach-p3_gold12.jsonl"
PROMPT_CU = [HERE / "prompt_ban5.md", HERE / "prompt_ban5_en.md", HERE / "prompt_ban5_en_tach"]
CAU_HOI = ["attack", "oppose"]
KET_LUAN = {"attack": ["attack", "profane", "clean"], "oppose": ["oppose", "suggest", "support", "none"]}
TRUONG = {"attack": "doi_tuong", "oppose": "van_de"}
CAT = 1500
COT_VAO = ["comment_uid", "split", "kiem_tra", "toxicity", "topic", "stance", "post_text", "parent_text", "text_public"]
CODE = ["scripts/clean_dataset.py", "scripts/danh_sach_dia_danh_truong.csv", "scripts/llm/chung.py", "scripts/llm/kiem_tra_lai.py"]
NHAC = {
    "attack": "\n\nCheck: you answered attack with `bang_chung` = {q!r}, but this text does not appear in <binh_luan>. Copy the "
              "demeaning phrase character by character from <binh_luan>; if there is none, the comment is not attack. Answer again.",
    "profane": "\n\nCheck: you answered profane, but <binh_luan> contains none of the known profane words or their variants. "
               "If you cannot copy a profane word from <binh_luan>, the answer is clean. Answer again.",
    "oppose": "\n\nCheck: you answered {kl} with `bang_chung` = {q!r}, but this text does not appear in <binh_luan>. Copy the "
              "phrase character by character from <binh_luan>; if there is none, the answer is none. Answer again.",
}


def schema(cau):
    props = {"ly_do": {"type": "string"}, TRUONG[cau]: {"type": "string"}, "bang_chung": {"type": "string"},
             "ket_luan": {"type": "string", "enum": KET_LUAN[cau]}}
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def load_prompt_kt():
    """({câu hỏi: system prompt = chung + câu hỏi}, phiên bản, sha256 12 ký tự)."""
    raw = (PROMPT_DIR / "chung.md").read_text(encoding="utf-8")
    ver = re.search(r"PROMPT_VERSION:\s*(\S+)", raw).group(1)
    head = chung._strip(raw)
    prompts = {c: head + "\n\n" + chung._strip((PROMPT_DIR / f"{c}.md").read_text(encoding="utf-8")) for c in CAU_HOI}
    sha = hashlib.sha256("\n\n=====\n\n".join(prompts[c] for c in CAU_HOI).encode("utf-8")).hexdigest()[:12]
    return prompts, ver, sha


def _norm(s):
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def cau_trung_prompt(gold):
    """comment_uid gold trùng ví dụ trong mọi prompt (bộ gán cũ và bộ kiểm tra)."""
    from danh_gia_llm import cau_trong_prompt
    out = set()
    for p in PROMPT_CU:
        if p.exists():
            out |= cau_trong_prompt(p, gold)
    quotes = [_norm(q) for q in set(re.findall(r'"([^"]{6,})"', "\n".join(load_prompt_kt()[0].values())))]
    out |= {u for u, t in zip(gold.index, gold.text_public) if any(q == _norm(t) or (len(q) > 12 and q in _norm(t)) for q in quotes)}
    return out


def cut(text):
    return text if len(text) <= CAT else text[:CAT].rstrip() + " […đã cắt]"


def user_message(row):
    post = row.post_text or "(không có)"
    parent = row.parent_text or "(không có, đây là bình luận gốc)"
    return f"<bai_dang>{post}</bai_dang>\n<binh_luan_cha>{parent}</binh_luan_cha>\n<binh_luan>{row.text_public}</binh_luan>"


def nhan_p3_gold(gi):
    """Nhãn của bộ gán đã khóa trên 480 câu gold (áp lại bản sửa kiểm tra bằng chứng nhiều đoạn, như khi khóa prompt)."""
    d = {}
    for line in open(P3_GOLD, encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            d[r["comment_uid"]] = r
    df = pd.DataFrame(d.values()).set_index("comment_uid")
    df = df[df.loi == ""].copy()
    for u in df[df.da_sua.str.contains("→", na=False)].index:
        if chung.kiem_tra_bang_chung("attack", df.at[u, "bang_chung"], gi.at[u, "text_public"]) is None:
            df.at[u, "toxicity"] = "attack"
    return df


def can_kiem_tra(tox, stance):
    return ";".join(c for c, ok in [("attack", tox == "attack"), ("oppose", stance == "oppose")] if ok)


# ---------------------------------------------------------------- chuẩn bị gói (trên máy)
def chuan_bi(args):
    prompts, ver, sha = load_prompt_kt()
    m = pd.read_csv(chung.MASKED, dtype=str, keep_default_na=False).set_index("comment_uid")
    th = pd.read_csv(TONG_HOP_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    th = th[th.nguon_nhan == "llm"].copy()
    if "toxicity_goc" in th.columns:  # dữ liệu đã áp lượt kiểm tra: dựng lại đầu vào từ nhãn của lượt gán chính
        th["toxicity"] = th.toxicity_goc.where(th.toxicity_goc != "", th.toxicity)
    th["kiem_tra"] = [can_kiem_tra(t, s) for t, s in zip(th.toxicity, th.stance)]
    du_lieu = th[th.kiem_tra != ""][["comment_uid", "split", "kiem_tra", "toxicity", "topic", "stance"]]
    gold = chung.load_gold([1, 2]).set_index("comment_uid")
    p3 = nhan_p3_gold(gold)
    p3["kiem_tra"] = [can_kiem_tra(t, s) for t, s in zip(p3.toxicity, p3.stance)]
    g = p3[p3.kiem_tra != ""][["kiem_tra", "toxicity", "topic", "stance"]].reset_index()
    g["split"] = m.loc[g.comment_uid, "split"].values
    trung = cau_trung_prompt(gold)
    print(f"{ver} sha {sha}; câu gold trùng ví dụ trong prompt (bỏ khi chấm): {len(trung)}")
    KT.mkdir(parents=True, exist_ok=True)
    out = KT / "goi_kiem_tra.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for ten, df in [("du_lieu", du_lieu), ("gold", g)]:
            df = df.join(m[["post_text", "parent_text", "text_public"]], on="comment_uid")
            df["post_text"], df["parent_text"] = df.post_text.map(cut), df.parent_text.map(cut)
            chan = [u for u, *t in df[["comment_uid", "post_text", "parent_text", "text_public"]].itertuples(index=False)
                    if chung.con_thong_tin_ca_nhan(*t)]
            if chan:
                raise SystemExit(f"{ten}: {len(chan)} câu còn khớp mẫu thông tin cá nhân, không đóng gói: {chan[:5]}")
            buf = io.StringIO()
            df[COT_VAO].to_csv(buf, index=False)
            z.writestr(f"data/llm/kiem_tra/dau_vao_{ten}.csv", buf.getvalue().encode("utf-8"))
            print(f"  dau_vao_{ten}.csv: {len(df):,} câu; {df.kiem_tra.value_counts().to_dict()}; split {df.split.value_counts().to_dict()}")
        for rel in CODE + sorted(p.relative_to(ROOT).as_posix() for p in PROMPT_DIR.glob("*.md")):
            z.write(ROOT / rel, rel)
        z.writestr("DOC_TRUOC.txt", (f"Gói kiểm tra lại attack/oppose NLP_N12 ({ver}, sha {sha}). Chỉ có văn bản đã che của các câu "
                                     "cần kiểm tra, không có nhãn gold. Không chia sẻ ra ngoài nhóm; để dataset Kaggle ở chế độ "
                                     "Private và xóa khi đã tải kết quả về.\n").encode("utf-8"))
    names = zipfile.ZipFile(out).namelist()
    assert not any("private" in n or "gan_nhan/" in n for n in names), names
    print(f"Đã ghi {out.relative_to(ROOT)} ({out.stat().st_size / 2**20:.1f} MB)")


# ---------------------------------------------------------------- chạy (trên Kaggle)
class VLLM:
    def __init__(self, base_url, model, max_tokens):
        import openai
        self.openai = openai
        self.client = openai.OpenAI(base_url=base_url, api_key="EMPTY", max_retries=4)
        self.model, self.max_tokens = model, max_tokens

    def call(self, system, text, sch, max_tokens):
        try:
            r = self.client.chat.completions.create(
                model=self.model, temperature=0, max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": text}],
                response_format={"type": "json_schema", "json_schema": {"name": "kiem_tra", "strict": True, "schema": sch}},
                extra_body={"chat_template_kwargs": {"enable_thinking": False}})
        except self.openai.BadRequestError as e:
            raise SystemExit(f"Request sai: {e}. Dừng để sửa, không gửi tiếp.")
        except (self.openai.RateLimitError, self.openai.APIConnectionError, self.openai.InternalServerError) as e:
            return None, None, f"tạm lỗi: {type(e).__name__}"
        if r.choices[0].finish_reason == "length":
            return None, r.model, "max_tokens"
        try:
            return json.loads(r.choices[0].message.content), r.model, None
        except (json.JSONDecodeError, TypeError):
            return None, r.model, "JSON hỏng"


class GiaLap:
    """Thử đường chạy trên máy: 'ngu' là attack (lần đầu trích sai nếu câu có 'BỊA'), 'trường' là oppose."""

    def call(self, system, text, sch, max_tokens):
        bl = re.search(r"<binh_luan>(.*?)</binh_luan>", text, re.S).group(1)
        if "doi_tuong" in sch["properties"]:
            if " ngu" in bl:
                q = "đồ bịa" if "BỊA" in bl and "Check:" not in text else "ngu"
                return {"ly_do": "giả lập", "doi_tuong": "người", "bang_chung": q, "ket_luan": "attack"}, "gia-lap", None
            return {"ly_do": "giả lập", "doi_tuong": "none", "bang_chung": "", "ket_luan": "clean"}, "gia-lap", None
        if "trường" in bl:
            return {"ly_do": "giả lập", "van_de": "trường", "bang_chung": "trường", "ket_luan": "oppose"}, "gia-lap", None
        return {"ly_do": "giả lập", "van_de": "none", "bang_chung": "", "ket_luan": "none"}, "gia-lap", None


def kiem_bang_chung(cau, kl, q, row):
    """Lý do phải hỏi lại, hoặc None nếu kết luận có căn cứ."""
    if cau == "attack":
        if kl == "attack" and not chung.bang_chung_co_that(q, row.text_public):
            return "attack"
        if kl == "profane" and not chung.co_tu_tuc(row.text_public):
            return "profane"
        return None
    if kl != "none" and not chung.bang_chung_co_that(q, row.text_public):
        return "oppose"
    return None


def mot_cau(row, prompts, backend, args):
    rec = {"comment_uid": row.comment_uid, "kiem_tra": row.kiem_tra, "toxicity_goc": row.toxicity, "stance_goc": row.stance,
           "toxicity_kt": "", "stance_kt": "", "loi": "", "da_sua": [], "model_tra_loi": ""}
    pii = chung.con_thong_tin_ca_nhan(row.post_text, row.parent_text, row.text_public)
    if pii:
        rec["loi"] = f"không gửi: còn mẫu thông tin cá nhân {pii}"
        return rec
    for cau in row.kiem_tra.split(";"):
        sch, text = schema(cau), user_message(row)
        out = None
        for lan in range(2):  # lần 2: hỏi lại khi bằng chứng không có trong câu
            out, served, err = backend.call(prompts[cau], text, sch, args.max_tokens)
            if err == "max_tokens":
                rec["da_sua"].append(f"{cau}: hỏi lại vì max_tokens")
                out, served, err = backend.call(prompts[cau], text, sch, 2 * args.max_tokens)
            if err:
                rec["loi"] = f"{cau}: {err}"
                return rec
            rec["model_tra_loi"] = served
            ly = kiem_bang_chung(cau, out["ket_luan"], out["bang_chung"], row)
            if ly is None:
                break
            if lan == 0:
                rec["da_sua"].append(f"hỏi lại {cau} vì bằng chứng của {out['ket_luan']} không có trong câu")
                text = user_message(row) + NHAC[ly].format(q=out["bang_chung"], kl=out["ket_luan"])
        kl = out["ket_luan"]
        if kiem_bang_chung(cau, kl, out["bang_chung"], row):  # vẫn không có căn cứ sau khi hỏi lại: hạ nhãn
            moi = ("profane" if kl == "attack" and chung.co_tu_tuc(row.text_public) else "clean") if cau == "attack" else "none"
            rec["da_sua"].append(f"{cau}: {kl}→{moi}")
            kl = moi
        rec[cau] = out
        rec["toxicity_kt" if cau == "attack" else "stance_kt"] = kl
    rec["da_sua"] = "; ".join(rec["da_sua"])
    return rec


def chay(args):
    prompts, ver, sha = load_prompt_kt()
    rows = pd.read_csv(KT / f"dau_vao_{args.nguon}.csv", dtype=str, keep_default_na=False)
    if args.gioi_han:
        rows = rows.head(args.gioi_han)
    path = KT / f"kt_{ver}_{args.nguon}.jsonl"
    xong = set()
    if path.exists():
        for line in open(path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("loi") == "" and r.get("prompt_sha") == sha:
                xong.add(r["comment_uid"])
        if path.stat().st_size and not path.read_bytes().endswith(b"\n"):
            with path.open("a", encoding="utf-8") as f:
                f.write("\n")
    todo = [r for r in rows.itertuples(index=False) if r.comment_uid not in xong]
    print(f"{ver} sha {sha} | {args.nguon}: {len(rows):,} câu, đã có {len(rows) - len(todo):,}, cần kiểm tra {len(todo):,} → {path}")
    backend = GiaLap() if args.gia_lap else VLLM(args.base_url, args.model, args.max_tokens)
    han = time.time() + args.dung_sau_phut * 60 if args.dung_sau_phut else None
    t0, lock, bo_qua = time.time(), threading.Lock(), 0

    def one(row):
        if han and time.time() > han:
            return None
        rec = mot_cau(row, prompts, backend, args)
        rec |= {"nguon": args.nguon, "prompt_version": ver, "prompt_sha": sha, "thoi_gian": datetime.now().isoformat(timespec="seconds")}
        return rec

    step = 20 if len(todo) <= 2000 else 500
    with ThreadPoolExecutor(max_workers=args.luong) as pool, path.open("a", encoding="utf-8") as f:
        futures = [pool.submit(one, r) for r in todo]
        for i, fut in enumerate(as_completed(futures), 1):
            rec = fut.result()
            if rec is None:
                bo_qua += 1
                continue
            with lock:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
            if i % step == 0 or i == len(todo):
                print(f"  {i:,}/{len(todo):,} ({datetime.now():%H:%M})", flush=True)
    if bo_qua:
        print(f"Dừng vì quá {args.dung_sau_phut} phút: còn {bo_qua:,} câu. Chạy lại cùng lệnh để kiểm tra tiếp.")
    kq = doc_kt(path, sha)
    tk = {"nguon": args.nguon, "prompt_version": ver, "prompt_sha": sha, "model": args.model, "max_tokens": args.max_tokens,
          "so_cau_dau_vao": len(rows), "co_ket_qua": int((kq.loi == "").sum()) if len(kq) else 0,
          "loi": int((kq.loi != "").sum()) if len(kq) else 0, "giay_phien_nay": round(time.time() - t0)}
    if len(kq):
        ok = kq[kq.loi == ""]
        for c, goc, moi in [("attack", "toxicity_goc", "toxicity_kt"), ("oppose", "stance_goc", "stance_kt")]:
            s = ok[ok.kiem_tra.str.contains(c)]
            tk[f"{c}_ket_qua"] = (s[goc] + "→" + s[moi]).value_counts().to_dict()
    (KT / f"kt_{ver}_{args.nguon}.tong_ket.json").write_text(json.dumps(tk, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(tk, ensure_ascii=False))


def doc_kt(path, sha):
    d = {}
    if Path(path).exists():
        for line in open(path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("prompt_sha") != sha:
                continue
            cu = d.get(r["comment_uid"])
            if cu is None or r["loi"] == "" or cu["loi"] != "":
                d[r["comment_uid"]] = r
    return pd.DataFrame(d.values())


# ---------------------------------------------------------------- chấm (trên máy)
def cham(args):
    from sklearn.metrics import cohen_kappa_score as K
    _, ver, sha = load_prompt_kt()
    gi = chung.load_gold([1, 2]).set_index("comment_uid")
    truoc = nhan_p3_gold(gi)
    kt = doc_kt(KT / f"kt_{ver}_gold.jsonl", sha)
    if kt.empty:
        raise SystemExit(f"Chưa có {KT / f'kt_{ver}_gold.jsonl'}: giải nén ket_qua_kiem_tra.zip vào gốc repo")
    kt = kt[kt.loi == ""].set_index("comment_uid")
    sau = truoc.copy()
    for u, r in kt.iterrows():
        if r.toxicity_kt:
            sau.at[u, "toxicity"] = r.toxicity_kt
        if r.stance_kt:
            sau.at[u, "stance"] = r.stance_kt
    trung = cau_trung_prompt(gi)
    bc = {"prompt_version": ver, "prompt_sha": sha, "so_cau_gold_kiem_tra": len(kt), "so_cau_trung_prompt": len(trung)}
    for v in ["2", "1"]:
        idx = gi[(gi.vong == v) & ~gi.index.isin(trung)].index.intersection(truoc.index)
        for h, lab in [("toxicity", "attack"), ("stance", "oppose")]:
            g, a, b = gi.loc[idx, h], truoc.loc[idx, h], sau.loc[idx, h]
            p = {}
            for ten, x in [("truoc", a), ("sau", b)]:
                tp, du = int(((x == lab) & (g == lab)).sum()), int((x == lab).sum())
                p[ten] = {"kappa": round(K(g, x), 3), "gan_" + lab: du, "dung": tp, "gold_" + lab: int((g == lab).sum())}
            bc[f"vong{v}_{h}"] = p
    quyet = {}
    for h in ["toxicity", "stance"]:
        t2, s2 = bc[f"vong2_{h}"]["truoc"]["kappa"], bc[f"vong2_{h}"]["sau"]["kappa"]
        t1, s1 = bc[f"vong1_{h}"]["truoc"]["kappa"], bc[f"vong1_{h}"]["sau"]["kappa"]
        quyet[h] = bool(s2 > t2 and s1 >= t1 - 0.02)
        print(f"{h}: vòng 2 κ {t2:.3f} → {s2:.3f}; vòng 1 κ {t1:.3f} → {s1:.3f} ⇒ {'DÙNG' if quyet[h] else 'KHÔNG DÙNG'} kết quả kiểm tra")
        for v in ["2", "1"]:
            x = bc[f"vong{v}_{h}"]
            lab = "attack" if h == "toxicity" else "oppose"
            print(f"   vòng {v}: gán {lab} {x['truoc']['gan_' + lab]} (đúng {x['truoc']['dung']}) → {x['sau']['gan_' + lab]} "
                  f"(đúng {x['sau']['dung']}); gold có {x['truoc']['gold_' + lab]}")
    bc["dung"] = quyet
    du = doc_kt(KT / f"kt_{ver}_du_lieu.jsonl", sha)
    if len(du):
        ok = du[du.loi == ""]
        bc["du_lieu"] = {"co_ket_qua": len(ok), "loi": int((du.loi != "").sum())}
        for c, goc, moi in [("attack", "toxicity_goc", "toxicity_kt"), ("oppose", "stance_goc", "stance_kt")]:
            s = ok[ok.kiem_tra.str.contains(c)]
            bc["du_lieu"][c] = (s[goc] + "→" + s[moi]).value_counts().to_dict()
        print("Toàn bộ dữ liệu:", json.dumps(bc["du_lieu"], ensure_ascii=False))
    out = KT / f"cham_gold_{ver}.json"
    out.write_text(json.dumps(bc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Đã ghi {out.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    sub = ap.add_subparsers(dest="lenh", required=True)
    sub.add_parser("chuan_bi")
    c = sub.add_parser("chay")
    c.add_argument("--nguon", choices=["gold", "du_lieu"], required=True)
    c.add_argument("--base-url", default="http://localhost:8000/v1")
    c.add_argument("--model", default="qwen3-14b")
    c.add_argument("--luong", type=int, default=16)
    c.add_argument("--max-tokens", type=int, default=512)
    c.add_argument("--dung-sau-phut", type=float, default=0)
    c.add_argument("--gioi-han", type=int, default=0)
    c.add_argument("--gia-lap", action="store_true")
    sub.add_parser("cham")
    args = ap.parse_args()
    {"chuan_bi": chuan_bi, "chay": chay, "cham": cham}[args.lenh](args)


if __name__ == "__main__":
    main()
