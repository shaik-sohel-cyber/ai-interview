import os
import json
import uuid
import asyncio
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from livekit import api
from livekit.api import LiveKitAPI
from dotenv import load_dotenv, find_dotenv
from resume_parser import parse_resume_to_context
from shadow_report import generate_shadow_report

load_dotenv(find_dotenv(), override=True)

IS_PRODUCTION = os.getenv("IS_PRODUCTION", "False") == "True"

app = FastAPI(title="JobGenesis Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs("data", exist_ok=True)

class ReportRequest(BaseModel):
    room_name: str

@app.post("/api/interview/start")
async def start_interview(pdf: UploadFile = File(None), candidate_name: str = Form("Candidate")):
    if not os.getenv("LIVEKIT_API_KEY") or not os.getenv("LIVEKIT_API_SECRET"):
        raise HTTPException(status_code=500, detail="LiveKit credentials not configured")

    room_name = f"interview-{uuid.uuid4().hex[:8]}"
    participant_identity = f"candidate-{uuid.uuid4().hex[:8]}"
    
    # 1. Parse Resume if uploaded
    resume_context = ""
    if pdf:
        content = await pdf.read()
        resume_context = parse_resume_to_context(content)
    else:
        resume_context = "No resume provided. Ask general software engineering questions."

    # 2. Save context for Agent (to read when it connects)
    resume_summary = resume_context
    if len(resume_summary) > 1024:
        resume_summary = resume_summary[:1020] + "..."

    context_data = {
        "candidate_name": candidate_name,
        "resume_context": resume_context,
    }
    with open(f"data/{room_name}.json", "w") as f:
        json.dump(context_data, f)

    token_metadata = json.dumps(
        {
            "candidate_name": candidate_name,
            "resume_summary": resume_summary,
        }
    )

    # 3. Generate token
    lkapi = LiveKitAPI(
        os.getenv("LIVEKIT_URL", "http://localhost:7880"),
        os.getenv("LIVEKIT_API_KEY"),
        os.getenv("LIVEKIT_API_SECRET")
    )
    
    grant = api.VideoGrants(room=room_name, room_join=True)
    access_token = api.AccessToken(
        os.getenv("LIVEKIT_API_KEY"),
        os.getenv("LIVEKIT_API_SECRET")
    )
    access_token.with_identity(participant_identity)
    access_token.with_name(candidate_name)
    access_token.with_grants(grant)
    access_token.with_metadata(token_metadata)
    
    token = access_token.to_jwt()
    await lkapi.aclose()

    return {
        "token": token,
        "room_name": room_name,
        "participant_identity": participant_identity,
        "url": os.getenv("LIVEKIT_URL")
    }

@app.post("/api/interview/report")
@app.post("/api/interview/report/")
async def get_report(req: ReportRequest):
    report_path = f"data/{req.room_name}_report.json"
    transcript_path = f"data/{req.room_name}_transcript.txt"

    # 1. Return cached report only if it's valid (no error field)
    if os.path.exists(report_path):
        with open(report_path, "r") as f:
            cached = json.load(f)
        if "error" not in cached:
            return cached
        # Stale error report — fall through and regenerate
        print(f"[API] Cached report has error, regenerating for {req.room_name}")
        os.remove(report_path)

    # 2. Need the transcript to (re)generate
    if not os.path.exists(transcript_path):
        raise HTTPException(status_code=404, detail="Session data not found yet")

    with open(transcript_path, "r") as f:
        transcript = f.read()

    report = generate_shadow_report(transcript)
    # Cache for next poll
    with open(report_path, "w") as f:
        json.dump(report, f)

    if "error" in report:
        raise HTTPException(status_code=503, detail=report.get("error", "Report generation failed"))

    return report

@app.get("/api/interview/report")
async def get_report_status():
    return {"status": "report endpoint alive"}

    with open(transcript_path, "r") as f:
        transcript = f.read()

    report = generate_shadow_report(transcript)
    # Cache for next poll
    with open(report_path, "w") as f:
        json.dump(report, f)

    if "error" in report:
        raise HTTPException(status_code=503, detail=report.get("error", "Report generation failed"))

    return report

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
