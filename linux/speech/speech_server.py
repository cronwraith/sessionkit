#!/usr/bin/env python3
"""The Linux speech server: what the kit asks of mlx-audio, served from the CPU.

On a Mac the kit's ears, mouth and phone bridge talk to mlx-audio's server on
127.0.0.1:8890, and mlx-audio runs only on Apple silicon. This server answers
the same requests with ONNX models, so the family packages need no change:

  GET  /                          a JSON line saying what this is
  GET  /openapi.json              lists the three audio routes. sessionvoice
                                  (ears/speech.py identify()) adopts a server on
                                  :8890 that lists all three, and starts nothing
  GET  /v1/models                 200: the installer's and the doctor's probe
  GET  /health                    which models are loaded, and where from
  POST /v1/audio/transcriptions   multipart `file` + `model` -> {"text": ...}
                                  Parakeet TDT 0.6b v3 (onnx-asr). A WAV is read
                                  here; anything else goes through ffmpeg
  POST /v1/audio/speech           JSON {model, input, voice, response_format,
                                  speed, lang_code}. `pcm` is a STREAM of s16le
                                  mono 24 kHz, one sentence at a time (the mouth
                                  plays it as it arrives); `wav` is one whole
                                  file (the phone asks for that). Kokoro-82M
                                  v1.0 (kokoro-onnx), the kit's own voice names
  GET  /v1/audio/voices           the voice names, from the local voice file
  POST /v1/audio/separations      501: not on Linux

Not served, and answered 501 so the caller says so plainly: voice clones (a
request with `ref_audio`) and source separation. Both are opt-in on the Mac.

It listens on 127.0.0.1 only, reads its models from disk (linux/speech/MODELS,
fetched by fetch-models.sh) and never downloads anything itself.

Run by the Linux installer under the supervisor, in its own venv
(linux/speech/requirements.txt). By hand:

  speech_server.py [--host 127.0.0.1] [--port 8890] [--models DIR] [--no-preload]

The installer's job also passes `--stands-in-for mlx_audio.server`, which this
program ignores. It is there to be read in the job's plist: sessionvoice looks
for a loaded job whose arguments name mlx_audio.server, and when it finds one
whose port is not answering it refuses to install a second server (which on
Linux would be the Apple-only one) and names this job instead.

Environment: SESSIONKIT_SPEECH_HOME (default ~/.local/share/sessionkit-linux/speech;
the models are in its `models` folder), SESSIONKIT_SPEECH_THREADS (CPU threads per
model; default: onnxruntime's own choice).
"""

from __future__ import annotations

import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np
import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import (
    JSONResponse,
    PlainTextResponse,
    Response,
    StreamingResponse,
)
from starlette.routing import Route

HOME = Path(
    os.environ.get("SESSIONKIT_SPEECH_HOME")
    or Path.home() / ".local/share/sessionkit-linux/speech"
)
MODELS_DIR = HOME / "models"

#: The model ids the kit's clients send by default. Any other id is served by
#: the same two engines: the route decides, not the name.
STT_MODEL_ID = "mlx-community/parakeet-tdt-0.6b-v3"
TTS_MODEL_ID = "mlx-community/Kokoro-82M-bf16"

#: What Kokoro renders at, and what the mouth expects of `pcm`.
RATE = 24000
#: What the transcriber is given.
STT_RATE = 16000
#: Sample rates onnx-asr resamples itself; anything else goes through ffmpeg.
STT_RATES = (8000, 11025, 16000, 22050, 24000, 32000, 44100, 48000)
#: A clip longer than this is cut at quiet points and read piece by piece.
STT_MAX_S = 30.0
#: How far back from a cut the quietest point is looked for.
STT_CUT_SEARCH_S = 8.0
#: A clip shorter than this holds no speech.
STT_MIN_S = 0.01
#: The largest upload read, in bytes.
MAX_UPLOAD = 512 * 1024 * 1024

#: Kokoro's language letter (a voice name's first letter, or `lang_code`) -> the
#: espeak-ng language kokoro-onnx phonemizes with.
LANGS = {
    "a": "en-us",
    "b": "en-gb",
    "e": "es",
    "f": "fr-fr",
    "h": "hi",
    "i": "it",
    "p": "pt-br",
    "j": "ja",
    "z": "cmn",
}
DEFAULT_VOICE = "af_sky"

_stt = None
_tts = None
_stt_load = threading.Lock()
_tts_load = threading.Lock()
# one inference at a time per engine: the models are already using every core
_stt_run = threading.Lock()
_tts_run = threading.Lock()
_load_errors: dict[str, str] = {}


def log(text: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} speech: {text}", file=sys.stderr, flush=True)


class NotInstalled(RuntimeError):
    """A model file is not on disk. The server never fetches one itself."""


def _session_options():
    threads = os.environ.get("SESSIONKIT_SPEECH_THREADS", "").strip()
    if not threads.isdigit() or int(threads) < 1:
        return None
    import onnxruntime

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = int(threads)
    return options


def stt():
    """The transcriber, loaded once."""
    global _stt
    with _stt_load:
        if _stt is None:
            folder = MODELS_DIR / "parakeet-tdt-0.6b-v3"
            if not (folder / "encoder-model.int8.onnx").is_file():
                raise NotInstalled(f"no Parakeet model in {folder}: run linux/speech/fetch-models.sh")
            import onnx_asr

            started = time.monotonic()
            _stt = onnx_asr.load_model(
                "nemo-parakeet-tdt-0.6b-v3",
                str(folder),
                quantization="int8",
                sess_options=_session_options(),
            )
            log(f"speech in ready: Parakeet TDT 0.6b v3 int8, loaded in {time.monotonic() - started:.1f}s")
        return _stt


def tts():
    """The voice, loaded once."""
    global _tts
    with _tts_load:
        if _tts is None:
            model = MODELS_DIR / "kokoro" / "kokoro-v1.0.onnx"
            voices = MODELS_DIR / "kokoro" / "voices-v1.0.bin"
            if not (model.is_file() and voices.is_file()):
                raise NotInstalled(f"no Kokoro model in {model.parent}: run linux/speech/fetch-models.sh")
            from kokoro_onnx import Kokoro

            started = time.monotonic()
            options = _session_options()
            if options is None:
                _tts = Kokoro(str(model), str(voices))
            else:
                import onnxruntime

                session = onnxruntime.InferenceSession(
                    str(model), sess_options=options, providers=["CPUExecutionProvider"]
                )
                _tts = Kokoro.from_session(session, str(voices))
            log(f"speech out ready: Kokoro-82M v1.0, {len(_tts.get_voices())} voices, "
                f"loaded in {time.monotonic() - started:.1f}s")
        return _tts


def preload() -> None:
    """Load both models in the background, so the first request does not wait
    for them. A model that is not on disk is logged, and its route answers 503."""
    for name, load in (("stt", stt), ("tts", tts)):
        try:
            load()
        except Exception as error:  # noqa: BLE001 - logged, and said again per request
            _load_errors[name] = str(error)
            log(f"{name} did not load: {error}")


def error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


# --- the small routes -----------------------------------------------------------


async def root(request: Request) -> JSONResponse:
    return JSONResponse({
        "message": "Session Kit speech server for Linux (ONNX on the CPU): "
                   "mlx-audio's audio routes, served by Parakeet and Kokoro",
        "docs": "/openapi.json",
    })


async def openapi(request: Request) -> JSONResponse:
    return JSONResponse({
        "openapi": "3.1.0",
        "info": {"title": "sessionkit-speech-linux", "version": "1"},
        "paths": {
            "/v1/models": {"get": {}},
            "/v1/audio/transcriptions": {"post": {}},
            "/v1/audio/speech": {"post": {}},
            "/v1/audio/voices": {"get": {}},
            "/v1/audio/separations": {"post": {}},
        },
    })


async def models(request: Request) -> JSONResponse:
    return JSONResponse({
        "object": "list",
        "data": [{"id": m, "object": "model", "owned_by": "sessionkit-linux"}
                 for m in (STT_MODEL_ID, TTS_MODEL_ID)],
    })


async def health(request: Request) -> JSONResponse:
    return JSONResponse({
        "status": "ok",
        "models_dir": str(MODELS_DIR),
        "stt": {"engine": "onnx-asr parakeet-tdt-0.6b-v3 int8", "loaded": _stt is not None,
                "error": _load_errors.get("stt")},
        "tts": {"engine": "kokoro-onnx Kokoro-82M v1.0", "loaded": _tts is not None,
                "error": _load_errors.get("tts")},
        "ffmpeg": shutil.which("ffmpeg") is not None,
    })


async def voices(request: Request) -> Response:
    try:
        names = sorted((await run_in_threadpool(tts)).get_voices())
    except NotInstalled as missing:
        return error(503, str(missing))
    return JSONResponse({"voices": names})


async def separations(request: Request) -> JSONResponse:
    return error(501, "source separation is not served on Linux")


# --- speech in ------------------------------------------------------------------


class Unreadable(ValueError):
    """The upload is not audio this server can decode."""


def read_wav(data: bytes) -> tuple[np.ndarray, int] | None:
    """A PCM WAV -> (mono float32, rate). None when DATA is not one this reads
    (another container, a float or compressed WAV): ffmpeg's to decode."""
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            channels, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
            frames = w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        return None
    if width != 2 or channels < 1 or rate not in STT_RATES:
        return None
    pcm = np.frombuffer(frames[: len(frames) - len(frames) % (2 * channels)], dtype="<i2")
    audio = pcm.astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    return audio, rate


def decode_with_ffmpeg(data: bytes) -> tuple[np.ndarray, int]:
    """Any audio ffmpeg reads -> (mono float32 at 16 kHz, 16000)."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise Unreadable("not a 16-bit PCM WAV, and ffmpeg is not installed to decode anything else")
    # a file, not a pipe: an m4a keeps its index at the end, which ffmpeg must seek to
    with tempfile.NamedTemporaryFile(suffix=".audio") as upload:
        upload.write(data)
        upload.flush()
        try:
            run = subprocess.run(
                [ffmpeg, "-nostdin", "-v", "error", "-i", upload.name, "-vn",
                 "-ac", "1", "-ar", str(STT_RATE), "-f", "s16le", "pipe:1"],
                capture_output=True, timeout=300, check=False,
            )
        except subprocess.TimeoutExpired:
            raise Unreadable("ffmpeg did not finish decoding the upload in 300 s") from None
    if run.returncode != 0:
        said = run.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Unreadable(f"ffmpeg could not decode the upload: {said[-1] if said else 'no reason given'}")
    return np.frombuffer(run.stdout, dtype="<i2").astype(np.float32) / 32768.0, STT_RATE


def pieces(audio: np.ndarray, rate: int, most: float = STT_MAX_S) -> list[np.ndarray]:
    """AUDIO as it is when no longer than MOST seconds; else cut into pieces of
    at most MOST seconds, each cut at the quietest 0.2 s of the last
    STT_CUT_SEARCH_S before the limit, so a cut lands between words."""
    limit = int(most * rate)
    if len(audio) <= limit:
        return [audio]
    frame = max(1, int(0.2 * rate))
    search = int(STT_CUT_SEARCH_S * rate)
    out, start = [], 0
    while len(audio) - start > limit:
        lo, hi = start + limit - search, start + limit
        best, best_energy = hi, None
        for at in range(lo, hi - frame + 1, frame // 2):
            energy = float(np.mean(np.square(audio[at:at + frame])))
            if best_energy is None or energy < best_energy:
                best, best_energy = at + frame // 2, energy
        out.append(audio[start:best])
        start = best
    out.append(audio[start:])
    return out


def transcribe(data: bytes) -> tuple[str, float]:
    """The upload's text, and how many seconds of audio it held."""
    read = read_wav(data)
    audio, rate = read if read is not None else decode_with_ffmpeg(data)
    seconds = len(audio) / rate
    if seconds < STT_MIN_S:
        return "", seconds
    model = stt()
    texts = []
    for piece in pieces(audio, rate):
        with _stt_run:
            texts.append(str(model.recognize(piece, sample_rate=rate)).strip())
    return " ".join(t for t in texts if t), seconds


async def transcriptions(request: Request) -> Response:
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_UPLOAD:
        return error(413, f"the upload is over {MAX_UPLOAD // (1024 * 1024)} MB")
    try:
        form = await request.form()
    except Exception as bad:  # noqa: BLE001 - a body that is not a form
        return error(400, f"not a multipart form: {bad}")
    upload = form.get("file")
    if upload is None or not hasattr(upload, "read"):
        return error(422, "the form has no `file` part")
    if not form.get("model"):
        return error(422, "the form has no `model` field")
    data = await upload.read()
    started = time.monotonic()
    try:
        text, seconds = await run_in_threadpool(transcribe, data)
    except Unreadable as bad:
        return error(400, str(bad))
    except NotInstalled as missing:
        return error(503, str(missing))
    took = time.monotonic() - started
    log(f"in  {seconds:6.2f}s of audio in {took:5.2f}s (x{took / seconds if seconds else 0:.2f}): "
        f"{len(text)} chars")
    if str(form.get("response_format") or "json").lower() == "text":
        return PlainTextResponse(text)
    return JSONResponse({"text": text})


# --- speech out -----------------------------------------------------------------

_SENTENCE = re.compile(r"(?<=[.!?;:…])\s+|\n+")


def sentences(text: str) -> list[str]:
    """TEXT cut after sentence punctuation and at line breaks: the unit the
    `pcm` stream is rendered and sent in, so the first words play while the
    rest are still being made."""
    parts = [part.strip() for part in _SENTENCE.split(text.strip())]
    return [part for part in parts if part] or [text.strip()]


def synthesize(text: str, voice: str, speed: float, lang: str) -> np.ndarray:
    """One piece of text -> mono float32 at RATE, held within [-1, 1]."""
    with _tts_run:
        samples, rate = tts().create(text, voice=voice, speed=speed, lang=lang)
    if rate != RATE:
        raise RuntimeError(f"Kokoro rendered at {rate} Hz, not {RATE}")
    return np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)


def s16le(samples: np.ndarray) -> bytes:
    return (samples * 32767.0).astype("<i2").tobytes()


async def speech(request: Request) -> Response:
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 - a body that is not JSON
        return error(400, "the body is not JSON")
    if not isinstance(body, dict):
        return error(400, "the body is not a JSON object")
    if body.get("ref_audio"):
        return error(501, "voice clones are not served on Linux: this server speaks Kokoro's voices only")
    text = str(body.get("input") or "").strip()
    if not text:
        return error(400, "`input` is empty")
    voice = str(body.get("voice") or DEFAULT_VOICE)
    fmt = str(body.get("response_format") or "wav").lower()
    if fmt not in ("pcm", "wav"):
        return error(400, f"response_format {fmt!r} is not served: pcm (s16le mono {RATE} Hz, streamed) or wav")
    try:
        speed = float(body.get("speed") or 1.0)
    except (TypeError, ValueError):
        return error(400, "`speed` is not a number")
    speed = min(max(speed, 0.5), 2.0)
    try:
        known = (await run_in_threadpool(tts)).get_voices()
    except NotInstalled as missing:
        return error(503, str(missing))
    if voice not in known:
        return error(400, f"unknown voice {voice!r}: GET /v1/audio/voices lists the {len(known)} served")
    lang = LANGS.get(str(body.get("lang_code") or voice[:1]), "en-us")
    parts = sentences(text)
    started = time.monotonic()

    def done(samples: int) -> None:
        took, seconds = time.monotonic() - started, samples / RATE
        log(f"out {seconds:6.2f}s of audio in {took:5.2f}s (x{took / seconds if seconds else 0:.2f}): "
            f"{len(text)} chars, {voice}, {fmt}")

    if fmt == "pcm":
        def stream():
            total = 0
            for part in parts:
                samples = synthesize(part, voice, speed, lang)
                total += len(samples)
                yield s16le(samples)
            done(total)

        return StreamingResponse(stream(), media_type="audio/pcm",
                                 headers={"X-Sample-Rate": str(RATE)})
    rendered = [await run_in_threadpool(synthesize, part, voice, speed, lang) for part in parts]
    samples = np.concatenate(rendered)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(s16le(samples))
    done(len(samples))
    return Response(out.getvalue(), media_type="audio/wav")


app = Starlette(routes=[
    Route("/", root),
    Route("/openapi.json", openapi),
    Route("/health", health),
    Route("/v1/models", models),
    Route("/v1/audio/transcriptions", transcriptions, methods=["POST"]),
    Route("/v1/audio/speech", speech, methods=["POST"]),
    Route("/v1/audio/voices", voices),
    Route("/v1/audio/separations", separations, methods=["POST"]),
])


def main(argv: list[str] | None = None) -> int:
    global MODELS_DIR
    parser = argparse.ArgumentParser(
        prog="speech_server.py",
        description="Session Kit's speech server for Linux: Parakeet in, Kokoro out, on the CPU.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="the address to listen on (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8890, help="the port (default 8890, where the kit looks)")
    parser.add_argument("--models", type=Path, default=None,
                        help=f"the models folder (default {MODELS_DIR})")
    parser.add_argument("--no-preload", action="store_true",
                        help="load each model at its first request, not at start")
    parser.add_argument("--stands-in-for", metavar="NAME", default=None,
                        help="ignored: names the server this one replaces, for whoever reads the job's plist")
    args = parser.parse_args(argv)
    if args.models is not None:
        MODELS_DIR = args.models.expanduser()
    log(f"listening on http://{args.host}:{args.port}, models in {MODELS_DIR}")
    if not args.no_preload:
        threading.Thread(target=preload, name="preload", daemon=True).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
