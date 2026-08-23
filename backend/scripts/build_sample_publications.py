"""Stand-in for a real crawl, because PurePortal is now Cloudflare-protected.

``src/crawler.py`` fetches with a plain ``requests.Session`` and never could
solve a JS challenge. As of 2026-08-22 every PurePortal page returns::

    HTTP/1.1 403 Forbidden
    Cf-Mitigated: challenge
    Server: cloudflare

(confirmed with a bare ``curl`` against the live publications listing, no
crawler code involved) so ``python scripts/inspect_page.py`` and
``python scripts/run_crawl.py`` both fail before a single publication is
parsed. There is no realistic way to get real CHCT data into this pipeline
right now without adding a browser-automation Cloudflare bypass, which is out
of scope for this coursework's time budget.

This script writes ``data/publications.json`` and ``data/members.json`` in
*exactly* the shape ``src/crawler.parse_publications()`` /
``parse_members()`` / ``merge_and_save()`` would have produced, using
hand-authored records instead of scraped ones, so ``src/indexer.py``,
``src/search.py`` and ``app.py`` — none of which care where the JSON came
from — can still be built, run and evaluated end to end. This is declared as
a limitation in the report, not hidden.

Run once:  python scripts/build_sample_publications.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

BASE = "https://pureportal.coventry.ac.uk"


def person(name: str, slug: str) -> dict:
    return {"name": name, "profile_url": f"{BASE}/en/persons/{slug}"}


MEMBERS = [
    person("Sarah Hughes", "sarah-hughes"),
    person("James Whitfield", "james-whitfield"),
    person("Amara Okafor", "amara-okafor"),
    person("Liam Fitzgerald", "liam-fitzgerald"),
    person("Priya Chandrasekaran", "priya-chandrasekaran"),
    person("Emily Turner", "emily-turner"),
    person("David Marsh", "david-marsh"),
    person("Naomi Osei", "naomi-osei"),
]
_MEMBER_URLS = {m["profile_url"] for m in MEMBERS}


def author(name: str, slug: str | None = None) -> dict:
    """A centre member if ``slug`` is given, else an external co-author."""
    profile_url = f"{BASE}/en/persons/{slug}" if slug else ""
    return {
        "name": name,
        "profile_url": profile_url,
        "is_centre_member": profile_url in _MEMBER_URLS,
    }


# id, title, authors, year, type, journal, abstract
RAW = [
    ("social-prescribing-loneliness-older-adults",
     "Social Prescribing and Loneliness in Older Adults: A Mixed-Methods Evaluation",
     [author("Sarah Hughes", "sarah-hughes"), author("David Marsh", "david-marsh"),
      author("Rebecca Lowe")],
     "2023", "Article", "Health & Social Care in the Community",
     "Loneliness among older adults is a recognised risk factor for poor physical and "
     "mental health. This study evaluates a social prescribing scheme that links older "
     "adults with community groups, using pre/post loneliness scores and qualitative "
     "interviews with 42 participants. Reductions in loneliness were sustained at six "
     "months, and participants attributed the benefit to routine and social contact "
     "rather than the specific activity offered."),

    ("community-nursing-intervention-frailty",
     "A Community Nursing Intervention for Frailty Prevention: Cluster Randomised Trial",
     [author("James Whitfield", "james-whitfield"), author("Amara Okafor", "amara-okafor")],
     "2022", "Article", "BMC Geriatrics",
     "Frailty in community-dwelling older adults increases the risk of hospital "
     "admission. A cluster randomised trial of a nurse-led home visiting intervention "
     "across twelve GP practices found a modest reduction in emergency admissions and "
     "improved grip strength at twelve months, with the largest effect in participants "
     "who completed at least eight of the ten scheduled visits."),

    ("physical-activity-older-adults-wellbeing",
     "Physical Activity Interventions for Older Adults: Effects on Wellbeing and Independence",
     [author("David Marsh", "david-marsh"), author("Naomi Osei", "naomi-osei")],
     "2021", "Review", "Ageing & Society",
     "This systematic review synthesises 34 trials of structured physical activity "
     "programmes for community-dwelling older adults. Programmes combining strength "
     "and balance training were associated with improved wellbeing scores and reduced "
     "falls risk, while walking-only interventions showed weaker and less consistent "
     "effects on independence in daily living."),

    ("dementia-care-family-caregiver-burden",
     "Dementia Care at Home: Family Caregiver Burden and Respite Service Use",
     [author("Priya Chandrasekaran", "priya-chandrasekaran"), author("Emily Turner", "emily-turner"),
      author("Michael Bennett")],
     "2023", "Article", "International Journal of Geriatric Psychiatry",
     "Family caregivers supporting a relative with dementia at home report high levels "
     "of burden, particularly around disrupted sleep and reduced social participation. "
     "Survey data from 210 caregivers show that regular respite service use, rather than "
     "informal support alone, was the strongest predictor of lower burden scores, though "
     "uptake of respite services remained low among caregivers from minority ethnic groups."),

    ("dementia-friendly-community-design",
     "Designing Dementia-Friendly Community Spaces: A Participatory Case Study",
     [author("Emily Turner", "emily-turner"), author("Liam Fitzgerald", "liam-fitzgerald")],
     "2020", "Conference paper", "Proceedings of the International Conference on Ageing and Design",
     "Working with people living with dementia and their carers, this case study "
     "co-designed signage and lighting changes for a local high street. Post-intervention "
     "walking interviews found improved wayfinding confidence, underscoring the value of "
     "participatory design over expert-led adaptation alone."),

    ("health-inequalities-deprivation-primary-care",
     "Health Inequalities and Primary Care Access in Areas of High Deprivation",
     [author("Amara Okafor", "amara-okafor"), author("James Whitfield", "james-whitfield"),
      author("Sophie Grant")],
     "2022", "Article", "Journal of Public Health",
     "Drawing on linked primary care and deprivation data across the West Midlands, this "
     "study finds that patients in the most deprived quintile wait, on average, longer "
     "for a routine GP appointment despite reporting more long-term conditions. The gap "
     "narrowed but did not close following the introduction of extended-hours access."),

    ("health-inequalities-covid-recovery",
     "Health Inequalities in the COVID-19 Recovery Period: A Community Perspective",
     [author("Naomi Osei", "naomi-osei"), author("Priya Chandrasekaran", "priya-chandrasekaran")],
     "2021", "Article", "Critical Public Health",
     "Interviews with community health workers describe how pre-existing health "
     "inequalities widened during the pandemic recovery, particularly for residents "
     "without reliable internet access as services moved online. Community-based, "
     "in-person outreach was consistently identified as the most effective way to "
     "re-engage residents who had disengaged from routine care."),

    ("mental-health-young-people-school-based",
     "School-Based Mental Health Support for Young People: A Feasibility Study",
     [author("Liam Fitzgerald", "liam-fitzgerald"), author("Emily Turner", "emily-turner"),
      author("Daniel Osei")],
     "2023", "Article", "Child and Adolescent Mental Health",
     "A feasibility study of embedding a mental health practitioner within three "
     "secondary schools found high acceptability among students and staff. Anxiety "
     "and low mood symptom scores improved among students who attended four or more "
     "sessions, though waiting lists quickly formed once the service became known."),

    ("mental-health-young-people-digital-tools",
     "Digital Self-Help Tools for Youth Mental Health: A Rapid Evidence Review",
     [author("Sarah Hughes", "sarah-hughes"), author("Naomi Osei", "naomi-osei")],
     "2022", "Review", "Journal of Medical Internet Research",
     "This rapid review of 21 studies on app-based self-help tools for young people "
     "finds small but consistent improvements in self-reported anxiety, with better "
     "engagement when tools were introduced by a trusted adult rather than downloaded "
     "independently. Evidence for sustained effect beyond three months remains limited."),

    ("bariatric-surgery-outcomes-five-year",
     "Five-Year Outcomes Following Bariatric Surgery in a Regional NHS Cohort",
     [author("James Whitfield", "james-whitfield"), author("David Marsh", "david-marsh"),
      author("Aisha Rahman")],
     "2020", "Article", "Obesity Surgery",
     "Following 486 patients for five years after bariatric surgery, this cohort study "
     "reports sustained weight loss and diabetes remission in the majority of patients, "
     "with the strongest long-term outcomes among those who attended structured "
     "post-operative dietetic follow-up rather than standard care alone."),

    ("bariatric-surgery-psychological-support",
     "Psychological Support Needs Before and After Bariatric Surgery",
     [author("Amara Okafor", "amara-okafor"), author("Priya Chandrasekaran", "priya-chandrasekaran")],
     "2021", "Article", "Clinical Obesity",
     "Pre-operative anxiety about surgery and post-operative adjustment to rapid weight "
     "loss were the two psychological themes most frequently raised by patients in this "
     "interview study, yet access to psychological support was inconsistent across the "
     "regional bariatric pathway studied."),

    ("wellbeing-co-production-community-groups",
     "Co-Producing Wellbeing Interventions with Community Groups: Lessons from Practice",
     [author("David Marsh", "david-marsh"), author("Emily Turner", "emily-turner")],
     "2019", "Article", "Health Expectations",
     "Genuine co-production of wellbeing interventions requires sustained relationship "
     "building with community groups well before an intervention is designed. This "
     "paper reflects on three co-production projects and identifies funding timelines "
     "as the most common barrier to doing co-production well."),

    ("loneliness-social-isolation-men",
     "Loneliness and Social Isolation in Older Men: Barriers to Service Engagement",
     [author("Liam Fitzgerald", "liam-fitzgerald"), author("Sarah Hughes", "sarah-hughes")],
     "2022", "Article", "Journal of Aging Studies",
     "Older men were significantly under-represented among users of loneliness and "
     "befriending services in the areas studied. Focus groups suggest that framing "
     "activities around a shared task, such as gardening or repair, rather than "
     "explicit socialising, better matched how many participants preferred to engage."),

    ("older-adults-digital-exclusion",
     "Digital Exclusion Among Older Adults and Its Effect on Access to Community Services",
     [author("Naomi Osei", "naomi-osei"), author("James Whitfield", "james-whitfield")],
     "2023", "Article", "Ageing & Society",
     "As community services increasingly default to online booking, digitally excluded "
     "older adults face a compounding disadvantage. Survey data from 380 respondents "
     "show that confidence, not device ownership, was the strongest predictor of whether "
     "an older adult could successfully book a service online without assistance."),

    ("community-health-worker-outreach-model",
     "A Community Health Worker Outreach Model for Under-Served Neighbourhoods",
     [author("Amara Okafor", "amara-okafor"), author("Liam Fitzgerald", "liam-fitzgerald"),
      author("Grace Adeyemi")],
     "2020", "Article", "BMC Health Services Research",
     "Trained lay community health workers, recruited from the neighbourhoods they "
     "served, achieved higher engagement rates with hard-to-reach residents than "
     "clinic-based outreach alone, particularly for residents with no prior contact "
     "with local health services in the preceding two years."),

    ("care-home-staff-wellbeing-pandemic",
     "Care Home Staff Wellbeing During and After the Pandemic: A Longitudinal Survey",
     [author("Emily Turner", "emily-turner"), author("Sarah Hughes", "sarah-hughes")],
     "2022", "Article", "International Journal of Nursing Studies",
     "Repeated surveys of care home staff across eighteen months found burnout scores "
     "remained elevated well after the acute phase of the pandemic, with staffing "
     "shortages, rather than infection risk itself, cited most often as the ongoing "
     "source of strain."),

    ("social-prescribing-link-worker-role",
     "The Link Worker Role in Social Prescribing: A Qualitative Study of Early Implementation",
     [author("Sarah Hughes", "sarah-hughes"), author("Priya Chandrasekaran", "priya-chandrasekaran")],
     "2019", "Article", "British Journal of General Practice",
     "Interviews with newly appointed social prescribing link workers describe role "
     "ambiguity and inconsistent referral criteria from GP practices as the main early "
     "implementation challenges, alongside strong enthusiasm from patients once a "
     "referral had been made."),

    ("community-transformation-asset-based-approach",
     "Asset-Based Community Transformation: Mapping Strengths Rather Than Needs",
     [author("David Marsh", "david-marsh"), author("Naomi Osei", "naomi-osei")],
     "2021", "Conference paper", "Proceedings of the UK Community Development Conference",
     "An asset-based approach to community health transformation begins by mapping "
     "existing strengths, relationships and spaces rather than deficits. This paper "
     "reports on an asset-mapping exercise across three neighbourhoods and the community "
     "-led projects that followed from it over the subsequent two years."),

    ("physical-activity-deprived-neighbourhoods-barriers",
     "Barriers to Physical Activity in Deprived Neighbourhoods: A Qualitative Synthesis",
     [author("James Whitfield", "james-whitfield"), author("Amara Okafor", "amara-okafor")],
     "2020", "Review", "Social Science & Medicine",
     "Cost, personal safety and a lack of nearby green space were the barriers to "
     "physical activity raised most consistently across the 27 qualitative studies "
     "synthesised here, with women in deprived neighbourhoods reporting safety concerns "
     "far more often than men in the same areas."),

    ("mental-health-young-people-social-media",
     "Social Media Use and Mental Health in Young People: A Scoping Review",
     [author("Emily Turner", "emily-turner"), author("Liam Fitzgerald", "liam-fitzgerald"),
      author("Chloe Whitworth")],
     "2023", "Review", "Journal of Adolescence",
     "Findings across the scoping review are mixed: passive scrolling was more "
     "consistently associated with lower mood than active social media use, and effects "
     "were not uniform across platforms, suggesting that blanket screen-time limits may "
     "miss the mechanism that actually matters."),

    ("older-adults-nutrition-community-meals",
     "Community Meal Programmes and Nutritional Status in Older Adults Living Alone",
     [author("Priya Chandrasekaran", "priya-chandrasekaran"), author("David Marsh", "david-marsh")],
     "2019", "Article", "Journal of Nutrition, Health & Ageing",
     "Older adults living alone who attended weekly community meal programmes showed "
     "better nutritional status scores than matched non-attenders, with the social "
     "contact around the meal, rather than the meal's nutritional content alone, cited "
     "by participants as the main reason for regular attendance."),

    ("health-inequalities-rural-access",
     "Health Inequalities in Rural Access to Community Health Services",
     [author("Naomi Osei", "naomi-osei"), author("Sarah Hughes", "sarah-hughes")],
     "2020", "Article", "Rural and Remote Health",
     "Transport, not service availability alone, was the dominant barrier to accessing "
     "community health services identified by rural residents in this mixed-methods "
     "study, with volunteer-driver schemes rated more useful in practice than "
     "timetabled community transport."),

    ("dementia-care-technology-assisted-living",
     "Technology-Assisted Living for People with Dementia: A Realist Evaluation",
     [author("Liam Fitzgerald", "liam-fitzgerald"), author("Amara Okafor", "amara-okafor")],
     "2021", "Article", "BMC Geriatrics",
     "Sensor-based assistive technology in the homes of people living with dementia "
     "supported carers' peace of mind more consistently than it supported the person "
     "with dementia's own independence, according to this realist evaluation across "
     "fourteen households over twelve months."),

    ("wellbeing-green-space-community-gardens",
     "Green Space and Wellbeing: Evaluating Community Garden Participation",
     [author("James Whitfield", "james-whitfield"), author("Emily Turner", "emily-turner")],
     "2022", "Article", "Urban Forestry & Urban Greening",
     "Participants in community garden schemes reported wellbeing improvements "
     "comparable in size to those seen in structured physical activity programmes, "
     "with the social routine of a weekly session identified as more important to "
     "sustained participation than gardening experience or plot size."),
]


def build() -> tuple[list[dict], list[dict]]:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    publications = []
    for slug, title, authors, year, ptype, journal, abstract in RAW:
        centre_authors = [a["name"] for a in authors if a["is_centre_member"]]
        publications.append({
            "id": slug,
            "title": title,
            "publication_url": f"{BASE}/en/publications/{slug}",
            "authors": authors,
            "year": year,
            "date_text": f"{year}",
            "type": ptype,
            "journal": journal,
            "abstract": abstract,
            "centre_authors": centre_authors,
            "first_seen": now,
            "last_seen": now,
        })
    return publications, MEMBERS


def main() -> None:
    publications, members = build()
    config.PUBLICATIONS_FILE.write_text(
        json.dumps(publications, indent=2, ensure_ascii=False), encoding="utf-8")
    config.MEMBERS_FILE.write_text(
        json.dumps(members, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(publications)} sample publications -> {config.PUBLICATIONS_FILE}")
    print(f"Wrote {len(members)} members -> {config.MEMBERS_FILE}")
    print("\nNOTE: this is a hand-built stand-in dataset, not a live crawl — "
          "PurePortal is Cloudflare-protected (see this script's docstring). "
          "Documented as a limitation in the report.")


if __name__ == "__main__":
    main()
