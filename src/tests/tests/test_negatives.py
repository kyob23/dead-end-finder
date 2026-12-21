"""Sentences that should and shouldn't count as a drug failing. Run: python3 -I tests/test_negatives.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pubmed  # noqa: E402

CASES = [
    # (sentence, drug names, expected kind or None)
    ("This study failed to demonstrate ponatinib efficacy.", ["ponatinib"], "efficacy"),
    ("Combining atezolizumab with paclitaxel did not improve PFS or OS versus paclitaxel alone.", ["atezolizumab"], "efficacy"),
    ("Pazopanib was well tolerated, but did not improve progression-free survival.", ["pazopanib"], "efficacy"),
    ("Nivolumab was given safely, but there was no significant difference in overall survival.", ["nivolumab"], "efficacy"),
    ("Sorafenib did not improve overall survival compared with placebo.", ["sorafenib"], "efficacy"),
    ("Treatment was stopped early due to unacceptable toxicity with cabozantinib.", ["cabozantinib"], "safety"),
    ("In the primary analysis, PFS with ripretinib was not superior to sunitinib.", ["ripretinib"], "efficacy"),
    # the drug's own clause says it worked
    ("Although anti-PD-1 alone was ineffective, the erdafitinib and anti-PD-1 combination induced significant tumor regression.", ["erdafitinib"], None),
    ("Compared to first-in-class Hsp90 inhibitors that were clinically ineffective, AUY922 showed promising activity.", ["auy922"], None),
    ("While vorinostat showed promising activity, toxicity was manageable.", ["vorinostat"], None),
    ("Unlike sorafenib, regorafenib improved overall survival in this population.", ["regorafenib"], None),
    # named as the comparator that did better, not the drug that failed
    ("In the primary analysis, PFS with ripretinib was not superior to sunitinib.", ["sunitinib"], None),
    ("Sorafenib was studied, whereas chemotherapy improved overall survival.", ["sorafenib"], None),
    # lab work, not a clinical failure
    # a null safety finding is reassuring news, not a failure
    ("Bexarotene treatment demonstrated no significant increase in the risk of the composite MACE endpoint.", ["bexarotene"], None),
    # a methods sentence: what was given, not what happened
    ("Seventeen patients, median age 5.9 years, received external beam radiation therapy administered concurrently with tipifarnib at dose levels ranging from 100 to 150 mg/m2/dose", ["tipifarnib"], None),
    # the failure is about monotherapy; the sentence's point is that the combination worked
    ("Adriamycin and cisplatin at low doses, that were not effective when given alone, manifested antitumor activity when combined with the polysaccharide fraction.", ["cisplatin"], None),
    # "showed no benefit" must not read as a positive result
    ("Adjuvant chemotherapy with doxorubicin and ifosfamide in resected soft-tissue sarcoma showed no benefit in relapse-free survival", ["doxorubicin"], "efficacy"),
    ("Lapatinib showed insufficient activity in HER2-amplified pretreated advanced gastric cancer.", ["lapatinib"], "efficacy"),
    # a concession followed by a positive verdict, a quality-of-life endpoint, reassurance about
    # toxicity, a commentary's list, and "either X or Y"
    ("Although the trial failed to reach goal of 21 confirmed tumor responses, paclitaxel poliglumex and capecitabine is well tolerated and effective in MBC.", ["paclitaxel poliglumex"], None),
    ("QOL assessment at 12 weeks after the introduction of axitinib showed no significant change.", ["axitinib"], None),
    ("No unacceptable toxicity was noted after conventional fraction IMRT and concurrent capecitabine chemotherapy.", ["capecitabine"], None),
    ("A few points have to be made: 1) most patients with lung cancer are 65 and older; 2) fatal toxicity can occur with the use of bevacizumab; and 3) costs are significant.", ["bevacizumab"], None),
    ("There was no significant difference in progression-free survival when treated with either radiotherapy alone or temozolomide chemotherapy alone.", ["temozolomide"], None),
    ("Although no significant differences were observed in DCR, PFS and OS, with milder toxicity, nab-paclitaxel plus gemcitabine appeared to be a more favorable option.", ["nab-paclitaxel"], None),
    ("There was no significant difference in the occurrence of grade III neutropenia between the two groups, nor in the response rate.", ["carboplatin"], None),
    ("Neoadjuvant treatment with AC followed by ixabepilone every 3 weeks or weekly paclitaxel was well tolerated with no significant difference in efficacy.", ["ixabepilone"], None),
    ("Overall treatment response rates were high (>70%), and there was no significant difference in treatment response between the groups.", ["cisplatin"], None),
    ("Although the study was closed early because of slow accrual, it showed that weekly oral alendronate prevented bone loss and increased bone density.", ["alendronate"], None),
    ("UCN-01 can be safely administered in combination with prednisone without unacceptable toxicity.", ["prednisone"], None),
    # lab immunology, and negative results about supportive care rather than cancer treatment
    ("We demonstrate no significant effect from vemurafenib on CD4+ and CD8+ T-cell cytokine production.", ["vemurafenib"], None),
    ("Prophylactic posaconazole was frequently changed to alternative therapy due to a perceived lack of efficacy.", ["posaconazole"], None),
    ("The use of intrarectal lidocaine is not superior to placebo during transrectal prostate biopsy for pain control.", ["lidocaine"], None),
    # a biomarker finding, a dose-finding toxicity table, lab work, a schedule comparison and a
    # prescribing survey are none of them a drug that failed
    ("Expression of HER-2/neu and beta-tubulin II did not show a correlation with the response to paclitaxel.", ["paclitaxel"], None),
    ("Six patients experienced a total of 11 dose-limiting toxicities with palifermin.", ["palifermin"], None),
    ("The major dose-limiting toxicities observed with CAPOX treatment were thrombocytopenia and HFS.", ["capecitabine"], None),
    ("An accumulation of autophagic vacuoles correlates with a lack of efficacy of everolimus.", ["everolimus"], None),
    ("The antitumor activity of the intermittent schedule of vemurafenib is not superior to the standard continuous schedule.", ["vemurafenib"], None),
    ("Strong opioids were the most frequently prescribed drugs, followed by megestrol; 51% of gastric protectors were prescribed with potential futility.", ["megestrol"], None),
    # but a trial actually halted for futility still counts
    ("The committee recommended that the study be stopped for futility and that participants discontinue ipilimumab.", ["ipilimumab"], "efficacy"),
    # a head-to-head comparison says the two are alike, not that either failed
    ("There was no significant difference between granisetron and ondansetron in either efficacy or toxicity.", ["granisetron"], None),
    ("In LUX-Lung 7, there was no significant difference in OS with afatinib versus gefitinib.", ["afatinib"], None),
    # but an added drug that changed nothing IS a failure of the addition
    ("No statistically significant difference in overall survival was observed between the doxorubicin plus olaratumab group vs the doxorubicin group", ["olaratumab"], "efficacy"),
    # dose comparisons and cell-culture work
    ("The log-rank test revealed no significant differences in PFS between the low-dose and high-dose pazopanib groups", ["pazopanib"], None),
    ("Parental U2-OS and SAOS cells were sensitive to zoledronic acid with no significant difference", ["zoledronic acid"], None),
    ("A nude mouse model of endometrial carcinoma was used to investigate fenofibrate in vivo but failed to show consistent effects", ["fenofibrate"], None),
    ("There were no adverse cardiovascular outcomes in either trial arm and no significant increase in AEs in the celecoxib arm", ["celecoxib"], None),
    # ordinary phase 1 reporting, not a failure
    ("There were no dose-limiting toxicities (DLTs) in the first dose level of alisertib", ["alisertib"], None),
    ("The dose-limiting toxicity of irinotecan was diarrhea; the MTD and recommended dose for phase II studies was 1,650 mg/m2", ["irinotecan"], None),
    # the positive word comes after the subject here
    ("Although the median OS of 12.8 months and the manageable toxicity profile of tremelimumab observed in this study seem promising, further study is needed", ["tremelimumab"], None),
    # a result in the drug's favour
    ("Increasing favezelimab exposures were associated with increased ORR and had no significant effect on safety.", ["favezelimab"], None),
    # a post-hoc subgroup split is not the trial's finding
    ("An additional post hoc analysis showed no significant differences in PFS or OS between PD-L1 subgroups for pembrolizumab", ["pembrolizumab"], None),
    # a baseline comparison, not an outcome
    ("There was no significant difference between the 2 groups with respect to tumor size, presence of lymphovascular invasion, or estrogen receptor status", ["tamoxifen"], None),
    # reassurance about toxicity is not a failure
    ("Toxicity to ci5-FU/MTX was mild and predictable, even in patients with severe toxicity under raltitrexed.", ["fluorouracil"], None),
    ("In vivo, FYJ-195 induced profound tumor regression in the MV4-11 xenograft model, whereas quizartinib did not.", ["quizartinib"], None),
]


def main():
    bad = 0
    for sentence, names, want in CASES:
        got = pubmed.negative_about(sentence, names)
        if got != want:
            bad += 1
            print(f"FAIL want {want!r} got {got!r}: {sentence[:90]}")
    print(f"{len(CASES) - bad}/{len(CASES)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
