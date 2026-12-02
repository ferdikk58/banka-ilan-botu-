"""Kaynak adaptörlerinin ortak taban sınıfı ve HTML yardımcıları."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from bs4 import BeautifulSoup

from ..text import normalize, tek_satir

if TYPE_CHECKING:  # pragma: no cover
    from ..filters import BankaEslestirici
    from ..http import HttpIstemci
    from ..locations import KonumCozucu
    from ..models import Ilan
    from ..settings import Ayarlar
    from ..storage import Depo


@dataclass
class Baglam:
    """Kaynakların ihtiyaç duyduğu ortak nesneler."""
    cfg: "Ayarlar"
    http: "HttpIstemci"
    bankalar: "BankaEslestirici"
    konum: "KonumCozucu"
    depo: "Depo"


class Kaynak:
    tip = "temel"
    gorunen_ad = "Web"

    def __init__(self, baglam: Baglam, banka: dict | None, ayar: dict | None = None):
        self.b = baglam
        self.banka = banka
        self.ayar = dict(ayar or {})
        self.ad = self.ayar.get("ad") or self.gorunen_ad

    @property
    def anahtar(self) -> str:
        """Durum dosyasında kullanılan kalıcı kimlik."""
        return f"{self.tip}:{normalize(self.ayar.get('url') or self.ad).replace(' ', '-')[:120]}"

    @property
    def etiket(self) -> str:
        banka = self.banka["ad"] if self.banka else "—"
        return f"{banka} · {self.ad}"

    @property
    def js_gerekli(self) -> bool:
        return bool(self.ayar.get("js"))

    def topla(self) -> list["Ilan"]:  # pragma: no cover - alt sınıflar uygular
        raise NotImplementedError

    def detay(self, ilan: "Ilan") -> None:
        """Detay sayfasından açıklama/konum/kapalı bilgisini doldurur (varsayılan: yok)."""
        return None


# ───────────────────────── HTML yardımcıları ─────────────────────────

def corba(icerik) -> BeautifulSoup:
    return BeautifulSoup(icerik, "lxml")


def jobposting_jsonld(soup: BeautifulSoup) -> list[dict]:
    """Sayfadaki schema.org JobPosting nesneleri (Google for Jobs işaretlemesi)."""
    sonuc: list[dict] = []

    def gez(nesne):
        if isinstance(nesne, list):
            for x in nesne:
                gez(x)
        elif isinstance(nesne, dict):
            tur = nesne.get("@type")
            turler = tur if isinstance(tur, list) else [tur]
            if "JobPosting" in turler:
                sonuc.append(nesne)
            for anahtar in ("@graph", "itemListElement", "item", "mainEntity"):
                if anahtar in nesne:
                    gez(nesne[anahtar])

    for etiket in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)}):
        try:
            gez(json.loads(etiket.string or etiket.get_text() or ""))
        except (ValueError, TypeError):
            continue
    return sonuc


def jobposting_konum(jp: dict) -> str:
    """JobPosting.jobLocation → "İstanbul, Ümraniye" gibi metin."""
    yerler = jp.get("jobLocation") or []
    if isinstance(yerler, dict):
        yerler = [yerler]
    parcalar: list[str] = []
    for yer in yerler:
        adres = (yer or {}).get("address") or {}
        if isinstance(adres, str):
            parcalar.append(adres)
            continue
        for alan in ("addressRegion", "addressLocality"):
            deger = adres.get(alan)
            if deger and deger not in parcalar:
                parcalar.append(str(deger))
    if not parcalar and jp.get("jobLocationType") == "TELECOMMUTE":
        parcalar.append("Uzaktan")
    return ", ".join(parcalar)


def html_metin(icerik: str) -> str:
    if not icerik:
        return ""
    if "<" not in icerik:
        return tek_satir(icerik)
    return tek_satir(BeautifulSoup(icerik, "lxml").get_text(" "))


def gereksizleri_sil(soup: BeautifulSoup, iskelet: bool = False) -> None:
    """script/style vb. kaldırır; iskelet=True ise header/footer/nav/aside da kaldırılır."""
    etiketler = ["script", "style", "noscript", "svg", "template", "iframe"]
    if iskelet:
        etiketler += ["header", "footer", "nav", "aside", "form"]
    for t in soup(etiketler):
        t.decompose()


_KART_SINIFI = re.compile(r"(card|item|ilan|job|position|pozisyon|vacanc|opening|result|list-?row)", re.I)


def sinif(el) -> str:
    return " ".join(el.get("class", []) or []) if hasattr(el, "get") else ""


def kart_sinifi_mi(el) -> bool:
    return el.name in ("li", "article", "tr") or bool(_KART_SINIFI.search(sinif(el)))


def metin_parcalari(el) -> list[str]:
    return [t for t in (tek_satir(s) for s in el.stripped_strings) if t]


def bolum_kes(satirlar: list[str], baslangiclar: list[str], bitisler: list[str]) -> str:
    """Satırlar arasında başlangıç işaretinden bitiş işaretine kadar olan bölümü döndürür."""
    norm = [normalize(s) for s in satirlar]
    bas_n = [normalize(b) for b in baslangiclar]
    bit_n = [normalize(b) for b in bitisler]
    bas = next((i for i, s in enumerate(norm) if any(s.startswith(b) for b in bas_n)), None)
    if bas is None:
        return ""
    bit = next((j for j in range(bas + 1, len(norm)) if any(norm[j].startswith(b) for b in bit_n)), len(norm))
    return tek_satir(" ".join(satirlar[bas + 1:bit]))[:8000]
