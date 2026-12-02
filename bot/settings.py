"""config.py dosyasını yükler; eksik ayarlar için güvenli varsayılanlar sağlar."""
from __future__ import annotations

import importlib.util
import logging
from pathlib import Path

log = logging.getLogger("bot.ayarlar")

VARSAYILANLAR = {
    "BANKA_GRUPLARI": [],
    "EK_KAYNAKLAR": [],
    "HABER_BESLEMELERI_AKTIF": True,
    "RSS_KAYNAKLARI": [],
    "HABER_ANAHTAR_KELIMELERI": [],
    "DUYURU_HARIC_KELIMELER": [],
    "RSS_MAKS_YAS_GUN": 7,
    "HABER_TEKRAR_PENCERESI_GUN": 14,
    "POZISYON_FILTRESI_AKTIF": True,
    "POZISYON_ACIKLAMADA_DA_ARA": False,
    "POZISYON_ANAHTAR_KELIMELERI": [],
    "ISTENMEYEN_POZISYONLAR": [],
    "DISLAMA_KELIMELERI": [],
    "DISLAMA_BASLIKTA_ARA": True,
    "DISLAMA_ACIKLAMADA_ARA": True,
    "ACIKLAMA_DISLAMA_ESIGI": 1,
    "DISLANANLARI_KAYDET": True,
    "HEDEF_KONUMLAR": {},
    "EK_SEMT_ILCE_ESLESMELERI": {},
    "KONUM_BILINMEYEN_ILANLAR": "atla",
    "TURKIYE_GENELI_ILANLARI_DAHIL": True,
    "GENEL_MUDURLUK_ISTANBUL_SAY": True,
    "HABER_DUYURU_KONUM_ZORUNLU": False,
    "MESAJDA_KAYNAK_GOSTER": True,
    "SESSIZ_SAATLER": (0, 8),
    "MAKS_BILDIRIM": 40,
    "ILK_CALISMA_MODU": "ozet",
    "FILTRE_DEGISINCE_OZET": True,
    "HATA_BILDIRIM_ESIGI": 3,
    "KARIYERNET_AKTIF": True,
    "KARIYERNET_MAKS_SAYFA": 3,
    "DETAY_SAYFASI_KONTROLU": True,
    "MAKS_DETAY_ISTEGI": 40,
    "HTTP_ZAMAN_ASIMI": 25,
    "ALAN_ADI_BEKLEME_SN": 1.5,
    "ROBOTS_TXT_UYULSUN": True,
    "HTTP_USER_AGENT": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "KAYIT_DOSYASI": "seen_jobs.json",
    "DISLANAN_DOSYASI": "excluded_jobs.json",
    "KAYIT_SAKLAMA_GUN": 120,
    "TEKRAR_ENGELLEME_GUN": 30,
}

_SECENEKLER = {
    "ILK_CALISMA_MODU": {"ozet", "sessiz", "tek_tek"},
    "KONUM_BILINMEYEN_ILANLAR": {"atla", "gonder"},
}


class Ayarlar:
    """config.py içeriğini nitelik olarak sunar (cfg.POZISYON_ANAHTAR_KELIMELERI gibi)."""

    def __init__(self, modul=None, **ezmeler):
        for ad, varsayilan in VARSAYILANLAR.items():
            setattr(self, ad, getattr(modul, ad, varsayilan) if modul is not None else varsayilan)
        for ad, deger in ezmeler.items():
            setattr(self, ad, deger)
        self._dogrula()

    @classmethod
    def yukle(cls, yol: str | Path = "config.py", **ezmeler) -> "Ayarlar":
        yol = Path(yol)
        if not yol.exists():
            raise FileNotFoundError(f"Ayar dosyası bulunamadı: {yol}")
        spec = importlib.util.spec_from_file_location("kullanici_config", yol)
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        return cls(modul, **ezmeler)

    def _dogrula(self) -> None:
        for ad, gecerli in _SECENEKLER.items():
            deger = getattr(self, ad)
            if deger not in gecerli:
                log.warning("%s için geçersiz değer %r; varsayılan %r kullanılıyor.",
                            ad, deger, VARSAYILANLAR[ad])
                setattr(self, ad, VARSAYILANLAR[ad])
        if not self.HEDEF_KONUMLAR:
            log.warning("HEDEF_KONUMLAR boş: konum filtresi hiçbir ilanı eşleştiremez.")

    def aktif_bankalar(self) -> list[dict]:
        """Aktif gruplardaki aktif bankalar (config sırasıyla)."""
        sonuc = []
        for grup in self.BANKA_GRUPLARI or []:
            if not grup.get("aktif", True):
                continue
            for banka in grup.get("bankalar", []):
                if banka.get("aktif", True):
                    kopya = dict(banka)
                    kopya.setdefault("grup", grup.get("ad", ""))
                    sonuc.append(kopya)
        return sonuc
