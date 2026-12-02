"""Sayfa izleme kaynağı: resmi duyuru sayfalarında YENİ beliren satır/bağlantıları yakalar.

İlk taramada sayfanın mevcut satırları yalnızca kaydedilir (bildirim yok). Sonraki
taramalarda yeni çıkan her satır bir "duyuru" adayı olur ve filtrelerden geçerse
(ör. "Uzman Yardımcısı İşe Alım İlanı") bildirilir.
"""
from __future__ import annotations

from urllib.parse import urljoin

from ..models import DUYURU, Ilan
from ..text import kisa_hash, normalize, tek_satir
from .base import Kaynak, corba, gereksizleri_sil

_BLOK_ETIKETLER = ["h1", "h2", "h3", "h4", "h5", "h6", "li", "p", "td", "th", "dt", "dd", "div"]


def satirlari_cikar(icerik, temel_url: str, secici: str | None = None) -> dict[str, tuple[str, str]]:
    """{anahtar: (metin, link)} — bağlantılar ve kısa metin blokları."""
    soup = corba(icerik)
    gereksizleri_sil(soup)
    alan = (soup.select_one(secici) if secici else None) or soup.body or soup
    ogeler: dict[str, tuple[str, str]] = {}
    link_metinleri: set[str] = set()
    for a in alan.find_all("a", href=True):
        metin = tek_satir(a.get_text(" ", strip=True))
        href = a["href"].strip()
        if not (8 <= len(metin) <= 250) or href.startswith(("javascript:", "mailto:", "tel:")):
            continue
        link = urljoin(temel_url, href)
        ogeler[kisa_hash(normalize(metin), link)] = (metin, link)
        link_metinleri.add(normalize(metin))
    for el in alan.find_all(_BLOK_ETIKETLER):
        if el.find(_BLOK_ETIKETLER):  # yalnızca en içteki bloklar (dev kapsayıcıları atla)
            continue
        metin = tek_satir(el.get_text(" ", strip=True))
        if not (12 <= len(metin) <= 300) or normalize(metin) in link_metinleri:
            continue  # yalnızca bir bağlantıyı saran blok: bağlantı zaten alındı
        ogeler.setdefault(kisa_hash(normalize(metin), ""), (metin, ""))
    return ogeler


class SayfaIzlemeKaynagi(Kaynak):
    tip = "sayfa_izleme"
    gorunen_ad = "Resmi Duyuru"

    @property
    def anahtar(self) -> str:
        return f"izleme:{kisa_hash(self.ayar.get('url', ''), self.ayar.get('secici') or '')}"

    def topla(self) -> list[Ilan]:
        url = self.ayar["url"]
        ogeler = satirlari_cikar(self.b.http.html(url, js=self.js_gerekli), url, self.ayar.get("secici"))
        onceki = self.b.depo.izleme_al(self.anahtar)
        self.b.depo.izleme_kaydet(self.anahtar, set(ogeler))
        if onceki is None:
            return []  # İlk tarama: yalnızca mevcut durumu kaydet
        yeniler = []
        for anahtar, (metin, link) in ogeler.items():
            if anahtar in onceki:
                continue
            yeniler.append(Ilan(
                banka=self.banka["ad"], baslik=metin[:200], link=link or url, kaynak=self.ad,
                ilan_id=f"duyuru-{kisa_hash(normalize(metin), link)}", tur=DUYURU,
            ))
        return yeniler
