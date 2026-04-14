import importlib.util
import os
import sys
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv(), override=True)

# Ensure local backend modules import correctly when agent is launched from the repo root.
sys.path.insert(0, os.path.dirname(__file__))

import json
import asyncio
import datetime
import numpy as np
from livekit.agents import (
    AutoSubscribe,
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    JobContext,
    JobProcess,
    WorkerOptions,
    cli,
    llm,
)
from livekit.agents.utils import shortuuid
from livekit.agents.voice import Agent, AgentSession
from livekit.agents.voice.events import ConversationItemAddedEvent
import livekit.plugins.cartesia as cartesia
import livekit.plugins.deepgram as deepgram
import livekit.plugins.google as google
import livekit.plugins.silero as silero_vad
import silero_tts as silero
import livekit.plugins.openai as lk_openai
import livekit.plugins.groq as lk_groq
from shadow_report import generate_shadow_report

IS_PRODUCTION = os.getenv("IS_PRODUCTION", "False").strip().lower() == "true"

# ---------------------------------------------------------------------------
# LLM Provider cascade — first one to succeed wins.
# Priority: Groq (fastest/free) → OpenAI GPT-4o → Gemini (multiple fallbacks)
# ---------------------------------------------------------------------------
def build_llm_candidates() -> list[tuple[str, llm.LLM]]:
    candidates = []

    groq_key = os.getenv("GROQ_API_KEY")
    if groq_key:
        candidates += [
            ("Groq llama-3.1-8b",     lk_groq.LLM(model="llama-3.1-8b-instant",     api_key=groq_key)),
            ("Groq mixtral-8x7b",     lk_groq.LLM(model="mixtral-8x7b-32768",       api_key=groq_key)),
            ("Groq gemma2-9b",        lk_groq.LLM(model="gemma2-9b-it",             api_key=groq_key)),
            ("Groq llama-3.3-70b",    lk_groq.LLM(model="llama-3.3-70b-versatile",  api_key=groq_key)),
        ]

    openrouter_key = os.getenv("OPENROUTER_API_KEY")
    if openrouter_key:
        candidates.append(
            (
                "OpenRouter Claude 3.5 Haiku",
                lk_openai.LLM(
                    model="anthropic/claude-3-5-haiku",
                    api_key=openrouter_key,
                    base_url="https://openrouter.ai/api/v1",
                ),
            )
        )

    openai_key = os.getenv("OPENAI_API_KEY")
    if openai_key:
        candidates += [
            ("OpenAI gpt-4o-mini",    lk_openai.LLM(model="gpt-4o-mini",            api_key=openai_key)),
            ("OpenAI gpt-4o",         lk_openai.LLM(model="gpt-4o",                 api_key=openai_key)),
        ]

    google_key = os.getenv("GOOGLE_API_KEY")
    if google_key:
        candidates += [
            ("Gemini 2.0 Flash Lite", google.LLM(model="gemini-2.0-flash-lite",     api_key=google_key)),
            ("Gemini 2.0 Flash",      google.LLM(model="gemini-2.0-flash",          api_key=google_key)),
            ("Gemini 2.0 Flash 001",  google.LLM(model="gemini-2.0-flash-001",      api_key=google_key)),
            ("Gemini 2.5 Flash",      google.LLM(model="gemini-2.5-flash",          api_key=google_key)),
            ("Gemini Flash Latest",   google.LLM(model="gemini-flash-latest",       api_key=google_key)),
        ]

    return candidates


def is_recoverable_tts_error(exc: Exception) -> bool:
    if isinstance(exc, (APIConnectionError, APITimeoutError)):
        return True

    if isinstance(exc, APIStatusError):
        if exc.status_code in {400, 401, 402, 404, 429, 499}:
            return True

    message = str(exc).upper()
    return any(
        token in message
        for token in [
            "402",
            "404",
            "429",
            "401",
            "400",
            "NOT_FOUND",
            "RESOURCE_EXHAUSTED",
            "INVALID RESPONSE STATUS",
            "QUOTA",
            "INSUFFICIENT_QUOTA",
            "TTS",
        ]
    )


def build_tts_candidates() -> list[tuple[str, object]]:
    candidates = []

    cartesia_key = os.getenv("CARTESIA_API_KEY")
    if IS_PRODUCTION and cartesia_key:
        candidates.append(
            (
                "Cartesia TTS",
                cartesia.TTS(
                    api_key=cartesia_key,
                    voice="british-entrepreneur",
                    text_pacing=True,
                ),
            )
        )

    try:
        candidates.append(("Silero Local TTS", silero.TTS()))
    except Exception as e:
        print(f"[Agent] Warning: local Silero TTS unavailable: {e}")

    if IS_PRODUCTION and not cartesia_key:
        print("[Agent] Warning: IS_PRODUCTION=True but CARTESIA_API_KEY is missing; falling back to local Silero TTS.")

    return candidates


def format_code_context(code: str, file_name: str, sender: str, timestamp: str) -> str:
    if not code:
        return ""

    snippet = code.strip()
    if len(snippet) > 1200:
        snippet = snippet[:1200] + "\n... [truncated]"

    return (
        f"Latest shared workspace code update from {sender} ({file_name}) at {timestamp}:\n"
        "```\n"
        f"{snippet}\n"
        "```"
    )


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero_vad.VAD.load()
    # Defer local TTS model loading until the first request to avoid job init timeouts.
    # Coqui TTS can take longer than the process startup timeout when prewarming.
    print("[Agent] Info: Skipping TTS prewarm to avoid startup initialization delays.")


async def entrypoint(ctx: JobContext):
    print(f"[Agent] Job started for room: {ctx.room.name}")

    room_name = ctx.room.name
    context_file = f"data/{room_name}.json"

    candidate_name = "Candidate"
    resume_text = "No resume provided."
    if ctx.room.metadata:
        try:
            metadata = json.loads(ctx.room.metadata)
            candidate_name = metadata.get("candidate_name", candidate_name)
            resume_text = metadata.get("resume_summary", resume_text)
            print(f"[Agent] Loaded room metadata for: {candidate_name}")
        except Exception:
            pass

    if os.path.exists(context_file):
        with open(context_file, "r") as f:
            data = json.load(f)
            candidate_name = data.get("candidate_name", candidate_name)
            resume_text = data.get("resume_context", resume_text)
        print(f"[Agent] Loaded context for: {candidate_name}")

    system_instructions = (
        "You are an expert technical interviewer for JobGenesis. "
        f"You are interviewing {candidate_name}. "
        f"Their resume details are: {resume_text}\n\n"
        "INSTRUCTIONS:\n"
        "1. Ask challenging but fair technical questions based on their resume.\n"
        "2. If a GitHub repository or project is present, ask specific questions about that project, its architecture, implementation details, tradeoffs, and testing.\n"
        "3. Adapt dynamically to their answers.\n"
        "4. Speak concisely. Do NOT give long conversational monologues.\n"
        "5. Be professional but highly technical.\n\n"
        "LATENCY STRATEGY:\n"
        "If you need more than 1 second to process a complex technical answer, start "
        "your response with a short filler like 'Interesting point,' or 'Right.' "
        "to maintain engagement while the rest of your response is being generated."
    )

    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    print(f"[Agent] Connected to room: {room_name}")

    @ctx.room.on("participant_connected")
    def on_participant_connected(participant):
        print(f"[Agent] Participant connected: {participant.identity}")

    @ctx.room.on("track_subscribed")
    def on_track_subscribed(track, publication, participant):
        print(f"[Agent] Track subscribed: {track.kind} from {participant.identity}")

    llm_candidates = build_llm_candidates()
    tts_candidates = build_tts_candidates()

    if not llm_candidates:
        print("[Agent] FATAL: No API keys found. Cannot start interview.")
        return

    if not tts_candidates:
        print("[Agent] FATAL: No TTS providers configured. Add CARTESIA_API_KEY or install pyttsx3 for local fallback.")
        return

    # Shared workspace code snapshot that can be injected into the LLM instructions.
    latest_code_snapshot: str | None = None
    latest_code_sender = "unknown"
    latest_code_file = "shared_workspace"
    latest_code_timestamp = datetime.datetime.utcnow().isoformat()
    agent: Agent | None = None

    async def update_agent_instructions_with_code() -> None:
        if agent is None or not latest_code_snapshot:
            return

        try:
            await agent.update_instructions(
                system_instructions
                + "\n\n"
                + format_code_context(
                    latest_code_snapshot,
                    latest_code_file,
                    latest_code_sender,
                    latest_code_timestamp,
                )
            )
            print("[Agent] Updated instructions with latest shared workspace code.")
        except Exception as e:
            print(f"[Agent] Warning: failed to refresh agent instructions with code context: {e}")

    @ctx.room.on("data_received")
    def on_data_received(data_packet):
        nonlocal latest_code_snapshot, latest_code_sender, latest_code_file, latest_code_timestamp

        if data_packet.topic != "code_update":
            return

        try:
            payload = json.loads(data_packet.data.decode("utf-8"))
        except Exception:
            print("[Agent] Warning: received data_received packet that is not valid JSON.")
            return

        if payload.get("type") != "code_update":
            return

        latest_code_snapshot = payload.get("code", "")
        latest_code_file = payload.get("file", "shared_workspace")
        latest_code_sender = payload.get("sender") or (
            data_packet.participant.identity if data_packet.participant else "unknown"
        )
        latest_code_timestamp = payload.get("timestamp") or datetime.datetime.utcnow().isoformat()

        os.makedirs("data", exist_ok=True)
        try:
            with open(f"data/{room_name}_code.json", "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "sender": latest_code_sender,
                        "timestamp": latest_code_timestamp,
                        "file": latest_code_file,
                        "code": latest_code_snapshot,
                    },
                    f,
                    indent=2,
                )
        except Exception as e:
            print(f"[Agent] Warning: failed to persist shared code update: {e}")

        print(
            f"[Agent] Shared code update received from {latest_code_sender} ({latest_code_file}) at {latest_code_timestamp}."
        )

        if agent is not None:
            asyncio.create_task(update_agent_instructions_with_code())

    # Try each LLM provider and TTS combo until one succeeds
    session = None
    selected_llm_label = None
    selected_llm_instance = None
    selected_tts_label = None
    def is_recoverable_llm_error(exc: Exception) -> bool:
        if isinstance(exc, APIStatusError) and exc.status_code == 429:
            return True

        message = str(exc).upper()
        return any(token in message for token in ["QUOTA", "INSUFFICIENT_QUOTA", "RESOURCE_EXHAUSTED"])

    for label, llm_instance in llm_candidates:
        for tts_label, tts_instance in tts_candidates:
            try:
                print(f"[Agent] Trying provider: {label} with TTS: {tts_label}")
                agent = Agent(
                    instructions=system_instructions,
                    stt=deepgram.STT(),
                    llm=llm_instance,
                    tts=tts_instance,
                    vad=ctx.proc.userdata["vad"],
                )
                session = AgentSession()
                await session.start(agent, room=ctx.room)
                if latest_code_snapshot:
                    await update_agent_instructions_with_code()
                selected_llm_label = label
                selected_llm_instance = llm_instance
                selected_tts_label = tts_label
                print(f"[Agent] ✓ Session started with: {label} + {tts_label}")
                break
            except Exception as e:
                err_str = str(e)
                print(f"[Agent] ✗ {label} + {tts_label} failed: {type(e).__name__}: {err_str[:100]}")
                if session:
                    try:
                        session.shutdown()
                    except Exception:
                        pass
                    session = None
                if is_recoverable_llm_error(e):
                    print(f"[Agent] Skipping {label} due to recoverable LLM quota/API error.")
                    break
                if is_recoverable_tts_error(e):
                    print(f"[Agent] Skipping {label} + {tts_label} due to recoverable TTS/API error.")
                    continue
                raise
        if session:
            break

    if not session:
        print("[Agent] FATAL: All providers failed. Cannot start interview.")
        return

    async def publish_prompt(prompt_text: str, file_name: str = "prompt") -> None:
        try:
            payload = {
                "type": "code_update",
                "code": prompt_text,
                "file": file_name,
                "timestamp": datetime.datetime.utcnow().isoformat(),
                "sender": "Interviewer",
                "kind": "prompt",
            }
            # publish via the Room's local participant so clients subscribed to `code_update` receive it
            try:
                await ctx.room.local_participant.publish_data(
                    json.dumps(payload), reliable=True, topic="code_update"
                )
                print(f"[Agent] Published prompt to room {room_name}")
            except Exception as e:
                print(f"[Agent] Warning: failed to publish prompt to room {room_name}: {e}")
        except Exception as e:
            print(f"[Agent] Error preparing prompt payload: {e}")

    # Send a starter coding prompt into the shared workspace so the candidate sees it in the editor.
    starter_prompt = (
        "// Problem: Two Sum (TypeScript)\n"
        "// Given an array of integers `nums` and an integer `target`, return indices of the two numbers such that they add up to `target`.\n"
        "// Implement `twoSum(nums: number[], target: number): number[]` with O(n) time complexity.\n\n"
        "function twoSum(nums: number[], target: number): number[] {\n"
        "  // Your implementation here\n"
        "  return [];\n"
        "}\n"
    )

    # publish prompt asynchronously (don't block agent startup)
    try:
        asyncio.create_task(publish_prompt(starter_prompt))
    except Exception as e:
        print(f"[Agent] Warning: could not schedule prompt publish: {e}")

    transcript = []

    @session.on("conversation_item_added")
    def on_conversation_item(event: ConversationItemAddedEvent):
        item = event.item
        if not hasattr(item, "role"):
            return
        content = item.content
        if isinstance(content, list):
            text = " ".join(
                c.text if hasattr(c, "text") else str(c)
                for c in content if c is not None
            )
        else:
            text = str(content) if content else ""

        if not text.strip():
            return

        if item.role == "user":
            transcript.append(f"Candidate: {text}")
            print(f"[Transcript] Candidate: {text[:80]}")
        elif item.role == "assistant":
            transcript.append(f"Interviewer: {text}")
            print(f"[Transcript] Interviewer: {text[:80]}")

    @ctx.room.on("participant_disconnected")
    def on_participant_disconnected(participant):
        print(f"[Agent] {participant.identity} left. Saving transcript...")
        os.makedirs("data", exist_ok=True)
        transcript_text = "\n".join(transcript)
        with open(f"data/{room_name}_transcript.txt", "w") as f:
            f.write(transcript_text)

        print(f"[Agent] Triggering Shadow Report for {room_name}...")
        try:
            report = generate_shadow_report(transcript_text)
            with open(f"data/{room_name}_report.json", "w") as f:
                json.dump(report, f)
            print("[Agent] Shadow Report saved.")
        except Exception as e:
            print(f"[Agent] Shadow report error: {e}")

    print("[Agent] Greeting candidate...")
    await asyncio.sleep(1)
    try:
        await session.say(
            f"Hello {candidate_name}, I am your JobGenesis AI interviewer. "
            "I've reviewed your resume. Let's get started. Are you ready?",
            allow_interruptions=True
        )
    except Exception as e:
        err_str = str(e)
        print(f"[Agent] Greeting failed: {type(e).__name__}: {err_str[:200]}")
        if is_recoverable_tts_error(e):
            fallback = None
            if IS_PRODUCTION and selected_tts_label != "Cartesia TTS" and os.getenv("CARTESIA_API_KEY"):
                print("[Agent] Falling back to Cartesia TTS due to TTS error.")
                fallback = cartesia.TTS(
                    api_key=os.getenv("CARTESIA_API_KEY"),
                    voice="british-entrepreneur",
                    text_pacing=True,
                )
                fallback_label = "Cartesia TTS"
            elif selected_tts_label != "Silero Local TTS":
                print("[Agent] Falling back to Silero Local TTS due to TTS error.")
                try:
                    fallback = silero.TTS()
                    fallback_label = "Silero Local TTS"
                except Exception as ex:
                    print(f"[Agent] Local Silero fallback unavailable: {ex}")
                    fallback = None
            else:
                fallback = None

            if fallback is not None:
                try:
                    session.shutdown()
                except Exception:
                    pass
                session = AgentSession()
                agent = Agent(
                    instructions=system_instructions,
                    stt=deepgram.STT(),
                    llm=selected_llm_instance,
                    tts=fallback,
                    vad=ctx.proc.userdata["vad"],
                )
                await session.start(agent, room=ctx.room)
                print(f"[Agent] ✓ Restarted session with {fallback_label}")
                await session.say(
                    f"Hello {candidate_name}, I am your JobGenesis AI interviewer. "
                    "I've reviewed your resume. Let's get started. Are you ready?",
                    allow_interruptions=True
                )
                return
        raise


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm))
