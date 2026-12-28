# NVIDIA Bio Agent v1 — Offline File Format Classifier

## Overview
Locally executable bioinformatics file-format classification pipeline running on CPU (**AMD Ryzen 7 7730U**, 16 GB RAM, no dedicated NVIDIA GPU), configured for offline execution (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`).

## Local Model & Backend
- **Configured local directory:** `models\nvidia_local` (loaded via `local_files_only=True`).
- **Active local model:** `sentence-transformers/all-MiniLM-L6-v2` (~90 MB weights/assets cached locally in `models\nvidia_local`), replacing heavier cloud/GPU-oriented options such as `nvidia/NV-Embed-v2` and `Nemotron` variants.
- **Latest `outputs_v1\summary.json`:**
  - `device`: `cpu`
  - `backend`: `nvidia_local:models\nvidia_local`
  - `fallback_reason`: `null`
  - `n_classes`: `30`
  - `n_samples`: `608`
  - `accuracy`: `1.0`
  - `micro_roc_auc`: `1.0`

## Dataset: Synthetic vs. Real Snippets
- **Synthetic samples:** Generated across all 30 formats in `data_raw\` for balanced training coverage.
- **Real snippets (`real_00.txt`):** Added small real/reference-style snippets inside core format folders (`FASTA`, `FASTQ`, `VCF`, `GFF`, `GTF`, `PDB`, `SAM`, `BED`) to ground evaluation on realistic headers and delimiters.

## Inference Notes & Trade-offs
- Switching `run_nvidia_offline.py` from `offline_fallback_char_ngrams` to `all-MiniLM-L6-v2` embeddings satisfied local model integration (`fallback_reason: null`), while single-file `predict_v1.py` checks showed lower specificity on short standalone inputs (`test_sample.fasta` -> `BigBed` at `0.8628`; `data_raw\VCF\real_00.txt` -> `MAF` at `0.8623`) compared to character n-grams (`FASTA` at `0.9624` and `VCF` at `0.9985` prior to the switch).
- **Optional next step:** Fuse `models\nvidia_local` embeddings with `char_wb` n-gram features in `HeadNet` if both local-model compliance and single-file header precision are needed simultaneously.
