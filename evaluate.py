"""Measure accuracy on files the model was not trained on.
Usage: python evaluate.py <folder>
The true format is taken from each file's extension."""
import sys
from collections import defaultdict
from pathlib import Path
from app_ui import run_predict

EXT = {".fasta": "FASTA", ".fa": "FASTA", ".fastq": "FASTQ", ".gb": "GenBank", ".gbk": "GenBank",
       ".embl": "EMBL", ".aln": "Clustal", ".sth": "Stockholm", ".sto": "Stockholm",
       ".phy": "PHYLIP", ".nex": "Nexus", ".nwk": "Newick", ".pdb": "PDB", ".cif": "mmCIF",
       ".sam": "SAM", ".vcf": "VCF", ".bed": "BED", ".gff": "GFF", ".gff3": "GFF",
       ".gtf": "GTF", ".mgf": "MGF", ".mzml": "mzML", ".wig": "Wig", ".maf": "MAF"}
LIMIT = 20  # files per format

def main():
    if len(sys.argv) < 2 or not Path(sys.argv[1]).is_dir():
        sys.exit("Usage: python evaluate.py <folder>")
    total, right, wrong = defaultdict(int), defaultdict(int), []
    for f in sorted(Path(sys.argv[1]).rglob("*")):
        fmt = EXT.get(f.suffix.lower())
        if not fmt or not f.is_file() or total[fmt] >= LIMIT or f.stat().st_size == 0:
            continue
        pred = run_predict(f.resolve())["predicted"]
        total[fmt] += 1
        if pred.lower() == fmt.lower():
            right[fmt] += 1
        else:
            wrong.append(f"{fmt} -> {pred}: {f}")
        print(".", end="", flush=True)
    n = sum(total.values())
    if not n:
        sys.exit("No test files found in that folder.")
    lines = [f"{k}: {right[k]}/{total[k]}" for k in sorted(total)]
    lines.append(f"TOTAL: {sum(right.values())}/{n} = {100 * sum(right.values()) / n:.1f}%")
    report = "\n".join(lines)
    print("\n" + report)
    Path("accuracy_report.txt").write_text(report + "\n\nWrong:\n" + "\n".join(wrong), encoding="utf-8")

if __name__ == "__main__":
    main()
