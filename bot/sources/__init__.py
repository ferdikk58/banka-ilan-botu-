"""Kaynak fabrikası: config'teki banka ve kaynak tanımlarından kaynak nesneleri üretir."""
from __future__ import annotations

import logging

from .base import Baglam, Kaynak
from .html_page import KariyerSayfasiKaynagi
from .json_api import JsonApiKaynagi
from .kariyernet import KariyerNetKaynagi
from .page_watch import SayfaIzlemeKaynagi
from .rss import RssKaynagi

log = logging.getLogger("bot.kaynaklar")

TIPLER = {
    "kariyer_sayfasi": KariyerSayfasiKaynagi,
    "sayfa_izleme": SayfaIzlemeKaynagi,
    "rss": RssKaynagi,
    "json_api": JsonApiKaynagi,
}

__all__ = ["Baglam", "Kaynak", "TIPLER", "kaynaklari_olustur"]


def _uret(baglam: Baglam, banka: dict | None, ayar: dict) -> Kaynak | None:
    sinif = TIPLER.get(ayar.get("tip", ""))
    if sinif is None:
        log.warning("Bilinmeyen kaynak tipi %r (%s) atlandı.", ayar.get("tip"), ayar.get("ad"))
        return None
    if sinif is not RssKaynagi and not banka:
        log.warning("%r kaynağının bağlı olduğu banka bulunamadı; 'banka' alanını kontrol edin.", ayar.get("ad"))
        return None
    if "url" not in ayar:
        log.warning("%r kaynağında 'url' eksik; atlandı.", ayar.get("ad"))
        return None
    return sinif(baglam, banka, ayar)


def kaynaklari_olustur(baglam: Baglam) -> list[Kaynak]:
    cfg = baglam.cfg
    bankalar = cfg.aktif_bankalar()
    ada_gore = {b["ad"]: b for b in bankalar}
    kaynaklar: list[Kaynak] = []

    for banka in bankalar:
        if cfg.KARIYERNET_AKTIF:
            for fpi in banka.get("kariyernet") or []:
                kaynaklar.append(KariyerNetKaynagi(baglam, banka, fpi=fpi))
            if banka.get("kariyernet_arama"):
                kaynaklar.append(KariyerNetKaynagi(baglam, banka, arama=banka["kariyernet_arama"]))
        for ayar in banka.get("kaynaklar") or []:
            if ayar.get("aktif", True):
                k = _uret(baglam, banka, ayar)
                if k:
                    kaynaklar.append(k)

    for ayar in cfg.EK_KAYNAKLAR or []:
        if not ayar.get("aktif", True):
            continue
        banka = ada_gore.get(ayar.get("banka", ""))
        if banka is None and ayar.get("banka"):
            log.info("%r kaynağının bankası (%s) aktif değil; atlandı.", ayar.get("ad"), ayar.get("banka"))
            continue
        k = _uret(baglam, banka, ayar)
        if k:
            kaynaklar.append(k)

    if cfg.HABER_BESLEMELERI_AKTIF:
        for ayar in cfg.RSS_KAYNAKLARI or []:
            if ayar.get("aktif", True):
                k = _uret(baglam, ada_gore.get(ayar.get("banka", "")), {**ayar, "tip": "rss"})
                if k:
                    kaynaklar.append(k)

    # Aynı anahtar iki kez tanımlandıysa (ör. aynı profil numarası) tekini tut
    gorulen: set[str] = set()
    tekil = []
    for k in kaynaklar:
        if k.anahtar not in gorulen:
            gorulen.add(k.anahtar)
            tekil.append(k)
    return tekil
