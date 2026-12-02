"""seen_jobs.json ve excluded_jobs.json dosyalarının yönetimi.

Dosyaya yalnızca tarih (saat değil) yazılır ve anahtarlar sıralanır; böylece dosya
gereksiz yere her çalışmada değişmez ve git geçmişi sade kalır.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from .models import Ilan

log = logging.getLogger("bot.depo")

GONDERILDI = "gonderildi"
OZET = "ozet"           # İlk çalışma özetinde bildirildi
SESSIZ = "sessiz"       # İlk çalışmada bildirilmeden kaydedildi
DISLANDI = "dislandi"   # Siber/BG dışlama listesine takıldı
ELENDI = "elendi"       # Detay incelemesi sonrası elendi (konum vb.) — filtre değişirse yeniden değerlendirilir
KAPALI = "kapali"       # İlan başvuruya kapalı
TEKRAR = "tekrar"       # Aynı ilan başka linkle zaten bildirildi

KESIN_DURUMLAR = {GONDERILDI, OZET, SESSIZ, DISLANDI, KAPALI, TEKRAR}
BILDIRILMIS = {GONDERILDI, OZET, SESSIZ}


def _bos_durum() -> dict:
    return {
        "aciklama": "Bu dosya bot tarafından otomatik güncellenir. Silerseniz bot sıfırdan başlar.",
        "surum": 1,
        "ilanlar": {},
        "baslatilan_kaynaklar": [],
        "sayfa_izleme": {},
        "kaynak_durumu": {},
        "filtre_imzasi": None,
    }


def _bos_dislanan() -> dict:
    return {
        "aciklama": "Siber güvenlik / bilgi güvenliği nedeniyle bu bottan dışlanan ilanlar.",
        "ilanlar": {},
    }


def _json_oku(yol: Path, varsayilan):
    if not yol.exists() or yol.stat().st_size == 0:
        return varsayilan()
    try:
        with yol.open(encoding="utf-8") as f:
            veri = json.load(f)
        if not isinstance(veri, dict):
            raise ValueError("beklenen JSON nesnesi değil")
        return veri
    except (json.JSONDecodeError, ValueError) as e:
        yedek = yol.with_suffix(yol.suffix + ".bozuk")
        log.error("%s okunamadı (%s); %s olarak yedeklenip sıfırdan başlanıyor.", yol, e, yedek.name)
        os.replace(yol, yedek)
        return varsayilan()


def _json_yaz(yol: Path, veri) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    fd, gecici = tempfile.mkstemp(dir=yol.parent, prefix=yol.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write("\n")
        os.replace(gecici, yol)
    except BaseException:
        if os.path.exists(gecici):
            os.unlink(gecici)
        raise


class Depo:
    def __init__(self, yol, dislanan_yol=None, saklama_gun: int = 120, bugun: date | None = None):
        self.yol = Path(yol)
        self.dislanan_yol = Path(dislanan_yol) if dislanan_yol else None
        self.saklama_gun = saklama_gun
        self.bugun = bugun or date.today()
        self.veri = _bos_durum()
        self.dislanan = _bos_dislanan()
        self.yeni_mi = True
        self._parmak_izleri: dict[str, str] | None = None

    # ------------------------------------------------------------ dosya işlemleri
    def yukle(self) -> "Depo":
        self.yeni_mi = not self.yol.exists() or self.yol.stat().st_size == 0
        self.veri = _json_oku(self.yol, _bos_durum)
        for anahtar, deger in _bos_durum().items():
            self.veri.setdefault(anahtar, deger)
        if self.dislanan_yol:
            self.dislanan = _json_oku(self.dislanan_yol, _bos_dislanan)
            self.dislanan.setdefault("ilanlar", {})
        if not self.veri["ilanlar"] and not self.veri["baslatilan_kaynaklar"]:
            self.yeni_mi = True
        return self

    def kaydet(self) -> None:
        _json_yaz(self.yol, self.veri)
        if self.dislanan_yol:
            _json_yaz(self.dislanan_yol, self.dislanan)

    @property
    def _bugun_str(self) -> str:
        return self.bugun.isoformat()

    # ------------------------------------------------------------ ilan kayıtları
    def kayit(self, ilan_id: str) -> dict | None:
        return self.veri["ilanlar"].get(ilan_id)

    def goruldu(self, ilan_id: str) -> None:
        kayit = self.kayit(ilan_id)
        if kayit is not None:
            kayit["son"] = self._bugun_str

    def ekle(self, ilan: Ilan, durum: str, *, konum: str = "", sebep: str = "",
             filtre: str | None = None, parmak_izi: str | list[str] | None = None) -> None:
        kayit = {
            "banka": ilan.banka,
            "pozisyon": ilan.baslik[:200],
            "konum": konum or ilan.konum[:120],
            "link": ilan.link,
            "kaynak": ilan.kaynak,
            "durum": durum,
            "ilk": self._bugun_str,
            "son": self._bugun_str,
        }
        eski = self.kayit(ilan.ilan_id)
        if eski:
            kayit["ilk"] = eski.get("ilk", self._bugun_str)
        if sebep:
            kayit["sebep"] = sebep[:160]
        if filtre:
            kayit["filtre"] = filtre
        if parmak_izi:
            izler = [parmak_izi] if isinstance(parmak_izi, str) else list(parmak_izi)
            kayit["iz"] = izler[0] if len(izler) == 1 else izler
            if durum in BILDIRILMIS and self._parmak_izleri is not None:
                for iz in izler:
                    self._parmak_izleri[iz] = kayit["ilk"]
        self.veri["ilanlar"][ilan.ilan_id] = kayit

    def atlanmali_mi(self, ilan_id: str, filtre_imzasi: str) -> bool:
        """Kayıt varsa ve yeniden değerlendirme gerekmiyorsa True."""
        kayit = self.kayit(ilan_id)
        if not kayit:
            return False
        if kayit.get("durum") in KESIN_DURUMLAR:
            return True
        return kayit.get("filtre") == filtre_imzasi  # ELENDI: filtre değiştiyse yeniden bak

    def tekrar_mi(self, parmak_izi: str, gun: int) -> bool:
        """Aynı parmak izli bir ilan son 'gun' gün içinde bildirildi mi?"""
        if not parmak_izi or gun <= 0:
            return False
        if self._parmak_izleri is None:
            self._parmak_izleri = {}
            for k in self.veri["ilanlar"].values():
                if not k.get("iz") or k.get("durum") not in BILDIRILMIS:
                    continue
                for iz in ([k["iz"]] if isinstance(k["iz"], str) else k["iz"]):
                    onceki = self._parmak_izleri.get(iz)
                    if onceki is None or k.get("ilk", "") > onceki:
                        self._parmak_izleri[iz] = k.get("ilk", "")
        tarih = self._parmak_izleri.get(parmak_izi)
        if not tarih:
            return False
        try:
            return (self.bugun - date.fromisoformat(tarih)) <= timedelta(days=gun)
        except ValueError:
            return False

    def temizle(self) -> int:
        """KAYIT_SAKLAMA_GUN'den uzun süredir görülmeyen kayıtları siler."""
        sinir = (self.bugun - timedelta(days=self.saklama_gun)).isoformat()
        silinecek = [k for k, v in self.veri["ilanlar"].items() if v.get("son", "") < sinir]
        for k in silinecek:
            del self.veri["ilanlar"][k]
        dis = [k for k, v in self.dislanan["ilanlar"].items() if v.get("son", "") < sinir]
        for k in dis:
            del self.dislanan["ilanlar"][k]
        if silinecek:
            self._parmak_izleri = None
        return len(silinecek) + len(dis)

    # ------------------------------------------------------------ dışlanan ilanlar
    def dislanan_ekle(self, ilan: Ilan, terimler: list[str], konum: str) -> bool:
        """Yeni eklendiyse True."""
        kayitlar = self.dislanan["ilanlar"]
        mevcut = kayitlar.get(ilan.ilan_id)
        if mevcut:
            mevcut["son"] = self._bugun_str
            return False
        kayitlar[ilan.ilan_id] = {
            "banka": ilan.banka, "pozisyon": ilan.baslik[:200], "konum": konum, "link": ilan.link,
            "kaynak": ilan.kaynak, "terimler": sorted(set(terimler))[:6],
            "ilk": self._bugun_str, "son": self._bugun_str,
        }
        return True

    # ------------------------------------------------------------ kaynak durumu / ilk çalışma
    def kaynak_baslatildi_mi(self, anahtar: str) -> bool:
        return anahtar in self.veri["baslatilan_kaynaklar"]

    def kaynak_baslat(self, anahtar: str) -> None:
        if anahtar not in self.veri["baslatilan_kaynaklar"]:
            self.veri["baslatilan_kaynaklar"].append(anahtar)
            self.veri["baslatilan_kaynaklar"].sort()

    def kaynak_hata(self, anahtar: str, mesaj: str) -> int:
        d = self.veri["kaynak_durumu"].setdefault(anahtar, {})
        d["ardisik_hata"] = int(d.get("ardisik_hata", 0)) + 1
        d["son_hata"] = mesaj[:300]
        d["son_hata_tarihi"] = self._bugun_str
        return d["ardisik_hata"]

    def kaynak_basari(self, anahtar: str) -> bool:
        """Başarıyı kaydeder; daha önce hata uyarısı gönderilmişse True döner (düzeldi bildirimi için)."""
        d = self.veri["kaynak_durumu"].get(anahtar)
        if not d:
            return False
        uyarilmisti = bool(d.get("uyari_gonderildi"))
        del self.veri["kaynak_durumu"][anahtar]
        return uyarilmisti

    def kaynak_uyari_isaretle(self, anahtar: str) -> None:
        self.veri["kaynak_durumu"].setdefault(anahtar, {})["uyari_gonderildi"] = True

    def kaynak_uyari_gonderildi_mi(self, anahtar: str) -> bool:
        return bool(self.veri["kaynak_durumu"].get(anahtar, {}).get("uyari_gonderildi"))

    # ------------------------------------------------------------ sayfa izleme
    def izleme_al(self, anahtar: str) -> set[str] | None:
        kayit = self.veri["sayfa_izleme"].get(anahtar)
        return set(kayit["satirlar"]) if kayit else None

    def izleme_kaydet(self, anahtar: str, satirlar: set[str]) -> None:
        eski = self.veri["sayfa_izleme"].get(anahtar)
        yeni = sorted(satirlar)[:800]
        if eski and eski.get("satirlar") == yeni:
            return
        self.veri["sayfa_izleme"][anahtar] = {"satirlar": yeni, "guncelleme": self._bugun_str}

    # ------------------------------------------------------------ filtre imzası
    @property
    def filtre_imzasi(self) -> str | None:
        return self.veri.get("filtre_imzasi")

    @filtre_imzasi.setter
    def filtre_imzasi(self, deger: str) -> None:
        self.veri["filtre_imzasi"] = deger


def bugun_tr() -> date:
    """Türkiye saatine göre bugünün tarihi."""
    return simdi_tr().date()


def simdi_tr() -> datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Europe/Istanbul"))
    except Exception:  # noqa: BLE001 — tz veritabanı yoksa sabit UTC+3 (Türkiye'de yaz saati yok)
        from datetime import timezone
        return datetime.now(timezone(timedelta(hours=3)))
