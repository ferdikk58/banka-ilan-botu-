"""Genel kariyer sayfası kaynağı (bankanın kendi sitesi veya bir ATS sayfası).

Üç yöntemden ilk sonuç vereni kullanılır:
  1) Sayfadaki schema.org JobPosting işaretlemesi (JSON-LD)
  2) config'te verilen CSS seçiciler (kart_secici, baslik_secici, konum_secici, link_secici)
  3) Otomatik: ilan bağlantısına benzeyen <a> etiketleri + çevresindeki kartın metni
"""
from __future__ import annotations

import logging
import re
from collections import OrderedDict
from urllib.parse import urldefrag, urljoin

from ..models import ILAN, Ilan
from ..text import kisa_hash, normalize, tek_satir
from .base import (
    Kaynak, corba, gereksizleri_sil, html_metin, jobposting_jsonld, jobposting_konum, kart_sinifi_mi,
    metin_parcalari,
)

log = logging.getLogger("bot.kariyer_sayfasi")

GENEL_ILAN_LINKI = re.compile(
    r"(is-ilan|ilan-detay|ilanlar?/|job|position|pozisyon|vacanc|opening|careers?/.+\d|kariyer/.+\d|apply)",
    re.I,
)
GENEL_LINK_METNI = {"detay", "detaylar", "incele", "basvur", "basvuru yap", "hemen basvur", "apply", "apply now",
                    "devami", "devamini oku", "more", "read more", "view", "goruntule", "ilani incele"}
KAPALI_IFADELER = ["başvuru süresi dolmuştur", "ilan kapanmıştır", "ilan yayından kaldırılmıştır",
                   "başvurular kapanmıştır", "no longer accepting", "position has been filled"]


def _kanonik(url: str) -> str:
    return urldefrag(url)[0].rstrip("/")


class KariyerSayfasiKaynagi(Kaynak):
    tip = "kariyer_sayfasi"
    gorunen_ad = "Kariyer Sayfası"

    @property
    def anahtar(self) -> str:
        return f"web:{kisa_hash(self.ayar.get('url', ''))}"

    def topla(self) -> list[Ilan]:
        url = self.ayar["url"]
        soup = corba(self.b.http.html(url, js=self.js_gerekli))
        ilanlar = self._jsonld(soup, url) or self._seciciler(soup, url) or self._otomatik(soup, url)
        if not ilanlar:
            log.warning("%s: sayfada ilan bulunamadı. Sayfa JavaScript ile yükleniyorsa \"js\": True, "
                        "farklı bir bağlantı yapısı varsa \"link_deseni\" ayarlayın.", self.etiket)
        return ilanlar

    def _ilan(self, baslik: str, link: str, konum: str = "", aciklama: str = "") -> Ilan:
        return Ilan(
            banka=self.banka["ad"], baslik=tek_satir(baslik)[:200], link=link, kaynak=self.ad,
            ilan_id=f"web-{kisa_hash(_kanonik(link))}", konum=tek_satir(konum)[:200],
            aciklama=aciklama, tur=ILAN, detay_destekli=bool(self.ayar.get("detay")),
        )

    def _jsonld(self, soup, url) -> list[Ilan]:
        sonuc = []
        for jp in jobposting_jsonld(soup):
            baslik = jp.get("title") or jp.get("name")
            link = jp.get("url") or jp.get("sameAs") or url
            if baslik:
                sonuc.append(self._ilan(baslik, urljoin(url, link), jobposting_konum(jp),
                                        html_metin(jp.get("description", ""))))
        return sonuc

    def _seciciler(self, soup, url) -> list[Ilan]:
        kart_secici = self.ayar.get("kart_secici")
        if not kart_secici:
            return []
        gereksizleri_sil(soup)
        sonuc = []
        for kart in soup.select(kart_secici):
            baslik_el = kart.select_one(self.ayar["baslik_secici"]) if self.ayar.get("baslik_secici") else None
            link_el = kart.select_one(self.ayar.get("link_secici") or "a[href]")
            konum_el = kart.select_one(self.ayar["konum_secici"]) if self.ayar.get("konum_secici") else None
            baslik = (baslik_el or link_el or kart).get_text(" ", strip=True)
            link = urljoin(url, link_el["href"]) if link_el and link_el.get("href") else url
            konum = konum_el.get_text(" ", strip=True) if konum_el else next(
                (p for p in metin_parcalari(kart) if self.b.konum.konum_metni_mi(p)), "")
            if baslik:
                sonuc.append(self._ilan(baslik, link, konum))
        return sonuc

    def _otomatik(self, soup, url) -> list[Ilan]:
        gereksizleri_sil(soup, iskelet=True)
        desen = re.compile(self.ayar["link_deseni"], re.I) if self.ayar.get("link_deseni") else GENEL_ILAN_LINKI
        gruplar: "OrderedDict[str, Ilan]" = OrderedDict()
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            tam = urljoin(url, href)
            if not desen.search(tam) or _kanonik(tam) == _kanonik(url):
                continue
            kart = a
            for _ in range(4):
                if kart_sinifi_mi(kart) or kart.parent is None or kart.parent.name in ("body", "html"):
                    break
                kart = kart.parent
            metin = tek_satir(a.get_text(" ", strip=True))
            if normalize(metin) in GENEL_LINK_METNI or len(metin) < 4:
                baslik_el = kart.find(["h1", "h2", "h3", "h4", "strong"])
                metin = tek_satir(baslik_el.get_text(" ", strip=True)) if baslik_el else metin
            if len(metin) < 4 or len(metin) > 200 or normalize(metin) in GENEL_LINK_METNI:
                continue
            konum = next((p for p in metin_parcalari(kart) if p != metin and self.b.konum.konum_metni_mi(p)), "")
            anahtar = _kanonik(tam)
            if anahtar not in gruplar:
                gruplar[anahtar] = self._ilan(metin, tam, konum)
        return list(gruplar.values())

    def detay(self, ilan: Ilan) -> None:
        if not self.ayar.get("detay"):
            return
        soup = corba(self.b.http.html(ilan.link, js=self.js_gerekli))
        jp = jobposting_jsonld(soup)
        if jp:
            ilan.aciklama = html_metin(jp[0].get("description", ""))
            ilan.konum = ilan.konum or jobposting_konum(jp[0])
            return
        tum = normalize(soup.get_text(" "))
        ilan.kapali = any(normalize(k) in tum for k in KAPALI_IFADELER)
        secici = self.ayar.get("aciklama_secici")
        if secici:
            el = soup.select_one(secici)
            ilan.aciklama = tek_satir(el.get_text(" ", strip=True))[:8000] if el else ""
            return
        # Seçici yoksa yalnızca <main>/<article> içeriği kullanılır; site altbilgisindeki
        # "Bilgi Güvenliği Politikası" gibi bağlantılar yanlış dışlamaya yol açmasın diye
        # header/footer/nav temizlenir. İkisi de yoksa açıklama boş bırakılır.
        gereksizleri_sil(soup, iskelet=True)
        el = soup.find("main") or soup.find("article")
        ilan.aciklama = tek_satir(el.get_text(" ", strip=True))[:8000] if el else ""
