"""Detect a file format from the signatures in its specification."""
import re
from pathlib import Path

BINARY = {".bam": "BAM", ".cram": "CRAM", ".bcf": "BCF", ".bb": "BigBed", ".bigbed": "BigBed",
          ".bw": "BigWig", ".bigwig": "BigWig"}

def _int(v):
    return v.lstrip("-").isdigit()

def detect(text, name=""):
    """Return (format, reason), or (None, "") if no rule matches."""
    ext = Path(name).suffix.lower()
    if ext in BINARY:
        return BINARY[ext], f"binary file, identified by the {ext} extension"
    t = (text or "").lstrip("\ufeff \r\n")
    lines = [l for l in t.splitlines() if l.strip()]
    if not lines:
        return None, ""
    first = lines[0]
    heads = [("##fileformat=VCF", "VCF"), ("##gff-version", "GFF"), ("##maf", "MAF"),
             ("#NEXUS", "Nexus"), ("# STOCKHOLM", "Stockholm"), ("CLUSTAL", "Clustal"),
             ("LOCUS ", "GenBank"), ("BEGIN IONS", "MGF"), ("CRAM", "CRAM"),
             ("track type=bedGraph", "BedGraph"), ("track type=wiggle", "Wig"),
             ("fixedStep", "Wig"), ("variableStep", "Wig"), ("BLASTN", "BLAST"),
             ("BLASTP", "BLAST"), ("BLASTX", "BLAST"), ("# BLAST", "BLAST"),
             ("Hugo_Symbol\t", "MAF"), ("data_", "mmCIF")]
    for prefix, fmt in heads:
        if first.startswith(prefix):
            return fmt, f"starts with '{prefix.strip()}'"
    if "multiple sequence alignment" in first.lower() or first.startswith(("PROBCONS", "MSAPROBS")):
        return "Clustal", "alignment program header"
    body = [l for l in lines if not l.startswith("#")]
    if body and (body[0].startswith("data_") or "\n_atom_site." in t):
        return "mmCIF", "mmCIF data block"
    if re.match(r"a( score=\S+)?\s*$|a score=", first) or re.search(r"(?m)^a score=.*\n^s ", t):
        return "MAF", "alignment blocks with 'a' and 's' lines"
    if re.match(r"(HEADER|TITLE |REMARK|CRYST1|COMPND)[ \d]", first):
        return "PDB", "PDB header record"
    if "<mzML" in t or "<indexedmzML" in t:
        return "mzML", "contains the <mzML> element"
    if re.match(r"@(HD|SQ|RG|PG)\t", first):
        return "SAM", "SAM header line"
    if first.startswith(">"):
        return "FASTA", "starts with a '>' header"
    if first.startswith("@") and len(lines) >= 4 and lines[2].startswith("+") and len(lines[1]) == len(lines[3]):
        return "FASTQ", "4-line read with matching quality length"
    if re.match(r"ID   \S", first):
        return "EMBL", "EMBL ID line"
    if any(re.match(r"(ATOM  |HETATM)[ \d]{5}", l) for l in lines[:200]) or re.match(r"HEADER    ", first):
        return "PDB", "PDB record layout"
    if first.startswith("(") and t.rstrip().endswith(";"):
        return "Newick", "bracketed tree ending with ';'"
    if re.fullmatch(r"\s*\d+\s+\d+\s*", first):
        return "PHYLIP", "first line gives taxa and site counts"
    data = [l for l in lines if not l.startswith(("#", "track", "browser"))]
    if not data:
        return None, ""
    c = data[0].split("\t")
    if len(c) >= 9 and _int(c[3]) and _int(c[4]):
        if re.search(r'gene_id "', c[8]):
            return "GTF", "9 columns with gene_id attribute"
        if "=" in c[8]:
            return "GFF", "9 columns with key=value attributes"
    if len(c) >= 11 and _int(c[1]) and _int(c[3]) and _int(c[4]):
        return "SAM", "11 SAM alignment columns"
    w = data[0].split()
    if len(w) == 12 and w[0].isdigit() and w[1].isdigit() and _int(w[-1]):
        return "BLAST", "12-column tabular BLAST output"
    if len(w) >= 7 and all(x in "ACGTDI0" for x in w[6:]) and w[4] in {"0", "1", "2", "-9"}:
        return "PED", "6 pedigree columns followed by alleles"
    if len(w) == 4 and _int(w[3]) and not _int(w[1]):
        try:
            float(w[2])
            return "MAP", "PLINK 4-column variant map"
        except ValueError:
            pass
    if len(w) >= 3 and _int(w[1]) and _int(w[2]):
        if len(w) == 4 and re.fullmatch(r"-?\d*\.\d+", w[3]):
            return "BedGraph", "interval with a decimal value"
        return "BED", "chrom, start, end columns"
    return None, ""
