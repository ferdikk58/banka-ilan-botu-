"""Kariyer.net firma ilan listesi kaynağı.

Firma profil sayfalarındaki "Tümünü Gör" bağlantısının açtığı liste kullanılır:
  https://www.kariyer.net/is-ilanlari?fpi=<profil no>&hc=T&scj=true&cp=<sayfa>
Bu sayfalar sunucu tarafında oluşturulur; her kartta başlık, firma ve konum
(ör. "İstanbul(Asya)") bulunur. Listede başka firmaların "Sponsorlu" kartları da
çıkabildiği için her kartın firma adı bankayla karşılaştırılır.
"""
from __future__ import annotations

import logging
import re
from collections import OrderedDict
from urllib.parse import quote_plus

from ..models import ILAN, Ilan
from ..text import normalize, tek_satir
from .base import (
    Kaynak, bolum_kes, corba, gereksizleri_sil, html_metin, jobposting_jsonld, jobposting_konum,
    kart_sinifi_mi, metin_parcalari, sinif,
)

log = logging.getLogger("bot.kariyernet")

KOK = "https://www.kariyer.net"
ILAN_HREF = re.compile(r"/is-ilani/([a-z0-9-]+?)-(\d{5,})(?:[/?#]|$)")

_BASLIK_SINIF = re.compile(r"(title|baslik|position-name|job-name|jobname)", re.I)
_ALT_BASLIK = re.compile(r"sub-?title|subtitle", re.I)
_FIRMA_SINIF = re.compile(r"(company|firma|employer|subtitle|sub-title)", re.I)
_KONUM_SINIF = re.compile(r"(location|konum|city|\bloc\b)", re.I)
_META = re.compile(
    r"^(is yerinde|hibrit|uzaktan|remote|onsite|tam zamanli|yari zamanli|part time|full time|"
    r"proje bazli|donemsel|stajyer|update|yeni|bugun|dun|sponsored|sponsorlu|"
    r"\d+\s*(gun|saat|dakika|hafta|ay|day|hour)s?)", re.I)
_FIRMA_IPUCU = re.compile(r"\b(bank|banka|bankasi|katilim|a s|anonim|finans|yatirim|holding|group|grubu)\b")

KAPALI_IFADELER = [
    "başvuruları artık kabul etmiyor", "artık başvuru kabul etmiyor", "ilan yayından kaldırılmıştır",
    "no longer accepting applications",
]
ACIKLAMA_BASLANGIC = [
    "İş İlanı Hakkında", "GENEL NİTELİKLER VE İŞ TANIMI", "İlan Hakkında", "About Job",
    "QUALIFICATIONS AND JOB DESCRIPTION", "About the Job",
]
ACIKLAMA_BITIS = [
    "Aday Kriterleri", "Preferred Candidate", "Candidate Criteria", "Şirket Hakkında", "About Company",
    "Bu Pozisyon İçin Sık Paylaşılan", "Yan Haklar", "Kariyer Tavsiyeleri",
    "Bu İlanla Birlikte Görüntülenenler", "Pozisyon Bilgileri", "Hakkımızda",
]


# ───────────────────────── ayrıştırıcılar (testlerde de kullanılır) ─────────────────────────

def _kapsayici(a, ilan_no: str):
    """Bir ilan bağlantısının ait olduğu kart öğesini bulur."""
    if len(metin_parcalari(a)) >= 3:
        return a  # Kartın tamamı <a> ile sarılmış
    dugum = a
    for _ in range(6):
        ust = dugum.parent
        if ust is None or ust.name in ("body", "html", "[document]"):
            break
        baska = {m.group(2) for x in ust.find_all("a", href=True) if (m := ILAN_HREF.search(x["href"]))}
        if baska - {ilan_no}:
            break
        dugum = ust
        if len(metin_parcalari(dugum)) >= 3 and kart_sinifi_mi(dugum):
            return dugum
    return dugum


def _sinifli_metin(kart, desen, haric=None) -> str:
    for el in kart.find_all(True):
        s = sinif(el)
        if s and desen.search(s) and not (haric and haric.search(s)):
            metin = tek_satir(el.get_text(" ", strip=True))
            if 2 <= len(metin) <= 200:
                return metin
    return ""


def _baslik(kart, baglantilar, parcalar) -> str:
    metin = _sinifli_metin(kart, _BASLIK_SINIF, _ALT_BASLIK)
    if metin:
        return metin
    for h in kart.find_all(["h1", "h2", "h3", "h4"]):
        metin = tek_satir(h.get_text(" ", strip=True))
        if metin:
            return metin
    for a in baglantilar:
        if len(metin_parcalari(a)) == 1:
            metin = tek_satir(a.get_text(" ", strip=True))
            if 3 <= len(metin) <= 180:
                return metin
    for a in baglantilar:
        metin = tek_satir(a.get("title") or "")
        if 3 <= len(metin) <= 180:
            return metin
    return parcalar[0] if parcalar else ""


def kartlari_ayristir(icerik, konum_cozucu) -> list[dict]:
    """Kariyer.net liste sayfasındaki ilan kartları."""
    soup = corba(icerik)
    gereksizleri_sil(soup)
    gruplar: "OrderedDict[str, list]" = OrderedDict()
    sluglar: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        m = ILAN_HREF.search(a["href"])
        if m:
            gruplar.setdefault(m.group(2), []).append(a)
            sluglar.setdefault(m.group(2), m.group(1))

    kartlar = []
    for ilan_no, baglantilar in gruplar.items():
        kart = _kapsayici(baglantilar[0], ilan_no)
        parcalar = metin_parcalari(kart)
        baslik = _baslik(kart, baglantilar, parcalar)

        konum = _sinifli_metin(kart, _KONUM_SINIF)
        if konum and not konum_cozucu.konum_metni_mi(konum):
            konum = ""
        if not konum:
            konum = next((p for p in parcalar if p != baslik and konum_cozucu.konum_metni_mi(p)), "")

        firma = _sinifli_metin(kart, _FIRMA_SINIF, _BASLIK_SINIF)
        if firma and (firma == baslik or firma == konum):
            firma = ""
        if not firma:
            for p in parcalar:
                n = normalize(p)
                if p in (baslik, konum) or _META.match(n):
                    continue
                if _FIRMA_IPUCU.search(n):
                    firma = p
                    break

        tum_metin = normalize(" ".join(parcalar) + " " + " ".join(sinif(e) for e in kart.find_all(True)))
        sponsorlu = " sponsor" in f" {tum_metin}" or "sponsorlu" in tum_metin
        kartlar.append({
            "no": ilan_no,
            "slug": sluglar[ilan_no],
            "link": f"{KOK}/is-ilani/{sluglar[ilan_no]}-{ilan_no}",
            "baslik": baslik,
            "firma": firma,
            "konum": konum,
            "sponsorlu": sponsorlu,
        })
    return kartlar


def detay_ayristir(icerik, konum_cozucu) -> dict:
    """Kariyer.net ilan detay sayfası → {"kapali", "konum", "aciklama"}."""
    soup = corba(icerik)
    jp = jobposting_jsonld(soup)
    gereksizleri_sil(soup, iskelet=True)
    satirlar = [s for s in (tek_satir(x) for x in soup.get_text("\n").split("\n")) if s]
    tum = normalize(" ".join(satirlar[:400]))
    kapali = any(normalize(k) in tum for k in KAPALI_IFADELER)

    konum = jobposting_konum(jp[0]) if jp else ""
    if not konum:
        h1 = soup.find("h1")
        baslik = tek_satir(h1.get_text(" ", strip=True)) if h1 else ""
        bas = next((i for i, s in enumerate(satirlar) if baslik and s == baslik), 0)
        konum = next((s for s in satirlar[bas + 1: bas + 15] if konum_cozucu.konum_metni_mi(s)), "")

    aciklama = html_metin(jp[0].get("description", "")) if jp else ""
    if not aciklama:
        aciklama = bolum_kes(satirlar, ACIKLAMA_BASLANGIC, ACIKLAMA_BITIS)
    return {"kapali": kapali, "konum": konum, "aciklama": aciklama}


# ───────────────────────── kaynak sınıfı ─────────────────────────

class KariyerNetKaynagi(Kaynak):
    tip = "kariyernet"
    gorunen_ad = "Kariyer.net"

    def __init__(self, baglam, banka: dict, fpi: int | None = None, arama: str | None = None):
        super().__init__(baglam, banka, {"ad": "Kariyer.net"})
        if not fpi and not arama:
            raise ValueError("fpi veya arama gerekli")
        self.fpi = int(fpi) if fpi else None
        self.arama = arama
        self._slug_adlari = [normalize(a).replace(" ", "-")
                             for a in [banka["ad"], *banka.get("isimler", [])] if normalize(a)]

    @property
    def anahtar(self) -> str:
        if self.fpi:
            return f"kariyernet:{self.fpi}"
        return f"kariyernet-ara:{normalize(self.arama).replace(' ', '-')}"

    @property
    def etiket(self) -> str:
        ek = f"profil {self.fpi}" if self.fpi else f"arama '{self.arama}'"
        return f"{self.banka['ad']} · Kariyer.net ({ek})"

    def _url(self, sayfa: int) -> str:
        if self.fpi:
            temel = f"{KOK}/is-ilanlari?fpi={self.fpi}&hc=T&scj=true"
        else:
            temel = f"{KOK}/is-ilanlari?kw={quote_plus(self.arama)}"
        return temel if sayfa == 1 else f"{temel}&cp={sayfa}"

    def _slug_uyar(self, slug: str) -> bool:
        cevre = f"-{slug}-"
        return any(slug.startswith(a + "-") or f"-{a}-" in cevre for a in self._slug_adlari)

    def _bankaya_ait(self, kart: dict) -> bool:
        firma_uyar = bool(kart["firma"]) and self.b.bankalar.ait_mi(kart["firma"], self.banka)
        if firma_uyar or self._slug_uyar(kart["slug"]):
            return True
        if kart["firma"] or kart["sponsorlu"]:
            return False
        return self.fpi is not None  # Firma okunamadı: profil listesindeyse kabul et

    def topla(self) -> list[Ilan]:
        maks = max(1, int(self.b.cfg.KARIYERNET_MAKS_SAYFA))
        ilanlar: "OrderedDict[str, Ilan]" = OrderedDict()
        for sayfa in range(1, maks + 1):
            yanit = self.b.http.get(self._url(sayfa))
            kartlar = kartlari_ayristir(yanit.content, self.b.konum)
            if sayfa == 1 and not kartlar and b"/is-ilani/" not in yanit.content and len(yanit.content) > 2000:
                log.info("%s: hiç ilan kartı yok (firmanın açık ilanı olmayabilir).", self.etiket)
            yeni = 0
            for kart in kartlar:
                if kart["no"] in ilanlar or not self._bankaya_ait(kart):
                    continue
                ilanlar[kart["no"]] = Ilan(
                    banka=self.banka["ad"], baslik=kart["baslik"], link=kart["link"], kaynak="Kariyer.net",
                    ilan_id=f"kariyernet-{kart['no']}", konum=kart["konum"], tur=ILAN, detay_destekli=True,
                )
                yeni += 1
            if yeni == 0 or len(kartlar) < 30:
                break
        return list(ilanlar.values())

    def detay(self, ilan: Ilan) -> None:
        yanit = self.b.http.get(ilan.link)
        bilgi = detay_ayristir(yanit.content, self.b.konum)
        ilan.kapali = bilgi["kapali"]
        if bilgi["konum"] and (not ilan.konum or "il daha" in normalize(ilan.konum) or len(bilgi["konum"]) > len(ilan.konum)):
            ilan.konum = bilgi["konum"]
        ilan.aciklama = bilgi["aciklama"]
