# 🎧 PL-to-EN Speech Drill Generator

A web application built with **Streamlit** and **Microsoft Edge Neural TTS** that converts bilingual phrase lists (Polish prompts & English target sentences) into structured MP3 audio drills designed for hands-free speaking practice while driving.

## ✨ Key Features

* **Active Recall & Shadowing Audio Structure:** Each phrase is automatically synthesized into a 3-step learning loop:
  1. **Polish Prompt** + configurable thinking pause (forces active recall instead of passive listening).
  2. **Natural-Speed English** (for ear training and natural prosody).
  3. **Slow-Paced English Split into Chunks** + dynamic word-count-based pause (allows comfortable shadowing and muscle-memory building).
* **Smart Sentence Splitting:** Automatically splits longer English sentences (above a configurable word threshold) at natural grammatical boundaries (commas, dashes, or conjunctions like *because, so, that, whether, before*).
* **Gap-Fill Practice (`[...]`):** Supports open-ended sentence frames. When `[...]` is detected, the synthesizer pauses naturally and inserts an extended silence window for spoken improvisation.
* **Flexible Input Methods:**
  * Interactive spreadsheet-like table editor (`st.data_editor`).
  * Bulk paste parser supporting semicolon (`PL;EN`), pipe (`PL | EN`), or direct copy-paste from Excel / Google Sheets (`Tab`-separated).
  * CSV import & export (UTF-8 with BOM for seamless Polish character support in Excel).
* **Zero-Disk In-Memory Processing:** Generates and serves MP3 files directly from RAM (`io.BytesIO`), making it fully compatible with ephemeral cloud environments.

## 🛠️ Tech Stack

* **Frontend / UI:** [Streamlit](https://streamlit.io/)
* **Text-to-Speech:** [edge-tts](https://github.com/rany2/edge-tts) (Microsoft Azure Neural Voices)
* **Audio Processing:** [pydub](https://github.com/jiaaro/pydub) + FFmpeg
* **Data Handling:** Pandas

## 🚀 Running Locally

### 1. Prerequisites
Ensure you have **Python 3.10+** and **FFmpeg** installed on your system:
* **Windows:** `winget install Gyan.FFmpeg`
* **macOS:** `brew install ffmpeg`
* **Linux (Ubuntu/Debian):** `sudo apt install ffmpeg`

### 2. Installation
Clone the repository and install the required Python packages:

```bash
git clone [https://github.com/YOUR_USERNAME/pl-to-en-speech.git](https://github.com/YOUR_USERNAME/pl-to-en-speech.git)
cd pl-to-en-speech
pip install -r requirements.txt
