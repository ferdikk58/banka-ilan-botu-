"""Metin normalleştirme ve anahtar kelime eşleştirme yardımcıları.

Türkçe metinlerde "İSTANBUL", "İstanbul'da", "istanbul" gibi farklı yazımların
aynı şekilde eşleşebilmesi için tüm karşılaştırmalar normalleştirilmiş metin
üzerinde yapılır: Türkçe karakterler ASCII'ye indirgenir, harfler küçültülür,
harf/rakam dışındaki her şey tek boşluğa çevrilir.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from functools import lru_cache
from typing import Iterable

_TR_TABLO = str.maketrans({
    "İ": "i", "I": "i", "ı": "i",
    "Ş": "s", "ş": "s",
    "Ğ": "g", "ğ": "g",
    "Ü": "u", "ü": "u",
    "Ö": "o", "ö": "o",
    "Ç": "c", "ç": "c",
    "Â": "a", "â": "a",
    "Î": "i", "î": "i",
    "Û": "u", "û": "u",
})
_ALNUM_DISI = re.compile(r"[^a-z0-9]+")
_BOSLUK = re.compile(r"\s+")

# Anahtar kelimelerin sonundaki yaygın Türkçe ekler. Kelimeler metinde ön ek
# (prefix) olarak arandığı için "müfettiş yardımcısı" yazılsa bile
# "Müfettiş Yardımcılığı" başlığı da yakalanır.
_KOK_EKLERI = ("lari", "leri", "ligi", "lugu", "lik", "luk", "si", "su", "i", "u")
_KISA_KELIME = 4  # Bu uzunluk ve altındaki kelimeler (SOC, IAM, gişe...) birebir aranır.


def normalize(metin) -> str:
    """'İstanbul(Avr.)' -> 'istanbul avr', 'Müfettiş Yrd.' -> 'mufettis yrd'."""
    if not metin:
        return ""
    metin = unicodedata.normalize("NFC", str(metin)).translate(_TR_TABLO).lower()
    metin = unicodedata.normalize("NFKD", metin)
    metin = "".join(c for c in metin if not unicodedata.combining(c))
    return _ALNUM_DISI.sub(" ", metin).strip()


def tek_satir(metin) -> str:
    """Fazla boşlukları ve satır sonlarını temizler (görüntüleme için)."""
    return _BOSLUK.sub(" ", str(metin or "")).strip()


def kisa_hash(*parcalar, uzunluk: int = 12) -> str:
    ham = "␟".join(str(p) for p in parcalar)
    return hashlib.sha1(ham.encode("utf-8")).hexdigest()[:uzunluk]


def _kok(kelime: str) -> str:
    if len(kelime) <= 6:
        return kelime
    for ek in _KOK_EKLERI:
        if kelime.endswith(ek) and len(kelime) - len(ek) >= 5:
            return kelime[: -len(ek)]
    return kelime


@lru_cache(maxsize=8192)
def ifade_deseni(ifade: str):
    """Bir anahtar ifadeyi derlenmiş regex'e çevirir.

    - Tırnak içindeki ifadeler ("soc") birebir kelime olarak aranır.
    - 4 harf ve kısa kelimeler birebir, daha uzunları Türkçe ekleri kapsayacak
      şekilde kök + devam (ön ek) olarak aranır.
    """
    ham = (ifade or "").strip()
    birebir = len(ham) >= 2 and ham[0] == ham[-1] == '"'
    if birebir:
        ham = ham[1:-1]
    parcalar = []
    for ham_kelime in ham.split():
        yildiz = ham_kelime.endswith("*")  # "bank*" → bank ile başlayan her kelime
        tokenler = normalize(ham_kelime.rstrip("*")).split()
        for i, k in enumerate(tokenler):
            son = i == len(tokenler) - 1
            if birebir:
                parcalar.append(re.escape(k))
            elif yildiz and son:
                parcalar.append(re.escape(k) + r"[a-z0-9]*")
            elif len(k) <= _KISA_KELIME or k.isdigit():
                parcalar.append(re.escape(k))
            else:
                parcalar.append(re.escape(_kok(k)) + r"[a-z0-9]*")
    if not parcalar:
        return None
    return re.compile(r"(?<![a-z0-9])" + r"\s+".join(parcalar) + r"(?![a-z0-9])")


def ifade_gecer_mi(norm_metin: str, ifade: str) -> bool:
    desen = ifade_deseni(ifade)
    return bool(desen and desen.search(norm_metin))


def eslesen_ifadeler(metin: str, ifadeler: Iterable[str], normalize_et: bool = True) -> list[str]:
    """Metinde geçen ifadeleri (config'teki yazımlarıyla) döndürür."""
    norm = normalize(metin) if normalize_et else metin
    if not norm:
        return []
    return [i for i in ifadeler if ifade_gecer_mi(norm, i)]


def ifade_sayisi(metin: str, ifadeler: Iterable[str]) -> int:
    """Metinde geçen FARKLI ifade sayısı."""
    return len(set(eslesen_ifadeler(metin, ifadeler)))


def ifade_birebir_gecer_mi(norm_metin: str, norm_ifade: str) -> bool:
    """Normalleştirilmiş metinde ifadeyi tam kelime sınırlarıyla arar (ek toleransı yok)."""
    if not norm_ifade:
        return False
    return f" {norm_ifade} " in f" {norm_metin} "
