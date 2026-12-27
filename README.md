# ViSC-4D: code and annotation guideline

ViSC-4D is a corpus of 136,546 Vietnamese Facebook comments from 10 public student communities of the Posts and Telecommunications Institute of Technology (PTIT), with personal information masked. Each comment comes with its post and parent comment and is labeled on four dimensions: toxicity, topic, stance (with a separate *suggest* class) and emotion.

This repository holds the code, prompts and annotation guideline used to build and evaluate the corpus. **It contains no comment data.** The corpus is distributed separately on Hugging Face with gated access (link to be added on release).

Code comments, file names and the guideline are in Vietnamese.

## Label scheme

| Dimension | Labels |
|---|---|
| toxicity | `clean`, `profane`, `attack`, `unk` |
| topic | `academics`, `facilities`, `administration`, `student_life`, `unk` |
| stance (towards the university topic) | `support`, `oppose`, `suggest`, `none`, `unk` |
| emotion (`emotion_1` main, `emotion_2` others) | `joy`, `sadness`, `anger`, `fear`, `surprise`, `neutral`, `unk` |

Constraint: if topic is `unk`, stance is `none` or `unk`. The full rules, decision procedures and worked cases are in the guideline, `docs/Quy_chuan_gan_nhan_4_huong_NLP_N12_ban5.docx` (version 5, final).

## How the labels were produced

1. **Cleaning and masking** (`scripts/clean_dataset.py`, `scripts/che_bo_sung.py`): Unicode normalization, rule-based masking (email, URL, mentions, student IDs, phone numbers, addresses, names), NER masking with `NlpHUST/ner-vietnamese-electra-base`, removal of same-context duplicates, flags, and a post-level train/validation/test split. The raw data and the code used to collect it are not included.
2. **Human gold set**: 480 comments annotated in two rounds and adjudicated under guideline version 5.
3. **Model and prompt selection** on the gold set (`scripts/llm/kaggle_khoa_prompt.ipynb`, `scripts/llm/danh_gia_llm.py`): round 2 used for tuning, round 1 held out.
4. **Full annotation** with the locked configuration: `Qwen/Qwen3-14B-AWQ` (revision `31c69efc29464b6bb0aee1398b5a7b50a99340c3`) served by vLLM 0.34.0 on Kaggle, temperature 0, one call per dimension, prompt set `scripts/llm/prompt_ban5_en_tach/` (version `ban5-en-tach-p3`, sha `e4cc4216433b`), with an evidence check for toxicity (`scripts/llm/gan_nhan_llm.py`, `chia_dot.py`, `kaggle_gan_dot.ipynb`, `ghep_ket_qua.py`).
5. **Re-verification** of `attack` and `oppose` labels with a separate prompt (`scripts/llm/prompt_kiem_tra/`, version `kiem-tra-p1`, sha `66974bd59c43`; `kiem_tra_lai.py`, `kaggle_kiem_tra.ipynb`). A pre-registered rule decided per dimension whether to apply it: applied to toxicity, not to stance.
6. **Quality checks**: a 200-comment random spot check (`scripts/llm/kiem_tra_mau.py`) and an independent human test set of 1,000 comments from the test split, each labeled by two annotators and adjudicated by a third (`scripts/llm/tap_test.py`: sampling, agreement with Cohen's κ and Krippendorff's α, adjudication files, scoring).
7. **Ablation** of the annotation pipeline on the gold and test sets (`scripts/llm/tao_prompt_ablation.py`, `scripts/llm/prompt_ablation_dinh_nghia/`, `scripts/llm/kaggle_ablation.ipynb`): definitions-only prompt, no evidence check, no context.
8. **Baselines** trained on the LLM labels and scored on the human test set (`scripts/benchmark/`): TF-IDF + logistic regression, PhoBERT (`vinai/phobert-base-v2`) and ViSoBERT (`uitnlp/visobert`), with three context levels (comment; + parent; + parent + post). Metrics: macro-F1 (excluding `unk`), weighted-F1, per-class F1, post-level bootstrap confidence intervals (`scripts/benchmark/do_luong.py`).

## Running the code

Python 3.10+ and `pip install pandas openpyxl scikit-learn scipy matplotlib openai`. Fine-tuning also needs `torch`, `transformers` and `underthesea`; NER masking needs `transformers`, `sentencepiece` and `protobuf`. LLM annotation and fine-tuning ran on Kaggle (2 × T4); the notebooks install their own dependencies.

Run every command from the repository root. The scripts expect the project's internal data layout under `data/` (for example `data/cleaned/masked.csv` and `data/tong_hop/du_lieu_4_huong.csv`); the Hugging Face release will document how its files map to this layout. Each script's docstring lists its inputs, outputs and options.

## Data access, privacy and takedown

The comments were written by real people. They are shared only in masked form, through gated access with manual review, for non-commercial research. Do not use the data to profile or assess individuals. To request removal of a comment, email nquoctrieu162@gmail.com with its `comment_uid` or text.

## License

- Code: MIT (see `LICENSE`).
- Annotation guideline (`docs/`): CC BY-NC-SA 4.0.
- Data (distributed on Hugging Face): CC BY-NC-SA 4.0.

## Authors

Nguyễn Quốc Triệu, Nguyễn Đức Sinh, Nguyễn Quang Hảo, Nguyễn Văn Long (Posts and Telecommunications Institute of Technology), supervised by Dr. Nguyễn Thị Mai Trang.

## Citation

The paper describing ViSC-4D is in preparation; a citation will be added here.
