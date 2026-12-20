"""
PubMed source for Dead End Finder.

For each of the most-tested drugs in the trial data, search PubMed for cancer
papers that report a negative result, then keep only papers whose abstract has
a clear "it didn't work" or "it wasn't safe" sentence about that drug. Each
paper is stored with that one sentence and a link back to PubMed.

Uses the free NCBI E-utilities API. Without a key it is limited to 3 requests
a second; set an NCBI_API_KEY environment variable (free at ncbi.nlm.nih.gov)
to go about 3 times faster.
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
KEY = os.environ.get("NCBI_API_KEY", "")
PAUSE = 0.12 if KEY else 0.36

NEG_TERMS = [
    "futility", "did not improve", "failed to", "no significant", "lack of efficacy",
    "not effective", "ineffective", "did not meet", "no benefit", "no clinical benefit",
    "not superior", "unacceptable toxicity", "terminated early", "no objective response",
    "negative trial", "did not prolong", "was not associated with improved",
]

# A sentence counts as a negative finding when it says so clearly (STRONG), or
# when a weaker phrase (WEAK) sits next to an outcome word like survival or
# response. Methods boilerplate ("until progression or unacceptable toxicity")
# and background sections never count.
STRONG_RX = re.compile(
    r"\b((stopped|halted|terminated|closed|discontinued|analys\w+|analyz\w+|boundary|interim)[^.;]{0,30}futilit\w+|futilit\w+ (analys|analyz|boundary|stopping|criteri)|failed to (improve|prolong|meet|reach)|failed to (achieve|demonstrate) (its|the|a) primary|"
    r"did not (improve|prolong|meet|reach|extend|translate)|"
    r"lack of (efficacy|clinical activity|activity|benefit|clinical benefit)|not superior|"
    r"no (clinical |survival |meaningful |additional )?benefit|insufficient (activity|efficacy)|"
    r"(was|were) (terminated|stopped|closed) (early|prematurely)|(terminated|stopped|closed) (early|prematurely) (due to|because|for|after)|"
    r"no objective (tumou?r )?respons|did not result in (improved|longer|better))", re.I)
WEAK_RX = re.compile(
    r"\b(no (statistically )?significant (difference|improvement|increase|prolongation|effect)|"
    r"not (statistically )?significantly (different|improve|improved|better|prolong|longer)|"
    r"ineffective|not effective|(was|were) not associated with (improved|better|longer)|"
    r"no improvement in|minimal (activity|efficacy)|limited (activity|efficacy)|modest activity|"
    r"(failed to|did not) (show|demonstrate|achieve)|not show any)", re.I)
OUTCOME_RX = re.compile(
    r"surviv|\bos\b|\bpfs\b|\bdfs\b|\befs\b|\borr\b|respons|efficacy|benefit|recurrence|relapse|remission|"
    r"progression|end ?point|outcome|tumou?r (growth|control|size|burden)|disease control|"
    r"(anti-?tumou?r|clinical|antileuk\w*) activity", re.I)
TOX_RX = re.compile(
    r"(unacceptable|excessive|prohibitive|severe|fatal|dose-limiting) toxicit|treatment-related death|"
    r"(toxicit|adverse events?|deaths?)[^.]{0,60}(led to|resulted in|caused|forced)[^.]{0,40}(clos|stop|terminat|discontinu|halt)|"
    r"(clos|stop|terminat|halt)\w*[^.]{0,40}(due to|because of|for)[^.]{0,30}(toxicit|safety|adverse|deaths?)|"
    r"not (tolerable|tolerated|feasible due to toxicit)|too toxic", re.I)
# "no significant difference with respect to tumour size" compares the groups at baseline;
# "toxicity was mild" is reassurance; neither says the drug failed.
BASELINE_RX = re.compile(r"(with respect to|in terms of|regarding|for)[^.]{0,70}"
                         r"\b(age|sex|gender|race|stage|tumou?r size|grade|histolog\w*|baseline|"
                         r"demographic|characteristic|comorbidit\w*|performance status)\b", re.I)
MILD_RX = re.compile(r"\b(toxicit\w*|adverse events?|side.?effects?|safety profile)\b[^.;]{0,30}"
                     r"\b(was|were|appeared|remained)\b[^.;]{0,20}"
                     r"\b(mild|manageable|acceptable|predictable|tolerable|favou?rable|low|similar|comparable)\b", re.I)
# a post-hoc or subgroup comparison is not the trial's finding about the drug
# "Seventeen patients received radiation concurrently with X at dose levels of..." describes
# what was given, not what happened. Such a sentence counts only if it also states a clear
# failure, not merely because a toxicity word appears somewhere in it.
DESCRIPTIVE_RX = re.compile(r"\b(patients?|participants?|subjects?|children|adults)\b[^.;]{0,70}"
                            r"\b(received|underwent|were (treated|given|enrolled|randomi[sz]ed|administered)|"
                            r"was administered|were assigned)\b", re.I)
# "at low doses, that were not effective when given ALONE, manifested antitumour activity when
# combined with..." -- the failure is about monotherapy and the sentence's point is the opposite
ALONE_RX = re.compile(r"\b(alone|monotherapy|single[- ]agent|as a single|by itself)\b", re.I)
SUBGROUP_RX = re.compile(r"post.?hoc|subgroup|sub-group|exploratory analys|"
                         r"(according to|across|by) ([\w-]+ )?(age|sex|gender|race|expression|status|mutation|"
                         r"positivity|level|group)s?\b", re.I)
# normal phase 1 reporting: finding the dose and saying there were no dose-limiting toxicities
# are both ordinary results, not a drug failing
DOSE_FINDING_RX = re.compile(r"\b(no|without|were no)\b[^.;]{0,25}dose.?limiting|"
                             r"dose.?limiting toxicit\w*(?:[^.]{0,90})\b(mtd|maximum tolerated|recommended (phase|dose)|"
                             r"recommended for phase|phase (ii|2) (dose|studies))\b|"
                             r"\b(mtd|maximum tolerated dose)\b[^.;]{0,40}\b(was|were)\b[^.;]{0,30}"
                             r"\b(determined|established|defined|identified|declared)\b", re.I)
BOILER_RX = re.compile(r"\buntil\b|who (had )?failed|after failing|\bin vitro\b|cell lines?\b|\bmice\b|\brats?\b|xenograft|\bpdx\b|murine|mouse model|preclinical|\beligible\b|were randomi[sz]ed|\bwill be\b|\bwe hypothesi|\baim(ed)? (was|of|to)\b", re.I)
SKIP_LABELS = {"BACKGROUND", "INTRODUCTION", "METHODS", "PATIENTS AND METHODS", "MATERIALS AND METHODS",
               "OBJECTIVE", "OBJECTIVES", "PURPOSE", "AIM", "AIMS", "DESIGN", "CONTEXT", "RATIONALE",
               "EXPERIMENTAL DESIGN", "STUDY DESIGN", "SETTING", "PARTICIPANTS", "INTERVENTIONS", "TRIAL REGISTRATION"}
SKIP_TYPES = {"Case Reports", "Review", "Systematic Review", "Editorial", "Comment", "Letter", "News",
              "Published Erratum", "Retracted Publication", "Clinical Trial Protocol"}


# A sentence can say one thing about one arm and the opposite about another:
# "Although anti-PD-1 alone was ineffective, the X and anti-PD-1 combination induced
# significant tumour regression." The negative phrase has to be about OUR drug, so when a
# sentence sets two things against each other, split it and judge the drug's own clause.
_CONTRAST = (r"although|though|whereas|however|but|while|in contrast|by contrast|conversely|"
             r"on the other hand|unlike|despite|compared with|compared to|rather than|as opposed to")
CONTRAST_RX = re.compile(r"\b(" + _CONTRAST + r")\b", re.I)
CLAUSE_RX = re.compile(r"\s*(?:;|,?\s*(?:" + _CONTRAST + r")\b)\s*", re.I)
# "PFS with ripretinib was not superior to sunitinib": sunitinib is the comparator that did
# better, not the drug that failed. A name counts only when it isn't sitting behind one of these.
COMPARATOR_RX = re.compile(r"(?:than|versus|vs\.?|compared with|compared to|superior to|inferior to|"
                           r"relative to|over|against)\s+(?:the\s+)?[\w\s,+/-]{0,20}$", re.I)


# "no significant increase in the risk of cardiac events" is reassuring news about a drug,
# not a finding that it failed.
NULL_HARM_RX = re.compile(r"no (statistically )?significant (increase|difference|elevation)[^.]{0,40}"
                          r"(risk|incidence|rate|toxicit|adverse|safety|mortality|death|mace|\bAEs?\b)|"
                          r"\bno (new |unexpected |treatment-related |unacceptable |dose-limiting )*(adverse |unacceptable )?[\w ]{0,20}(events?|outcomes?|effects?|toxicit\w+) (was|were) (noted|observed|seen|reported)|\bno (new |unexpected |treatment-related |unacceptable )*adverse [\w ]{0,20}(events?|outcomes?|effects?)|\bwithout (any )?(unacceptable|significant|undue|added|additional|new) (toxicit\w+|adverse|side)|\b(can|could|may) be safely (administered|given|combined|used)", re.I)


def as_subject(c, lname):
    """Is one of these names the thing being judged, rather than what it was judged against?"""
    low = c.lower()
    for n in lname:
        for m in re.finditer(re.escape(n), low):
            if not COMPARATOR_RX.search(low[max(0, m.start() - 30):m.start()]):
                return True
    return False
POSITIVE_RX = re.compile(
    r"(significantly (improv|increas|prolong|reduc|better|longer)|improved (survival|os|pfs|dfs|outcomes?|respons)|"
    r"induced (a )?(significant|marked|complete|durable|substantial)?\s*(tumou?r )?(regression|response|shrink)|"
    r"(was|were) superior|(was|were) (highly |well )?(effective|efficacious)|"
    r"(demonstrated|showed|achieved) (a )?(significant|marked|durable|complete|promising|encouraging)|"
    r"prolonged (survival|os|pfs|dfs)|promising (activity|efficacy|results)|(response|remission|control|survival) rates? (were|was) (high|excellent|encouraging|favou?rable)|\b(prevented|reduced|increased|improved|preserved|maintained|restored)\b[^.;]{0,30}\b(bone loss|bone (mineral )?density|quality of life|survival|response|function|weight|count)\b|(appear\w*|seem\w*) to be (a )?(more |the )?(favou?rable|better|effective|promising|safer)|(is|are|was|were) (well tolerated and |safe and )?(effective|active|beneficial)\b|"
    r"(survival|os|pfs|dfs|respons\w*) (was|were) (significantly )?(longer|higher|better|improved)|"
    r"(increased|improved|higher|greater|enhanced)\s+(\w+\s+){0,2}(orr|response rate|respons\w*|survival|pfs|\bos\b|efficacy|activity)|"
    # the positive word can also come after: "... of X seem promising"
    r"\b(promising|encouraging)\b|"
    # the gap must not swallow a negation: "showed no benefit" is not a positive result
    r"(manifested|exhibited|displayed|demonstrated|showed|retained)\s+"
    r"(?:(?!\b(?:no|not|little|limited|insufficient|inadequate|poor|minimal|lack|few|without)\b)\w+\s+){0,2}"
    r"(anti-?tumou?r |antineoplastic )?(activity|efficacy|responses?|benefit))", re.I)


# "No significant difference between afatinib and gefitinib" says the two are alike, not that
# either failed. But "doxorubicin plus olaratumab vs doxorubicin" IS a failure of the addition,
# so a comparison is only dropped when nothing marks one side as a control or an add-on.
HEAD_TO_HEAD = re.compile(r"\b(versus|vs\.?|compared with|compared to|"
                          r"compar(ing|ison)\b[^.;]{0,40}\bwith)\b|\bbetween\b[^.;]{0,60}\band\b|\beither\b[^.;]{0,60}\bor\b|\bbetween the (two|three|2|3) (groups?|arms?|regimens?|cohorts?|schedules?)\b|\b(weekly|every \d+ weeks?|q\d+w|\d+ ?mg(/m2| daily| TIW| QW)?)\b[^.;]{0,25}\bor\b[^.;]{0,25}\b(weekly|every \d+ weeks?|q\d+w|\d+ ?mg)\b", re.I)
CONTROLLED = re.compile(r"\b(placebo|control|standard|observation|best supportive|no treatment|usual care|"
                        r"plus|added to|addition of|combin\w*|"
                        r"in combination)\b", re.I)
# "3.9 months with pembrolizumab 2 mg/kg, 4.0 months with 10 mg/kg" compares doses
DOSE_COMPARE = re.compile(r"(\d+\s*(mg|mcg|g)\s*/\s*(kg|m\(?2\)?|m2)|dose level|low-?\s*and\s*high-?\s*dose|"
                          r"\b(low|high)[- ]dose\b[^.;]{0,40}\b(low|high)[- ]dose\b|\b\d+\s*(or|vs\.?|versus)\s*\d+\s*(cycles|courses|doses|weeks|months))", re.I)
# cell-culture work
INVITRO_RX = re.compile(r"\bcell lines?\b|\bin vitro\b|\bcells\b[^.;]{0,25}(were|was) (sensitive|resistant|treated)|"
                        r"\bIC50\b|cytotoxicity assay|proliferation assay|\bU2-?OS\b|\bSAOS\b|\bHeLa\b|"
                        r"\bMCF-?7\b|\bA549\b|\bHCT-?116\b|\bPC-?3\b|\bDU145\b", re.I)


# "Expression of HER-2 did not show a correlation with response to paclitaxel" is a finding about a
# biomarker, not about the drug failing
CORRELATION_RX = re.compile(r"\b(no|not|lack of|failed to|without)\b[^.;]{0,25}?"
                            r"\b(correlat|associat|predict)\w*", re.I)
# "Six patients experienced 11 dose-limiting toxicities" and "the major DLTs were thrombocytopenia"
# describe what happened in a dose-finding study; they are not a verdict on the drug
DLT_REPORT_RX = re.compile(r"(dose-limiting toxicit\w*|\bDLTs?\b)[^.;]{0,40}\b(were|was|included|consisted|"
                           r"comprised|observed|reported)\b|\b(experienced|observed|reported|occurred)\b"
                           r"[^.;]{0,40}(dose-limiting toxicit\w*|\bDLTs?\b)", re.I)
# laboratory mechanism work
LAB_RX = re.compile(r"autophag|apoptosis|western blot|immunoblot|cell cycle|knockdown|siRNA|shRNA|transfect|"
                    r"\bvacuole|immunocompeten|tumor host|flow cytometry|\bassays?\b|lysosom|\bin vivo\b|cell death|\bexpression\b[^.;]{0,30}\b(level|profil)|cytokine|\bCD\d+\+|T-cells?\b[^.;]{0,25}(response|production|proliferat|activat|function)|lymphocyte subset", re.I)
# "the intermittent schedule is not superior to the continuous schedule" compares two ways of giving
# the same drug
SCHEDULE_RX = re.compile(r"\b(intermittent|continuous|alternative|experimental|modified|weekly|biweekly|"
                         r"every[- ]\d+[- ]week)\b[^.;]{0,30}\b(schedule|regimen|dosing)\b|"
                         r"\b(schedule|dosing)\b[^.;]{0,30}\b(not superior|no (significant )?difference)", re.I)
# Supportive care and procedures. Someone checking whether a cancer treatment has already failed
# is not helped by an antifungal prophylaxis study or a prostate-biopsy anaesthetic trial, even
# though both are indexed under cancer. These are real negative results about something else.
SUPPORTIVE_RX = re.compile(r"\bprophyla\w+|antifungal|antibacterial|antiemetic|antiemesis|"
                           r"\bbiops(y|ies)\b|analgesi|pain control|\bsedation\b|oral care|"
                           r"mouthwash|\bcatheter|venous access", re.I)
# "Although the trial failed to reach its goal, X is well tolerated and effective" concedes the
# miss and then concludes the opposite
CONCESSION_RX = re.compile(r"^\s*(although|though|while|despite|whilst|even though)\b", re.I)
# quality-of-life and patient-reported endpoints: a trial that worked can still show no QOL change
QOL_RX = re.compile(r"\bQOL\b|\bQoL\b|quality of life|\bHRQoL\b|\bEORTC\b|\bFACT-|\bSF-36\b|"
                    r"Short Form|patient-reported outcome", re.I)
# a commentary that lists its points
ENUM_RX = re.compile(r"\b1\)\s.{0,400}\b2\)\s|a few points|several points (have|need)", re.I)
# prescribing surveys and chart reviews
SURVEY_RX = re.compile(r"\bprescrib\w+|prescription|chart review|medical records? (were )?review|"
                       r"questionnaire|\bsurvey\b", re.I)


def excluded(s):
    """Reasons this whole sentence isn't a drug failing, checked before any clause splitting.

    The clause splitter exists to work out WHICH drug a negative statement is about. These
    checks have to come first: "a mouse model ... but failed to show an effect" would
    otherwise have its giveaway stripped away and the remainder read as a clinical failure.
    """
    if (BOILER_RX.search(s) or NULL_HARM_RX.search(s) or BASELINE_RX.search(s) or MILD_RX.search(s)
            or SUBGROUP_RX.search(s) or DOSE_FINDING_RX.search(s) or INVITRO_RX.search(s)
            or DOSE_COMPARE.search(s) or CORRELATION_RX.search(s) or DLT_REPORT_RX.search(s)
            or LAB_RX.search(s) or SCHEDULE_RX.search(s) or SURVEY_RX.search(s)
            or SUPPORTIVE_RX.search(s)
            or QOL_RX.search(s) or ENUM_RX.search(s)):
        return True
    if CONCESSION_RX.search(s) and POSITIVE_RX.search(s):
        return True
    if DESCRIPTIVE_RX.search(s) and not STRONG_RX.search(s):
        return True
    if ALONE_RX.search(s) and POSITIVE_RX.search(s):
        return True
    # a head-to-head comparison with nothing marking a control arm or an added drug
    if HEAD_TO_HEAD.search(s) and not CONTROLLED.search(s):
        return True
    return False


# "Pazopanib was well tolerated, but did not improve PFS": the second clause names no drug
# but carries the first one's subject, so a clause that opens with a bare verb inherits it.
CONT_RX = re.compile(r"^(and |yet |also )?(did not|does not|was not|were not|failed to|had no|"
                     r"showed no|demonstrated no|there (was|were) no|no (statistically )?significant)\b", re.I)


def negative_about(s, lname):
    """Is this sentence negative ABOUT one of these names? Returns the kind, or None."""
    # checked on the whole sentence: "the DLT was diarrhoea; the MTD was 1,650 mg" is normal
    # phase 1 reporting, and splitting it into clauses would hide that
    if excluded(s):
        return None
    if CONTRAST_RX.search(s):
        seen = False
        for c in CLAUSE_RX.split(s):
            if not c:
                continue
            here = as_subject(c, lname)
            seen = seen or here
            if not here and not (seen and CONT_RX.match(c.strip())):
                continue
            if POSITIVE_RX.search(c):
                return None  # the drug's own clause says it worked
            kind = is_negative(c)
            if kind:
                return kind
        return None
    if POSITIVE_RX.search(s) or not as_subject(s, lname):
        return None
    return is_negative(s)


def is_negative(s):
    if (BOILER_RX.search(s) or NULL_HARM_RX.search(s) or BASELINE_RX.search(s)
            or MILD_RX.search(s) or SUBGROUP_RX.search(s) or DOSE_FINDING_RX.search(s)):
        return None
    if TOX_RX.search(s):
        return "safety"
    if STRONG_RX.search(s) or (WEAK_RX.search(s) and OUTCOME_RX.search(s)):
        return "efficacy"
    return None


SAFETY_RX = re.compile(r"toxicit|adverse|safety|death|fatal|tolerab|side effect", re.I)
PHASES = {"Clinical Trial, Phase I": "Phase 1", "Clinical Trial, Phase II": "Phase 2",
          "Clinical Trial, Phase III": "Phase 3", "Clinical Trial, Phase IV": "Phase 4"}
SENT_SPLIT =re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")


def _get(endpoint, params):
    params = dict(params, tool="dead-end-finder", **({"api_key": KEY} if KEY else {}))
    url = EUTILS + endpoint + "?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                data = r.read()
            time.sleep(PAUSE)
            return data
        except Exception as e:
            wait = 2 ** attempt
            print(f"  PubMed retry in {wait}s ({e})", file=sys.stderr)
            time.sleep(wait)
    return None


def query_for(names):
    names = [n for n in names if len(n) >= 3][:4]
    drug = " OR ".join(f'"{n}"[tiab]' for n in names)
    neg = " OR ".join(f'"{t}"[tiab]' for t in NEG_TERMS)
    return f"({drug}) AND (neoplasms[mh] OR cancer[tiab] OR tumor[tiab] OR carcinoma[tiab]) AND ({neg})"


def search(names, per_drug):
    raw = _get("esearch.fcgi", {"db": "pubmed", "term": query_for(names), "retmax": per_drug,
                                "retmode": "json", "sort": "relevance"})
    if not raw:
        return []
    return json.loads(raw).get("esearchresult", {}).get("idlist", [])


def fetch(pmids):
    out = []
    for i in range(0, len(pmids), 200):
        raw = _get("efetch.fcgi", {"db": "pubmed", "id": ",".join(pmids[i:i + 200]), "retmode": "xml"})
        if raw:
            out.extend(parse(raw))
    return out


def _text(el):
    if el is None:
        return ""
    t = re.sub(r"\s+", " ", "".join(el.itertext())).strip()
    # some journals (the Lancet) write decimals with a raised dot: 9·7 means 9.7
    return re.sub(r"(?<=\d)[\u00b7\u2219\u22c5](?=\d)", ".", t)


def parse(xml_bytes):
    """Turn efetch XML into simple dicts."""
    root = ET.fromstring(xml_bytes)
    papers = []
    for art in root.iter("PubmedArticle"):
        mc = art.find("MedlineCitation")
        a = mc.find("Article") if mc is not None else None
        if a is None:
            continue
        parts = []
        for at in a.findall("Abstract/AbstractText"):
            parts.append(((at.get("Label") or at.get("NlmCategory") or "").upper(), _text(at)))
        year = (_text(a.find("Journal/JournalIssue/PubDate/Year"))
                or _text(a.find("Journal/JournalIssue/PubDate/MedlineDate"))[:4])
        types = [_text(t) for t in a.findall("PublicationTypeList/PublicationType")]
        papers.append({
            "pmid": _text(mc.find("PMID")),
            "title": _text(a.find("ArticleTitle")),
            "journal": _text(a.find("Journal/ISOAbbreviation")) or _text(a.find("Journal/Title")),
            "year": year[:4],
            "abstract": parts,
            "types": types,
            "mesh": [_text(m.find("DescriptorName")) for m in mc.findall("MeshHeadingList/MeshHeading")],
        })
    return papers


CONCLUDING = {"CONCLUSION", "CONCLUSIONS", "INTERPRETATION", "SUMMARY", "IMPLICATIONS"}


def key_sentence(paper, names):
    """The clearest negative sentence that is about one of the drug's names.

    Only the paper's own conclusion counts. Hand-checking three samples of what this used to
    keep showed the same thing each time: a results sentence that reads like a failure usually
    is not one. "Treatment-related deaths occurred in five patients" is routine reporting in a
    trial that worked; "the major dose-limiting toxicities were thrombocytopenia and HFS" is a
    dose-finding table; "patients benefited more from pemetrexed" is good news about the other
    arm. The authors' conclusion is where they say what the study showed, so that is the only
    place worth reading. It costs recall, and that is the right way round for this tool: a paper
    it misses leaves the researcher where they already were, a paper it gets wrong sends them
    away from something that might work.
    """
    lname = [n.lower() for n in names if len(n) >= 4]
    best = None
    if any(t in SKIP_TYPES for t in paper["types"]):
        return None
    parts = [(l, t) for l, t in paper["abstract"] if l not in SKIP_LABELS]
    labelled = any(l in CONCLUDING for l, _ in parts)
    for n, (label, text) in enumerate(parts):
        sents = [x for x in SENT_SPLIT.split(text) if x.strip()]
        for i, s in enumerate(sents):
            if labelled:
                if label not in CONCLUDING:
                    continue
            # an unlabelled abstract: the conclusion is the last sentence or two of the last part
            elif not (n == len(parts) - 1 and i >= len(sents) - 2):
                continue
            kind = negative_about(s, lname)
            if not kind:
                continue
            rank = (kind != "safety", len(s) > 400, i)
            if best is None or rank < best[0]:
                best = (rank, s.strip(), kind)
    return (best[1], best[2]) if best else None


CANCER_MESH = re.compile(r"neoplas|cancer|carcinom|lymphom|leukemi|melanom|sarcom|myelom|gliom|"
                         r"blastom|mesotheliom|adenom|tumor|tumour|oncolog|myelodysplastic|hodgkin", re.I)


def about_cancer(paper):
    """Keep only papers whose own indexing says they are about cancer. Without this, a
    negative sentence about antibiotics in a paper that merely mentions cancer gets in."""
    if any(CANCER_MESH.search(m) for m in paper.get("mesh", [])):
        return True
    # not every record is indexed yet; fall back to the title
    return bool(CANCER_MESH.search(paper.get("title", "")))


def collect(groups, trial_rows, top=300, per_drug=25):
    """Search PubMed for the `top` most-tested drugs. Returns page rows."""
    count = {}
    for t in trial_rows:
        for gid in t["d"]:
            count[gid] = count.get(gid, 0) + 1
    ranked = sorted(count, key=lambda g: -count[g])[:top]
    print(f"Searching PubMed for negative results on {len(ranked)} drugs ...")

    found = {}  # pmid -> row
    for n, gid in enumerate(ranked, 1):
        names = groups[gid]
        pmids = [p for p in search(names, per_drug) if p not in found]
        for paper in fetch(pmids) if pmids else []:
            if not about_cancer(paper):
                continue
            found_s = key_sentence(paper, names)
            if not found_s:
                continue
            sent, kind = found_s
            found[paper["pmid"]] = {
                "s": "p",
                "id": paper["pmid"],
                "t": paper["title"],
                "st": "Published",
                "why": sent,
                "r": kind,
                "ph": [PHASES[t] for t in paper["types"] if t in PHASES][:1],
                "yr": paper["year"],
                "sp": paper["journal"],
                "n": None,
                "c": [m for m in paper["mesh"] if re.search(r"neoplas|cancer|carcinom|lymphom|leukemi|melanom|sarcom|myelom|gliom", m, re.I)
                      and not re.match(r"antineoplastic|neoplasms$|neoplasm (staging|recurrence|metastasis|proteins|invasiveness|grading)|neoplastic cells", m, re.I)][:4],
                "k": [],
                "d": [gid],
            }
        # a paper found for one drug may be about others too: merge later
        if n % 25 == 0:
            print(f"  {n}/{len(ranked)} drugs, {len(found):,} papers kept")

    # link each paper to every drug it names
    # whole words only, so a short code can't match inside another word
    pats = {g: re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(x.lower()) for x in groups[g] if len(x) >= 4) + r")(?![a-z0-9])")
            for g in ranked if any(len(x) >= 4 for x in groups[g])}
    for row in found.values():
        hay = (row["t"] + " " + row["why"]).lower()
        row["d"] = sorted(set(row["d"]) | {g for g, rx in pats.items() if rx.search(hay)})
    print(f"  kept {len(found):,} papers with a clear negative finding")
    return list(found.values())
