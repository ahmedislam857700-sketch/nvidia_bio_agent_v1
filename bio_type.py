import re

def detect_bio_type(text: str) -> dict:
    clean = (text or "").strip()
    if not clean:
        return {"type": "غير محدد", "reason": "لا يوجد نص مدخل"}

    upper = clean.upper()
    if "LOCUS " in upper and ("ORIGIN" in upper or "FEATURES" in upper):
        return {"type": "GenBank (جينوم / تعليقات)", "reason": "وجود LOCUS/FEATURES/ORIGIN"}

    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    seq_lines = [ln for ln in lines if not ln.startswith((">", "@", "#", ";", "//", "+"))]
    seq_alpha = re.sub(r"[^A-Z*]", "", "".join(seq_lines).upper())

    if not seq_alpha:
        return {"type": "بيانات وصفية / غير تسلسلي", "reason": "لا توجد أحرف تسلسل واضحة"}

    dna_ratio = sum(ch in "ACGTN" for ch in seq_alpha) / len(seq_alpha)
    rna_ratio = sum(ch in "ACGUN" for ch in seq_alpha) / len(seq_alpha)

    if "U" in seq_alpha and "T" not in seq_alpha and rna_ratio >= 0.85:
        return {"type": "RNA / Transcript", "reason": f"تطابق {rna_ratio:.0%} مع قواعد RNA"}
    if dna_ratio >= 0.90:
        return {"type": "DNA / Genomic (جينوم)", "reason": f"تطابق {dna_ratio:.0%} مع ACGTN"}
    if "*" in seq_alpha or any(ch in seq_alpha for ch in "EFILPQ"):
        return {"type": "Protein (بروتين)", "reason": "وجود أحماض أمينية خارج ACGTN"}

    return {"type": "مختلط أو غير مؤكد", "reason": "يحتاج مراجعة مع Top-3"}