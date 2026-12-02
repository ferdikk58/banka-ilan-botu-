"""Pozisyon, dışlama (siber/BG) ve konum filtreleri."""
from __future__ import annotations

import json
from dataclasses import dataclass

from .locations import BELIRSIZ, BILINMIYOR, DIGER_SEHIR, ESLESTI, KonumCozucu, KonumSonucu
from .models import DUYURU, HABER, Ilan
from .text import eslesen_ifadeler, ifade_birebir_gecer_mi, kisa_hash, normalize


@dataclass
class Karar:
    gecti: bool
    sebep: str = ""


class FiltreMotoru:
    def __init__(self, cfg):
        self.cfg = cfg
        self.konum_cozucu = KonumCozucu(
            cfg.HEDEF_KONUMLAR,
            ek_semtler=cfg.EK_SEMT_ILCE_ESLESMELERI,
            turkiye_geneli_dahil=cfg.TURKIYE_GENELI_ILANLARI_DAHIL,
            genel_mudurluk_istanbul=cfg.GENEL_MUDURLUK_ISTANBUL_SAY,
        )

    # ------------------------------------------------------------ dışlama
    def baslik_dislama(self, ilan: Ilan) -> list[str]:
        if not self.cfg.DISLAMA_BASLIKTA_ARA:
            return []
        return eslesen_ifadeler(ilan.baslik, self.cfg.DISLAMA_KELIMELERI)

    def aciklama_dislama(self, ilan: Ilan) -> list[str]:
        if not (self.cfg.DISLAMA_ACIKLAMADA_ARA and ilan.aciklama):
            return []
        terimler = eslesen_ifadeler(ilan.aciklama, self.cfg.DISLAMA_KELIMELERI)
        esik = max(1, int(self.cfg.ACIKLAMA_DISLAMA_ESIGI or 1))
        return terimler if len(set(terimler)) >= esik else []

    # ------------------------------------------------------------ pozisyon
    def pozisyon(self, ilan: Ilan) -> Karar:
        istenmeyen = eslesen_ifadeler(ilan.baslik, self.cfg.ISTENMEYEN_POZISYONLAR)
        if istenmeyen:
            return Karar(False, f"istenmeyen pozisyon ({istenmeyen[0]})")
        if ilan.tur in (HABER, DUYURU):
            haric = eslesen_ifadeler(ilan.baslik, self.cfg.DUYURU_HARIC_KELIMELER)
            if haric:
                return Karar(False, f"duyuru türü dışarıda ({haric[0]})")
            uyan = eslesen_ifadeler(ilan.baslik, self.cfg.HABER_ANAHTAR_KELIMELERI)
            return Karar(bool(uyan), uyan[0] if uyan else "alım/ilan ifadesi yok")
        if not self.cfg.POZISYON_FILTRESI_AKTIF:
            return Karar(True, "pozisyon filtresi kapalı")
        uyan = eslesen_ifadeler(ilan.baslik, self.cfg.POZISYON_ANAHTAR_KELIMELERI)
        if not uyan and self.cfg.POZISYON_ACIKLAMADA_DA_ARA and ilan.aciklama:
            uyan = eslesen_ifadeler(ilan.aciklama, self.cfg.POZISYON_ANAHTAR_KELIMELERI)
        return Karar(bool(uyan), uyan[0] if uyan else "pozisyon anahtar kelimesi yok")

    # ------------------------------------------------------------ konum
    def konum_zorunlu(self, ilan: Ilan) -> bool:
        if ilan.tur in (HABER, DUYURU):
            return bool(self.cfg.HABER_DUYURU_KONUM_ZORUNLU)
        return True

    def konum(self, ilan: Ilan, aciklama_kullan: bool = False) -> KonumSonucu:
        return self.konum_cozucu.coz(ilan.konum, ilan.baslik, ilan.aciklama if aciklama_kullan else "")

    def konum_karari(self, sonuc: KonumSonucu, ilan: Ilan, detay_bekleniyor: bool) -> Karar:
        """'gecti' = bildirilebilir; detay bekleniyorsa belirsiz/bilinmeyen için 'detay' sebebi döner."""
        if sonuc.durum == ESLESTI:
            return Karar(True, sonuc.goruntu())
        if sonuc.durum == DIGER_SEHIR:
            return Karar(False, "başka şehir: " + ", ".join(sonuc.diger_sehirler))
        if not self.konum_zorunlu(ilan):
            return Karar(True, "konum zorunlu değil")
        if detay_bekleniyor:
            return Karar(False, "detay")
        if sonuc.durum == BELIRSIZ:
            return Karar(self.cfg.KONUM_BILINMEYEN_ILANLAR == "gonder", "konum listesi eksik (+N il)")
        if sonuc.durum == BILINMIYOR:
            return Karar(self.cfg.KONUM_BILINMEYEN_ILANLAR == "gonder", "konum belirtilmemiş")
        return Karar(False, "konum")

    # ------------------------------------------------------------ yardımcılar
    def imza(self) -> str:
        """Filtre ayarlarının parmak izi: değişirse özet modu tetiklenebilir."""
        c = self.cfg
        veri = {
            "poz": c.POZISYON_ANAHTAR_KELIMELERI, "poz_aktif": c.POZISYON_FILTRESI_AKTIF,
            "poz_aciklama": c.POZISYON_ACIKLAMADA_DA_ARA, "istenmeyen": c.ISTENMEYEN_POZISYONLAR,
            "dislama": c.DISLAMA_KELIMELERI, "esik": c.ACIKLAMA_DISLAMA_ESIGI,
            "dis_baslik": c.DISLAMA_BASLIKTA_ARA, "dis_aciklama": c.DISLAMA_ACIKLAMADA_ARA,
            "konum": c.HEDEF_KONUMLAR, "semt": c.EK_SEMT_ILCE_ESLESMELERI,
            "bilinmeyen": c.KONUM_BILINMEYEN_ILANLAR, "tr": c.TURKIYE_GENELI_ILANLARI_DAHIL,
            "gm": c.GENEL_MUDURLUK_ISTANBUL_SAY, "haber_konum": c.HABER_DUYURU_KONUM_ZORUNLU,
            "haber": c.HABER_ANAHTAR_KELIMELERI, "duyuru_haric": c.DUYURU_HARIC_KELIMELER,
        }
        return kisa_hash(json.dumps(veri, sort_keys=True, ensure_ascii=False, default=str))


class BankaEslestirici:
    """Haber/duyuru başlığından bankayı bulur (en uzun ad eşleşmesi kazanır).

    "Ziraat Katılım 20 müfettiş yardımcısı alacak" → Ziraat Katılım (Ziraat Bankası değil).
    """

    def __init__(self, bankalar: list[dict]):
        self._adlar: list[tuple[str, str]] = []
        for b in bankalar:
            for ad in [b["ad"], *b.get("isimler", [])]:
                n = normalize(ad)
                if n:
                    self._adlar.append((n, b["ad"]))
        self._adlar.sort(key=lambda x: -len(x[0]))

    def bul_hepsi(self, metin: str) -> list[str]:
        """Metinde geçen tüm bankalar (bir adın parçası olan kısa adlar tekrar sayılmaz)."""
        kalan = f" {normalize(metin)} "
        bulunan: list[str] = []
        for ad, banka in self._adlar:
            if f" {ad} " in kalan:
                kalan = kalan.replace(f" {ad} ", " ⁣ ")
                if banka not in bulunan:
                    bulunan.append(banka)
        return bulunan

    def bul(self, metin: str) -> str | None:
        hepsi = self.bul_hepsi(metin)
        return hepsi[0] if hepsi else None

    def ait_mi(self, metin: str, banka: dict) -> bool:
        """Metin (ör. kart üzerindeki firma adı) bu bankaya mı ait?"""
        norm = normalize(metin)
        for ad in [banka["ad"], *banka.get("isimler", [])]:
            if ifade_birebir_gecer_mi(norm, normalize(ad)):
                return True
        return False
