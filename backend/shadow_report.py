import json
import os
from google import genai

REPORT_PROMPT_TEMPLATE = """
You are an expert technical interviewer evaluator.
Read the following interview transcript and generate a "Shadow Report".
Output ONLY raw valid JSON, without any markdown formatting like ```json or anything else.

The JSON structure must be:
{{
  "confidence_level": "High|Medium|Low",
  "technical_gaps": ["gap 1", "gap 2"],
  "strengths": ["strength 1", "strength 2"],
  "overall_score": <number 1-100>,
  "gaze_confidence_score": <number 1-100, estimate based on any mentions of focus or consistency>,
  "heatmap_data": [
    {{ "subject": "Coding", "value": <number 1-100> }},
    {{ "subject": "System Design", "value": <number 1-100> }},
    {{ "subject": "Communication", "value": <number 1-100> }},
    {{ "subject": "Problem Solving", "value": <number 1-100> }},
    {{ "subject": "Technical Depth", "value": <number 1-100> }}
  ],
  "summary": "Short 2 sentence summary"
}}

Transcript:
{transcript}
"""

EMPTY_REPORT = {
    "confidence_level": "Low",
    "technical_gaps": ["Interview too short to evaluate"],
    "strengths": [],
    "overall_score": 0,
    "gaze_confidence_score": 0,
    "heatmap_data": [
        {"subject": "Coding", "value": 0},
        {"subject": "System Design", "value": 0},
        {"subject": "Communication", "value": 0},
        {"subject": "Problem Solving", "value": 0},
        {"subject": "Technical Depth", "value": 0},
    ],
    "summary": "The interview session was too short or no transcript was available.",
}


def _parse_json(text: str) -> dict:
    """Strip markdown fencing and parse JSON."""
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    if text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return json.loads(text.strip())


def _try_google(prompt: str) -> dict | None:
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return None
    client = genai.Client(api_key=api_key)
    for model in ["gemini-2.0-flash", "gemini-2.0-flash-001", "gemini-2.5-flash"]:
        try:
            response = client.models.generate_content(model=model, contents=prompt)
            result = _parse_json(response.text)
            print(f"[ShadowReport] Generated via Google {model}.")
            return result
        except Exception as e:
            print(f"[ShadowReport] Google {model} failed: {e}")
    return None


def _try_openai(prompt: str) -> dict | None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        import openai
        client = openai.OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1024,
        )
        result = _parse_json(response.choices[0].message.content)
        print("[ShadowReport] Generated via OpenAI gpt-4o-mini.")
        return result
    except Exception as e:
        print(f"[ShadowReport] OpenAI failed: {e}")
    return None


def generate_shadow_report(transcript: str) -> dict:
    """
    Generate a structured JSON evaluation from the interview transcript.
    Tries Google Gemini first, falls back to OpenAI if Gemini fails.
    """
    if not transcript or not transcript.strip():
        print("[ShadowReport] Empty transcript — returning default report.")
        return {**EMPTY_REPORT, "error": "No transcript available"}

    prompt = REPORT_PROMPT_TEMPLATE.format(transcript=transcript)

    result = _try_google(prompt)
    if result:
        return result

    result = _try_openai(prompt)
    if result:
        return result

    print("[ShadowReport] All providers failed.")
    return {
        **EMPTY_REPORT,
        "error": "All providers failed to generate report",
        "summary": "Report generation failed. Please try again.",
    }
