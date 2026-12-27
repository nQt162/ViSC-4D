"""Dựng bộ prompt ablation "chỉ định nghĩa nhãn" từ bộ prompt đã khóa (chỉ đọc bộ đã khóa, không sửa).

Chạy từ thư mục gốc repo:
    python scripts/llm/tao_prompt_ablation.py      # ghi scripts/llm/prompt_ablation_dinh_nghia/ (PROMPT_VERSION ablation-dinh-nghia-p1)

Bản ablation GIỮ: phần chung (chung.md: mô tả nhiệm vụ, các thẻ đầu vào, nguyên tắc chung về unk, hard, ly_do), dòng tiêu đề và
định nghĩa nhãn của từng hướng (kể cả các ví dụ ngắn nằm trong định nghĩa), cách ghi cảm xúc đa nhãn và phần Output.
Bản ablation BỎ: mọi quy tắc quyết định riêng của từng hướng cùng ví dụ của chúng (Rules, Hard cases, Settled cases, Other rules,
Decide in this order, Examples of step 3, Before choosing..., Check before answering) và quy tắc bằng chứng của toxicity.
Ví dụ nằm xen trong các quy tắc nên không tách riêng "quy tắc" và "ví dụ" được: bản ablation đo đóng góp của cả khối quy tắc
quyết định cùng ví dụ của nó. Lược đồ JSON giữ nguyên (toxicity vẫn có trường bang_chung) để chỉ có prompt thay đổi.
Chạy cùng --khong-kiem-tra để bỏ luôn bước kiểm tra bằng chương trình (prompt thường, không có quy trình kiểm chứng).
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import chung  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
NGUON = chung.HERE / "prompt_ban5_en_tach"
DICH = chung.HERE / "prompt_ablation_dinh_nghia"
PHIEN_BAN = "ablation-dinh-nghia-p1"
PHIEN_BAN_KHOA = "ban5-en-tach-p3"
# khối (đoạn cách nhau bằng dòng trống) được giữ, nhận theo phần đầu của dòng đầu tiên
GIU = {
    "toxicity": ["# Dimension", "Based on OLID", "# Output", "Return one JSON"],
    "topic": ["# Dimension", "Topics:", "# Output", "Return one JSON"],
    "stance": ["# Dimension", "Based on SemEval", "# Output", "Return one JSON"],
    "emotion": ["# Dimension", "Basic emotions", "How to record", "# Output", "Return one JSON"],
}
# chỗ định nghĩa trỏ tới quy tắc đã bỏ: thay bằng định nghĩa đầy đủ (lấy từ chính quy tắc đó)
THAY = {
    "topic": [("- unk: see step 4. ", "- unk: the comment has no words besides tags, emoji and laughter, or is unintelligible. ")],
}


def loc(text, h):
    khoi = re.split(r"\n\s*\n", text.strip())
    giu = [k for k in khoi if any(k.lstrip().startswith(p) for p in GIU[h])]
    bo = [k.splitlines()[0][:60] for k in khoi if k not in giu]
    out = "\n\n".join(giu) + "\n"
    for cu, moi in THAY.get(h, []):
        assert out.count(cu) == 1, (h, cu)
        out = out.replace(cu, moi)
    return out, bo


def main():
    raw = (NGUON / "chung.md").read_text(encoding="utf-8")
    assert f"PROMPT_VERSION: {PHIEN_BAN_KHOA}" in raw, "bộ prompt nguồn không phải bản đã khóa"
    _, _, sha_khoa = chung.load_prompt_tach(NGUON)
    assert sha_khoa == "e4cc4216433b", sha_khoa
    than = re.sub(r"<!--.*?-->\s*", "", raw, flags=re.S)
    DICH.mkdir(exist_ok=True)
    (DICH / "chung.md").write_text(
        f"<!-- PROMPT_VERSION: {PHIEN_BAN} -->\n<!-- Sinh tự động bằng scripts/llm/tao_prompt_ablation.py từ {PHIEN_BAN_KHOA} "
        f"(sha {sha_khoa}): giữ phần chung, định nghĩa nhãn và Output; bỏ quy tắc quyết định, ca khó, ca đã chốt cùng ví dụ "
        "của chúng, và quy tắc bằng chứng. Chỉ dùng cho ablation, không dùng để gán dữ liệu. Không sửa tay. -->\n\n" + than,
        encoding="utf-8")
    for h in chung.HUONG_TACH:
        text, bo = loc((NGUON / f"{h}.md").read_text(encoding="utf-8"), h)
        (DICH / f"{h}.md").write_text(text, encoding="utf-8")
        print(f"{h}: giữ {len(text):,} ký tự (bản khóa {len((NGUON / f'{h}.md').read_text(encoding='utf-8')):,}); bỏ {len(bo)} khối: {bo}")
    _, ver, sha = chung.load_prompt_tach(DICH)
    print(f"Đã ghi {DICH.relative_to(chung.ROOT)}: {ver}, sha {sha}")


if __name__ == "__main__":
    main()
