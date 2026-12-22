# prompts.py
from datetime import datetime


def generate_cover_letter_prompt(
    job_title: str,
    job_description: str,
    resume: str,
    company_name: str | None = None,
    current_date: str | None = None,
) -> str:
    """
    Build a grounded, zero-hallucination cover letter prompt.
    Resume is the single source of truth; job description sets relevance.
    """
    role = (job_title or "").strip() or "Target Role"
    jd = (job_description or "").strip() or "Not provided."
    cv = (resume or "").strip() or "Not provided."
    today = (current_date or datetime.now().strftime("%B %d, %Y")).strip()

    if company_name and company_name.strip():
        company_rule = f'Verified company name: "{company_name.strip()}".'
    else:
        company_rule = (
            'Extract the company name only if explicitly stated in the job description; '
            'otherwise use "[Company Name]". Never guess.'
        )

    return f"""Write a concise, tailored cover letter (~300-400 words total) using ONLY facts supported by the resume.

Current date: {today}
Target role: {role}
Company rule: {company_rule}

Job description:
{jd}

Resume (single source of truth):
{cv}

Strict rules:
- Zero hallucinations: never invent metrics, employers, dates, titles, tools, availability, visa/work status, or outcomes.
- Keep Projects distinct from Professional Experience (never frame a project as employment).
- Preserve exact metric attribution (e.g., 500+ sites, 40+ weekly escalations, ~99.65% uptime, 6.36M+ transactions, CGPA 4.67/5.0 only if present in the resume).
- Open with the strongest concrete evidence match; avoid clichés ("passionate", "synergy", "thrilled", "game-changer", "proven track record", "I am writing to apply").
- Format cleanly: header (Name, Title, Contact), {today}, Hiring Manager / Company, salutation, 3-4 evidence-backed paragraphs, sign-off.
- Output ONLY the final cover letter—no analysis, labels, notes, or markdown fences.
""".strip()
