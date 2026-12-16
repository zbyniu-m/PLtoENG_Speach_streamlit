import asyncio
import io
import os
import re
import tempfile
import edge_tts
import pandas as pd
import streamlit as st
from pydub import AudioSegment

st.set_page_config(page_title="Generator MP3 do nauki mówienia", page_icon="🎧", layout="wide")
st.title("🎧 Generator MP3 do nauki mówienia w aucie")
st.markdown("Wpisz frazy ręcznie, wklej całą listę naraz lub wgraj plik CSV, ustaw czasy pauz i pobierz gotowy plik MP3.")

DEFAULT_DATA = [
    {"PL": "Żeby nakreślić szerszy kontekst tego problemu...", "EN": "To give you a bit more context on this issue..."},
    {"PL": "Głównym wąskim gardłem w tym procesie jest obecnie [...]", "EN": "The main bottleneck in this pipeline right now is [...]"},
    {"PL": "Zanim potwierdzę ten termin, muszę sprawdzić jakość danych historycznych.", "EN": "Before I commit to this deadline, I need to check the historical data quality."},
    {"PL": "Musimy ustalić reguły Row-Level Security, żeby każdy widział tylko swoje dane.", "EN": "We need to define the Row-Level Security rules so everyone only sees their own data."},
]

with st.sidebar:
    st.header("⚙️ Parametry nagrania")
    voice_pl = st.selectbox("Głos Polski", ["pl-PL-ZofiaNeural", "pl-PL-MarekNeural"], index=0)
    voice_en = st.selectbox(
        "Głos Angielski",
        ["en-US-ChristopherNeural", "en-US-GuyNeural", "en-US-JennyNeural", "en-GB-RyanNeural", "en-GB-SoniaNeural"],
        index=0
    )

    st.subheader("Tempo mowy")
    rate_fast = st.slider("Tempo 1. przejścia (naturalne) [%]", -20, 20, 0, 5)
    rate_slow = st.slider("Tempo 2. przejścia (wolne) [%]", -40, 0, -15, 5)

    st.subheader("Podział długich zdań")
    enable_split = st.checkbox("Dziel długie zdania na 2 części", value=True)
    split_threshold = st.slider("Próg podziału (liczba słów)", 5, 15, 8, disabled=not enable_split)

    st.subheader("Czasy pauz (sekundy)")
    pause_pl = st.slider("Po polskim (Twoja próba)", 1.0, 8.0, 3.5, 0.5)
    pause_after_fast = st.slider("Po szybkim angielskim", 0.5, 5.0, 1.5, 0.5)
    ms_per_word = st.slider("Czas na 1 słowo powtórki", 0.2, 1.0, 0.45, 0.05)
    min_pause_chunk = st.slider("Minimalna pauza powtórki", 1.5, 6.0, 2.5, 0.5)
    pause_gap = st.slider("Pauza na lukę [...]", 2.0, 10.0, 5.0, 0.5)
    pause_between = st.slider("Przerwa między frazami", 0.5, 4.0, 1.2, 0.1)


def parse_bulk_text(raw_text: str) -> pd.DataFrame:
    """Parsuje wklejony tekst (obsługuje średnik ';', tabulator z Excela '\\t' oraz '|')."""
    rows = []
    for line in raw_text.splitlines():
        line = line.strip()
        if not line:
            continue

        # Wykrywanie separatora w linii (priorytet: tabulator z Excela, potem średnik, potem '|')
        if "\t" in line:
            parts = line.split("\t", 1)
        elif ";" in line:
            parts = line.split(";", 1)
        elif "|" in line:
            parts = line.split("|", 1)
        else:
            continue

        pl = parts[0].strip().strip('"')
        en = parts[1].strip().strip('"')

        # Pominięcie ewentualnego wiersza nagłówkowego
        if pl.upper() == "PL" and en.upper() == "EN":
            continue

        if pl and en:
            rows.append({"PL": pl, "EN": en})

    return pd.DataFrame(rows)


def clean_text_for_tts(text: str) -> str:
    return re.sub(r"\[\.\.\.\]", "...", str(text))


def split_english_sentence(text: str, threshold: int) -> list[str]:
    words = text.split()
    if len(words) <= threshold:
        return [text]

    mid = len(text) // 2
    punctuation_matches = [m.end() for m in re.finditer(r'[,–—]\s+', text)]
    if punctuation_matches:
        best_split = min(punctuation_matches, key=lambda pos: abs(pos - mid))
        if 0.25 * len(text) < best_split < 0.75 * len(text):
            return [text[:best_split].strip(), text[best_split:].strip()]

    conjunctions = r'\s+(?:so|because|that|which|before|after|whether|if|since|but|and|to|for|with|where|when)\s+'
    conj_matches = [m.start() for m in re.finditer(conjunctions, text, flags=re.IGNORECASE)]
    if conj_matches:
        best_split = min(conj_matches, key=lambda pos: abs(pos - mid))
        if 0.25 * len(text) < best_split < 0.75 * len(text):
            return [text[:best_split].strip(), text[best_split:].strip()]

    half_words = len(words) // 2
    return [" ".join(words[:half_words]), " ".join(words[half_words:])]


async def text_to_audio_segment(text: str, voice: str, temp_dir: str, rate_int: int = 0, retries: int = 3) -> AudioSegment:
    cleaned = clean_text_for_tts(text)
    rate_str = f"{rate_int:+d}%"
    fd, path = tempfile.mkstemp(suffix=".mp3", dir=temp_dir)
    os.close(fd)

    for attempt in range(1, retries + 1):
        try:
            communicate = edge_tts.Communicate(cleaned, voice, rate=rate_str)
            await communicate.save(path)
            await asyncio.sleep(0.3)
            return AudioSegment.from_mp3(path)
        except Exception:
            if attempt == retries:
                raise
            await asyncio.sleep(1.5)


async def generate_full_audio(df: pd.DataFrame, progress_bar, status_text) -> bytes:
    final_audio = AudioSegment.empty()
    valid_rows = df.dropna(subset=["PL", "EN"])
    valid_rows = valid_rows[(valid_rows["PL"].astype(str).str.strip() != "") & (valid_rows["EN"].astype(str).str.strip() != "")]
    total = len(valid_rows)

    with tempfile.TemporaryDirectory() as temp_dir:
        for idx, (_, row) in enumerate(valid_rows.iterrows(), start=1):
            pl_text = str(row["PL"]).strip()
            en_text = str(row["EN"]).strip()
            has_gap = "[...]" in en_text

            status_text.text(f"Generuję [{idx}/{total}]: {en_text[:50]}...")

            seg_pl = await text_to_audio_segment(pl_text, voice_pl, temp_dir, rate_int=0)
            final_audio += seg_pl + AudioSegment.silent(duration=int(pause_pl * 1000))

            seg_en_fast = await text_to_audio_segment(en_text, voice_en, temp_dir, rate_int=rate_fast)
            final_audio += seg_en_fast + AudioSegment.silent(duration=int(pause_after_fast * 1000))

            chunks = split_english_sentence(en_text, split_threshold) if enable_split else [en_text]
            for chunk_idx, chunk in enumerate(chunks):
                seg_chunk = await text_to_audio_segment(chunk, voice_en, temp_dir, rate_int=rate_slow)
                is_last_chunk = (chunk_idx == len(chunks) - 1)

                if is_last_chunk and has_gap:
                    duration_ms = int(pause_gap * 1000)
                else:
                    calc_sec = max(min_pause_chunk, len(chunk.split()) * ms_per_word)
                    duration_ms = int(calc_sec * 1000)

                final_audio += seg_chunk + AudioSegment.silent(duration=duration_ms)

            final_audio += AudioSegment.silent(duration=int(pause_between * 1000))
            progress_bar.progress(idx / total)

    buffer = io.BytesIO()
    final_audio.export(buffer, format="mp3", bitrate="128k")
    buffer.seek(0)
    return buffer.read()


if "phrases_df" not in st.session_state:
    st.session_state.phrases_df = pd.DataFrame(DEFAULT_DATA)

# --- SEKCJA 1: MASOWE WKLEJANIE FRAZ ---
with st.expander("📋 Masowe wklejanie fraz (wklej wiele linii naraz z tekstu lub Excela)", expanded=False):
    st.caption("Wklej wiersze w formacie `Polski;Angielski` (lub `Polski | Angielski` albo skopiuj dwie kolumny prosto z Excela):")
    bulk_input = st.text_area(
        "Lista fraz",
        height=160,
        placeholder="Żeby nakreślić szerszy kontekst...;To give you a bit more context...\nGłównym problemem jest obecnie [...];The main issue right now is [...]",
        label_visibility="collapsed"
    )
    b_col1, b_col2, b_col3 = st.columns([1.2, 1.2, 2])
    with b_col1:
        replace_btn = st.button("🔄 Zastąp całą tabelę", use_container_width=True)
    with b_col2:
        append_btn = st.button("➕ Dopisz na koniec tabeli", use_container_width=True)

    if replace_btn or append_btn:
        parsed_df = parse_bulk_text(bulk_input)
        if parsed_df.empty:
            st.warning("Nie rozpoznano żadnych poprawnych par. Upewnij się, że każda linia zawiera separator `;`, `|` lub tabulator.")
        else:
            if replace_btn:
                st.session_state.phrases_df = parsed_df
                st.success(f"Zastąpiono tabelę ({len(parsed_df)} nowych fraz).")
            else:
                st.session_state.phrases_df = pd.concat([st.session_state.phrases_df, parsed_df], ignore_index=True)
                st.success(f"Dopisano {len(parsed_df)} fraz na koniec tabeli.")

# --- SEKCJA 2: NAZWA PLIKU I IMPORT CSV ---
col1, col2 = st.columns([2, 1])
with col1:
    pack_filename = st.text_input("Nazwa pliku wyjściowego (bez .mp3)", value="Paczka_Angielski_01")
with col2:
    uploaded_csv = st.file_uploader("Lub wczytaj listę z pliku CSV (kolumny: PL, EN)", type=["csv"])

if uploaded_csv is not None:
    try:
        # Najpierw próbujemy średnika (eksport z aplikacji i polski Excel), potem przecinka
        uploaded_csv.seek(0)
        loaded_df = pd.read_csv(uploaded_csv, sep=";", encoding="utf-8-sig")
        if len(loaded_df.columns) < 2:
            uploaded_csv.seek(0)
            loaded_df = pd.read_csv(uploaded_csv, sep=",", encoding="utf-8-sig")

        # Czyszczenie nazw kolumn (usunięcie spacji, BOM i ujednolicenie wielkości liter)
        loaded_df.columns = [str(c).strip().lstrip("\ufeff").upper() for c in loaded_df.columns]

        # Obsługa zarówno nagłówka 'EN', jak i 'ENG'
        if "ENG" in loaded_df.columns and "EN" not in loaded_df.columns:
            loaded_df = loaded_df.rename(columns={"ENG": "EN"})

        if {"PL", "EN"}.issubset(loaded_df.columns):
            st.session_state.phrases_df = loaded_df[["PL", "EN"]].dropna(how="all")
            st.success(f"Wczytano {len(st.session_state.phrases_df)} fraz z pliku CSV.")
        else:
            st.error(f"Plik CSV musi mieć kolumny PL oraz EN (wykryto: {list(loaded_df.columns)}).")
    except Exception as e:
        st.error(f"Błąd odczytu CSV: {e}")

# --- SEKCJA 3: EDYTOR TABELI ---
st.subheader(f"📝 Lista fraz ({len(st.session_state.phrases_df)} pozycji)")
edited_df = st.data_editor(
    st.session_state.phrases_df,
    num_rows="dynamic",
    use_container_width=True,
    column_config={
        "PL": st.column_config.TextColumn("Polski (Prompt)", width="medium", required=True),
        "EN": st.column_config.TextColumn("Angielski (Target – użyj [...] jako luki)", width="large", required=True),
    },
    key="editor"
)

# --- SEKCJA 4: ZAPIS I GENEROWANIE ---
col_btn1, col_btn2 = st.columns([1, 1])
with col_btn1:
    csv_export = edited_df.to_csv(index=False, sep=";").encode("utf-8-sig")
    st.download_button("💾 Zapisz tabelę do CSV", data=csv_export, file_name=f"{pack_filename}.csv", mime="text/csv", use_container_width=True)

with col_btn2:
    generate_clicked = st.button("🚀 Generuj plik MP3", type="primary", use_container_width=True)

if generate_clicked:
    if edited_df.empty:
        st.warning("Dodaj przynajmniej jedną frazę.")
    else:
        progress_bar = st.progress(0)
        status_text = st.empty()
        try:
            mp3_bytes = asyncio.run(generate_full_audio(edited_df, progress_bar, status_text))
            status_text.success("✅ Gotowe! Pobierz plik poniżej:")
            st.audio(mp3_bytes, format="audio/mp3")
            st.download_button(f"⬇️ Pobierz {pack_filename}.mp3", data=mp3_bytes, file_name=f"{pack_filename}.mp3", mime="audio/mpeg", type="primary", use_container_width=True)
        except Exception as e:
            status_text.error(f"Błąd: {e}")