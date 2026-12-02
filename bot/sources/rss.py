"""RSS / Atom kaynağı (Google Haberler, Google Alerts, rss.app, FetchRSS ...)."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from lxml import etree

from ..models import HABER, ILAN, Ilan, KaynakHatasi
from ..text import kisa_hash, tek_satir
from .base import Kaynak, html_metin

log = logging.getLogger("bot.rss")


@dataclass
class RssOgesi:
    baslik: str
    link: str
    kimlik: str
    tarih: datetime | None
    ozet: str
    yayinci: str


def _yerel(el) -> str:
    return etree.QName(el).localname.lower() if isinstance(el.tag, str) else ""


def _tarih(metin: str | None) -> datetime | None:
    if not metin:
        return None
    metin = metin.strip()
    try:
        t = parsedate_to_datetime(metin)
    except (TypeError, ValueError, IndexError):
        try:
            t = datetime.fromisoformat(metin.replace("Z", "+00:00"))
        except ValueError:
            return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def rss_ayristir(icerik: bytes) -> list[RssOgesi]:
    parser = etree.XMLParser(recover=True, resolve_entities=False, no_network=True)
    try:
        kok = etree.fromstring(icerik, parser)
    except etree.XMLSyntaxError as e:
        raise KaynakHatasi(f"RSS okunamadı: {e}") from e
    if kok is None:
        raise KaynakHatasi("RSS boş veya geçersiz")
    ogeler: list[RssOgesi] = []
    for el in kok.iter():
        if _yerel(el) not in ("item", "entry"):
            continue
        alanlar: dict[str, str] = {}
        link = ""
        yayinci = ""
        for c in el:
            ad = _yerel(c)
            if ad == "link":
                href = c.get("href")
                if href and (c.get("rel") in (None, "alternate") or not link):
                    link = href
                elif not href and (c.text or "").strip():
                    link = c.text.strip()
            elif ad == "source":
                yayinci = tek_satir(c.text or "")
            elif ad not in alanlar:
                alanlar[ad] = "".join(c.itertext())
        baslik = tek_satir(alanlar.get("title", ""))
        if not baslik:
            continue
        ozet = html_metin(alanlar.get("description") or alanlar.get("summary") or alanlar.get("content") or "")
        tarih = _tarih(alanlar.get("pubdate") or alanlar.get("published") or alanlar.get("updated")
                       or alanlar.get("date"))
        kimlik = tek_satir(alanlar.get("guid") or alanlar.get("id") or link or baslik)
        ogeler.append(RssOgesi(baslik, link, kimlik, tarih, ozet[:4000], yayinci))
    return ogeler


class RssKaynagi(Kaynak):
    tip = "rss"
    gorunen_ad = "RSS"

    @property
    def anahtar(self) -> str:
        return f"rss:{kisa_hash(self.ayar.get('url', ''))}"

    @property
    def etiket(self) -> str:
        return self.ad

    def topla(self) -> list[Ilan]:
        # Beslemeler otomatik okuyucular için yayımlanır; robots.txt tarama kuralı uygulanmaz.
        yanit = self.b.http.get(self.ayar["url"], robots=False)
        tur = HABER if self.ayar.get("tur", "ilan") == "haber" else ILAN
        sinir = datetime.now(timezone.utc) - timedelta(days=int(self.b.cfg.RSS_MAKS_YAS_GUN))
        sonuc = []
        for o in rss_ayristir(yanit.content):
            if o.tarih and o.tarih < sinir:
                continue
            baslik = o.baslik
            if o.yayinci and baslik.endswith(f" - {o.yayinci}"):
                baslik = baslik[: -len(o.yayinci) - 3]
            if tur == HABER:
                bankalar = self.b.bankalar.bul_hepsi(baslik)
                if not bankalar:
                    continue
                banka = ", ".join(bankalar)
            else:
                banka = (self.banka or {}).get("ad") or self.ayar.get("banka") or self.b.bankalar.bul(
                    f"{baslik} {o.ozet}")
                if not banka:
                    continue
            ilan = Ilan(
                banka=banka, baslik=baslik, link=o.link or self.ayar["url"], kaynak=self.ad,
                ilan_id=f"rss-{kisa_hash(o.kimlik)}", aciklama=o.ozet, tur=tur, tarih=o.tarih,
            )
            if o.yayinci:
                ilan.ekstra["yayinci"] = o.yayinci
            sonuc.append(ilan)
        return sonuc
