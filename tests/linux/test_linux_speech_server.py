"""linux/speech/speech_server.py against what the kit asks of port 8890.

The engines are stand-ins here (the real models are a gigabyte, and are
checked by the installer on the machine that uses them). What is real: the
routes, the audio in and out, and sessionvoice's own probe, which must take
this server for the one it adopts.
"""

from __future__ import annotations

import importlib.util
import io
import re
import shutil
import socket
import subprocess
import threading
import time
import wave

import numpy as np
import pytest
from conftest import LINUX

SPEECH = LINUX / "speech"


@pytest.fixture(scope="module")
def server():
    pytest.importorskip("starlette")
    pytest.importorskip("multipart")
    spec = importlib.util.spec_from_file_location("speech_server", SPEECH / "speech_server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeSTT:
    """Says what it was handed: one word per piece, `<samples>@<rate>`."""

    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def recognize(self, audio, sample_rate):
        assert audio.dtype == np.float32 and audio.ndim == 1
        self.calls.append((len(audio), sample_rate))
        return f"{len(audio)}@{sample_rate}"


class FakeTTS:
    """Renders 10 ms of a ramp per character, and remembers each request."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, float, str]] = []

    def get_voices(self):
        return ["af_sky", "bf_emma", "ff_siwis"]

    def create(self, text, voice, speed, lang):
        self.calls.append((text, voice, speed, lang))
        return np.linspace(-0.5, 0.5, 240 * len(text), dtype=np.float32), 24000


@pytest.fixture
def client(server, monkeypatch):
    from starlette.testclient import TestClient

    stt, tts = FakeSTT(), FakeTTS()
    monkeypatch.setattr(server, "stt", lambda: stt)
    monkeypatch.setattr(server, "tts", lambda: tts)
    with TestClient(server.app) as c:
        c.stt, c.tts = stt, tts
        yield c


def wav_bytes(seconds: float, rate: int = 16000, channels: int = 1, width: int = 2) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        tone = (np.sin(np.arange(int(seconds * rate)) * 0.05) * 8000).astype("<i2")
        w.writeframes(np.repeat(tone, channels).tobytes() if width == 2 else bytes(len(tone) * channels * width))
    return out.getvalue()


# --- who it says it is ------------------------------------------------------------


def test_sessionvoices_own_probe_adopts_it(server):
    """`ears services install` asks what holds :8890 and uses only a server
    it takes for mlx-audio; anything else it refuses, and the ears are deaf."""
    speech = pytest.importorskip("ears.speech")
    uvicorn = pytest.importorskip("uvicorn")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    config = uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="error")
    running = uvicorn.Server(config)
    thread = threading.Thread(target=running.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not running.started and time.monotonic() < deadline:
            time.sleep(0.05)
        identity, why = speech.identify("127.0.0.1", port)
        assert identity == "mlx-audio", why
        probe = speech.Probe(port=port, connects=True, identity=identity, why=why)
        assert speech.decide(probe, None, mouth=True).kind == "use"
    finally:
        running.should_exit = True
        thread.join(timeout=10)


def test_openapi_lists_every_route_the_probe_wants(client):
    speech = pytest.importorskip("ears.speech")
    paths = client.get("/openapi.json").json()["paths"]
    assert all(route in paths for route in speech.ROUTES)


def test_it_does_not_claim_mlx_audios_welcome_line(client):
    speech = pytest.importorskip("ears.speech")
    assert not client.get("/").json()["message"].startswith(speech.WELCOME)


def test_models_answers_200_with_the_ids_the_clients_send(client, server):
    backends = pytest.importorskip("mouth.backends")
    stt = pytest.importorskip("sessionphone.bridge.stt")
    got = client.get("/v1/models")
    assert got.status_code == 200
    ids = {m["id"] for m in got.json()["data"]}
    assert ids == {backends.KOKORO_MODEL, stt.MODEL_DEFAULTS["mlx-audio"]}
    assert ids == {server.TTS_MODEL_ID, server.STT_MODEL_ID}


def test_health_and_voices(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/v1/audio/voices").json() == {"voices": ["af_sky", "bf_emma", "ff_siwis"]}


def test_separations_is_not_served(client):
    assert client.post("/v1/audio/separations").status_code == 501


# --- speech in ----------------------------------------------------------------------


def test_the_ears_wav_is_read_as_it_is(client):
    got = client.post(
        "/v1/audio/transcriptions",
        files={"file": ("chunk.wav", wav_bytes(2.0), "audio/wav")},
        data={"model": "mlx-community/parakeet-tdt-0.6b-v3", "response_format": "json"},
    )
    assert got.status_code == 200
    assert got.json() == {"text": "32000@16000"}


def test_a_stereo_wav_is_mixed_to_mono_at_its_own_rate(client):
    got = client.post(
        "/v1/audio/transcriptions",
        files={"file": ("a.wav", wav_bytes(1.0, rate=44100, channels=2), "audio/wav")},
        data={"model": "m"},
    )
    assert got.json() == {"text": "44100@44100"}


def test_an_empty_wav_is_no_speech_and_the_model_is_not_asked(client):
    got = client.post(
        "/v1/audio/transcriptions",
        files={"file": ("a.wav", wav_bytes(0.0), "audio/wav")},
        data={"model": "m"},
    )
    assert got.json() == {"text": ""}
    assert client.stt.calls == []


def test_text_format_returns_plain_text(client):
    got = client.post(
        "/v1/audio/transcriptions",
        files={"file": ("a.wav", wav_bytes(1.0), "audio/wav")},
        data={"model": "m", "response_format": "text"},
    )
    assert got.text == "16000@16000"


def test_a_long_clip_is_read_in_pieces_and_nothing_is_lost(client, server):
    got = client.post(
        "/v1/audio/transcriptions",
        files={"file": ("a.wav", wav_bytes(75.0), "audio/wav")},
        data={"model": "m"},
    )
    lengths = [n for n, _ in client.stt.calls]
    assert len(lengths) == 3
    assert sum(lengths) == 75 * 16000
    assert all(n <= server.STT_MAX_S * 16000 for n in lengths)
    assert got.json()["text"].count("@16000") == 3


def test_a_cut_lands_on_the_quiet_part(server):
    rate = 16000
    audio = np.full(40 * rate, 0.5, dtype=np.float32)
    audio[27 * rate:28 * rate] = 0.0          # one quiet second, inside the search window
    first, rest = server.pieces(audio, rate)
    assert 27 * rate <= len(first) <= 28 * rate
    assert len(first) + len(rest) == len(audio)


def test_a_form_with_no_file_or_no_model_is_refused(client):
    assert client.post("/v1/audio/transcriptions", data={"model": "m"}).status_code in (400, 422)
    got = client.post(
        "/v1/audio/transcriptions", files={"file": ("a.wav", wav_bytes(1.0), "audio/wav")}
    )
    assert got.status_code == 422


def test_the_phones_formats_go_through_ffmpeg(client, tmp_path):
    """A Delta Chat voice message is not a WAV; the phone sends it as it came."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is not on PATH")
    (tmp_path / "in.wav").write_bytes(wav_bytes(1.5, rate=48000))
    made = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(tmp_path / "in.wav"), str(tmp_path / "voice.ogg")],
        capture_output=True, check=False,
    )
    if made.returncode != 0:
        pytest.skip("this ffmpeg cannot write ogg")
    got = client.post(
        "/v1/audio/transcriptions",
        files={"file": ("voice.ogg", (tmp_path / "voice.ogg").read_bytes(), "audio/ogg")},
        data={"model": "m"},
    )
    assert got.status_code == 200
    samples, rate = got.json()["text"].split("@")
    assert rate == "16000"
    assert abs(int(samples) - 24000) < 1600          # 1.5 s, give or take the codec's padding


def test_an_upload_that_is_not_audio_is_a_400_that_says_why(client):
    got = client.post(
        "/v1/audio/transcriptions",
        files={"file": ("a.bin", b"not audio at all", "application/octet-stream")},
        data={"model": "m"},
    )
    assert got.status_code == 400
    assert "decode" in got.json()["detail"]


# --- speech out -----------------------------------------------------------------------


def say(client, **body):
    return client.post("/v1/audio/speech", json={"model": "mlx-community/Kokoro-82M-bf16", **body})


def test_pcm_is_s16le_mono_and_made_a_sentence_at_a_time(client):
    got = say(client, input="One two. Three four! Five?", voice="af_sky", response_format="pcm")
    assert got.status_code == 200
    assert [call[0] for call in client.tts.calls] == ["One two.", "Three four!", "Five?"]
    expected = b"".join(
        (np.linspace(-0.5, 0.5, 240 * len(text), dtype=np.float32) * 32767.0).astype("<i2").tobytes()
        for text in ("One two.", "Three four!", "Five?")
    )
    assert got.content == expected


def test_wav_is_one_whole_24k_mono_file(client):
    got = say(client, input="Hello there.", voice="af_sky", response_format="wav")
    assert got.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(got.content), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 24000)
        assert w.getnframes() == 240 * len("Hello there.")


def test_the_language_follows_the_voice_unless_lang_code_says(client):
    say(client, input="Hi.", voice="af_sky", response_format="wav")
    say(client, input="Hi.", voice="bf_emma", response_format="wav")
    say(client, input="Salut.", voice="ff_siwis", response_format="wav")
    say(client, input="Hi.", voice="af_sky", response_format="wav", lang_code="b")
    assert [call[3] for call in client.tts.calls] == ["en-us", "en-gb", "fr-fr", "en-gb"]


def test_speed_is_passed_on_and_held_in_range(client):
    say(client, input="Hi.", voice="af_sky", response_format="wav", speed=1.2)
    say(client, input="Hi.", voice="af_sky", response_format="wav", speed=9)
    say(client, input="Hi.", voice="af_sky", response_format="wav")
    assert [call[2] for call in client.tts.calls] == [1.2, 2.0, 1.0]


def test_a_clone_is_refused_with_501_and_nothing_is_rendered(client):
    got = say(client, input="Hi.", voice="alice", response_format="wav", ref_audio="/x/default.wav")
    assert got.status_code == 501
    assert client.tts.calls == []


@pytest.mark.parametrize(
    "body",
    [
        {"input": "  ", "voice": "af_sky"},
        {"input": "Hi.", "voice": "zz_nobody"},
        {"input": "Hi.", "voice": "af_sky", "response_format": "mp3"},
        {"input": "Hi.", "voice": "af_sky", "speed": "fast"},
    ],
)
def test_a_request_it_cannot_serve_is_a_400(client, body):
    got = say(client, **body)
    assert got.status_code == 400
    assert got.json()["detail"]


def test_a_missing_model_is_a_503_that_names_the_fetch_script(server, monkeypatch, tmp_path):
    from starlette.testclient import TestClient

    monkeypatch.setattr(server, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(server, "_stt", None)
    monkeypatch.setattr(server, "_tts", None)
    with TestClient(server.app) as c:
        out = c.post("/v1/audio/speech", json={"input": "Hi.", "voice": "af_sky"})
        heard = c.post(
            "/v1/audio/transcriptions",
            files={"file": ("a.wav", wav_bytes(1.0), "audio/wav")},
            data={"model": "m"},
        )
    for got in (out, heard):
        assert got.status_code == 503
        assert "fetch-models.sh" in got.json()["detail"]


# --- the pins -----------------------------------------------------------------------------


def test_every_model_file_is_pinned_to_a_commit_and_a_sha256():
    rows = [
        line.split("\t")
        for line in (SPEECH / "MODELS").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert len(rows) == 7
    for path, size, sha, url in rows:
        assert size.isdigit() and int(size) > 0
        assert re.fullmatch(r"[0-9a-f]{64}", sha), path
        assert re.fullmatch(
            r"https://huggingface\.co/[\w.-]+/[\w.-]+/resolve/[0-9a-f]{40}/[\w.-]+", url
        ), url
        assert url.rsplit("/", 1)[1] == path.rsplit("/", 1)[1]


def test_the_server_reads_the_files_the_list_fetches(server):
    listed = {
        line.split("\t")[0]
        for line in (SPEECH / "MODELS").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    source = (SPEECH / "speech_server.py").read_text(encoding="utf-8")
    for name in ("encoder-model.int8.onnx", "kokoro-v1.0.onnx", "voices-v1.0.bin"):
        assert name in source
        assert any(path.endswith(name) for path in listed)


def test_the_requirements_are_compiled_with_hashes_from_the_pins():
    pins = [
        line.strip()
        for line in (SPEECH / "requirements.in").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    compiled = (SPEECH / "requirements.txt").read_text(encoding="utf-8")
    for pin in pins:
        assert re.fullmatch(r"[a-z0-9-]+==[0-9.]+", pin), pin
        assert re.search(rf"^{re.escape(pin)} \\$", compiled, re.MULTILINE), pin
    names = re.findall(r"^([a-z0-9-]+)==", compiled, re.MULTILINE)
    assert names and compiled.count("--hash=sha256:") >= len(names)


def test_the_speech_dependencies_stay_out_of_the_kits_own():
    pyproject = (LINUX.parent / "pyproject.toml").read_text(encoding="utf-8")
    for name in ("onnx-asr", "kokoro-onnx", "onnxruntime"):
        assert name not in pyproject
