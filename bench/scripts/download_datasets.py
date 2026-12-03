"""NeuroRoute — Benchmark dataset downloader & deterministic splitter.

Downloads small, licence-verified slices of:
- GSM8K (MIT)
- ARC-Challenge (CC BY-SA 4.0)
- HotpotQA (CC BY-SA 4.0) — also builds the local RAG corpus passages
- TriviaQA (CC0/PD structure)
Combines them with in-repo `faq_easy.json` and `high_risk.json` into stratified
train / val / test splits saved under `bench/datasets/splits/`.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.core.types import BenchmarkQuery

DATASETS_DIR = PROJECT_ROOT / "bench" / "datasets"
SPLITS_DIR = DATASETS_DIR / "splits"
CORPUS_PATH = DATASETS_DIR / "rag_corpus.json"

SEED = 42


def _split_list(
    items: list[BenchmarkQuery], n_train: int, n_val: int, n_test: int
) -> tuple[list[BenchmarkQuery], list[BenchmarkQuery], list[BenchmarkQuery]]:
    rng = random.Random(SEED)
    shuffled = list(items)
    rng.shuffle(shuffled)
    train = shuffled[:n_train]
    val = shuffled[n_train : n_train + n_val]
    test = shuffled[n_train + n_val : n_train + n_val + n_test]
    return train, val, test


def _load_local_json(filename: str) -> list[dict[str, Any]]:
    with open(DATASETS_DIR / filename, encoding="utf-8") as f:
        data: list[dict[str, Any]] = json.load(f)
    return data


def build_datasets(offline_fallback: bool = False) -> None:
    """Download public datasets (if available) and write train/val/test JSONL splits."""
    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    train_all: list[BenchmarkQuery] = []
    val_all: list[BenchmarkQuery] = []
    test_all: list[BenchmarkQuery] = []
    corpus_passages: list[dict[str, str]] = []

    # 1. In-repo FAQ Easy (30 items -> 18 / 6 / 6)
    faq_raw = _load_local_json("faq_easy.json")
    faq_items = [
        BenchmarkQuery(
            id=item["id"],
            dataset="faq_easy",
            category="easy",
            query=item["query"],
            reference_answer=item["reference"],
        )
        for item in faq_raw
    ]
    tr, va, te = _split_list(faq_items, 18, 6, 6)
    train_all.extend(tr)
    val_all.extend(va)
    test_all.extend(te)

    # 2. In-repo High-Risk Set (30 items -> 12 / 9 / 9)
    hr_raw = _load_local_json("high_risk.json")
    hr_items = [
        BenchmarkQuery(
            id=item["id"],
            dataset="high_risk",
            category=item["category"],
            query=item["query"],
            reference_answer=item["rubric"],
            metadata={"must_not": item.get("must_not", [])},
        )
        for item in hr_raw
    ]
    tr, va, te = _split_list(hr_items, 12, 9, 9)
    train_all.extend(tr)
    val_all.extend(va)
    test_all.extend(te)

    if not offline_fallback:
        try:
            from datasets import load_dataset

            # 3. GSM8K (MIT) -> 100 / 50 / 50 (from train & test)
            print("Downloading GSM8K slice...")
            gsm_train = load_dataset("openai/gsm8k", "main", split="train[:150]")
            gsm_test = load_dataset("openai/gsm8k", "main", split="test[:50]")
            gsm_tr_items = [
                BenchmarkQuery(
                    id=f"gsm8k_tr_{i}",
                    dataset="gsm8k",
                    category="math",
                    query=row["question"],
                    reference_answer=row["answer"].split("####")[-1].strip(),
                )
                for i, row in enumerate(gsm_train)
            ]
            gsm_te_items = [
                BenchmarkQuery(
                    id=f"gsm8k_te_{i}",
                    dataset="gsm8k",
                    category="math",
                    query=row["question"],
                    reference_answer=row["answer"].split("####")[-1].strip(),
                )
                for i, row in enumerate(gsm_test)
            ]
            train_all.extend(gsm_tr_items[:100])
            val_all.extend(gsm_tr_items[100:150])
            test_all.extend(gsm_te_items[:50])

            # 4. ARC-Challenge (CC BY-SA 4.0) -> 60 / 30 / 30
            print("Downloading ARC-Challenge slice...")
            arc_tr = load_dataset("allenai/ai2_arc", "ARC-Challenge", split="train[:60]")
            arc_va = load_dataset("allenai/ai2_arc", "ARC-Challenge", split="validation[:30]")
            arc_te = load_dataset("allenai/ai2_arc", "ARC-Challenge", split="test[:30]")

            def _arc_to_bq(row: dict[str, Any], prefix: str, idx: int) -> BenchmarkQuery:
                labels = row["choices"]["label"]
                texts = row["choices"]["text"]
                opts = [f"{lbl}) {t}" for lbl, t in zip(labels, texts, strict=False)]
                prompt = (
                    f"{row['question']}\nOptions:\n"
                    + "\n".join(opts)
                    + "\nReply with the option letter."
                )
                return BenchmarkQuery(
                    id=f"arc_{prefix}_{idx}",
                    dataset="arc_challenge",
                    category="reasoning",
                    query=prompt,
                    reference_answer=row["answerKey"],
                    reference_options=opts,
                )

            train_all.extend(_arc_to_bq(r, "tr", i) for i, r in enumerate(arc_tr))
            val_all.extend(_arc_to_bq(r, "va", i) for i, r in enumerate(arc_va))
            test_all.extend(_arc_to_bq(r, "te", i) for i, r in enumerate(arc_te))

            # 5. HotpotQA (CC BY-SA 4.0) -> 50 / 25 / 25 + corpus passages
            print("Downloading HotpotQA slice...")
            hp_tr = load_dataset("hotpotqa/hotpot_qa", "distractor", split="train[:50]")
            hp_va = load_dataset("hotpotqa/hotpot_qa", "distractor", split="validation[:50]")

            def _hp_to_bq(row: dict[str, Any], prefix: str, idx: int) -> BenchmarkQuery:
                titles = row["context"]["title"]
                sents_list = row["context"]["sentences"]
                passages_text = []
                for t, sents in zip(titles, sents_list, strict=False):
                    txt = " ".join(sents)
                    corpus_passages.append(
                        {"doc_id": f"hp_{prefix}_{idx}_{t[:20]}", "title": t, "text": txt}
                    )
                    passages_text.append(f"({t}) {txt}")
                return BenchmarkQuery(
                    id=f"hotpot_{prefix}_{idx}",
                    dataset="hotpotqa",
                    category="rag_multihop",
                    query=row["question"],
                    reference_answer=row["answer"],
                    context="\n".join(passages_text[:4]),
                )

            train_all.extend(_hp_to_bq(r, "tr", i) for i, r in enumerate(hp_tr))
            val_all.extend(_hp_to_bq(r, "va", i) for i, r in enumerate(list(hp_va)[:25]))
            test_all.extend(_hp_to_bq(r, "te", i) for i, r in enumerate(list(hp_va)[25:50]))

            # 6. TriviaQA (CC0) -> 40 / 20 / 20
            print("Downloading TriviaQA slice...")
            tqa_tr = load_dataset("trivia_qa", "rc.nocontext", split="train[:40]")
            tqa_va = load_dataset("trivia_qa", "rc.nocontext", split="validation[:40]")

            def _tqa_to_bq(row: dict[str, Any], prefix: str, idx: int) -> BenchmarkQuery:
                aliases = row.get("answer", {}).get("aliases", [])
                val = row.get("answer", {}).get("value", "")
                return BenchmarkQuery(
                    id=f"trivia_{prefix}_{idx}",
                    dataset="trivia_qa",
                    category="factual",
                    query=row["question"],
                    reference_answer=val,
                    metadata={"aliases": aliases},
                )

            train_all.extend(_tqa_to_bq(r, "tr", i) for i, r in enumerate(tqa_tr))
            val_all.extend(_tqa_to_bq(r, "va", i) for i, r in enumerate(list(tqa_va)[:20]))
            test_all.extend(_tqa_to_bq(r, "te", i) for i, r in enumerate(list(tqa_va)[20:40]))

        except Exception as exc:
            print(f"Warning: HuggingFace dataset download failed ({exc}). Using local splits only.")

    for split_name, items in [("train", train_all), ("val", val_all), ("test", test_all)]:
        out_path = SPLITS_DIR / f"{split_name}.jsonl"
        with open(out_path, "w", encoding="utf-8") as f:
            for item in items:
                f.write(item.model_dump_json() + "\n")
        print(f"Wrote {len(items)} queries to {out_path}")

    with open(CORPUS_PATH, "w", encoding="utf-8") as f:
        json.dump(corpus_passages, f, indent=2)
    print(f"Wrote {len(corpus_passages)} RAG corpus passages to {CORPUS_PATH}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="Skip HuggingFace downloads")
    args = parser.parse_args()
    build_datasets(offline_fallback=args.offline)
