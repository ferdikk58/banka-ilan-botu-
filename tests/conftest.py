"""Ortak test yardımcıları: ağsız (offline) çalışan sahte HTTP, kaynak ve bildirici."""
from __future__ import annotations

import copy
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

from bot.models import KaynakHatasi  # noqa: E402
from bot.notifier import ilan_mesaji  # noqa: E402
from bot.settings import Ayarlar  # noqa: E402
from bot.sources.base import Kaynak  # noqa: E402

FIXTURE = KOK / "tests" / "fixtures"


def fixture_oku(ad: str) -> bytes:
    return (FIXTURE / ad).read_bytes()


def google_news_fixture() -> bytes:
    simdi = datetime.now(timezone.utc)
    metin = (FIXTURE / "google_news.xml").read_text(encoding="utf-8")
    metin = (metin.replace("{GUN1}", format_datetime(simdi - timedelta(days=1)))
             .replace("{GUN2}", format_datetime(simdi - timedelta(days=2)))
             .replace("{ESKI}", format_datetime(simdi - timedelta(days=400))))
    return metin.encode("utf-8")


@pytest.fixture
def cfg(tmp_path):
    return Ayarlar.yukle(
        KOK / "config.py",
        KAYIT_DOSYASI=str(tmp_path / "seen_jobs.json"),
        DISLANAN_DOSYASI=str(tmp_path / "excluded_jobs.json"),
        SESSIZ_SAATLER=None,
    )


class SahteYanit:
    def __init__(self, icerik: bytes, json_veri=None):
        self.content = icerik
        self.text = icerik.decode("utf-8", "replace")
        self._json = json_veri
        self.headers = {"Content-Type": "text/html"}

    def json(self):
        if self._json is None:
            raise ValueError("json yok")
        return self._json


class SahteHttp:
    """URL → içerik eşlemesiyle çalışan, ağa çıkmayan HTTP istemcisi."""

    def __init__(self, harita: dict):
        self.harita = harita
        self.istekler: list[str] = []

    def _bul(self, url):
        if url in self.harita:
            return self.harita[url]
        for anahtar, deger in self.harita.items():
            if url.startswith(anahtar):
                return deger
        raise KaynakHatasi(f"HTTP 404: {url}")

    def get(self, url, robots=True, **kw):
        self.istekler.append(url)
        deger = self._bul(url)
        if isinstance(deger, Exception):
            raise deger
        if isinstance(deger, (dict, list)):
            return SahteYanit(b"{}", deger)
        return SahteYanit(deger)

    post = get

    def html(self, url, js=False, **kw):
        return self.get(url).content

    def kapat(self):
        pass


class SahteBildirici:
    def __init__(self, basarili: bool = True):
        self.basarili = basarili
        self.mesajlar: list[str] = []
        self.hazir = True
        self.kuru = False

    def gonder(self, metin, sessiz=None):
        if self.basarili:
            self.mesajlar.append(metin)
        return self.basarili

    def ilan_gonder(self, ilan, konum):
        return self.gonder(ilan_mesaji(ilan, konum))


class SahteKaynak(Kaynak):
    tip = "sahte"

    def __init__(self, baglam, banka, ilanlar, anahtar="sahte:1", detaylar=None, hata=None):
        super().__init__(baglam, banka, {"ad": "Sahte"})
        self._ilanlar = ilanlar
        self._anahtar = anahtar
        self.detaylar = detaylar or {}
        self.hata = hata

    @property
    def anahtar(self):
        return self._anahtar

    def topla(self):
        if self.hata:
            raise KaynakHatasi(self.hata)
        return [copy.deepcopy(i) for i in self._ilanlar]

    def detay(self, ilan):
        d = self.detaylar.get(ilan.ilan_id)
        if d is None:
            return
        if isinstance(d, Exception):
            raise d
        ilan.aciklama = d.get("aciklama", "")
        ilan.kapali = d.get("kapali", False)
        if d.get("konum"):
            ilan.konum = d["konum"]
