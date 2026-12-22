# hf_inference.py
import os
import time
from typing import Any, Dict, List
import requests

HF_API_URL = os.getenv("HF_API_URL", "https://router.huggingface.co/v1/chat/completions")
HF_MODEL_ID = os.getenv("HF_MODEL_ID", "meta-llama/Llama-3.1-8B-Instruct")

SYSTEM_PROMPT = (
    "You are a professional career assistant that writes clear, "
    "concise, tailored cover letters based strictly on the provided resume "
    "and job description."
)

DEMO_COVER_LETTER = (
    "Dear Hiring Manager,\n\n"
    "I am writing to apply for this role. With hands-on experience resolving "
    "40+ weekly technical escalations, supporting 500+ live telecommunications sites, "
    "and automating operational reporting with Excel VBA, I bring disciplined "
    "root-cause troubleshooting and clear stakeholder communication.\n\n"
    "I look forward to discussing how my network operations, analytics, and "
    "engineering background can support your team's SLA and reliability goals.\n\n"
    "Sincerely,\nOlalemi Olaoluwakintan Emmanuel"
)


def _post_chat_completions(
    url: str,
    api_key: str,
    model: str,
    prompt: str,
    retries: int = 2,
    timeout: int = 45,
) -> str:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.6,
        "max_tokens": 750,
    }

    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            if resp.status_code in (402, 429):
                detail = resp.text.strip()[:300]
                raise RuntimeError(f"HTTP {resp.status_code} ({url}): {detail}")
            resp.raise_for_status()
            data = resp.json()
            return (data["choices"][0]["message"]["content"] or "").strip()

        except requests.exceptions.Timeout as e:
            last_err = e
            if attempt < retries:
                time.sleep(1.5 * attempt)
                continue

        except requests.exceptions.RequestException as e:
            body = ""
            status = 0
            if getattr(e, "response", None) is not None:
                status = e.response.status_code
                body = f" | body: {e.response.text.strip()[:300]}"
            last_err = RuntimeError(f"{e}{body}")
            if attempt < retries and status >= 500:
                time.sleep(1.5 * attempt)
                continue
            break

    raise RuntimeError(f"Failed for {model}: {last_err}")


def query_llama3(prompt: str, retries: int = 2) -> Dict[str, Any]:
    """
    Returns:
      {"ok": bool, "content": str, "provider": str, "is_demo": bool, "error": str}
    """
    hf_token = (os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACEHUB_API_TOKEN") or "").strip()
    fallback_url = (os.getenv("FALLBACK_API_URL") or "").strip()
    fallback_key = (os.getenv("FALLBACK_API_KEY") or "").strip()
    fallback_model = (os.getenv("FALLBACK_MODEL_ID") or "").strip()
    demo_mode = (os.getenv("INKAPPLY_DEMO_MODE") or "").strip().lower() in ("1", "true", "yes")

    errors: List[str] = []

    if hf_token:
        try:
            text = _post_chat_completions(HF_API_URL, hf_token, HF_MODEL_ID, prompt, retries=retries)
            return {
                "ok": True,
                "content": text,
                "provider": f"Hugging Face ({HF_MODEL_ID})",
                "is_demo": False,
                "error": "",
            }
        except Exception as e:
            errors.append(f"HF failed: {e}")
    else:
        errors.append("HF_TOKEN not set.")

    if fallback_url and fallback_key and fallback_model:
        try:
            text = _post_chat_completions(fallback_url, fallback_key, fallback_model, prompt, retries=retries)
            return {
                "ok": True,
                "content": text,
                "provider": f"Fallback ({fallback_model})",
                "is_demo": False,
                "error": "",
            }
        except Exception as e:
            errors.append(f"Fallback failed: {e}")

    if demo_mode:
        return {
            "ok": True,
            "content": DEMO_COVER_LETTER,
            "provider": "Demo Mode",
            "is_demo": True,
            "error": " | ".join(errors),
        }

    return {
        "ok": False,
        "content": "",
        "provider": "None",
        "is_demo": False,
        "error": " | ".join(errors),
    }
