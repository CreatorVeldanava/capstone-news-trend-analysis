import re
import html

from Sastrawi.Stemmer.StemmerFactory import StemmerFactory
from Sastrawi.StopWordRemover.StopWordRemoverFactory import (
    StopWordRemoverFactory,
)

stemmer = StemmerFactory().create_stemmer()

stopwords = set(StopWordRemoverFactory().get_stop_words())
stopwords.update({
    "terkait", "tersebut", "menurut", "melalui",
    "terhadap", "dalam", "antara", "hingga",
    "sejumlah", "orang", "tahun", "kini",
})

PROTECTED_TERMS = {
    "meninggal": "qzxdeathtermqzx",
    "meninggalnya": "qzxdeathtermqzx",
    "pemerintah": "qzxgovernmenttermqzx",
    "tersangka": "qzxsuspecttermqzx",
    "pelaku": "qzxperpetratortermqzx",
    "pembunuhan": "qzxhomicidetermqzx",
    "pembunuh": "qzxkillert er m qzx".replace(" ", ""),
    "perundungan": "qzxbullingtermqzx",
    "penembakan": "qzxshootingtermqzx",
    "penculikan": "qzxkidnappingtermqzx",
    "penganiayaan": "qzxassaulttermqzx",
    "pembakaran": "qzxarsontermqzx",
    "kecelakaan": "qzxaccidenttermqzx",
}

RESTORE_TERMS = {
    "qzxdeathtermqzx": "meninggal",
    "qzxgovernmenttermqzx": "pemerintah",
    "qzxsuspecttermqzx": "tersangka",
    "qzxperpetratortermqzx": "pelaku",
    "qzxhomicidetermqzx": "pembunuhan",
    "qzxkillert ermqzx".replace(" ", ""): "pembunuh",
    "qzxbullingtermqzx": "perundungan",
    "qzxshootingtermqzx": "penembakan",
    "qzxkidnappingtermqzx": "penculikan",
    "qzxassaulttermqzx": "penganiayaan",
    "qzxarsontermqzx": "pembakaran",
    "qzxaccidenttermqzx": "kecelakaan",
}

def clean_text(text):
    if text is None:
        return ""
    text = html.unescape(str(text))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()

def process_text_v2(text):
    text = clean_text(text).lower()
    words = re.findall(r"[a-z]+", text)
    words = [word for word in words if word not in stopwords]

    if not words:
        return ""

    words = [PROTECTED_TERMS.get(word, word) for word in words]
    result = stemmer.stem(" ".join(words))

    for placeholder, original in RESTORE_TERMS.items():
        result = result.replace(placeholder, original)

    words = [word for word in result.split() if word not in stopwords]
    return " ".join(words)
