import streamlit as st
import pandas as pd
import re

st.set_page_config(
    page_title="Lead Triage System",
    layout="wide"
)

st.title("Lead Triage System")
st.write("Upload a lead export to automatically score and prioritise leads.")

# -----------------------------
# DATA CLEANING
# -----------------------------

def parse_budget_range(value):
    """
    Convert messy budget responses into minimum and maximum
    monthly budget values.

    Examples:
        "$6k/mo"       -> (6000, 6000)
        "$6-8k"        -> (6000, 8000)
        "~7k"          -> (7000, 7000)
        "~$7k/month"   -> (7000, 7000)
        "5k-7k"        -> (5000, 7000)
        "$8,000/mo"    -> (8000, 8000)
        "TBD"          -> (0, 0)
    """

    if pd.isna(value):
        return 0, 0

    text = str(value).lower().strip()

    invalid_values = [
        "",
        "nan",
        "none",
        "n/a",
        "na",
        "tbd",
        "depends",
        "asdf"
    ]

    if text in invalid_values:
        return 0, 0

    # Remove symbols that do not affect the numeric value.
    text = text.replace(",", "")
    text = text.replace("$", "")
    text = text.replace("~", "")
    text = text.replace("/month", "")
    text = text.replace("/mo", "")
    text = text.replace("per month", "")

    # Extract numbers and whether they were written with "k".
    matches = re.findall(
        r"(\d+(?:\.\d+)?)\s*(k)?",
        text
    )

    if not matches:
        return 0, 0

    values = []

    for number, k in matches:
        number = float(number)

        if k:
            number *= 1000

        values.append(number)

    # Remove duplicate values while preserving order.
    values = list(dict.fromkeys(values))

    if len(values) == 1:
        return values[0], values[0]

    # Preserve both ends of a budget range.
    return min(values), max(values)


def clean_data(df):
    """
    Clean and standardise a raw lead export so the system
    can be reused with future exports.
    """

    df = df.copy()

    # -------------------------
    # 1. Remove duplicate header rows
    # -------------------------

    if "name" in df.columns:
        df = df[
            df["name"].astype(str).str.strip().str.lower() != "name"
        ]

    # -------------------------
    # 2. Remove completely blank rows
    # -------------------------

    df = df.dropna(how="all")

    # -------------------------
    # 3. Clean text fields
    # -------------------------

    text_columns = df.select_dtypes(include=["object", "string"]).columns

    for column in text_columns:
        df[column] = (
            df[column]
            .fillna("")
            .astype(str)
            .str.strip()
        )

    # -------------------------
    # 4. Clean budget information
    # -------------------------

    if "monthly_budget" in df.columns:

        # Preserve the original response
        df["monthly_budget_raw"] = df["monthly_budget"]

        # Parse into minimum and maximum
        budget_values = df["monthly_budget"].apply(
            parse_budget_range
        )

        df["budget_min"] = budget_values.apply(lambda x: x[0])
        df["budget_max"] = budget_values.apply(lambda x: x[1])

    else:
        df["budget_min"] = 0
        df["budget_max"] = 0

    # -------------------------
    # 5. Make important fields safe
    # -------------------------

    for column in [
        "name",
        "company",
        "title",
        "website",
        "notes"
    ]:
        if column in df.columns:
            df[column] = df[column].fillna("")

    # -------------------------
    # 6. Remove exact duplicate leads
    # -------------------------

    duplicate_columns = [
        column for column in [
            "name",
            "email",
            "company"
        ]
        if column in df.columns
    ]

    if duplicate_columns:
        df = df.drop_duplicates(
            subset=duplicate_columns,
            keep="first"
        )

    # -------------------------
    # 7. Reset index
    # -------------------------

    df.reset_index(drop=True, inplace=True)

    return df

# -----------------------------
# SCORING FUNCTIONS
# -----------------------------

def score_title(title):
    title = str(title).lower()

    # Decision makers
    decision_makers = [
        "ceo", "chief executive", "founder", "co-founder",
        "owner", "president", "managing director",
        "general manager", "partner"
    ]

    # Potential buyers who may influence the decision
    potential_buyers = [
        "director", "head", "vp", "vice president",
        "manager", "lead", "marketing director",
        "sales director", "operations director",
        "marketing manager", "sales manager"
    ]

    if any(role in title for role in decision_makers):
        return 8
    elif any(role in title for role in potential_buyers):
        return 5
    else:
        return 0


def score_company(company):
    company = str(company).strip().lower()

    # A simple credibility check:
    # a named organisation is treated as a real company,
    # while obvious non-company responses are excluded.
    invalid_company_terms = [
        "", "nan", "n/a", "na", "none",
        "student", "freelancer", "individual"
    ]

    if company in invalid_company_terms:
        return 0

    return 5


def score_website(website):
    website = str(website).strip().lower()

    if website in ["", "nan", "none", "n/a", "na"]:
        return 0

    return 3


def score_budget(budget_min):
    try:
        budget = float(budget_min)
    except:
        return 0

    if budget >= 15000:
        return 14
    elif budget >= 12000:
        return 12
    elif budget >= 10000:
        return 10
    elif budget >= 8000:
        return 8
    elif budget >= 6000:
        return 6
    elif budget >= 5000:
        return 4
    else:
        return 0
    
def score_intent(notes):
    notes = str(notes).lower()

    score = 0

    # -----------------------------
    # Clear problem — 7 points
    # -----------------------------

    clear_problem_terms = [
        "manual",
        "manually",
        "automation",
        "automating",
        "automate",
        "bottleneck",
        "inefficient",
        "time-consuming",
        "time consuming",
        "spending hours",
        "overwhelmed",
        "leads go stale",
        "hot leads go stale",
        "copy-pasting",
        "copy pasting",
        "triaging",
        "routing",
        "enriching",
        "scoring leads",
        "qualifying leads",
        "follow-ups",
        "follow ups",
        "chasing",
        "reporting",
        "data entry",
        "moving leads",
        "researching prospects",
        "summarizing call recordings",
        "pacing ad budgets"
    ]

    if any(term in notes for term in clear_problem_terms):
        score += 7

    # -----------------------------
    # Recurring problem — 7 points
    # -----------------------------

    recurring_problem_terms = [
        "every day",
        "daily",
        "every week",
        "weekly",
        "every month",
        "monthly",
        "regularly",
        "repeatedly",
        "ongoing",
        "constantly",
        "across multiple",
        "across dozens",
        "40+ clients",
        "across 6 tools"
    ]

    if any(term in notes for term in recurring_problem_terms):
        score += 7

    # -----------------------------
    # Significant impact — 7 points
    # -----------------------------

    significant_impact_terms = [
        "eating our week",
        "wasting our week",
        "wasting time",
        "losing leads",
        "leads go stale",
        "hot leads go stale",
        "missed opportunities",
        "hurting revenue",
        "costly",
        "significant impact",
        "taking up significant time",
        "slowing the team",
        "can't keep up",
        "cannot keep up",
        "bottleneck"
    ]

    if any(term in notes for term in significant_impact_terms):
        score += 7

    # -----------------------------
    # Desired outcome — 5 points
    # -----------------------------

    desired_outcome_terms = [
        "want it automated",
        "automated end to end",
        "automate",
        "automation",
        "streamline",
        "eliminate manual work",
        "reduce manual work",
        "save time",
        "improve efficiency",
        "scale",
        "end-to-end",
        "end to end",
        "integrate"
    ]

    if any(term in notes for term in desired_outcome_terms):
        score += 5

    # -----------------------------
    # Actively exploring — 4 points
    # -----------------------------

    actively_exploring_terms = [
        "exploring",
        "looking into",
        "interested in",
        "curious about",
        "evaluating",
        "researching",
        "considering",
        "comparing",
        "looking at options",
        "researching options"
    ]

    if any(term in notes for term in actively_exploring_terms):
        score += 4

    return score

def score_urgency(notes):
    notes = str(notes).lower()

    if any(phrase in notes for phrase in [
        "wants to start asap",
        "want to start asap",
        "start now",
        "immediate"
    ]):
        return 15

    elif any(phrase in notes for phrase in [
        "keen to move fast",
        "ready to act very soon"
    ]):
        return 12

    elif any(phrase in notes for phrase in [
        "this is my priority to solve",
        "priority for the quarter"
    ]):
        return 10

    return 0


def score_budget_commitment(notes):
    notes = str(notes).lower()

    if any(phrase in notes for phrase in [
        "budget approved",
        "budget committed",
        "budget allocated",
        "real budget"
    ]):
        return 10

    elif any(phrase in notes for phrase in [
        "have some budget",
        "budget ready",
        "budget set aside"
    ]):
        return 6

    elif any(phrase in notes for phrase in [
        "budget not locked",
        "depends",
        "price sensitive"
    ]):
        return 2

    elif any(phrase in notes for phrase in [
        "no real budget",
        "can't pay",
        "tiny budget"
    ]):
        return 0

    return 0


def score_timeline(notes):
    notes = str(notes).lower()

    if any(phrase in notes for phrase in [
        "asap",
        "next 2 weeks",
        "in 2 weeks"
    ]):
        return 9

    elif any(phrase in notes for phrase in [
        "this month",
        "decision this month"
    ]):
        return 7

    elif "about a month" in notes:
        return 5

    return 0


def score_authority(notes):
    notes = str(notes).lower()

    if any(phrase in notes for phrase in [
        "i make the call here",
        "decision is mine"
    ]):
        return 6

    elif any(phrase in notes for phrase in [
        "would need to loop in the team",
        "not sure who signs off internally"
    ]):
        return 3

    return 0


def calculate_readiness(notes):
    return (
        score_urgency(notes)
        + score_budget_commitment(notes)
        + score_timeline(notes)
        + score_authority(notes)
    )

uploaded_file = st.file_uploader(
    "Upload your lead CSV",
    type=["csv"]
)

if uploaded_file is not None:
    df = pd.read_csv(uploaded_file)

# Clean and standardise the uploaded export
    df = clean_data(df)

    # -----------------------------
    # FIT SCORING
    # -----------------------------

    df["title_score"] = df["title"].apply(score_title)

    df["company_score"] = df["company"].apply(score_company)

    df["website_score"] = df["website"].apply(score_website)

    df["budget_score"] = df["budget_min"].apply(score_budget)

    df["fit_score"] = (
        df["title_score"]
        + df["company_score"]
        + df["website_score"]
        + df["budget_score"]
    )

    # -----------------------------
    # INTENT SCORING
    # -----------------------------

    df["intent_score"] = df["notes"].apply(score_intent)

    # -----------------------------
    # READINESS SCORING
    # -----------------------------

    df["urgency_score"] = df["notes"].apply(score_urgency)

    df["budget_commitment_score"] = df["notes"].apply(
        score_budget_commitment
    )

    df["timeline_score"] = df["notes"].apply(score_timeline)

    df["authority_score"] = df["notes"].apply(score_authority)

    df["readiness_score"] = (
        df["urgency_score"]
        + df["budget_commitment_score"]
        + df["timeline_score"]
        + df["authority_score"]
    )

    # -----------------------------
    # FINAL SCORE
    # -----------------------------

    df["lead_score"] = (
        df["fit_score"]
        + df["intent_score"]
        + df["readiness_score"]
    )

    # Rank highest-scoring leads first
    df = df.sort_values(
        by="lead_score",
        ascending=False
    ).reset_index(drop=True)

        # -----------------------------
    # RECOMMENDATION
    # -----------------------------

    def get_recommendation(score):
        if score >= 60:
            return "Contact now"
        elif score >= 30:
            return "Nurture"
        else:
            return "Disqualify"

    df["recommendation"] = df["lead_score"].apply(
        get_recommendation
    )

    st.success(f"Loaded {len(df)} leads.")

        # -----------------------------
    # SUMMARY
    # -----------------------------

    total_leads = len(df)
    contact_now = (df["recommendation"] == "Contact now").sum()
    nurture = (df["recommendation"] == "Nurture").sum()
    disqualify = (df["recommendation"] == "Disqualify").sum()

    st.subheader("Lead Triage Summary")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Leads", total_leads)
    col2.metric("Contact Now", contact_now)
    col3.metric("Nurture", nurture)
    col4.metric("Disqualify", disqualify)
    st.subheader("Qualified Leads")

    display_columns = [
        "lead_id",
        "name",
        "email",
        "company",
        "title",
        "lead_score",
        "recommendation"
    ]

    st.dataframe(
        df[display_columns],
        width="stretch"
    )
        # -----------------------------
    # DOWNLOAD RESULTS
    # -----------------------------

    csv_output = df.to_csv(index=False)

    st.download_button(
        label="Download Ranked Results",
        data=csv_output,
        file_name="lead_triage_results.csv",
        mime="text/csv",
        width="stretch"
    )