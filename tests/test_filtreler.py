"""Pozisyon, siber/BG dışlama ve banka tanıma testleri."""
from pathlib import Path

import pytest

from bot.filters import BankaEslestirici, FiltreMotoru
from bot.locations import BILINMIYOR
from bot.models import DUYURU, HABER, ILAN, Ilan
from bot.settings import Ayarlar


def ilan(baslik, tur=ILAN, aciklama="", konum="", banka="Test Bank"):
    return Ilan(banka=banka, baslik=baslik, link="https://x", kaynak="t", ilan_id="1",
                konum=konum, aciklama=aciklama, tur=tur)


@pytest.fixture
def fm(cfg):
    return FiltreMotoru(cfg)


@pytest.mark.parametrize("baslik,gecer", [
    ("Karaköy Şube Müdürlüğü - Obi Portföy Yönetmeni", True),
    ("Core Teftiş - Müfettiş Yardımcısı Yeni Mezun Programı", True),
    ("Uyum Uzman Yardımcısı", True),
    ("İç Kontrol ve Uyum Kontrolörü", True),
    ("Gişe Yetkilisi - İstanbul Avrupa Yakası", True),
    ("Kredi Tahsis Uzmanı / Uzman Yardımcısı", True),
    ("İst. Avr. Şubeleri / Bireysel Bank. Müşteri Temsilcisi", True),
    ("Ticari Bankacılık Portföy Yöneticisi", True),
    ("Hazine Operasyon Uzmanı", True),
    ("Genel Başvuru", True),
    ("Management Trainee Programı", True),
    ("Arapça Çağrı Alan Çağrı Merkezi Müşteri Temsilcisi", False),
    ("DevOps Mühendisi", False),
    ("Uzun Dönem Stajyer - Hazine", False),        # istenmeyen: staj*
    ("Güvenlik Görevlisi (Genel Müdürlük)", False),
])
def test_pozisyon(fm, baslik, gecer):
    assert fm.pozisyon(ilan(baslik)).gecti is gecer


@pytest.mark.parametrize("baslik,dislanir", [
    ("Cyber Security Engineer", True),
    ("Application Security Engineer", True),
    ("Bilgi Güvenliği Uzmanı", True),
    ("Siber Güvenlik Operasyon Uzman Yardımcısı", True),
    ("SOC Analisti (L1)", True),
    ("BT Güvenlik Uzman Yardımcısı", True),
    ("Sızma Testi Uzmanı", True),
    ("Social Media Uzmanı", False),
    ("Operasyon Yetkilisi", False),
    ("Güvenlik Görevlisi", False),
    ("Müfettiş Yardımcısı", False),
])
def test_baslik_dislama(fm, baslik, dislanir):
    assert bool(fm.baslik_dislama(ilan(baslik))) is dislanir


def test_aciklama_dislama_esigi(tmp_path):
    aciklama = "Şube operasyonlarını bilgi güvenliği politikalarına uygun yürütmek."
    tek = FiltreMotoru(Ayarlar.yukle(Path(__file__).resolve().parents[1] / "config.py", ACIKLAMA_DISLAMA_ESIGI=1))
    iki = FiltreMotoru(Ayarlar.yukle(Path(__file__).resolve().parents[1] / "config.py", ACIKLAMA_DISLAMA_ESIGI=2))
    assert tek.aciklama_dislama(ilan("Operasyon Yetkilisi", aciklama=aciklama)) == ["bilgi güvenliği"]
    assert iki.aciklama_dislama(ilan("Operasyon Yetkilisi", aciklama=aciklama)) == []
    guclu = aciklama + " SOC ekibinde SIEM ve sızma testi çalışmaları."
    assert len(iki.aciklama_dislama(ilan("Operasyon Yetkilisi", aciklama=guclu))) >= 2


@pytest.mark.parametrize("baslik,tur,gecer", [
    ("Halkbank 700 personel alımı yapacak: Müfettiş yardımcısı başvuru şartları", HABER, True),
    ("Ziraat Katılım 20 müfettiş yardımcısı alacak", HABER, True),
    ("Akbank kredi kampanyası başladı", HABER, False),
    ("Ziraat Bankası işe alım sınav sonuçları açıklandı", HABER, False),
    ("Ziraat Bankası Müfettiş Yardımcısı İşe Alım İlanı", DUYURU, True),
    ("KYK Burs/Kredi 2027 Ödeme Takvimi", DUYURU, False),
])
def test_haber_duyuru_pozisyon(fm, baslik, tur, gecer):
    assert fm.pozisyon(ilan(baslik, tur=tur)).gecti is gecer


def test_haber_konumsuz_gecer_ilan_gecmez(fm):
    h = ilan("Halkbank personel alımı", tur=HABER)
    i = ilan("Gişe Yetkilisi", tur=ILAN)
    ks_h, ks_i = fm.konum(h), fm.konum(i)
    assert ks_h.durum == ks_i.durum == BILINMIYOR
    assert fm.konum_karari(ks_h, h, detay_bekleniyor=False).gecti is True
    assert fm.konum_karari(ks_i, i, detay_bekleniyor=False).gecti is False
    assert fm.konum_karari(ks_i, i, detay_bekleniyor=True).sebep == "detay"


def test_imza_filtre_degisince_degisir(cfg):
    a = FiltreMotoru(cfg).imza()
    cfg.POZISYON_ANAHTAR_KELIMELERI = cfg.POZISYON_ANAHTAR_KELIMELERI + ["çağrı merkezi"]
    assert FiltreMotoru(cfg).imza() != a


@pytest.mark.parametrize("metin,beklenen", [
    ("Ziraat Katılım 20 müfettiş yardımcısı alacak", ["Ziraat Katılım"]),
    ("Ziraat Bankası 150 uzman yardımcısı alıyor", ["Ziraat Bankası"]),
    ("Halkbank ve VakıfBank personel alımı", ["VakıfBank", "Halkbank"]),
    ("Albaraka Türk Geleceğin Müfettişleri programı", ["Albaraka Türk"]),
    ("ING Türkiye yeni mezun alıyor", ["ING"]),
    ("Marketing uzmanı aranıyor", []),
    ("Vakıf Katılım müfettiş yardımcısı sınavı", ["Vakıf Katılım"]),
])
def test_banka_eslestirici(cfg, metin, beklenen):
    be = BankaEslestirici(cfg.aktif_bankalar())
    assert sorted(be.bul_hepsi(metin)) == sorted(beklenen)
