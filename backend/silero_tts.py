import asyncio
import importlib
import importlib.util
import os
import platform
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from livekit.agents.tts import ChunkedStream, TTS as BaseTTS, TTSCapabilities
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from livekit.agents.utils import shortuuid

MODEL_CACHE_DIR = Path(os.getenv("SILERO_MODEL_DIR", Path.home() / ".cache" / "silero_tts"))
MODEL_CACHE_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_SAMPLE_RATE = 24000
SILERO_REPO = "snakers4/silero-models"
SILERO_MODEL = "silero_tts"
SILERO_SPEAKER = os.getenv("SILERO_SPEAKER", "lj")
COQUI_MODEL_NAME = os.getenv("COQUI_TTS_MODEL", "tts_models/en/ljspeech/fast_pitch")
COQUI_SPEECH_SPEED = float(os.getenv("COQUI_SPEECH_SPEED", "0.95"))
COMMON_ESPEAK_PATHS = [
    Path("C:/Program Files/eSpeak NG"),
    Path("C:/Program Files (x86)/eSpeak NG"),
    Path("C:/Program Files/eSpeak"),
    Path("C:/Program Files (x86)/eSpeak"),
]

_cached_model = None
_cached_coqui_tts = None
_cached_coqui_sample_rate = None


def _torch_available() -> bool:
    spec = importlib.util.find_spec("torch")
    if spec is None:
        return False

    torch = importlib.import_module("torch")
    return hasattr(torch, "hub")


def _add_espeak_to_path() -> None:
    current_paths = {p.strip().lower() for p in os.environ.get("PATH", "").split(os.pathsep) if p}
    for candidate in COMMON_ESPEAK_PATHS:
        if candidate.exists():
            candidate_str = str(candidate)
            if candidate_str.lower() not in current_paths:
                os.environ["PATH"] = candidate_str + os.pathsep + os.environ.get("PATH", "")
                current_paths.add(candidate_str.lower())


def _find_espeak_executable() -> str | None:
    _add_espeak_to_path()
    for exe in ("espeak-ng", "espeak"):
        path = shutil.which(exe)
        if path:
            return path
    return None


def _espeak_available() -> bool:
    espeak_path = _find_espeak_executable()
    if not espeak_path:
        return False

    os.environ.setdefault("PHONEMIZER_ESPEAK_PATH", espeak_path)
    return True


def _coqui_available() -> bool:
    if importlib.util.find_spec("TTS") is None:
        return False
    _add_espeak_to_path()
    return True


def _windows_sapi_available() -> bool:
    return platform.system() == "Windows"


def _load_silero_model():
    global _cached_model
    if _cached_model is not None:
        return _cached_model

    torch = importlib.import_module("torch")
    try:
        model = torch.hub.load(
            SILERO_REPO,
            SILERO_MODEL,
            language="en",
            speaker=SILERO_SPEAKER,
            trust_repo=True,
        )
    except Exception as exc:
        raise RuntimeError(
            "Unable to download or initialize the Silero TTS model. "
            "Check internet connectivity and torch installation."
        ) from exc

    model.eval()
    _cached_model = model
    return model


def _load_coqui_model():
    global _cached_coqui_tts, _cached_coqui_sample_rate
    if _cached_coqui_tts is not None:
        return _cached_coqui_tts, _cached_coqui_sample_rate

    _add_espeak_to_path()
    from TTS.api import TTS as CoquiTTS

    print(f"[silero.TTS] Loading Coqui model {COQUI_MODEL_NAME} at speed={COQUI_SPEECH_SPEED}")
    coqui = CoquiTTS(model_name=COQUI_MODEL_NAME, progress_bar=False, gpu=False)
    sample_rate = getattr(coqui, "output_sample_rate", None)
    if sample_rate is None and hasattr(coqui, "synthesizer"):
        sample_rate = getattr(coqui.synthesizer, "output_sample_rate", None)
    if sample_rate is None:
        sample_rate = DEFAULT_SAMPLE_RATE

    _cached_coqui_tts = coqui
    _cached_coqui_sample_rate = sample_rate
    return _cached_coqui_tts, _cached_coqui_sample_rate


def _download_silero_model() -> None:
    if not _torch_available():
        raise RuntimeError("Torch is required for silero.TTS local synthesis")

    _load_silero_model()


class TTS(BaseTTS):
    def __init__(self, *, sample_rate: int = DEFAULT_SAMPLE_RATE, voice: str | None = None) -> None:
        super().__init__(
            capabilities=TTSCapabilities(streaming=False, aligned_transcript=False),
            sample_rate=sample_rate,
            num_channels=1,
        )
        self._voice = voice or SILERO_SPEAKER
        self._model_ready = False
        self._use_coqui = _coqui_available() and _espeak_available()
        self._use_pyttsx3 = importlib.util.find_spec("pyttsx3") is not None
        self._use_windows_sapi = _windows_sapi_available()
        self._use_torch = _torch_available()
        self._use_silent = not (self._use_coqui or self._use_pyttsx3 or self._use_torch or self._use_windows_sapi)

        if self._use_silent:
            print(
                "[silero.TTS] Warning: No local audio engine is available. "
                "Falling back to silent local TTS. Install TTS, torch, pyttsx3, or run on Windows for built-in SAPI support."
            )
        elif self._use_coqui:
            print("[silero.TTS] Info: Using Coqui TTS neural voice fallback.")
        elif self._use_pyttsx3:
            print("[silero.TTS] Info: Using pyttsx3 fallback for faster local TTS.")
        elif self._use_torch:
            print("[silero.TTS] Info: Using Silero local TTS model.")
        elif self._use_windows_sapi:
            print("[silero.TTS] Info: Using Windows SAPI fallback for local TTS.")

    @property
    def model(self) -> str:
        if self._use_coqui:
            return "coqui-local"
        if self._use_pyttsx3:
            return "pyttsx3-local"
        if self._use_torch:
            return "silero-local"
        if self._use_windows_sapi:
            return "windows-sapi-local"
        return "silent-local"

    @property
    def provider(self) -> str:
        if self._use_coqui:
            return "coqui"
        if self._use_pyttsx3:
            return "pyttsx3"
        if self._use_torch:
            return "silero"
        if self._use_windows_sapi:
            return "sapi"
        return "silent"

    async def aclose(self) -> None:
        return None

    def prewarm(self) -> None:
        if self._use_coqui or self._use_torch:
            self._ensure_model_ready()

    def synthesize(self, text: str, *, conn_options=DEFAULT_API_CONNECT_OPTIONS) -> "SileroChunkedStream":
        return SileroChunkedStream(tts=self, input_text=text, conn_options=conn_options)

    def _ensure_model_ready(self) -> None:
        if self._model_ready:
            return
        if self._use_coqui:
            try:
                _load_coqui_model()
                self._model_ready = True
                return
            except Exception as exc:
                print(f"[silero.TTS] Warning: Coqui TTS init failed: {exc}. Falling back to another local TTS engine.")
                self._use_coqui = False

        if self._use_pyttsx3:
            self._model_ready = True
            return

        if self._use_torch:
            try:
                _download_silero_model()
                self._model_ready = True
                return
            except Exception as exc:
                print(f"[silero.TTS] Warning: Silero TTS init failed: {exc}. Falling back to another local TTS engine.")
                self._use_torch = False

        if self._use_windows_sapi:
            self._model_ready = True
            return

        self._use_silent = True
        self._model_ready = True

    def _generate_audio_bytes(self, text: str) -> bytes:
        if self._use_coqui:
            tts, sample_rate = _load_coqui_model()
            output = tts.tts(text, speed=COQUI_SPEECH_SPEED)
            sample_rate = getattr(tts, "output_sample_rate", sample_rate)

            if isinstance(output, tuple) and len(output) == 2:
                audio, sample_rate = output
            elif isinstance(output, list):
                if not output:
                    raise RuntimeError("Coqui TTS returned empty audio output.")
                audio = np.asarray(output, dtype=np.float32)
            else:
                audio = np.asarray(output, dtype=np.float32)

            if isinstance(audio, np.ndarray) and audio.ndim > 1:
                audio = audio[:, 0]

            audio = np.asarray(audio, dtype=np.float32)
            if np.max(np.abs(audio)) <= 1.0:
                audio = np.clip(audio, -1.0, 1.0)
                audio = (audio * 32767.0).astype(np.int16)
            else:
                audio = audio.astype(np.int16)

            if sample_rate != self.sample_rate:
                new_len = int(len(audio) * self.sample_rate / sample_rate)
                audio = np.interp(
                    np.linspace(0, len(audio) - 1, new_len, dtype=np.float64),
                    np.arange(len(audio), dtype=np.float64),
                    audio.astype(np.float64),
                ).astype(np.int16)

            audio_bytes = audio.tobytes()
            print(f"[silero.TTS] Generated Coqui PCM audio: {len(audio_bytes)} bytes, sample_rate={sample_rate}")
            return audio_bytes
        elif self._use_pyttsx3:
            try:
                import pyttsx3
            except ModuleNotFoundError as exc:
                raise RuntimeError("pyttsx3 is required for fallback local TTS") from exc

            engine = pyttsx3.init()
            rate = engine.getProperty("rate")
            engine.setProperty("rate", int(rate * 0.95))
            if self._voice:
                voices = engine.getProperty("voices")
                for voice in voices:
                    if self._voice.lower() in voice.name.lower() or self._voice.lower() in voice.id.lower():
                        engine.setProperty("voice", voice.id)
                        break

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_file:
                tmp_path = tmp_file.name

            try:
                engine.save_to_file(text, tmp_path)
                engine.runAndWait()
                with wave.open(tmp_path, "rb") as wf:
                    sample_rate = wf.getframerate()
                    num_channels = wf.getnchannels()
                    sampwidth = wf.getsampwidth()
                    raw_data = wf.readframes(wf.getnframes())

                dtype = {1: np.uint8, 2: np.int16}.get(sampwidth)
                if dtype is None:
                    raise RuntimeError(f"Unsupported sample width: {sampwidth}")

                audio = np.frombuffer(raw_data, dtype=dtype)
                if num_channels > 1:
                    audio = audio.reshape(-1, num_channels).mean(axis=1)

                if sample_rate != self.sample_rate:
                    new_len = int(len(audio) * self.sample_rate / sample_rate)
                    audio = np.interp(
                        np.linspace(0, len(audio) - 1, new_len, dtype=np.float64),
                        np.arange(len(audio), dtype=np.float64),
                        audio.astype(np.float64),
                    ).astype(np.int16)

                if sampwidth == 1:
                    audio = ((audio.astype(np.int16) - 128) << 8).astype(np.int16)

                return audio.tobytes()
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
        elif self._use_torch:
            import torch

            model = _load_silero_model()
            try:
                with torch.no_grad():
                    audio = model.apply_tts(
                        texts=[text],
                        speaker=self._voice,
                        sample_rate=self.sample_rate,
                    )
            except Exception as exc:
                raise RuntimeError("Silero TTS model failed to synthesize audio") from exc

            if hasattr(audio, "cpu"):
                audio = audio.cpu()

            if isinstance(audio, torch.Tensor):
                audio = audio.detach().numpy()

            if isinstance(audio, list):
                audio = audio[0]

            if isinstance(audio, np.ndarray) and audio.ndim > 1:
                audio = audio[0]

            audio = np.asarray(audio, dtype=np.float32)
            audio = np.clip(audio, -1.0, 1.0)
            pcm_data = (audio * 32767.0).astype(np.int16)
            audio_bytes = pcm_data.tobytes()
            print(f"[silero.TTS] Generated Silero PCM audio: {len(audio_bytes)} bytes, sample_rate={self.sample_rate}")
            return audio_bytes
        elif self._use_windows_sapi:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_file:
                tmp_path = tmp_file.name

            escaped_text = text.replace("'", "''")
            script = (
                "$speak = New-Object -ComObject SAPI.SpVoice; "
                "$speak.Rate = 1; "
                "$stream = New-Object -ComObject SAPI.SpFileStream; "
                f"$stream.Open('{tmp_path}', 3, $true); "
                "$speak.AudioOutputStream = $stream; "
                f"$speak.Speak('{escaped_text}'); "
                "$stream.Close();"
            )

            subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], check=True)

            with wave.open(tmp_path, "rb") as wf:
                sample_rate = wf.getframerate()
                num_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                raw_data = wf.readframes(wf.getnframes())

            try:
                dtype = {1: np.uint8, 2: np.int16}.get(sampwidth)
                if dtype is None:
                    raise RuntimeError(f"Unsupported sample width: {sampwidth}")

                audio = np.frombuffer(raw_data, dtype=dtype)
                if num_channels > 1:
                    audio = audio.reshape(-1, num_channels).mean(axis=1)

                if sample_rate != self.sample_rate:
                    new_len = int(len(audio) * self.sample_rate / sample_rate)
                    audio = np.interp(
                        np.linspace(0, len(audio) - 1, new_len, dtype=np.float64),
                        np.arange(len(audio), dtype=np.float64),
                        audio.astype(np.float64),
                    ).astype(np.int16)

                if sampwidth == 1:
                    audio = ((audio.astype(np.int16) - 128) << 8).astype(np.int16)

                return audio.tobytes()
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        duration_seconds = max(0.2, min(1.0, len(text) * 0.02))
        num_samples = int(self.sample_rate * duration_seconds)
        silent_audio = np.zeros(num_samples, dtype=np.int16)
        return silent_audio.tobytes()


class SileroChunkedStream(ChunkedStream):
    async def _run(self, output_emitter):
        output_emitter.initialize(
            request_id=shortuuid(),
            sample_rate=self._tts.sample_rate,
            num_channels=self._tts.num_channels,
            mime_type="audio/pcm",
        )
        audio_bytes = await asyncio.to_thread(self._tts._generate_audio_bytes, self._input_text)
        if not audio_bytes:
            raise RuntimeError("Generated audio bytes are empty")
        print(f"[silero.TTS] Pushing {len(audio_bytes)} bytes to AudioEmitter at {self._tts.sample_rate}Hz")
        output_emitter.push(audio_bytes)
        output_emitter.flush()
