# app.py
import os
import re
import base64
from datetime import datetime
from io import BytesIO

import streamlit as st
from PyPDF2 import PdfReader
from docx import Document

from prompts import generate_cover_letter_prompt
from hf_inference import query_llama3

# ---------------- PAGE CONFIG ----------------
st.set_page_config(
    page_title="InkApply – AI Cover Letter Generator",
    page_icon="Inkapply-logo.png" if os.path.exists("Inkapply-logo.png") else "📝",
    layout="wide",
)

# ---------------- SESSION STATE DEFAULTS ----------------
st.session_state.setdefault("uploaded_sig", None)
st.session_state.setdefault("uploaded_file_name", "")
st.session_state.setdefault("resume_content", "")
st.session_state.setdefault("cover_letter", "")
st.session_state.setdefault("generated_title", "")
st.session_state.setdefault("provider_used", "")
st.session_state.setdefault("is_demo_output", False)

# ---------------- GLOBAL STYLING ----------------
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 2.5rem !important;
        max-width: 100% !important;
        padding-left: 2.5rem !important;
        padding-right: 2.5rem !important;
    }
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
    section[data-testid="stSidebar"] { padding-top: 1rem; }
    .sidebar-logo { display: flex; justify-content: center; padding: 0.5rem 0 1rem 0; }
    .sidebar-logo img { border-radius: 50%; width: 88px; height: 88px; object-fit: cover; border: 1px solid #2a2a2a; }
    textarea, input {
        background-color: #1f1f1f !important;
        border: 1px solid #2b2b2b !important;
        border-radius: 12px !important;
        padding: 0.75rem !important;
        color: #ffffff !important;
    }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    textarea::placeholder, input::placeholder { color: #9aa0a6 !important; }
    textarea:focus, input:focus {
        border-color: #10A37F !important;
        box-shadow: 0 0 0 1px rgba(16,163,127,0.45);
        outline: none !important;
    }
    .ink-nb { margin-top: 0.5rem; font-size: 0.78rem; color: #9aa0a6; font-style: italic; }
    .ink-nb span { color: #f0a500; font-weight: 600; font-style: normal; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------- HELPERS ----------------
def parse_uploaded_file(file_bytes: bytes, filename: str) -> str:
    try:
        fn = filename.lower()
        if fn.endswith(".pdf"):
            reader = PdfReader(BytesIO(file_bytes))
            return "\n".join(p.extract_text() for p in reader.pages if p.extract_text()).strip()
        if fn.endswith(".docx"):
            doc = Document(BytesIO(file_bytes))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip()).strip()
        if fn.endswith(".txt"):
            return file_bytes.decode("utf-8", errors="ignore").strip()
        return ""
    except Exception as e:
        st.error(f"Failed to read file: {e}")
        return ""


def compute_jd_overlap(cover_letter: str, job_desc: str) -> tuple[int, int]:
    if not job_desc.strip():
        return (0, 0)
    stopwords = {
        "with", "that", "this", "from", "have", "will", "your", "their", "about",
        "into", "more", "than", "also", "been", "were", "what", "when", "they",
        "role", "team", "work", "experience", "skills", "years", "strong", "using",
    }
    jd_words = {
        w for w in re.findall(r"[a-zA-Z]{4,}", job_desc.lower())
        if w not in stopwords
    }
    cl_words = set(re.findall(r"[a-zA-Z]{4,}", cover_letter.lower()))
    if not jd_words:
        return (0, 0)
    return (len(jd_words & cl_words), len(jd_words))


def build_docx(title: str, content: str) -> BytesIO:
    doc = Document()
    doc.add_heading(f"Cover Letter – {title}", level=1)
    for para in [p.strip() for p in content.split("\n\n") if p.strip()]:
        doc.add_paragraph(para)
    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer


# ---------------- SIDEBAR ----------------
logo_path = "Inkapply-logo.png"
if os.path.exists(logo_path):
    with open(logo_path, "rb") as f:
        logo_base64 = base64.b64encode(f.read()).decode()
    st.sidebar.markdown(
        f'<div class="sidebar-logo"><img src="data:image/png;base64,{logo_base64}" /></div>',
        unsafe_allow_html=True,
    )
else:
    st.sidebar.markdown("### InkApply")

st.sidebar.markdown(
    "<p style='color:#9aa0a6; text-align:center;'>AI Resume & Cover Letter Generator</p>",
    unsafe_allow_html=True,
)

# ---------------- HERO ----------------
st.markdown(
    "<h3 style='margin-bottom:0.35rem;'>AI Cover Letter Generator</h3>"
    "<p style='color:#9aa0a6; margin-top:0;'>Create tailored cover letters in seconds.</p>",
    unsafe_allow_html=True,
)

# ---------------- INPUTS ----------------
job_title = st.text_input(
    "Job title",
    placeholder="Job title (e.g. Technical Support Engineer)",
    label_visibility="collapsed",
    key="job_title_input",
)
job_description = st.text_area(
    "Job description",
    placeholder="Paste the job description here (optional but recommended)",
    height=150,
    label_visibility="collapsed",
    key="job_desc_input",
)

# ---------------- FILE UPLOADER ----------------
uploaded_file = st.file_uploader(
    "Upload your resume (PDF preferred, DOCX/TXT supported)",
    type=["pdf", "docx", "txt"],
    key="resume_uploader",
)

if uploaded_file is not None:
    sig = (uploaded_file.name, uploaded_file.size)
    if st.session_state.uploaded_sig != sig:
        parsed_text = parse_uploaded_file(uploaded_file.getvalue(), uploaded_file.name)
        st.session_state.uploaded_sig = sig
        st.session_state.uploaded_file_name = uploaded_file.name
        if parsed_text:
            st.session_state.resume_content = parsed_text
            st.success(f"Resume '{uploaded_file.name}' loaded successfully.")
        else:
            st.warning("Could not extract text. Please paste your resume below.")

if st.session_state.uploaded_file_name:
    st.caption(f"Loaded file: **{st.session_state.uploaded_file_name}**")

resume_text = st.text_area(
    label=(
        f"Resume content ({st.session_state.uploaded_file_name})"
        if st.session_state.uploaded_file_name else "Resume content"
    ),
    value=st.session_state.resume_content,
    placeholder="Or paste your resume content here…",
    height=250,
    key="resume_textarea",
)
if resume_text != st.session_state.resume_content:
    st.session_state.resume_content = resume_text

# ---------------- GENERATE ----------------
if st.button("Generate cover letter ✨", key="generate_btn"):
    if not job_title.strip():
        st.warning("Please enter a job title.")
    elif not st.session_state.resume_content.strip():
        st.warning("Please upload or paste your resume.")
    else:
        resume_words = st.session_state.resume_content.split()
        desc_words = (job_description or "").split()

        if len(resume_words) > 600:
            st.info(f"Resume trimmed from {len(resume_words)} to 600 words for model context limits.")
        if len(desc_words) > 350:
            st.info(f"Job description trimmed from {len(desc_words)} to 350 words for model context limits.")

        prompt = generate_cover_letter_prompt(
            job_title.strip(),
            " ".join(desc_words[:350]),
            " ".join(resume_words[:600]),
            current_date=datetime.now().strftime("%B %d, %Y"),
        )

        with st.spinner("Generating your cover letter…"):
            result = query_llama3(prompt)

        if isinstance(result, dict):
            if result.get("ok"):
                st.session_state.cover_letter = (result.get("content") or "").strip()
                st.session_state.generated_title = job_title.strip()
                st.session_state.provider_used = result.get("provider") or "Live"
                st.session_state.is_demo_output = bool(result.get("is_demo"))
                if st.session_state.is_demo_output:
                    st.warning("Showing Demo Mode output because live inference credits are currently unavailable.")
            else:
                st.session_state.cover_letter = ""
                st.error(f"Generation failed: {result.get('error', 'Unknown error')}")
        else:
            raw_text = (result or "").strip()
            if raw_text.lower().startswith(("error:", "api request failed:", "request timed out", "failed to generate")):
                st.session_state.cover_letter = ""
                st.error(f"Generation failed: {raw_text}")
            else:
                st.session_state.cover_letter = raw_text
                st.session_state.generated_title = job_title.strip()
                st.session_state.provider_used = "Legacy"
                st.session_state.is_demo_output = False

st.markdown(
    "<p class='ink-nb'><span>•</span> N.B. Review the cover letter output and regenerate if any errors occurred "
    "before downloading. InkApply can make mistakes.</p>",
    unsafe_allow_html=True,
)

# ---------------- OUTPUT & ANALYTICS ----------------
if st.session_state.cover_letter:
    st.markdown("### Your cover letter")

    word_count = len(st.session_state.cover_letter.split())
    matched, total_kw = compute_jd_overlap(st.session_state.cover_letter, job_description)
    c1, c2, c3 = st.columns(3)
    c1.metric("Word Count", word_count)
    c2.metric("Provider", st.session_state.provider_used or "Live")
    if total_kw > 0:
        c3.metric("JD Keyword Overlap", f"{matched}/{total_kw}")
    else:
        c3.metric("JD Keyword Overlap", "No JD provided")

    st.text_area(
        "Generated cover letter",
        value=st.session_state.cover_letter,
        height=360,
        label_visibility="collapsed",
        key="cover_letter_output",
    )

    col_dl1, col_dl2 = st.columns(2)
    with col_dl1:
        st.download_button(
            "Download TXT",
            st.session_state.cover_letter,
            "cover_letter.txt",
            "text/plain",
            key="dl_txt",
        )
    with col_dl2:
        st.download_button(
            "Download Word (.docx)",
            build_docx(st.session_state.generated_title or "Application", st.session_state.cover_letter),
            "cover_letter.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            key="dl_docx",
        )
