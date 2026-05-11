# Jarvis — Local AI Voice Assistant (Windows)

Greek-speaking local voice assistant for **Windows 10/11**.
Μίλα ελληνικά → LLM απαντάει → ακούς την απάντηση.

> LLM + STT τρέχουν **offline** μετά το πρώτο κατέβασμα.
> Μόνο το TTS (edge-tts) απαιτεί internet.

This is a Windows port of [Reezxy's macOS Jarvis](https://github.com/Reezxy/Jarvis---Local-Voice-assistant), re-stacked for Windows-native execution. The macOS Swift wrapper and AppleScript automation are gone; the cross-platform Python pipeline stays.

---

## Stack

| Component | Tech |
|---|---|
| **LLM** | Qwen 2.5 3B Instruct Q4_K_M via `llama-cpp-python` (CPU) |
| **STT** | `faster-whisper` (`small`, int8) + `webrtcvad` με pre-roll buffer |
| **TTS** | `edge-tts` — voice `el-GR-NestorasNeural` (online, free, χωρίς API key) |
| **Launcher** | PowerShell (`start-demo.ps1`) |
| **Downloads** | `huggingface_hub` + `hf_transfer` (parallel chunks) |

---

## Setup (one-time)

**Προαπαιτούμενα:** Windows 10/11, Python 3.11, μικρόφωνο, internet (για first-run downloads + TTS).

```powershell
# 1. Clone
git clone https://github.com/msolomos/jarvis-local-ai-assistant.git
cd jarvis-local-ai-assistant

# 2. Create venv
python -m venv .venv311
.\.venv311\Scripts\Activate.ps1

# 3. Install deps (most packages)
pip install -r requirements_windows_demo.txt

# 4. Install llama-cpp-python from prebuilt CPU wheel
#    (avoids ~5-min build + Windows long-path issues with bundled llama.cpp sources)
pip install llama-cpp-python==0.3.22 --force-reinstall `
    --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
```

### HuggingFace token (συνιστάται)

Για γρήγορα downloads χωρίς rate limits, πάρε ένα **read token** από
[huggingface.co/settings/tokens](https://huggingface.co/settings/tokens).
Ο launcher θα σου το ζητήσει την πρώτη φορά και θα το αποθηκεύσει στο `.hf_token` (gitignored).

> Χωρίς token, οι downloads δουλεύουν αλλά γίνονται throttle μετά από ~5GB/h.

---

## Run

```powershell
.\start-demo.ps1
```

**Πρώτη φορά** κατεβαίνουν στο HF cache (`%USERPROFILE%\.cache\huggingface\`):
- Qwen 2.5 3B GGUF (~2 GB)
- Whisper `small` (~500 MB)

**Επόμενες φορές** — ~10 δευτερόλεπτα warmup, και μπαίνεις σε voice loop:

1. `🎤 Άκουσμα...` — μίλα
2. VAD ανιχνεύει σιωπή (~1s) και κόβει
3. Whisper transcribe → `👤 ...`
4. LLM απαντάει → `🤖 ...`
5. edge-tts λέει την απάντηση
6. Loop. `Ctrl+C` για έξοδο.

---

## Configuration

Όλες οι παράμετροι βρίσκονται ως inline constants στην κορυφή του `chatbot_windows_demo.py`:

| Const | Τι ελέγχει |
|---|---|
| `LLM_REPO` / `LLM_FILE` | Ποιο GGUF μοντέλο φορτώνεται |
| `STT_MODEL` / `STT_LANG` | Whisper size (`tiny`/`base`/`small`/`medium`) + γλώσσα (`el`) |
| `TTS_VOICE` | edge-tts φωνή — π.χ. `el-GR-NestorasNeural` (♂) ή `el-GR-AthinaNeural` (♀) |
| `SILENCE_CUTOFF_MS` | Πόση σιωπή σημαίνει "τελείωσα να μιλάω" (default 1000) |
| `VAD_AGGRESSIVENESS` | 0-3. Lower = πιο ευαίσθητο. Default 1 |
| `PREROLL_MS` | Buffer πριν το VAD trigger ώστε να μην κόβεται η αρχή της ομιλίας |
| `SYSTEM_PROMPT` | Persona / οδηγίες αφεντικού |
| `HISTORY_TURNS` | Πόσους γύρους conversation να θυμάται |

---

## Repository layout

```
├── chatbot_windows_demo.py        # Voice loop (entry point)
├── requirements_windows_demo.txt  # Pinned deps
├── start-demo.ps1                 # PowerShell launcher (token mgmt + env vars)
├── ws_server.py                   # WebSocket + HTTP static server (UNUSED — kept for future UI)
├── frontend/                      # Vite + Three.js orb (UNUSED — kept for future UI)
│   ├── dist/                      # Pre-built UI (committed)
│   └── src/                       # TypeScript sources
├── LICENSE
└── README.md
```

**Not committed (gitignored):**
- `.venv311/` — Python virtual environment
- `.hf_token` — your HuggingFace token

---

## Troubleshooting

**`pip install llama-cpp-python` fails με long-path error**
→ Use the prebuilt wheel command from step 4 above, not plain `pip install`.

**HF download κολλάει στα single-digit %**
→ Πιθανώς rate-limited χωρίς token. Πάρε read token από HF και τρέξε ξανά τον launcher για να το αποθηκεύσει.

**`(δεν κατάλαβα — X.Xs ηχογραφήθηκαν αλλά κενή μεταγραφή)`**
→ Πολύ χαμηλή ένταση mic, ή πολύ σύντομη ομιλία. Δοκίμασε να μιλήσεις πιο δυνατά, ή να μειώσεις το `VAD_AGGRESSIVENESS` σε 0.

**Edge-tts σπάει με network error**
→ Είναι online service. Έλεγξε internet. Δεν υπάρχει offline fallback ακόμα.

---

## Roadmap

- [x] Terminal-only voice demo (Greek)
- [ ] GPU acceleration (CUDA wheel για NVIDIA / Vulkan για AMD-Intel)
- [ ] Σύνδεση με `ws_server.py` + orb UI στο browser
- [ ] Offline TTS (ελληνική SAPI φωνή ή local Greek TTS model)
- [ ] System commands (volume, open apps, screenshots) μέσω PowerShell
- [ ] Tauri wrapper για native app feeling
- [ ] MSIX / Inno Setup installer

---

## Credits

- Upstream macOS project: [Reezxy/Jarvis---Local-Voice-assistant](https://github.com/Reezxy/Jarvis---Local-Voice-assistant)
- LLM: [Qwen 2.5](https://qwenlm.github.io/) (Alibaba) — GGUF quants by [bartowski](https://huggingface.co/bartowski)
- STT: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (Systran)
- TTS: [edge-tts](https://github.com/rany2/edge-tts) (Microsoft Edge cloud voices)

---

## License

MIT — see [LICENSE](LICENSE).
