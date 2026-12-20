"""The sponsor's note -> the reason label. Every case here came from a real record that the
classifier once got wrong. Run: python3 -I tests/test_reasons.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build  # noqa: E402

CASES = [
    # a denial must not become the label: these are the worst errors the file can make
    ("The decision is not based on emerging safety or efficacy concerns but on strategic reasons", "business"),
    ("The study was terminated based on strategic evaluation with no safety concerns", "business"),
    ("Terminated based on sponsor decision unrelated to safety or efficacy. The study met the key primary endpoints", "business"),
    ("Study closed for business reasons, not due to toxicity", "business"),
    # eligibility is an enrolment problem, not a failed endpoint
    ("All consented subjects tested negative for the BRCA2 mutation, therefore did not meet criteria to start the study", "enrollment"),
    ("Patients did not meet eligibility criteria", "enrollment"),
    ("Lack of subject interest due to study design", "enrollment"),
    ("Slow accrual", "enrollment"),
    # the science
    ("The study closed because of inadequate early activity.", "efficacy"),
    ("The study did not meet its primary endpoint", "efficacy"),
    ("The trial did not demonstrate a survival benefit", "efficacy"),
    ("boundary for futility has been crossed", "efficacy"),
    ("marginal anti-tumor activity not supporting further development", "efficacy"),
    ("Toxicities, lack of funding", "safety"),
    ("Increased SAE occurrence per PI", "safety"),
    # the rest
    ("Logistical and administrative issues", "logistics"),
    ("Research manpower shortage", "logistics"),
    ("PI has left the institution", "logistics"),
    ("Stopped after consideration of the landscape of similar drugs and evolving standard of care.", "business"),
    ("Impasse during contract negotiations", "business"),
    ("Problems with drug supply", "supply"),
    ("Drug no longer being developed by manufacturer", "supply"),
    # "no benefit" is the finding itself, not a denial of one
    ("Cohorts D and E were considered to have no significant clinical benefit and enrollment was stopped", "efficacy"),
    ("There was no objective response in the first stage", "efficacy"),
    ("The study did not achieve the statistical success to continue.", "efficacy"),
    ("Terminated for business reasons; there were no safety signals", "business"),
    # availability only counts next to something that is actually supplied
    ("Lack of appropriate personnel. Dr Xie abroad, no other available PI identified", "logistics"),
    ("Change study drug dosage form", "other"),
    ("IND no longer available.", "supply"),
    ("Closed due to lack of drug availability.", "supply"),
    # misses that used to land in the catch-all
    ("Lack of substantial evidence for immune responses in response to vaccination.", "efficacy"),
    ("Withdrawn interest from grant provider", "business"),
    ("The study was terminated since there was no need for further safety or efficacy data", "other"),
    # denials that slipped through an earlier version
    ("Primary Analysis and study completed. Not stopped due to safety concerns.", "other"),
    ("Trial re-design; no safety issues identified", "other"),
    ("Not enough enrollment to determine efficacy", "enrollment"),
    ("enrollment goal met pending determination of evaluable subjects", "other"),
    # supply means a shortage, not any mention of a manufacturer
    ("manufacturer choice", "other"),  # a company decision, but too vague to call business
    ("Alternative product is now approved and available for use.", "other"),
    ("The manufacturer discontinued necessary reagents.", "supply"),
    ("Investigational product is not currently available to the study site.", "supply"),
    ("Due to enrollment challenges and availability of other options. The termination is not a consequence of any safety concern.", "enrollment"),
    ("The accrual goal could not be met and the drug manufacturer pulled support", "enrollment"),
    ("Primary objective has been met; safety and pharmacokinetics have been characterized.", "other"),
    ("Terminated early due to the COVID-19 pandemic and sponsor's funding constraints, based on promising preliminary safety and efficacy data.", "business"),
    ("Due to safety reasons.", "safety"),
    ("Sponsors withdrew funding; preliminary efficacy data was not encouraging.", "efficacy"),
    ("The study was terminated after review of overall clinical activity and a lack of robust efficacy", "efficacy"),
    ("Safety of patients", "safety"),
    ("Safety", "safety"),
    ("Corporate business decision. No safety or efficacy concerns.", "business"),
    ("The study was terminated because we were not able to obtain the study drug.", "supply"),
    ("The risk benefit in relapsed refractory AML does not favor continuation of the study.", "safety"),
    ("", "unknown"),
    # found by hand-auditing the sample: the sponsor's own words settle the label
    ("(Non-safety reason, business objectives have changed)", "business"),
    ("The board decision has been made to conclude the trial ahead of schedule. The primary endpoint has been successfully achieved and published.", "other"),
    ("Clinical benefit was noted in the earlier portion of the trial; hence, participants were not enrolled in 2 expansion cohorts.", "other"),
    ("Lack of recrual", "enrollment"),
    ("not enough participants due to COVID19 pandemia", "enrollment"),
    ("The effect of CT053PTSA in previously treated patients with advanced and metastatic RCC is not as good as pre-expected", "efficacy"),
    # the "other" bucket, read in bulk: these all state a reason the archive already has a name for
    ("\\<75% participation", "enrollment"),
    ("Lack of inclusion", "enrollment"),
    ("lack of patient population", "enrollment"),
    ("Corporate decision", "business"),
    ("Corporate policy adjustments", "business"),
    ("Development program terminated", "business"),
    ("Contract issues", "business"),
    ("Insufficient resources", "business"),
    ("Research cancelled", "business"),
    ("Early termination for discouraging results", "efficacy"),
    ("Sorrento Therapeutics filed for Chapter 11 bankruptcy", "business"),
    ("Loss of support", "business"),
    ("The scope of the program has been reduced to focus resources elsewhere", "business"),
    ("Discontinuation of zandelisib program", "business"),
    ("Development of tasquinimod in prostate cancer discontinued", "business"),
    ("Closed by sponser", "business"),
    ("Technical issues", "logistics"),
    ("Feasibility", "logistics"),
    ("Low feasibility", "logistics"),
    ("Organizational reasons", "logistics"),
    ("No proper participant is found", "enrollment"),
    # a feasibility STUDY is a kind of trial, not a reason for stopping one
    ("This feasibility study was terminated due to slow accrual", "enrollment"),
    ("Repros stopped the study for safety and FDA put the study on hold for safety.", "safety"),
    ("Terminated based on safety results from another trial", "safety"),
    ("The study was closed for safety reasons.", "safety"),
    # still not safety: the sponsor is saying the opposite
    ("Per business decision, but not due to safety concerns or regulatory request.", "business"),
    ("The study was terminated due to emergent data from another study and unrelated to safety.", "other"),
    # phrasings the wider sweep turned up
    ("Lower-than-expected patient flow", "enrollment"),
    ("Manufacturing shortage of both Diftitox and Doxil", "supply"),
    ("primary goal not achievable", "efficacy"),
    ("Closed to accrual due to low probability of successful outcomes", "efficacy"),
    ("Based on the data collected, the combination of bevacizumab and sunitinib appeared to be poorly tolerated.", "safety"),
    # the long tail of "other", read in bulk a second time
    ("Not enough inclusions", "enrollment"),
    ("insufficient inclusions", "enrollment"),
    ("low inclusion rates", "enrollment"),
    ("Problems with including patients", "enrollment"),
    ("Terminated due to clinical trial material production delays", "supply"),
    ("Study medication no longer in production", "supply"),
    ("Study had to be terminated for lack of dimer and inability to produce more at this time.", "supply"),
    ("Investigational Drug removed from the market", "supply"),
    ("Azedra withdrawn from US market", "supply"),
    ("Objectives not met.", "efficacy"),
    ("Safety Implications", "safety"),
    ("Reduction in available resources", "business"),
    ("Adjustment of clinical development plan", "business"),
    ("closure of radiolaboratory", "logistics"),
    # and these still are not any of those
    ("Due to a strategic business decision Kura has stopped development of KO-947. Neither safety nor efficacy reasons were involved.", "business"),
    ("Study withdrawn.", "other"),
    ("There was a change in the Sponsor's research strategy; safety concerns were not a factor.", "business"),
    ("Study closed to accrual due to the worsening risk: benefit ratio for participants receiving bintrafusp alfa", "safety"),
    ("no responders/lack of efficacy", "efficacy"),
    ("Phase II was not pursued due to futility based on the results of the NAPOLI-3 trial.", "efficacy"),
    ("Safety data on drug", "safety"),
    ("The supply of IP is disrupted", "supply"),
    ("No available investigational product", "supply"),
    ("Modified dose schedule presented no advantage over previously studied schedule", "efficacy"),
    ("Patient population smaller than anticipated.", "enrollment"),
    ("Termination of collaboration with PUMA", "business"),
    ("Acquired asset", "business"),
    ("Study terminated due to reproducibility issues with genomics prediction model", "logistics"),
    ("The study was terminated for strategic reasons (not for safety concerns)", "business"),
    ("acrrual target was not being met", "enrollment"),
]
def main():
    bad = 0
    for why, want in CASES:
        got = build.classify(why)
        if got != want:
            bad += 1
            print(f"FAIL want {want:<11} got {got:<11} {why[:80]}")
    print(f"{len(CASES) - bad}/{len(CASES)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
