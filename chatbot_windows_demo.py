"""
Jarvis Windows Demo — Greek terminal voice loop
─────────────────────────────────────────────────────────────────────────────
Mic (VAD) → faster-whisper (el) → Qwen 2.5 3B → edge-tts (el-GR) → speaker

Minimum-effort Windows port for quick demo. No UI, no WebSocket, no system
commands. Press Ctrl+C to exit.
"""

import asyncio
import os
import queue
import time
from collections import deque

import miniaudio
import numpy as np
import sounddevice as sd
import webrtcvad
from edge_tts import Communicate
from faster_whisper import WhisperModel
from huggingface_hub import hf_hub_download, login, snapshot_download
from llama_cpp import Llama

# ── Config ───────────────────────────────────────────────────────────────────
SAMPLE_RATE      = 16_000
FRAME_MS         = 30
FRAME_SIZE       = int(SAMPLE_RATE * FRAME_MS / 1_000)
SILENCE_CUTOFF_MS = 1_000          # silence to end utterance
MAX_UTTERANCE_S  = 20
MIN_SPEECH_MS    = 250
PREROLL_MS       = 400             # capture this much audio BEFORE VAD triggers
VAD_AGGRESSIVENESS = 1             # 0-3; 1 catches soft speech, 2-3 misses it

LLM_REPO = "bartowski/Qwen2.5-3B-Instruct-GGUF"
LLM_FILE = "Qwen2.5-3B-Instruct-Q4_K_M.gguf"

STT_MODEL = "small"  # base/small/medium — small is a good balance
STT_REPO  = "Systran/faster-whisper-small"
STT_LANG  = "el"

TTS_VOICE       = "el-GR-NestorasNeural"  # male; alt: el-GR-AthinaNeural (female)
TTS_SAMPLE_RATE = 24_000                  # edge-tts default output

SYSTEM_PROMPT = (
    "Είσαι ο Jarvis, ένας βοηθός AI. "
    "Απαντάς ΠΑΝΤΑ στα ελληνικά, ποτέ σε άλλη γλώσσα. "
    "Χρησιμοποιείς μόνο ελληνικούς χαρακτήρες — όχι λατινικούς, αραβικούς ή άλλους. "
    "Οι απαντήσεις σου είναι σύντομες (1-3 προτάσεις), φυσικές, χωρίς bullet points ή markdown. "
    "Αν δεν ξέρεις κάτι (π.χ. καιρό, ώρα, πραγματικού χρόνου πληροφορία), το λες ευθέως."
)

HISTORY_TURNS = 6


# ── Mic capture with VAD + pre-roll ──────────────────────────────────────────
def record_utterance(vad: webrtcvad.Vad) -> np.ndarray | None:
    """Block until speech starts (with pre-roll), then capture until silence."""
    print("🎤  Άκουσμα... (μίλα τώρα)", flush=True)

    audio_q: queue.Queue = queue.Queue()

    def _cb(indata, frames, time_info, status):
        audio_q.put(indata.copy())

    preroll_frames = max(1, PREROLL_MS // FRAME_MS)
    preroll: deque = deque(maxlen=preroll_frames)
    speech_frames: list[np.ndarray] = []
    silence_ms = 0
    speech_ms = 0
    started = False
    max_frames = int(MAX_UTTERANCE_S * 1_000 / FRAME_MS)
    frame_count = 0

    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="int16",
        blocksize=FRAME_SIZE,
        callback=_cb,
    ):
        while frame_count < max_frames:
            try:
                frame = audio_q.get(timeout=1.0)
            except queue.Empty:
                continue
            frame_count += 1
            pcm = frame[:, 0].tobytes()
            try:
                is_speech = vad.is_speech(pcm, SAMPLE_RATE)
            except Exception:
                is_speech = False

            if is_speech:
                if not started:
                    started = True
                    print("   …καταγραφή", flush=True)
                    # flush pre-roll so we don't clip the start of speech
                    speech_frames.extend(preroll)
                    speech_ms += len(preroll) * FRAME_MS
                speech_frames.append(frame)
                speech_ms += FRAME_MS
                silence_ms = 0
            elif started:
                speech_frames.append(frame)
                silence_ms += FRAME_MS
                if silence_ms >= SILENCE_CUTOFF_MS and speech_ms >= MIN_SPEECH_MS:
                    break
            else:
                preroll.append(frame)

    if not started or speech_ms < MIN_SPEECH_MS:
        return None

    audio_i16 = np.concatenate(speech_frames, axis=0)[:, 0]
    audio_f32 = audio_i16.astype(np.float32) / 32768.0
    return audio_f32


# ── TTS via edge-tts (MP3 → PCM with miniaudio) ──────────────────────────────
async def _fetch_mp3(text: str) -> bytes:
    chunks: list[bytes] = []
    async for chunk in Communicate(text, TTS_VOICE).stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def speak(text: str) -> None:
    if not text.strip():
        return
    mp3 = asyncio.run(_fetch_mp3(text))
    decoded = miniaudio.decode(
        mp3,
        output_format=miniaudio.SampleFormat.FLOAT32,
        nchannels=1,
        sample_rate=TTS_SAMPLE_RATE,
    )
    audio = np.frombuffer(decoded.samples, dtype=np.float32)
    sd.play(audio, decoded.sample_rate)
    sd.wait()


# ── Model bootstrap ──────────────────────────────────────────────────────────
def _hf_login_if_token() -> None:
    tok = os.environ.get("HF_TOKEN")
    if tok:
        try:
            login(token=tok, add_to_git_credential=False)
            print("🔑 HF auth: εντάξει", flush=True)
        except Exception as e:
            print(f"⚠️  HF login απέτυχε ({e}) — συνεχίζω χωρίς auth", flush=True)
    else:
        print("ℹ️  Χωρίς HF token (slower downloads). Δες .hf_token στο start-demo.ps1.", flush=True)


def _load_whisper() -> WhisperModel:
    print(f"\n📦 [1/2] Whisper STT '{STT_MODEL}' (~500 MB πρώτη φορά)", flush=True)
    t0 = time.time()
    # Pre-fetch so tqdm progress shows clearly before model load
    snapshot_download(repo_id=STT_REPO)
    print(f"   download: {time.time()-t0:.1f}s — φορτώνω στη μνήμη...", flush=True)
    t0 = time.time()
    stt = WhisperModel(STT_MODEL, device="cpu", compute_type="int8")
    print(f"   load: {time.time()-t0:.1f}s ✅", flush=True)
    return stt


def _load_llama() -> Llama:
    print(f"\n📦 [2/2] Qwen 2.5 3B Instruct Q4_K_M (~2 GB πρώτη φορά)", flush=True)
    t0 = time.time()
    gguf_path = hf_hub_download(repo_id=LLM_REPO, filename=LLM_FILE)
    print(f"   download: {time.time()-t0:.1f}s — φορτώνω στη μνήμη...", flush=True)
    t0 = time.time()
    llm = Llama(
        model_path=gguf_path,
        n_ctx=4096,
        n_threads=os.cpu_count() or 4,
        n_gpu_layers=0,
        verbose=False,
    )
    print(f"   load: {time.time()-t0:.1f}s ✅", flush=True)
    return llm


# ── Main loop ────────────────────────────────────────────────────────────────
def main() -> None:
    print("⚙️  Εκκίνηση Jarvis Demo (Greek, Windows)\n", flush=True)
    _hf_login_if_token()

    stt = _load_whisper()
    llm = _load_llama()

    vad = webrtcvad.Vad(VAD_AGGRESSIVENESS)

    print("✅  Έτοιμος. Πάτα Ctrl+C για έξοδο.\n", flush=True)

    history: list[dict] = []

    try:
        while True:
            audio = record_utterance(vad)
            if audio is None:
                print("   (δεν άκουσα τίποτα)\n", flush=True)
                continue

            segments, _ = stt.transcribe(
                audio, language=STT_LANG, beam_size=5, vad_filter=True,
            )
            user_text = " ".join(s.text for s in segments).strip()
            if not user_text:
                dur = len(audio) / SAMPLE_RATE
                print(f"   (δεν κατάλαβα — {dur:.1f}s ηχογραφήθηκαν αλλά κενή μεταγραφή)\n", flush=True)
                continue

            print(f"👤  {user_text}", flush=True)

            history.append({"role": "user", "content": user_text})
            history = history[-(HISTORY_TURNS * 2):]

            messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history]
            resp = llm.create_chat_completion(
                messages=messages,
                max_tokens=256,
                temperature=0.7,
                top_p=0.9,
            )
            answer = resp["choices"][0]["message"]["content"].strip()
            history.append({"role": "assistant", "content": answer})

            print(f"🤖  {answer}\n", flush=True)
            speak(answer)

    except KeyboardInterrupt:
        print("\n👋  Αντίο.")


if __name__ == "__main__":
    main()
