#!/usr/bin/env python3
"""
Dead End Finder - build script.

Pulls every stopped (terminated, withdrawn or suspended) interventional
cancer trial from the public ClinicalTrials.gov API, sorts out why each one
stopped, links drug names to their lab codes and brand names, and writes a
single search page you can open in any browser.

Also searches PubMed for papers reporting that a drug didn't work or wasn't
safe, for the 300 most-tested drugs (see pubmed.py).

Usage:
    python3 build.py              # full download (trials + papers, ~10-20 min)
    python3 build.py --no-pubmed  # trials only (a few minutes)
    python3 build.py --limit 2000 # quick test with the first 2,000 trials
    python3 build.py --fixture tests/fixture.json   # offline test data

Output:
    site/index.html   - the search page (open it by double-clicking)
    data/trials.json  - the cleaned data, for reuse

Needs only Python 3.8+. No packages to install.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date

API = "https://clinicaltrials.gov/api/v2/studies"
HERE = os.path.dirname(os.path.abspath(__file__))

# Only unambiguously oncological words. "adenoma" is usually benign and a bare "malignant"
# catches things like malignant hyperthermia, so neither is here.
CANCER_TERMS = (
    "cancer OR neoplasm OR tumor OR carcinoma OR lymphoma OR leukemia OR "
    "melanoma OR sarcoma OR myeloma OR glioma OR glioblastoma OR blastoma OR "
    "mesothelioma OR oncology OR tumour OR leukaemia OR myelodysplastic OR "
    "myeloproliferative OR Hodgkin OR astrocytoma OR carcinoid OR neuroendocrine OR "
    "plasmacytoma OR mycosis fungoides OR Ewing OR Wilms OR seminoma OR "
    "cholangiocarcinoma OR metastases"
)
STOPPED = ["TERMINATED", "WITHDRAWN", "SUSPENDED"]

# ---------------------------------------------------------------- download

def fetch_page(token=None, page_size=1000):
    params = {
        "query.cond": CANCER_TERMS,
        "filter.overallStatus": "|".join(STOPPED),
        "pageSize": str(page_size),
        "format": "json",
    }
    if token:
        params["pageToken"] = token
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "dead-end-finder/0.1 (research search prototype)",
    })
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # network hiccup: back off and retry
            wait = 2 ** attempt
            print(f"  retrying in {wait}s ({e})", file=sys.stderr)
            time.sleep(wait)
    raise SystemExit("Could not reach ClinicalTrials.gov. Check your internet connection.")


def download(limit=None):
    studies, token, page = [], None, 0
    while True:
        page += 1
        data = fetch_page(token)
        batch = data.get("studies", [])
        studies.extend(batch)
        print(f"  page {page}: {len(studies):,} trials so far")
        token = data.get("nextPageToken")
        if not token or (limit and len(studies) >= limit):
            break
        time.sleep(0.3)  # be polite to the public API
    return studies[:limit] if limit else studies

# ---------------------------------------------------------------- posted results

def _cut(s, n):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def tidy_p(s):
    """ClinicalTrials.gov writes p-values like ">0.05", which reads as "p=>0.05"."""
    return re.sub(r"p=\s*([<>])", r"p\1", str(s or ""))


def shape_results(study):
    """Primary outcomes, analyses, serious adverse events and limitations, kept short."""
    rs = study.get("resultsSection") or {}
    out = []
    for m in [m for m in (rs.get("outcomeMeasuresModule") or {}).get("outcomeMeasures", []) if m.get("type") == "PRIMARY"][:3]:
        G = {g.get("id"): g.get("title") for g in m.get("groups", [])}
        v = []
        for c in m.get("classes", []):
            for cat in c.get("categories", []):
                for x in cat.get("measurements", []):
                    if len(v) < 6:
                        txt = f"{G.get(x.get('groupId'), x.get('groupId'))}{' (' + c['title'] + ')' if c.get('title') else ''}: {x.get('value')}"
                        if x.get("spread"):
                            txt += f" ± {x['spread']}"
                        if x.get("lowerLimit"):
                            txt += f" [{x['lowerLimit']}–{x.get('upperLimit')}]"
                        v.append(_cut(txt, 160))
        p = []
        for a in m.get("analyses", [])[:3]:
            bits = [a.get("statisticalMethod") or "", "p=" + a["pValue"] if a.get("pValue") else "",
                    f"{a['paramType']} {a['paramValue']}" if a.get("paramType") and a.get("paramValue") else "",
                    f"CI {a['ciLowerLimit']}–{a.get('ciUpperLimit')}" if a.get("ciLowerLimit") else ""]
            t = _cut(", ".join(b for b in bits if b), 200)
            if t:
                p.append(t)
        out.append({"t": _cut(m.get("title"), 200), "u": _cut(m.get("unitOfMeasure"), 60), "tf": _cut(m.get("timeFrame"), 120), "v": v, "p": p})
    tot = {}
    for e in (rs.get("adverseEventsModule") or {}).get("seriousEvents", []):
        n = sum(x.get("numAffected") or 0 for x in e.get("stats", []))
        if n:
            tot[e.get("term")] = tot.get(e.get("term"), 0) + n
    ae = [f"{k} ({v})" for k, v in sorted(tot.items(), key=lambda kv: -kv[1])[:5]]
    lim = _cut(((rs.get("moreInfoModule") or {}).get("limitationsAndCaveats") or {}).get("description"), 500)
    return {"o": out, "ae": ae, "lim": lim} if (out or ae or lim) else None


def download_results():
    """Posted results for every stopped cancer trial that has them."""
    res, token, page = {}, None, 0
    while True:
        page += 1
        params = {"query.cond": CANCER_TERMS, "filter.overallStatus": "|".join(STOPPED), "aggFilters": "results:with",
                  "fields": "NCTId,OutcomeMeasuresModule,AdverseEventsModule,MoreInfoModule", "pageSize": "200", "format": "json"}
        if token:
            params["pageToken"] = token
        req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params), headers={"Accept": "application/json", "User-Agent": "dead-end-finder/0.2"})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.load(r)
                break
            except Exception as e:
                time.sleep(2 ** attempt)
        else:
            raise SystemExit("Could not reach ClinicalTrials.gov for results.")
        for st in data.get("studies", []):
            x = shape_results(st)
            if x:
                res[st["protocolSection"]["identificationModule"]["nctId"]] = x
        print(f"  results page {page}: {len(res):,} trials with results")
        token = data.get("nextPageToken")
        if not token:
            return res
        time.sleep(0.3)

# ---------------------------------------------------------------- why it stopped

# Order matters: the first matching category wins. Science failures first,
# because those are the true dead ends researchers want to know about.
REASONS = [
    ("safety", r"toxicit|adverse|side.?effect|\bdeath|\bdied|\bfatal|\bsae\b|\bdlt\b|unsafe|"
               r"not (well )?tolerated|tolerab|(poorly|badly) tolerated|"
               r"safety (concern|issue|event|signal|risk|reason|problem|finding|measure|hold|profile|"               r"implication|review board|stopping|data on|"
               r"of (the )?(patient|participant|subject))|"
               r"(concern|issue|event|signal|risk|problem)s?[^.;]{0,15}(about|with|of|regarding|over) safety|"
               r"\bsafety\b(?=[^.;]{0,25}\b(stop|halt|terminat|discontinu|withdraw|hold)\w*)|"               r"(stop|halt|terminat|discontinu|withdraw|clos|suspend|hold)\w*[^.;]{0,30}\b(for|on|due to) safety\b|"               r"\bsafety (results?|findings?|data|signals?) (from|in|of)\b|"               r"\bfor safety reasons\b|"
               r"(?:^|[.;]\s*)\s*safety\s*(?:$|[.;])|"  # a note that says only "Safety"
               r"risk[ -]?benefit[^.;]{0,30}(does not favor|did not favor|unfavou?rable|negative)|"               r"(worsen\w*|deteriorat\w*|adverse|negative|unfavou?rable) [^.;]{0,15}risk\s*[:/-]?\s*benefit|"               r"risk\s*[:/-]\s*benefit[^.;]{0,25}(worsen|deteriorat|concern)|"
               r"(unfavou?rable|negative|poor)[^.;]{0,15}risk[ -]?benefit"),
    ("efficacy", r"futil|efficac|ineffective|not effective|no (clinical )?benefit|lack of (response|activity|benefit|effect)|not as good as (pre-?)?expected|worse than (pre-?)?expected|below expectations|"
                 r"interim analysis|primary (end ?point|outcome)|insufficient (activity|response|clinical benefit|data to support)|"
                 r"no (objective )?responses?|did not (show|demonstrate)|did not (meet|achieve)\s+(its |the |pre-?specified |primary |protocol )*(end ?point|outcome|objective|goal|target|criteria for|statistical (success|significance))|unlikely to (meet|achieve|demonstrate|show)|"
                 r"negative results?|clinical benefit|stopping rule|(first|1st) stage|stage (1|one|i) (complete|results)|"
                 r"poor (response|activity|outcome)|low (response|activity)|inferior|not support|disease progression|discouraging results?|disappointing results?|no (clear |significant |added |additional )?advantage|did not (confer|provide|offer|yield)[^.;]{0,25}(advantage|benefit|improvement)|(primary )?(goal|objective|end ?point)s?[^.;]{0,20}not (achievable|attainable|reachable)|low probability of (successful|success)|(objective|goal|end ?point|aim)s?\b[^.;]{0,15}\b(were|was|are|is)? ?not (met|reached|achieved)|"
                 r"no improvement|minimal (activity|response)|inadequate (response|activity|early activity)|"r"lack of (substantial )?evidence|no (immune|objective|measurable) respons|"
                 r"(marginal|insufficient|inadequate|limited) (anti-?tumou?r |clinical )?activity"),
    ("enrollment", r"accru|accural|acrual|acrrual|accrrual|recrual|recural|enrol|recruit|slow|not enough (patients|participants|subjects)|insufficient (number of )?(patients|participants|subjects)|"
                   r"lack of (eligible )?(patients|participants|subjects)|no (patients|participants|subjects)|"
                   r"lack of (subject|patient|participant) interest|did not meet [^.]{0,20}(eligibility|inclusion|entry) criteria|did not meet criteria to|<\s*\d+\s*%\s*participation|participation rate|lack of inclusions?\b|lack of (a |an |the )?(eligible |suitable |target )?patient population|\b0 participants\b|no participants (were )?(enrolled|randomi)|no proper participant|(low|lower|poor|slow)[- ]?(than[- ]expected )?patient flow|patient flow|patient population[^.;]{0,25}(smaller|lower|less) than|(smaller|fewer)[^.;]{0,25}than (anticipated|expected|projected|planned)|(not enough|insufficient|low|few|poor|lack of|no) inclusions?\b|inclusion rate|\d+ inclusions?\b|problems? with includ|difficult\w*[^.]{0,20}includ"),
    ("business", r"fund|grant|sponsor|business|strateg|commercial|financ|company|portfolio|budget|priorit|"
                 r"acquisition|license|pipeline|standard of care|competitive|contract negotiat|corporate|development program[^.]{0,30}(terminat|discontinu|clos|chang|halt|stopp)|(change|revision)[^.]{0,20}development program|contract issue|(insufficient|lack of) resources|project (was )?(terminated|cancelled|canceled|stopped|discontinued)|research (was )?cancell?ed|bankrupt|chapter 11|loss of support|scope of the program|liquidation|termination of (the )?collaboration|collaboration (was )?(terminated|ended)|acquired asset|asset (was )?acquired|reduction in [^.]{0,25}resources|(adjustment|change|revision|modification) (of|to|in) [^.]{0,25}(development|clinical) plan|approved for marketing|discontinuation of [^.]{0,40}(program|clinical investigation|development)|development of [^.]{0,45}(discontinued|terminated|stopped|halted)|sponser"),
    ("supply", r"drug supply|supply of (the )?(drug|study|product|agent|material)|\bsupplies\b|"
               r"(drug|product|agent|device|vaccine|ind|material|compound)[^.]{0,30}(not|no longer|un|never)\s*(\w+\s+){0,2}availab|"
               r"(not|no longer|un|never)\s*(\w+\s+){0,2}availab\w*[^.]{0,30}(drug|product|agent|device|vaccine|material)|"
               r"no longer (being )?(developed|manufactured|produced|supplied)|"
               r"lack of [^.]{0,20}(drug|product|agent|supply|availab)|"
               r"manufactur\w*[^.]{0,25}(issue|problem|delay|fail|discontinu|capacit|halt|stopp|cease|shortage)|"               r"shortage of [^.]{0,40}(drug|product|agent|compound|supply|and)|"               r"(no|not|lack of|unavailab\w*|disrupt\w*)[^.;]{0,25}(investigational product|\bIP\b)|"               r"(investigational product|\bIP\b)[^.;]{0,25}(unavailab|not available|no longer available|disrupt|shortage)|"               r"supply of [^.;]{0,20}(is|was|were)? ?(disrupt|interrupt|halt|stopp)|"               r"\bproduc(tion|ing|ed|e)\b[^.]{0,25}(delay|issue|problem|fail|stopp|halt|discontinu|cease)|"               r"(no longer|not) (in |being )?\bproduc\w*|cannot be produc|inability to produce|"               r"(removed|withdrawn|suspended|taken off)[^.]{0,25}(the )?(us |u\.s\. |worldwide )?market|"               r"off (the )?market|"
               r"(product|drug|device|cell|batch|lot|reagent)[^.]{0,25}manufactur|"
               r"drug shortage|product shortage|"
               r"(not able|unable|could not|failed) to (obtain|source|procure|get|secure)[^.;]{0,25}(drug|product|agent|material)"),
    ("logistics", r"\bpi\b|investigator|staff|manpower|personnel|left the|relocat|irb|regulator|fda|covid|"
                  r"site closed|institution|logistic|administrative|technical (issue|problem|difficult|fail)|closure of [^.]{0,25}(laborator|facilit|unit|department|centre|center)|laborator\w* clos|^\s*feasibility\s*\.?\s*$|(low|lack of|poor|insufficient) feasibility|feasibility (issue|problem|concern)|not feasible|organi[sz]ational reasons?|reproducibility (issue|problem)|site did not permit|\bp\.?\s?i\.?\s+(left|departed|no longer)"),
]

# A sponsor often says what the reason was NOT: "terminated for strategic reasons, with no
# safety concerns". Reading "safety" out of that turns a business decision into a safety
# failure, which is the worst mistake this file can make. Two kinds of span are masked out
# before the categories are tested: denials, and endpoints the trial actually MET.
# Two different shapes, and only one of them is a denial of the reason:
#   "terminated for strategic reasons, NOT due to safety"  -> safety is denied
#   "the cohort was considered to have NO clinical benefit" -> that IS the finding
# So an explicit "not because of X" masks anything, while a bare "no X" only masks words
# that name a *concern* (safety, toxicity). "No benefit" stays a failure.
EXPLICIT_DENIAL = re.compile(
    r"(?:"
    # "terminated not due to safety", "for reasons other than efficacy", "neither safety nor efficacy"
    r"\b(?:no(?:t)?\s+(?:(?!enough|sufficient|able|possible|feasible|recruited|accrued|enrolled|pursued|continued|initiated|started|opened|activated|completed|conducted|performed|done|undertaken|carried|proceed\w*)\w+\s+){0,3}"
    r"(?:due to|based on|related to|because of|the result of|a consequence of|attributable to|caused by|driven by|linked to)|"
    r"unrelated to|independent of|other than|rather than|non-?safety|non-?efficacy|non-?toxicity|"
    r"not safety|not efficacy|not for safety|not for efficacy|neither(?=[^.;]{0,60}\bnor\b))\b"
    # "safety concerns were not a factor"
    r"|\b(?:safety|efficacy|toxicity|tolerability)\b[^.;]{0,30}\b(?:were|was|is|are)?\s*not\s+"
    r"(?:a factor|a reason|involved|the reason|the cause)"
    r")"
    # read on until the clause ends or turns ("...but on strategic reasons")
    r"(?:(?!\b(?:but|rather|however|instead|although|though)\b)[^.;,]){0,70}", re.I)
NO_CONCERN = re.compile(
    r"(?:\b(?:with|has|have|had|there (?:were|was|is|are))\s+no\b|\bno\b|\bwithout(?:\s+any)?\b|\bfree of\b|\babsent\b)"
    r"(?:(?!\b(?:lack|fail\w*|absence|insufficient|inadequate|poor)\b|/)[^.;]){0,25}?(?:\b(?:safety|toxicit\w*|adverse|side.?effects?|tolerab\w*|sae|dlt|efficacy|futility|concerns?|signals?|issues?|events?)\b[\s,]*(?:and/or|and|or|,)?[\s,]*){1,5}", re.I)
MET = re.compile(r"\b(were|was)? ?not (be )?enroll\w*\b[^.;]{0,30}\b(expansion )?(cohorts?|arms?|stages?)\b|\bsuccessfully (achiev|met|reach|complet|demonstrat)\w*\b[^.;]{0,40}|\b(end ?point|outcome|objective|goal|target)s?\b[^.;]{0,30}\bsuccessfully\b|\b(clinical )?(benefit|efficacy|activity|respons\w*)\b[^.;]{0,20}\b(was|were)\b[^.;]{0,15}\b(noted|observed|seen|demonstrated|shown)\b[^.;]{0,30}|\b(met|achieved|reached)\b[^.;]{0,40}?\b(end ?point|outcome|objective|goal|target)s?\b"r"|\b(\w+\s+)?(end ?point|outcome|objective|goal|target)s?\b(?:(?!\bnot\b|n't|\bfail|\bunable)[^.;]){0,20}?\b(met|achieved|reached)\b"r"|\bto (determine|assess|evaluate|measure)\b[^.;]{0,40}"
                 r"|\bno (further |additional )?need (for|to)\b(?:(?!\b(?:but|rather|however|instead)\b)[^.;])*", re.I)


# "based on promising preliminary safety and efficacy data" is a trial stopped for other
# reasons while the drug looked fine. But "preliminary efficacy data was not encouraging" and
# "a lack of robust efficacy" use the same words negated, so the negator has to be checked.
POSITIVE = re.compile(r"\b(promising|encouraging|favou?rable|positive|robust|strong)\b[^.;]{0,30}?"
                      # consume the whole list: "promising safety and efficacy data"
                      r"(?:\b(?:safety|efficacy|activity|respons\w*|benefit|results?|data)\b"
                      r"(?:[\s,]+(?:and|or)?[\s,]*)?){1,4}", re.I)
NEGATOR = re.compile(r"\b(no|not|lack|without|absence|insufficient|inadequate|poor|low|limited|fail\w*|n't)\b", re.I)


def _drop_positive(why):
    out, last = [], 0
    for m in POSITIVE.finditer(why):
        before = why[max(0, m.start() - 22):m.start()]
        if NEGATOR.search(before):      # "not encouraging", "lack of robust efficacy"
            continue
        out.append(why[last:m.start()])
        last = m.end()
    out.append(why[last:])
    return " ".join(out)


def _stated(why):
    """The note with the parts that deny a reason, or report one being met, taken out."""
    # MET first: a bare "no X" denial would otherwise eat half of "no need for further X data"
    return EXPLICIT_DENIAL.sub(" ", NO_CONCERN.sub(" ", _drop_positive(MET.sub(" ", why))))


REASON_RES = [(k, re.compile(p, re.I)) for k, p in REASONS]


def classify(why):
    """Pick the reason a trial stopped from the sponsor's own note.

    Order matters: the science reasons are tested first, because those are the ones a
    researcher most needs to see. A category only counts if its words survive outside the
    parts of the sentence that deny them.
    """
    if not why:
        return "unknown"
    stripped = _stated(why)
    for key, rx in REASON_RES:
        if rx.search(why) and rx.search(stripped):
            return key
    # everything that matched was inside a denial: fall back to whatever else is stated
    for key, rx in REASON_RES:
        if rx.search(stripped):
            return key
    return "other"

# ---------------------------------------------------------------- name matcher

COMBO_RX = re.compile(r"\s(and|plus|with|or|vs\.?|versus|followed by|then|in combination)\s|[+/;&,]", re.I)
DESCR_RX = re.compile(r"\b(dose|doses|regimen|arm|cycles?|mg|schedule|infusion|treatment|therapy|combination|based|"
                      r"standard|control|group|cohort|maintenance|induction|consolidation|vaccine|antibody|antibodies|"
                      r"inhibitor|agent|drug|containing|monoclonal|placebo|investigational|study|product|biosimilar|"
                      r"generic|chemo|chemotherapy|radiation|cells?|weekly|daily)\b", re.I)
GENERIC = {
    "placebo", "chemotherapy", "standard of care", "best supportive care", "radiation",
    "radiotherapy", "surgery", "observation", "laboratory biomarker analysis",
    "pharmacological study", "questionnaire administration", "quality-of-life assessment",
    "quality of life assessment", "saline", "normal saline", "vehicle", "control",
    "standard chemotherapy", "investigator's choice", "physician's choice", "biopsy",
    "drug", "study drug", "investigational drug", "combination chemotherapy",
    "standard treatment", "standard therapy", "immunotherapy", "targeted therapy", "hormone therapy",
    # companies, salts and other words that are not a drug's name
    "roche", "celgene", "pfizer", "novartis", "merck", "msd", "genentech", "amgen", "astrazeneca", "bms",
    "bristol-myers squibb", "lilly", "eli lilly", "sanofi", "bayer", "abbvie", "gsk", "glaxosmithkline",
    "janssen", "takeda", "teva", "sandoz", "hospira", "mylan", "fresenius kabi", "accord", "hikma",
    "hydrochloride", "sodium", "phosphate", "acetate", "mesylate", "tosylate", "sulfate", "citrate",
    "injection", "tablet", "tablets", "capsule", "capsules", "oral", "iv", "intravenous", "solution",
    "immunoglobulin g4", "igg4", "igg1", "anti-pd-1", "anti-pd1", "anti-pd-l1", "pd-1 antibody", "anti-vegf",
    "placebo oral tablet", "placebo administration", "day", "prüfsubstanz", "windows of opportunity", "woo (windows of opportunity)", "trade name",
}


def tidy(s):
    s = re.sub(r"[®™©]|\((tm|r)\)", "", s or "", flags=re.I)
    return re.sub(r"\s+", " ", s).strip(" .;:-")


def norm(s):
    return re.sub(r"\s+", " ", s.strip().lower())


# Words that describe a form or a salt, not a different drug: "imatinib mesylate
# tablets" and "Imatinib" are one drug.
FORMS = (r"injection|injectable|tablets?|capsules?|infusion|oral solution|oral|iv|i\.v\.|intravenous|"
         r"subcutaneous|solution|powder|concentrate|film-coated|extended-release|for")
SALTS = (r"hydrochloride|hcl|dihydrochloride|mesylate|mesilate|dimesylate|acetate|sodium|disodium|sulfate|sulphate|"
         r"citrate|maleate|tosylate|besylate|tartrate|bitartrate|fumarate|malate|succinate|bromide|phosphate|"
         r"monohydrate|hydrate|calcium|potassium|free base")
TAIL_RX = re.compile(rf"\s+({FORMS}|{SALTS})$")


def canon(s):
    """The key a drug name is matched on."""
    s = norm(tidy(s))
    s = re.sub(r"^[^:]{0,30}:\s*", "", s)           # "Experimental Arm A: pemetrexed"
    s = re.sub(r"^((with|plus|and|the|or|maintenance|day of|low-dose|high-dose|standard)\s+)+", "", s)
    s = re.sub(r"\s*[\[(][^\])]*[\])]\s*", " ", s)  # brand or code in brackets is handled as an alias
    s = re.sub(r"\s+\d[\d.,]*\s*(mg|mcg|µg|g|ml|iu|units?|%)(/\S+)?\b.*$", "", s)  # "600 mg oral tablet"
    s = re.sub(r"^\d[\d.,]*\s*(mg|mcg|µg|g|ml|iu|units?)(/\S+)?\s+", "", s)           # "400mg ABT-199"
    s = re.sub(r"[()\[\]]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .,;:-")
    prev = None
    while prev != s:
        prev, s = s, TAIL_RX.sub("", s).strip(" .,;:-")
    return s


# things trials put in "other names" that are not names: phases, doses, arms, plain numbers
NOT_A_NAME = re.compile(r"^(phase|stage|part|step|period|cohort|group|level|dose|day|week|cycle|course|visit|"
                        r"arm|treatment|regimen|schedule|n/?a|none|other|woo|tbd|test|study)\b|"
                        r"^[\d.,\s/%-]*(mg|mcg|µg|g|ml|iu|units?|mg/m2|mg/kg|%)?\s*$|^[a-z]$|^[ivx]+$", re.I)


def bracketed(s):
    """Names written in brackets after a drug, as in 'Pembrolizumab (KEYTRUDA)'."""
    out = []
    for m in re.findall(r"[\[(]([^()\[\]]{3,40})[\])]", s or ""):
        for part in re.split(r"[,;/]", m):
            part = part.strip()
            if len(part) >= 3 and not re.fullmatch(r"[\d\s.,%-]+", part) and not DESCR_RX.search(part):
                out.append(part)
    return out


class Aliases:
    """Union-find over drug names: a trial that says 'Pembrolizumab (MK-3475,
    Keytruda)' tells us those three names are the same drug."""

    def __init__(self):
        self.parent = {}
        self.variants = {}     # key -> {written form: times seen}
        self.pairs = {}        # (main, alias) -> times seen
        self.as_main = {}      # key -> times used as an intervention's main name

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra

    def _key(self, name):
        name = tidy(name)
        n = canon(name)
        if len(n) < 3 or n in GENERIC or len(n) > 60 or DESCR_RX.fullmatch(n) or NOT_A_NAME.search(n):
            return None
        written = re.sub(r"\s*[\[(][^\])]*[\])]\s*$", "", name).strip() or name
        written = re.sub(r"^((with|plus|and|or)\s+)+", "", written, flags=re.I).strip() or written
        v = self.variants.setdefault(n, {})
        v[written] = v.get(written, 0) + 1
        self.find(n)
        return n

    def add(self, name, others):
        """Returns the drug keys this intervention names. A combo name
        ('A + B') becomes separate drugs, and its other names are ignored,
        since they can't be told apart."""
        name = tidy(name)
        if COMBO_RX.search(re.sub(r"\([^)]*\)", "", name)):
            parts = COMBO_RX.split(re.sub(r"\([^)]*\)", "", name))
            keys = [self._key(part) for part in parts
                    if part and not COMBO_RX.fullmatch(" " + part + " ") and not DESCR_RX.search(part)]
            return [k for k in keys if k]
        n = self._key(name)
        if not n:
            return []
        self.as_main[n] = self.as_main.get(n, 0) + 1
        for o in list(others or []) + bracketed(name):
            o = tidy(o)
            if COMBO_RX.search(o) or DESCR_RX.search(o):
                continue
            on = self._key(o)
            if on and on != n:
                self.pairs[(n, on)] = self.pairs.get((n, on), 0) + 1
        return [n]

    def settle(self):
        """Join an alias to a drug only when the records agree: the alias is
        mostly listed under that one drug, and if the alias is itself used as a
        drug name elsewhere, the pairing has to show up repeatedly."""
        by_alias = {}
        for (n, on), k in self.pairs.items():
            by_alias.setdefault(on, {})[n] = k
        for on, mains in by_alias.items():
            top, k = max(mains.items(), key=lambda kv: kv[1])
            total = sum(mains.values())
            if k / total < 0.8:
                continue
            if self.as_main.get(on, 0) >= 2 and k < 3:
                continue
            self.union(top, on)


AKA = []


# Brand and generic names that no trial in the archive happens to write together, so nothing
# links them. Testing 88 well-known oncology brand/generic pairs found 79 already merged by the
# registry's own "Generic (Brand)" phrasings; these are the ones that stayed apart. A list like
# this is hand-kept on purpose: it is short because the problem is small, and a synonym API
# would be a lot of machinery for a handful of merges.
SYNONYMS = [
    ("fluorouracil", "5-fu"), ("fluorouracil", "5 fu"), ("fluorouracil", "5-fluorouracil"),
    ("gefitinib", "iressa"), ("mitomycin", "mutamycin"), ("mitomycin", "mitomycin c"),
    ("leuprolide", "lupron"), ("leuprolide", "leuprorelin"),
    ("trastuzumab emtansine", "kadcyla"), ("trastuzumab emtansine", "t-dm1"),
    ("everolimus", "afinitor"), ("cabozantinib", "cabometyx"), ("bleomycin", "blenoxane"),
    ("tretinoin", "atra"), ("tretinoin", "all-trans retinoic acid"),
    ("cytarabine", "ara-c"), ("mercaptopurine", "6-mp"), ("methotrexate", "mtx"),
    ("dactinomycin", "actinomycin d"), ("mechlorethamine", "mustine"),
]


def build_groups(al, max_size=150):
    al.settle()
    # "Ara-C", "Ara C" and "AraC" are one drug written three ways, and so are "LBH 589" and
    # "LBH589". canon() keeps spaces and hyphens, so each spelling becomes a key of its own and
    # the drug ends up split across several groups: searching ZD1839 found 5 records while
    # Gefitinib had 33. Join any keys that are identical once punctuation and spacing are gone.
    tight = {}
    for n in list(al.parent):
        t = re.sub(r"[^a-z0-9]", "", n)
        if len(t) >= 4:          # too short and unrelated codes start colliding
            if t in tight:
                al.union(tight[t], n)
            else:
                tight[t] = n
    # the hand-kept pairs above, applied only where both names are actually in the data
    for x, y in SYNONYMS:
        if x in al.parent and y in al.parent:
            al.union(x, y)
    al.settle()
    AKA.clear()
    groups = {}
    for n in list(al.parent):
        groups.setdefault(al.find(n), []).append(n)
    out, member = [], {}

    def names_of(keys):
        # one written form per spelling (the most common casing), the drug's
        # most-used name first, then readable names before codes
        best = {}
        for k in keys:
            for w, c in al.variants.get(k, {}).items():
                lw = w.lower()
                score = (al.as_main.get(k, 0), c)
                if lw not in best or score > best[lw][1]:
                    best[lw] = (w, score, k)
        rows = sorted(best.values(), key=lambda r: (-r[1][0], -r[1][1], bool(re.search(r"\d", r[0])), r[0].isupper(), len(r[0])))
        names = [r[0] for r in rows]
        if names and names[0].islower():
            names[0] = names[0][0].upper() + names[0][1:]
        # the genuinely different names (one per key), for display
        seen, aka = {rows[0][2]} if rows else set(), []
        main = rows[0][2] if rows else ""
        for w, _, k in rows[1:]:
            # skip spellings that only add a word to the main name ("weekly paclitaxel")
            if k in seen or w.endswith("-") or (main and (main in k or k in main)):
                continue
            seen.add(k); aka.append(w)
        AKA.append(aka)
        return names

    for root, keys in groups.items():
        if len(keys) > max_size:  # a bad merge; keep names apart
            print(f"  note: split an oversized name group ({len(keys)} names)", file=sys.stderr)
            for k in keys:
                member[k] = len(out)
                out.append(names_of([k]))
            continue
        member.update({k: len(out) for k in keys})
        out.append(names_of(keys))
    return out, member

# ---------------------------------------------------------------- clean up

def g(d, *path, default=None):
    for p in path:
        if not isinstance(d, dict):
            return default
        d = d.get(p)
    return d if d is not None else default


PHASE = lambda xs: [x.replace("PHASE", "Phase ").replace("EARLY_Phase 1", "Early phase 1")
                    for x in (xs or []) if x and x != "NA"]


def completed_rows(items, al):
    """Trials that finished, posted their statistics, and missed their primary endpoint.

    ClinicalTrials.gov has no "met / not met" field, so this is worked out from the posted
    analyses: every superiority test on a primary outcome came back above p=0.05. Trials that
    posted no statistics (four in five of them) or only non-inferiority tests can't be judged
    and are not here. The page says the verdict was computed, never that a sponsor said it.
    """
    rows = []
    for it in items:
        drugs = []
        for iv in it.get("iv", []) or []:
            drugs.extend(al.add(iv.get("n", ""), iv.get("o")))
        p = it.get("pmin")
        lines = [x for o in it.get("res", {}).get("o", []) for x in o.get("p", [])]
        # quote the analysis that produced the best p-value, not just the first one listed
        def same_p(x):
            m = re.search(r"p=\s*([<>=~]*)\s*([\d.eE-]+)", x)
            try:
                return m and abs(float(m.group(2)) - float(p)) < 1e-12
            except (TypeError, ValueError):
                return False
        line = next((x for x in lines if same_p(x)), "") or next((x for x in lines if "p=" in x), "")
        why = tidy_p(f"Primary outcome analysis reported {line}" if line else f"Primary outcome analysis reported p={p}")
        for o in it.get("res", {}).get("o", []):
            o["p"] = [tidy_p(x) for x in o.get("p", [])]
        # A trial can post several primary outcomes, and the verdict comes from the one measuring
        # whether the treatment worked. Show that one first: a record whose first outcome is an
        # adverse-event count reads as though the p-value was about toxicity, which it was not.
        outs = it.get("res", {}).get("o", [])
        if outs and line:
            outs.sort(key=lambda o: line not in (o.get("p") or []))
        rows.append({
            "s": "c", "id": it["id"], "t": it.get("t", ""), "st": "COMPLETED",
            "why": why.rstrip(". ") + ".", "calc": 1, "pmin": p, "ntest": it.get("nTests", 0),
            "r": "efficacy", "ph": PHASE(it.get("ph")), "yr": (it.get("yr") or "")[:4],
            "sp": it.get("sp", ""), "n": it.get("n"), "c": it.get("c", []) or [],
            "k": it.get("k", []) or [], "res": it.get("res"), "_d": drugs,
        })
    return rows


def clean(studies, completed=()):
    al = Aliases()
    rows = []
    for s in studies:
        p = s.get("protocolSection", {})
        if g(p, "designModule", "studyType") not in (None, "INTERVENTIONAL"):
            continue
        drugs = []
        for iv in g(p, "armsInterventionsModule", "interventions", default=[]) or []:
            if iv.get("type") not in ("DRUG", "BIOLOGICAL", "COMBINATION_PRODUCT"):
                continue
            drugs.extend(al.add(iv.get("name", ""), iv.get("otherNames")))
        why = g(p, "statusModule", "whyStopped", default="")
        rows.append({
            "s": "t",
            "id": g(p, "identificationModule", "nctId"),
            "t": g(p, "identificationModule", "briefTitle", default=""),
            "st": g(p, "statusModule", "overallStatus", default=""),
            "why": why,
            "r": classify(why),
            "ph": [x.replace("PHASE", "Phase ").replace("EARLY_Phase 1", "Early phase 1")
                   for x in g(p, "designModule", "phases", default=[]) or [] if x != "NA"],
            "yr": (g(p, "statusModule", "startDateStruct", "date", default="") or "")[:4],
            "sp": g(p, "sponsorCollaboratorsModule", "leadSponsor", "name", default=""),
            "n": g(p, "designModule", "enrollmentInfo", "count"),
            "c": g(p, "conditionsModule", "conditions", default=[]) or [],
            "k": g(p, "conditionsModule", "keywords", default=[]) or [],
            "_d": drugs,
        })
    rows += completed_rows(completed, al)
    groups, member = build_groups(al)
    for r in rows:
        r["d"] = sorted({member[k] for k in r.pop("_d") if k in member})
    return rows, groups

# ---------------------------------------------------------------- page

PM_N = [0]  # how many drugs PubMed was searched for


def tag_targets(records, groups):
    sys.path.insert(0, HERE)  # python -I drops the script's own directory
    """Label every record with the drug targets it mentions, so a researcher can search the
    way they think: by target, not only by drug name."""
    import targets as TG
    n = 0
    for r in records:
        text = " ".join([r.get("t", ""), " ".join(r.get("k", [])), " ".join(r.get("c", [])),
                         " ".join(" ".join(groups[g]) for g in r.get("d", []))])
        hits = TG.find(text)
        if hits:
            r["tg"] = hits
            n += 1
    print(f"Tagged {n:,} records with at least one target")
    return [[name, TG.KINDS[name]] for name in TG.NAMES]


# Chemotherapy backbones are in a very large share of cancer trials, so they are in a very large
# share of the stopped ones too. "Cisplatin failed nine times in lung cancer" is true and tells you
# nothing: cisplatin is standard of care, and this archive cannot see the trials where it worked.
# Record count catches the single agents; the combination regimens are listed by name because each
# is recorded as one drug and so never reaches the count.
WIDELY_USED_RECORDS = 100
# FOLFIRI-3, FOLFOX-6, R-CHOP-21 and friends: same backbone, a variant name
BACKBONE_PREFIX = re.compile(r"^(folf|r?-?chop|xelox|capox|beacopp|hyper-?cvad|dd-?mvac)", re.I)
BACKBONE_REGIMENS = {
    "folfiri", "folfox", "folfirinox", "folfoxiri", "xelox", "capox", "flot", "ecf", "ecx",
    "chop", "r-chop", "r-chop21", "rchop", "abvd", "beacopp", "cvp", "r-cvp", "ice", "dhap",
    "hyper-cvad", "fec", "tac", "ac-t", "ddac", "tcarbo", "carboplatin-paclitaxel",
    "cisplatin-etoposide", "bep", "mvac", "dd-mvac", "gemcitabine-cisplatin", "pcv", "cmf",
    # long-established single agents that sit under the record threshold only because the archive
    # records them under a short name, or because most of their use is outside trials
    "5-fu", "5fu", "5-fluorouracil", "letrozole", "tamoxifen", "anastrozole", "exemestane",
    "leuprolide", "goserelin", "bicalutamide", "flutamide", "methotrexate", "mercaptopurine",
    "hydroxyurea", "prednisolone", "cytarabine", "ara-c", "vinblastine", "bleomycin",
}


def widely_used(rows, groups):
    """Group indexes whose repeats say little on their own. Explained above."""
    count = {}
    for r in rows:
        for g in r.get("d", ()):
            count[g] = count.get(g, 0) + 1
    out = []
    for i, names in enumerate(groups):
        if (count.get(i, 0) >= WIDELY_USED_RECORDS
                or any(n.strip().lower() in BACKBONE_REGIMENS or BACKBONE_PREFIX.match(n.strip()) for n in names)):
            out.append(i)
    return out


def write_page(rows, groups, out_html, papers=(), split=False, target_names=()):
    with open(os.path.join(HERE, "template.html"), encoding="utf-8") as f:
        tpl = f.read()
    payload = json.dumps({"built": date.today().isoformat(), "trials": rows + list(papers), "drugs": groups, "aka": AKA, "pmDrugs": PM_N[0], "targets": list(target_names),
                          "wide": widely_used(rows + list(papers), groups)},
                         separators=(",", ":"), ensure_ascii=False)
    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    if split:  # data in its own file next to the page (for hosting)
        with open(os.path.join(os.path.dirname(out_html), "dead-ends.json"), "w", encoding="utf-8") as f:
            f.write(payload)
        html = tpl
    else:
        payload = payload.replace("<", "\\u003c")  # safe inside <script>
        html = tpl.replace("/*__DATA__*/null", payload)
    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, help="stop after this many trials (quick test)")
    ap.add_argument("--fixture", help="use a saved API response instead of downloading")
    ap.add_argument("--out", default=os.path.join(HERE, "site", "index.html"))
    ap.add_argument("--split", action="store_true", help="write the data as dead-ends.json beside the page (for hosting)")
    ap.add_argument("--no-pubmed", action="store_true", help="skip the PubMed papers step")
    ap.add_argument("--pubmed-drugs", type=int, default=300, help="how many of the most-tested drugs to look up (default 300)")
    ap.add_argument("--pubmed-per-drug", type=int, default=25, help="papers to check per drug (default 25)")
    ap.add_argument("--pubmed-fixture", help="use a saved PubMed XML file instead of downloading (testing)")
    ap.add_argument("--papers", help="reload papers a previous run classified, instead of searching PubMed")
    ap.add_argument("--save-papers", help="write the classified papers out for --papers to reload")
    ap.add_argument("--pubmed-cache", action="append", help="use saved PubMed results ({ids: {drug: [pmid]}, xml: [...]}) instead of downloading; repeat to merge several")
    ap.add_argument("--fetch-results", action="store_true", help="also download posted results for stopped trials (a few minutes)")
    ap.add_argument("--completed", help="completed trials that missed their endpoint, as saved by the completed step")
    ap.add_argument("--results", help="posted trial results, as saved by the results step ({nct: {o, ae, lim}})")
    ap.add_argument("--previous", help="the dead-ends.json from the last build, to keep each record's first-seen date")
    a = ap.parse_args()

    if a.fixture:
        with open(a.fixture, encoding="utf-8") as f:
            saved = json.load(f)
        # saved either as the API's own {"studies": [...]} or as the bare list of studies
        studies = saved["studies"] if isinstance(saved, dict) else saved
        print(f"Loaded {len(studies)} trials from {a.fixture}")
    else:
        print("Downloading stopped cancer trials from ClinicalTrials.gov ...")
        studies = download(a.limit)

    completed = []
    if a.completed:
        with open(a.completed, encoding="utf-8") as f:
            completed = json.load(f)
        print(f"Loaded {len(completed):,} completed trials that missed their primary endpoint")

    rows, groups = clean(studies, completed)

    papers = []
    # A weekly refresh re-reads ClinicalTrials.gov, which is where new stopped trials appear,
    # but re-running the PubMed sweep every time would take hours and hit NCBI's rate limit.
    # --papers reloads papers classified by an earlier run. They are stored against drug NAMES
    # rather than group indexes, because the grouping shifts whenever the drug list changes.
    if a.papers:
        with open(a.papers, encoding="utf-8") as f:
            stored = json.load(f)
        where = {}
        for i, names in enumerate(groups):
            for n in (names or ()):
                where.setdefault(n.lower(), i)
        for rec in stored.get("papers", ()):
            rec["d"] = sorted({where[n.lower()] for n in rec.pop("dn", ()) if n.lower() in where})
            if rec["d"]:
                papers.append(rec)
        print(f"Loaded {len(papers):,} papers classified earlier, from {a.papers}")
    elif not a.no_pubmed:
        sys.path.insert(0, HERE)
        import pubmed
        if a.pubmed_fixture:
            with open(a.pubmed_fixture, "rb") as f:
                fx = pubmed.parse(f.read())
            pubmed.search = lambda names, k: [p["pmid"] for p in fx]
            pubmed.fetch = lambda ids: [p for p in fx if p["pmid"] in ids]
        if a.pubmed_cache:
            by_id, ids = {}, {}
            for path in a.pubmed_cache:
                with open(path, encoding="utf-8") as f:
                    cache = json.load(f)
                # "xml" is raw efetch output; "papers" is the same records already parsed, which
                # is how the big sweeps are saved because the raw XML runs to hundreds of megabytes
                for chunk in cache.get("xml", ()):
                    for p in pubmed.parse(chunk.encode("utf-8")):
                        by_id[p["pmid"]] = p
                for p in cache.get("papers", ()):
                    p["abstract"] = [tuple(x) for x in p.get("abstract", ())]
                    by_id[p["pmid"]] = p
                ids.update({k.lower(): v for k, v in cache["ids"].items()})
            print(f"Loaded {len(by_id):,} PubMed records for {len(ids)} drugs from {a.pubmed_cache}")
            pubmed.search = lambda names, k: next((ids[n.lower()] for n in names if n.lower() in ids), [])
            pubmed.fetch = lambda pmids: [by_id[i] for i in pmids if i in by_id]
            a.pubmed_drugs = max(a.pubmed_drugs, len(ids) + 200)
            PM_N[0] = len(ids)
        papers = pubmed.collect(groups, rows, top=a.pubmed_drugs, per_drug=a.pubmed_per_drug)

    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    with open(os.path.join(HERE, "data", "trials.json"), "w", encoding="utf-8") as f:
        json.dump({"trials": rows, "papers": papers, "drugs": groups}, f, ensure_ascii=False)
    # the same papers keyed by drug name, so a later run can reload them without PubMed
    if a.save_papers:
        keep = []
        for rec in papers:
            out = {k: v for k, v in rec.items() if k != "d"}
            out["dn"] = [groups[i][0] for i in rec.get("d", ()) if i < len(groups)]
            keep.append(out)
        with open(a.save_papers, "w", encoding="utf-8") as f:
            json.dump({"papers": keep, "count": len(keep)}, f, ensure_ascii=False)
        print(f"Saved {len(keep):,} classified papers to {a.save_papers}")
    # posted results for trials that have them
    res = None
    if a.results:
        with open(a.results, encoding="utf-8") as f:
            res = json.load(f)
    elif a.fetch_results:
        print("Downloading posted results ...")
        res = download_results()
    if res:
        n = 0
        for r in rows:
            if r["s"] == "t" and r["id"] in res:
                x = res[r["id"]]
                # the same event can be listed under several body systems: add them up
                tot = {}
                for e in x.get("ae", []):
                    m = re.match(r"(.*) \((\d+)\)$", e)
                    if m:
                        tot[m[1]] = tot.get(m[1], 0) + int(m[2])
                x["ae"] = [f"{k} ({v})" for k, v in sorted(tot.items(), key=lambda kv: -kv[1])[:5]]
                for o in x.get("o", []):
                    o["p"] = [tidy_p(y) for y in o.get("p", [])]
                r["res"] = x; n += 1
        print(f"Attached posted results to {n:,} trials")

    # first-seen dates: carry them over from the last build, so "new" means new
    today = date.today().isoformat()
    seen = {}
    if a.previous and os.path.exists(a.previous):
        with open(a.previous, encoding="utf-8") as f:
            for r in json.load(f).get("trials", []):
                if r.get("fs"):
                    seen[(r.get("s", "t"), r["id"])] = r["fs"]
    for r in rows + papers:
        r["fs"] = seen.get((r.get("s", "t"), r["id"]), today)
    new = sum(1 for r in rows + papers if r["fs"] == today)
    print(f"{new:,} records are new in this build")

    target_names = tag_targets(rows + papers, groups)
    write_page(rows, groups, a.out, papers, split=a.split, target_names=target_names)

    counts = {}
    for r in rows:
        if r["s"] == "t":
            counts[r["r"]] = counts.get(r["r"], 0) + 1
    nc = sum(1 for r in rows if r["s"] == "c")
    print(f"\nDone: {len(rows) - nc:,} stopped trials, {nc:,} completed trials that missed their endpoint, "
          f"{len(papers):,} negative-result papers, {len(groups):,} drugs.")
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {k:<11} {v:,}")
    print(f"\nOpen this file in your browser:\n  {a.out}")


if __name__ == "__main__":
    main()
