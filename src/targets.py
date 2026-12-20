"""Cancer drug targets, and how to spot them in a trial record.

Researchers think in targets ("what has failed against KRAS?"), not only in drug names, but
ClinicalTrials.gov has no target field. So each target below carries a hand-written pattern.
The risky ones are the short names that are also ordinary words -- MET, AR, ER, KIT, RET --
and those only count when the surrounding words make the gene reading the obvious one.
"""
import re

# (display name, kind, pattern). Patterns are matched case-sensitively where the case carries
# the meaning, so \bMET\b is the gene and "met the endpoint" is not.
TARGETS = [
    ("EGFR", "receptor", r"\bEGFRs?\b|epidermal growth factor receptor|\bHER1\b|\bERBB1\b"),
    ("HER2", "receptor", r"\bHER-?2\b|\bERBB2\b|human epidermal growth factor receptor 2|\bneu\b(?= onco)"),
    ("HER3", "receptor", r"\bHER-?3\b|\bERBB3\b"),
    ("KRAS", "oncogene", r"\bK-?RAS\b"),
    ("NRAS", "oncogene", r"\bN-?RAS\b"),
    ("BRAF", "kinase", r"\bBRAF\b|\bB-RAF\b"),
    ("MEK", "kinase", r"\bMEK\b|\bMAP2K1\b|\bMEK1/2\b"),
    ("ERK", "kinase", r"\bERK\b|\bERK1/2\b|\bMAPK\b"),
    ("ALK", "kinase", r"\bALK\b|anaplastic lymphoma kinase"),
    ("ROS1", "kinase", r"\bROS1\b"),
    ("RET", "kinase", r"\bRET\b(?!\w)(?=[^a-z]*(?:fusion|rearrang|mutat|inhibit|positive|altered|kinase|proto))|\bRET fusion\b|rearranged during transfection"),
    ("MET", "kinase", r"\bc-?MET\b|\bMET\b(?=[^a-z]*(?:amplif|exon|mutat|inhibit|positive|altered|kinase|fusion|overexpress))|hepatocyte growth factor receptor"),
    ("NTRK", "kinase", r"\bNTRK\d?\b|\bTRK[ABC]?\b|tropomyosin receptor kinase"),
    ("FGFR", "receptor", r"\bFGFR\d?\b|fibroblast growth factor receptor"),
    ("VEGF / VEGFR", "angiogenesis", r"\bVEGFR?-?[12]?\b|vascular endothelial growth factor|\bKDR\b|\bFLT1\b"),
    ("PDGFR", "receptor", r"\bPDGFR[AB]?\b|platelet-derived growth factor receptor"),
    ("KIT", "kinase", r"\bc-?KIT\b|\bKIT\b(?=[^a-z]*(?:mutat|inhibit|positive|exon|altered|kinase))|\bCD117\b"),
    ("FLT3", "kinase", r"\bFLT-?3\b"),
    ("JAK", "kinase", r"\bJAK[123]?\b|janus kinase"),
    ("BTK", "kinase", r"\bBTK\b|bruton"),
    ("PI3K", "kinase", r"\bPI3-?K\b|\bPIK3CA\b|phosphoinositide 3-kinase|phosphatidylinositol 3-kinase"),
    ("AKT", "kinase", r"\bAKT[123]?\b|protein kinase B"),
    ("mTOR", "kinase", r"\bmTOR(?:C[12])?\b|mammalian target of rapamycin"),
    ("CDK4/6", "cell cycle", r"\bCDK-?4/?6?\b|\bCDK6\b|cyclin-dependent kinase 4"),
    ("CDK7/9", "cell cycle", r"\bCDK-?[79]\b"),
    ("Aurora kinase", "cell cycle", r"aurora kinase|\bAURKA?B?\b"),
    ("PLK1", "cell cycle", r"\bPLK-?1\b|polo-like kinase"),
    ("WEE1", "DNA damage", r"\bWEE-?1\b"),
    ("ATR", "DNA damage", r"\bATR\b(?=[^a-z]*(?:inhibit|kinase|mutat))|ataxia telangiectasia and rad3"),
    ("CHK1", "DNA damage", r"\bCHK-?1\b|checkpoint kinase 1"),
    ("PARP", "DNA damage", r"\bPARP-?[12]?\b|poly.?ADP.?ribose"),
    ("BRCA1/2", "DNA damage", r"\bBRCA-?[12]?\b"),
    ("TP53", "tumour suppressor", r"\bTP53\b|\bp53\b"),
    ("MDM2", "tumour suppressor", r"\bMDM-?2\b"),
    ("PTEN", "tumour suppressor", r"\bPTEN\b"),
    ("RB1", "tumour suppressor", r"\bRB-?1\b|retinoblastoma protein"),
    ("MYC", "transcription", r"\b[cn]-?MYC\b|\bMYCN\b|\bMYC\b(?=[^a-z]*(?:amplif|inhibit|express|driven))"),
    ("BCL-2", "apoptosis", r"\bBCL-?2\b|\bBCL2\b"),
    ("MCL-1", "apoptosis", r"\bMCL-?1\b"),
    ("XPO1", "transport", r"\bXPO-?1\b|exportin"),
    ("BCR-ABL", "fusion", r"\bBCR-?ABL\b|\bABL1?\b(?=[^a-z]*(?:kinase|inhibit|fusion|positive))|philadelphia chromosome"),
    ("IDH1/2", "metabolism", r"\bIDH-?[12]\b|isocitrate dehydrogenase"),
    ("PD-1", "immune checkpoint", r"\bPD-?1\b|\bPDCD1\b|programmed (cell )?death.?1\b"),
    ("PD-L1", "immune checkpoint", r"\bPD-?L1\b|\bCD274\b|programmed death.?ligand"),
    ("CTLA-4", "immune checkpoint", r"\bCTLA-?4\b|\bCD152\b"),
    ("LAG-3", "immune checkpoint", r"\bLAG-?3\b"),
    ("TIGIT", "immune checkpoint", r"\bTIGIT\b"),
    ("TIM-3", "immune checkpoint", r"\bTIM-?3\b|\bHAVCR2\b"),
    ("OX40", "immune agonist", r"\bOX-?40\b|\bCD134\b|\bTNFRSF4\b"),
    ("4-1BB", "immune agonist", r"\b4-?1BB\b|\bCD137\b|\bTNFRSF9\b"),
    ("CD47 / SIRPa", "immune checkpoint", r"\bCD47\b|\bSIRP-?(?:alpha|a|\u03b1)\b"),
    ("STING", "innate immune", r"\bSTING\b"),
    ("TLR", "innate immune", r"\bTLR-?[0-9]?\b|toll-like receptor"),
    ("IDO1", "immune metabolism", r"\bIDO-?1?\b(?=[^a-z]*(?:inhibit|pathway|express))|indoleamine"),
    ("CD19", "surface antigen", r"\bCD-?19\b"),
    ("CD20", "surface antigen", r"\bCD-?20\b"),
    ("CD22", "surface antigen", r"\bCD-?22\b"),
    ("CD30", "surface antigen", r"\bCD-?30\b"),
    ("CD33", "surface antigen", r"\bCD-?33\b"),
    ("CD38", "surface antigen", r"\bCD-?38\b"),
    ("BCMA", "surface antigen", r"\bBCMA\b|\bTNFRSF17\b"),
    ("GD2", "surface antigen", r"\bGD-?2\b(?=[^a-z]*(?:antigen|positive|target|chimeric|CAR))|disialoganglioside"),
    ("Mesothelin", "surface antigen", r"mesothelin|\bMSLN\b"),
    ("TROP2", "surface antigen", r"\bTROP-?2\b|\bTACSTD2\b"),
    ("Claudin 18.2", "surface antigen", r"claudin.?18|\bCLDN18\b"),
    ("PSMA", "surface antigen", r"\bPSMA\b|prostate-specific membrane antigen"),
    ("Androgen receptor", "hormone", r"androgen receptor|\bAR\b(?=[^a-z]*(?:signal|inhibit|antagonist|positive|pathway|blockade))"),
    ("Oestrogen receptor", "hormone", r"(o?estrogen receptor)|\bER\+|\bER-positive\b|\bESR1\b"),
    ("HDAC", "epigenetic", r"\bHDAC-?[0-9]?\b|histone deacetylase"),
    ("EZH2", "epigenetic", r"\bEZH-?2\b"),
    ("DNMT", "epigenetic", r"\bDNMT-?[13]?[AB]?\b|DNA methyltransferase"),
    ("BET / BRD4", "epigenetic", r"\bBET\b(?=[^a-z]*(?:inhibit|bromodomain|protein))|\bBRD-?4\b|bromodomain"),
    ("Menin", "epigenetic", r"\bmenin\b|\bKMT2A\b|\bMLL\b(?=[^a-z]*(?:rearrang|fusion|translocat))"),
    ("PRMT5", "epigenetic", r"\bPRMT-?5\b"),
    ("LSD1", "epigenetic", r"\bLSD-?1\b|\bKDM1A\b"),
    ("SHP2", "signalling", r"\bSHP-?2\b|\bPTPN11\b"),
    ("Hedgehog / SMO", "signalling", r"hedgehog|\bSMO\b(?=[^a-z]*(?:inhibit|mutat|pathway))|smoothened"),
    ("Notch", "signalling", r"\bNOTCH-?[1-4]?\b|gamma.?secretase"),
    ("Wnt", "signalling", r"\bWNT\b|beta.?catenin|\bCTNNB1\b"),
    ("TGF-beta", "signalling", r"TGF-?(?:beta|b|\u03b2)\b|transforming growth factor"),
    ("Proteasome", "degradation", r"proteasome"),
    ("HSP90", "chaperone", r"\bHSP-?90\b|heat shock protein 90"),
    ("Topoisomerase", "DNA", r"topoisomerase|\bTOP[12]A?\b"),
    ("Microtubule", "cytoskeleton", r"microtubule|tubulin"),
    ("Angiogenesis", "angiogenesis", r"angiogenesis|anti-?angiogenic"),
]

COMPILED = [(name, kind, re.compile(pat)) for name, kind, pat in TARGETS]
# the patterns rely on capitals, so they run against the record's original text, not a
# lowercased copy; a few plain-English ones are matched case-insensitively instead
CASE_FREE = {"Angiogenesis", "Microtubule", "Topoisomerase", "Proteasome", "Mesothelin", "Menin"}
COMPILED_CI = [(n, k, re.compile(p, re.I)) for n, k, p in TARGETS if n in CASE_FREE]
COMPILED = [(n, k, p) for n, k, p in COMPILED if n not in CASE_FREE] + COMPILED_CI
NAMES = [name for name, _, _ in TARGETS]
KINDS = {name: kind for name, kind, _ in TARGETS}
INDEX = {name: i for i, name in enumerate(NAMES)}


def find(text):
    """Which targets this record mentions, as indexes into NAMES."""
    return sorted({INDEX[name] for name, _, rx in COMPILED if rx.search(text)})
