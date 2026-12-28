import random
from pathlib import Path

FORMATS_30 = [
    "FASTA", "FASTQ", "VCF", "BCF", "SAM", "BAM", "CRAM", "BED", "BedGraph", "BigBed",
    "BigWig", "GFF", "GTF", "GenBank", "EMBL", "MAF", "MAP", "PED", "PLINK", "BLAST",
    "Clustal", "Stockholm", "PHYLIP", "Newick", "Nexus", "PDB", "mmCIF", "MGF", "mzML", "Wig",
]

BASES = "ACGT"
CHROMS = ["chr1", "chr2", "chr3", "chr7", "chr12", "chrX"]
STRANDS = ["+", "-"]

def rand_dna(n: int, rng: random.Random) -> str:
    return "".join(rng.choice(BASES) for _ in range(n))

def make_sample(fmt: str, idx: int, rng: random.Random) -> str:
    chrom = rng.choice(CHROMS)
    start = rng.randint(1000, 900000)
    end = start + rng.randint(120, 5000)
    strand = rng.choice(STRANDS)
    seq = rand_dna(rng.randint(45, 90), rng)

    if fmt == "FASTA":
        return f">seq_{idx:03d} organism=Homo_sapiens length={len(seq)}\n{seq}\n"
    if fmt == "FASTQ":
        qual = "".join(rng.choice('!"#$%&()*+,-./0123456789:;<=>?@ABCDEFGHI') for _ in seq)
        return f"@READ_{idx:03d} run=R{rng.randint(10,99)}\n{seq}\n+\n{qual}\n"
    if fmt == "VCF":
        ref, alt = rng.sample(BASES, 2)
        return f"##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n{chrom}\t{start}\trs{rng.randint(1000,99999)}\t{ref}\t{alt}\t{rng.randint(20,99)}\tPASS\tDP={rng.randint(10,120)}\n"
    if fmt == "SAM":
        return f"@HD\tVN:1.6\tSO:coordinate\nREAD_{idx:03d}\t{rng.choice([0,16,99,147])}\t{chrom}\t{start}\t{rng.randint(10,60)}\t{len(seq)}M\t*\t0\t0\t{seq}\t*\n"
    if fmt == "BED":
        return f"{chrom}\t{start}\t{end}\tfeat_{idx:03d}\t{rng.randint(100,1000)}\t{strand}\n"
    if fmt == "BedGraph":
        return f"track type=bedGraph name=bg_{idx}\n{chrom}\t{start}\t{end}\t{rng.uniform(0.5, 45.0):.2f}\n"
    if fmt == "GFF":
        return f"##gff-version 3\n{chrom}\tENSEMBL\texon\t{start}\t{end}\t.\t{strand}\t0\tID=exon_{idx};Parent=gene_{rng.randint(1,50)}\n"
    if fmt == "GTF":
        return f'{chrom}\tHAVANA\tCDS\t{start}\t{end}\t.\t{strand}\t0\tgene_id "ENSG{idx:05d}"; transcript_id "ENST{idx:05d}";\n'
    if fmt == "GenBank":
        return f"LOCUS       LOC_{idx:04d}      {len(seq)} bp    DNA     linear   PRI\nDEFINITION  Synthetic GenBank record {idx}.\nORIGIN\n        1 {seq.lower()}\n//\n"
    if fmt == "EMBL":
        return f"ID   EMBL_{idx:04d}; SV 1; linear; genomic DNA; STD; HUM; {len(seq)} BP.\nDE   Synthetic EMBL entry {idx}.\nSQ   Sequence {len(seq)} BP;\n     {seq}\n//\n"
    if fmt == "MAF":
        return f"##maf version=1\na score={rng.randint(100,900)}\ns hg38.{chrom} {start} {len(seq)} {strand} 248956422 {seq}\ns panTro6.{chrom} {start+10} {len(seq)} {strand} 229974691 {seq}\n"
    if fmt == "MAP":
        return f"{rng.randint(1,22)}\tsnp_{idx:04d}\t0\t{start}\n"
    if fmt == "PED":
        a1, a2 = rng.choice(BASES), rng.choice(BASES)
        return f"FAM{idx:03d} IND{idx:03d} 0 0 {rng.choice([1,2])} {rng.choice([1,2])} {a1} {a2} {a2} {a1}\n"
    if fmt == "PLINK":
        return f"FID\tIID\tPAT\tMAT\tSEX\tPHENOTYPE\nFAM{idx:03d}\tIND{idx:03d}\t0\t0\t1\t{rng.choice([1,2])}\n"
    if fmt == "BLAST":
        return f"# BLASTN 2.15.0+\n# Query: q_{idx:03d}\n# Fields: query acc.ver, subject acc.ver, % identity, alignment length, evalue, bit score\nq_{idx:03d}\tref|{chrom}\t{rng.uniform(85,100):.2f}\t{len(seq)}\t1e-{rng.randint(5,80)}\t{rng.randint(90,500)}\n"
    if fmt == "Clustal":
        s1, s2 = rand_dna(40, rng), rand_dna(40, rng)
        return f"CLUSTAL W (1.83) multiple sequence alignment\n\nseqA_{idx:02d}    {s1}\nseqB_{idx:02d}    {s2}\n"
    if fmt == "Stockholm":
        return f"# STOCKHOLM 1.0\n#=GF ID FAM_{idx:03d}\nseq_{idx:02d}/1-40    {rand_dna(40, rng)}\n//\n"
    if fmt == "PHYLIP":
        return f" 3 40\nTaxA_{idx:02d}  {rand_dna(40, rng)}\nTaxB_{idx:02d}  {rand_dna(40, rng)}\nTaxC_{idx:02d}  {rand_dna(40, rng)}\n"
    if fmt == "Newick":
        return f"((A_{idx}:{rng.uniform(0.01,0.5):.3f},B_{idx}:{rng.uniform(0.01,0.5):.3f}):{rng.uniform(0.01,0.3):.3f},C_{idx}:{rng.uniform(0.01,0.5):.3f});\n"
    if fmt == "Nexus":
        return f"#NEXUS\nBEGIN TAXA;\n  DIMENSIONS NTAX=3;\n  TAXLABELS T1 T2 T3;\nEND;\n"
    if fmt == "PDB":
        x, y, z = rng.uniform(-30, 30), rng.uniform(-30, 30), rng.uniform(-30, 30)
        return f"HEADER    PROTEIN_{idx:04d}\nATOM  {idx+1:5d}  CA  ALA A{idx+1:4d}    {x:8.3f}{y:8.3f}{z:8.3f}  1.00 20.00           C\nEND\n"
    if fmt == "mmCIF":
        return f"data_ENTRY_{idx:04d}\n_entry.id ENTRY_{idx:04d}\nloop_\n_atom_site.group_PDB\nATOM {idx+1} C ALA A 1 {rng.uniform(1,50):.2f}\n"
    if fmt == "MGF":
        return f"BEGIN IONS\nTITLE=spectrum_{idx:04d}\nPEPMASS={rng.uniform(300,1200):.4f}\nCHARGE=2+\n{rng.uniform(120,400):.3f} {rng.randint(50,5000)}\nEND IONS\n"
    if fmt == "mzML":
        return f'<mzML xmlns="http://psi.hupo.org/ms/mzml"><run id="run_{idx:03d}"><spectrum index="{idx}" id="scan={rng.randint(1,999)}"/></run></mzML>\n'
    if fmt == "Wig":
        return f"variableStep chrom={chrom} span={rng.randint(10,50)}\n{start} {rng.uniform(0.1,99.0):.2f}\n{start+100} {rng.uniform(0.1,99.0):.2f}\n"
    return f"# BINARY_HEADER_PROXY FORMAT={fmt} SAMPLE={idx}\nregion={chrom}:{start}-{end}\nchecksum={rng.randint(100000,999999)}\n"

def build_dataset(root_dir: str = "data_raw", count_per_fmt: int = 12, seed: int = 42):
    rng = random.Random(seed)
    root = Path(root_dir)
    for fmt in FORMATS_30:
        folder = root / fmt
        folder.mkdir(parents=True, exist_ok=True)
        for i in range(count_per_fmt):
            (folder / f"sample_{i:02d}.txt").write_text(make_sample(fmt, i, rng), encoding="utf-8")
    print(f"Generated {len(FORMATS_30) * count_per_fmt} varied files across {len(FORMATS_30)} formats.")

if __name__ == "__main__":
    build_dataset()
