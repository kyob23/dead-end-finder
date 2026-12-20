"""Completed cancer trials that posted statistics and missed their primary endpoint.

ClinicalTrials.gov has no "met / not met" field, so the verdict is worked out from the posted
analyses: a trial counts as having missed if every superiority test on a primary outcome came
back above p=0.05. Non-inferiority and equivalence tests are skipped, because for those a
p-value above 0.05 means something different. Trials that posted no statistics can't be judged
and are left out.

This used to be done by hand through a browser, which is why only 327 trials were ever checked.
"""
import json, os, re, sys, time, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # so -I still finds build.py
import build  # for CANCER_TERMS and shape_results

API = "https://clinicaltrials.gov/api/v2/studies"
FIELDS = ",".join([
    "NCTId", "BriefTitle", "OverallStatus", "Phase", "EnrollmentInfo", "StartDateStruct",
    "LeadSponsor", "Condition", "Keyword", "ArmsInterventionsModule",
    "OutcomeMeasuresModule", "AdverseEventsModule", "MoreInfoModule",
])
# a p-value above 0.05 only means "missed" for a test that was trying to show superiority
SKIP_TEST = {"NON_INFERIORITY", "EQUIVALENCE", "NON_INFERIORITY_OR_EQUIVALENCE"}

# A non-significant p-value only means a treatment failed if the endpoint was measuring whether
# it worked. Plenty of cancer trials have a primary outcome that is a toxicity count, a symptom
# score, a biomarker or a surgical complication rate, and "p=0.4 on dose-limiting toxicities" or
# "p=0.9 on Ki-67" says nothing about whether the drug shrinks tumours. Judge only the outcomes
# that are about survival, response or progression, and say so on the page.
EFFICACY_OUTCOME = re.compile(r"""
 \b(overall|progression[- ]free|disease[- ]free|event[- ]free|recurrence[- ]free|relapse[- ]free
 |metastasis[- ]free|failure[- ]free|time to (progression|treatment failure|recurrence|relapse|death))\b
|\b(survival|OS|PFS|DFS|EFS|RFS|TTP|TTF)\b
|\b(objective |overall |complete |partial |best |confirmed |pathologic(al)? |major |clinical )?
  (response|remission)\s*(rate|rates)?\b|\bORR\b|\bpCR\b|\bRECIST\b
|\bdisease control\b|\bclinical benefit rate\b
|\b(tumou?r|lesion)\s*(size|burden|volume|shrinkage|regression|control)\b
|\b(progression|recurrence|relapse|metastas[ei]s)\b
""", re.I | re.X)
NOT_EFFICACY_OUTCOME = re.compile(r"""
 \b(dose[- ]limiting|DLT|toxicit|adverse event|safety|tolerability|AEs?|SAEs?)\b
|\b(quality of life|QOL|pain|dyspnea|dyspnoea|nausea|vomiting|emesis|fatigue|mucositis
 |neuropathy|neurotoxicity|anxiety|depression|insomnia|appetite|weight|sleep|distress|symptom)\b
|\b(infection|lymphocele|fistula|wound|bleeding|thrombo|anastomotic|complication|engraftment)\b
|\b(Ki-?67|proliferation rate|spectral|biomarker|pharmacokinetic|PK|concentration|exposure
 |immunogenicity|seroconversion|antibody tit(er|re)|expression level)\b
|\b(feasibility|adherence|compliance|satisfaction|knowledge|accuracy|sensitivity|specificity)\b
|\b(BCVA|visual acuity|letter score|geographic atrophy|hyperalgesia|neutrophil count)\b
|\b(maximum tolerated dose|MTD|recommended phase ?(2|ii) dose|RP2D|dose escalation|dose finding)\b
|\b(odds ratio of|association (of|between)|correlat\w+|predictive value)\b
""", re.I | re.X)


def about_efficacy(title):
    t = title or ""
    return bool(EFFICACY_OUTCOME.search(t)) and not NOT_EFFICACY_OUTCOME.search(t)


def p_of(a):
    """The analysis's p-value as a number, or None if it can't be read as one."""
    raw = (a.get("pValue") or "").strip()
    if not raw:
        return None
    m = re.match(r"^([<>=]*)\s*([\d.]+(?:[eE]-?\d+)?)$", raw.replace(" ", ""))
    if not m:
        return None
    try:
        v = float(m.group(2))
    except ValueError:
        return None
    # "<0.001" is a pass, not a miss; "**>**0.05" is a miss. Treat < as its own value.
    return v if 0 <= v <= 1 else None


def verdict(study):
    """(min p over superiority tests on primary outcomes, how many such tests) or None."""
    rs = study.get("resultsSection") or {}
    ps = []
    for m in (rs.get("outcomeMeasuresModule") or {}).get("outcomeMeasures", []):
        if m.get("type") != "PRIMARY" or not about_efficacy(m.get("title")):
            continue
        for a in m.get("analyses", []) or []:
            if (a.get("nonInferiorityType") or "").upper() in SKIP_TEST:
                continue
            v = p_of(a)
            if v is not None:
                ps.append(v)
    return (min(ps), len(ps)) if ps else None


def page(token=None, status="COMPLETED"):
    params = {"query.cond": build.CANCER_TERMS, "filter.overallStatus": status,
              "filter.advanced": "AREA[StudyType]INTERVENTIONAL", "aggFilters": "results:with",
              "fields": FIELDS, "pageSize": "100", "format": "json", "countTotal": "true"}
    if token:
        params["pageToken"] = token
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params),
                                 headers={"Accept": "application/json",
                                          "User-Agent": "dead-end-finder/0.2"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except Exception as e:
            if attempt == 4:
                raise
            print(f"    retry {attempt + 1}: {e}", file=sys.stderr)
            time.sleep(2 ** attempt)


def main(out_path):
    kept, seen, token, n = [], 0, None, 0
    while True:
        data = page(token)
        if n == 0:
            print(f"  {data.get('totalCount'):,} completed cancer trials with posted results")
        for st in data.get("studies", []):
            seen += 1
            v = verdict(st)
            if not v or v[0] <= 0.05:
                continue
            ps = st.get("protocolSection") or {}
            ident = ps.get("identificationModule") or {}
            des = ps.get("designModule") or {}
            kept.append({
                "id": ident.get("nctId"),
                "t": ident.get("briefTitle", ""),
                "yr": ((ps.get("statusModule") or {}).get("startDateStruct") or {}).get("date", "")[:4],
                "ph": (des.get("phases") or []),
                "n": (des.get("enrollmentInfo") or {}).get("count"),
                "c": (ps.get("conditionsModule") or {}).get("conditions", []) or [],
                "k": ((ps.get("conditionsModule") or {}).get("keywords") or [])[:6],
                "sp": (((ps.get("sponsorCollaboratorsModule") or {}).get("leadSponsor")) or {}).get("name", ""),
                "iv": [{"n": iv.get("name", ""), "o": iv.get("otherNames", []) or []}
                       for iv in (ps.get("armsInterventionsModule") or {}).get("interventions", []) or []],
                "pmin": v[0], "nTests": v[1],
                "res": build.shape_results(st) or {},
            })
        n += 1
        print(f"  page {n}: read {seen:,}, kept {len(kept):,} that missed their endpoint")
        token = data.get("nextPageToken")
        if not token:
            break
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(kept, f)
    print(f"\n{len(kept):,} of {seen:,} completed trials missed their primary endpoint -> {out_path}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "def_completed2.json")
