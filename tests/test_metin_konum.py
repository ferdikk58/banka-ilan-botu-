"""Metin normalleştirme, anahtar kelime eşleşmesi ve konum çözümleme testleri."""
import pytest

from bot.locations import BELIRSIZ, BILINMIYOR, DIGER_SEHIR, ESLESTI, ILLER, KonumCozucu
from bot.text import eslesen_ifadeler, ifade_gecer_mi, normalize


# ───────────────────────── normalize ─────────────────────────
@pytest.mark.parametrize("girdi,beklenen", [
    ("İSTANBUL", "istanbul"),
    ("İstanbul(Avr.)", "istanbul avr"),
    ("Kağıthane", "kagithane"),
    ("ŞİŞLİ", "sisli"),
    ("Müfettiş Yrd.", "mufettis yrd"),
    ("Kadıköy'de", "kadikoy de"),
    ("IĞDIR", "igdir"),
    ("", ""),
])
def test_normalize(girdi, beklenen):
    assert normalize(girdi) == beklenen


# ───────────────────────── ifade eşleşmesi ─────────────────────────
@pytest.mark.parametrize("ifade,metin,beklenen", [
    ("müfettiş yardımcısı", "Müfettiş Yardımcılığı Giriş Sınavı", True),
    ("müfettiş yardımcısı", "Ziraat Bankası Müfettiş Yardımcısı İşe Alım Sınavı", True),
    ("uzman yrd", "Satış Uzman Yrd. (Sales Trainee)", True),
    ("gişe", "Gişe Yetkilisi - İstanbul Avrupa Yakası", True),
    ("gişe", "Girişimci Portföy", False),
    ('"soc"', "SOC Analisti", True),
    ('"soc"', "Social Media Uzmanı", False),
    ("bireysel bank*", "İst. Şubeleri / Bireysel Bank. Müşteri Temsilcisi", True),
    ("bireysel bank*", "Bireysel Bankacılığı Yöneticisi", True),
    ("kurumsal bank*", "Kurumsal Bankacılık Portföy Yöneticisi", True),
    ("staj*", "Uzun Dönem Stajyer", True),
    ("internship", "International Banking Specialist", False),
    ("siber", "SiberGüvenlik Uzmanı", True),
    ("bilgi güvenliği", "Bilgi Güvenliği Uzmanı", True),
    ("bilgi güvenliği", "bilgi güvenlik politikası", True),
    ("bt güvenlik", "BT Güvenliği Uzman Yardımcısı", True),
    ("iso 27001", "ISO 27001 Baş Denetçi", True),
    ('"iam"', "IAM Uzmanı", True),
    ('"iam"', "Diamond Uzmanı", False),
    ("kredi", "Kredi Tahsis Yetkilisi", True),
    ("finans", "Finansal Kontrol Uzmanı", True),
    ("denetçi", "İç Denetçi Yardımcısı", True),
    ("tahsis", "Tahsisat Operasyon Uzman Yardımcısı", True),
])
def test_ifade_eslesmesi(ifade, metin, beklenen):
    assert ifade_gecer_mi(normalize(metin), ifade) is beklenen


def test_eslesen_ifadeler_config_yazimini_dondurur():
    assert eslesen_ifadeler("Hazine Uzmanı", ["kredi", "hazine"]) == ["hazine"]


# ───────────────────────── konum ─────────────────────────
@pytest.fixture
def kc(cfg):
    return KonumCozucu(cfg.HEDEF_KONUMLAR)


def test_il_listesi_81_il():
    assert len(ILLER) == 81 == len(set(ILLER))


@pytest.mark.parametrize("konum,baslik,durum,gorunen", [
    ("İstanbul(Asya) (Ümraniye)", "", ESLESTI, "İstanbul / Ümraniye"),
    ("İstanbul(Avr.)", "Fatih Şube - Girişimci Portföy Yönetmeni", ESLESTI, "İstanbul / Fatih"),
    ("İstanbul(Asya), İstanbul(Avr.)", "", ESLESTI, "İstanbul (Avrupa ve Anadolu Yakası)"),
    ("İstanbul(Avr.), Kocaeli, İstanbul(Asya)", "", ESLESTI, "İstanbul (Avrupa ve Anadolu Yakası), Kocaeli"),
    ("Kocaeli (Gebze)", "", ESLESTI, "Kocaeli / Gebze"),
    ("İstanbul (Tümü) +7 il daha", "", ESLESTI, "İstanbul"),
    ("Ankara, İstanbul(Asya), İzmir", "", ESLESTI, "İstanbul (Anadolu Yakası)"),
    ("Ankara", "İstanbul Gişe Yetkilisi", DIGER_SEHIR, "Ankara"),
    ("Sakarya (Akyazı)", "", DIGER_SEHIR, "Sakarya"),
    ("Balıkesir (Bandırma)", "", DIGER_SEHIR, "Balıkesir"),
    ("Bursa +3 il daha", "", BELIRSIZ, None),
    ("Adana +81 il daha", "", ESLESTI, None),
    ("", "Kadıköy Şube - Gişe Yetkilisi", ESLESTI, "İstanbul / Kadıköy"),
    ("", "Karaköy Şube Müdürlüğü - Obi Portföy Yönetmeni", ESLESTI, "İstanbul / Beyoğlu"),
    ("", "İzmit Şube Ticari Bankacılık Portföy Yöneticisi", ESLESTI, "Kocaeli / İzmit"),
    ("", "Kastamonu Şubesi - Portföy Yöneticisi", DIGER_SEHIR, "Kastamonu"),
    ("", "Bodrum Şube Uzun Dönem Stajyer", DIGER_SEHIR, "Muğla"),
    ("", "Müşteri Temsilcisi", BILINMIYOR, "Belirtilmemiş"),
    ("", "Genel Müdürlük - Hazine Uzmanı", ESLESTI, "İstanbul (Genel Müdürlük)"),
    ("Türkiye geneli", "", ESLESTI, None),
])
def test_konum_cozumleme(kc, konum, baslik, durum, gorunen):
    sonuc = kc.coz(konum, baslik)
    assert sonuc.durum == durum
    if gorunen:
        assert sonuc.goruntu() == gorunen


def test_aydinlatma_metni_aydin_sayilmaz(kc):
    sonuc = kc.coz("", "Operasyon Yetkilisi", "Aydınlatma Metnimize buradan ulaşabilirsin. Müşteri odaklı.")
    assert sonuc.durum == BILINMIYOR


def test_istanbul_ekli_yazim(kc):
    assert kc.coz("", "İstanbul'da görev alacak Gişe Yetkilisi").durum == ESLESTI
    assert kc.coz("", "İstanbulda görev alacak Gişe Yetkilisi").durum == ESLESTI


@pytest.mark.parametrize("metin,beklenen", [
    ("İstanbul(Asya) (Ümraniye)", True),
    ("Adana +81 il daha", True),
    ("Mersin (Yenişehir)", True),
    ("İstanbul Avrupa Yakası Şubeleri - Tecrübeli Gişe Uzmanı", False),
    ("Ankara Şube - Gişe Yetkilisi", False),
    ("İş Yerinde", False),
    ("Türkiye Finans Katılım Bankası", False),
])
def test_konum_metni_mi(kc, metin, beklenen):
    assert kc.konum_metni_mi(metin) is beklenen
