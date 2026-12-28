import re

def detect_bio_type(text: str) -> dict:
    clean = (text or "").strip()
    if not clean:
        return {"type": "Unknown", "reason": "No input"}

    upper = clean.upper()
    if "LOCUS " in upper and ("ORIGIN" in upper or "FEATURES" in upper):
        return {"type": "GenBank (annotated genome)", "reason": "Contains LOCUS/FEATURES/ORIGIN"}

    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    seq_lines = [ln for ln in lines if not ln.startswith((">", "@", "#", ";", "//", "+"))]
    seq_alpha = re.sub(r"[^A-Z*]", "", "".join(seq_lines).upper())

    if not seq_alpha:
        return {"type": "Metadata / not a sequence", "reason": "No clear sequence letters"}

    dna_ratio = sum(ch in "ACGTN" for ch in seq_alpha) / len(seq_alpha)
    rna_ratio = sum(ch in "ACGUN" for ch in seq_alpha) / len(seq_alpha)

    if "U" in seq_alpha and "T" not in seq_alpha and rna_ratio >= 0.85:
        return {"type": "RNA / Transcript", "reason": f"{rna_ratio:.0%} RNA bases"}
    if dna_ratio >= 0.90:
        return {"type": "DNA / Genomic", "reason": f"{dna_ratio:.0%} ACGTN"}
    if "*" in seq_alpha or any(ch in seq_alpha for ch in "EFILPQ"):
        return {"type": "Protein", "reason": "Contains amino acids outside ACGTN"}

    return {"type": "Mixed or uncertain", "reason": "Check the Top-3"}