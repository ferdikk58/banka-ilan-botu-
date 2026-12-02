"""Uçtan uca iş akışı testleri (sahte kaynak + sahte Telegram + geçici kayıt dosyası)."""
import json
from datetime import date, timedelta

from conftest import SahteBildirici, SahteHttp, SahteKaynak

from bot.models import HABER, ILAN, Ilan, KaynakHatasi
from bot.pipeline import Calistirici

BUGUN = date(2026, 12, 2)


def ilan(no, baslik, konum="İstanbul(Asya)", banka="Türkiye Finans", tur=ILAN, detay=True):
    return Ilan(banka=banka, baslik=baslik, link=f"https://www.kariyer.net/is-ilani/x-{no}", kaynak="Kariyer.net",
                ilan_id=f"kariyernet-{no}", konum=konum, tur=tur, detay_destekli=detay)


def banka(cfg, ad="Türkiye Finans"):
    return next(b for b in cfg.aktif_bankalar() if b["ad"] == ad)


def calistir(cfg, ilanlar, *, detaylar=None, bildirici=None, bugun=BUGUN, anahtar="sahte:1", hata=None,
             ek_kaynaklar=()):
    bildirici = bildirici or SahteBildirici()

    def uret(b):
        kaynaklar = [SahteKaynak(b, banka(cfg), ilanlar, anahtar=anahtar, detaylar=detaylar, hata=hata)]
        kaynaklar += [f(b) for f in ek_kaynaklar]
        return kaynaklar

    c = Calistirici(cfg, bildirici=bildirici, http=SahteHttp({}), bugun=bugun, kaynak_uretici=uret)
    ist = c.calistir()
    return ist, bildirici


def durum(cfg):
    with open(cfg.KAYIT_DOSYASI, encoding="utf-8") as f:
        return json.load(f)


def test_ilk_calisma_ozet_sonra_tek_tek(cfg):
    ilk = [
        ilan(1, "Karaköy Şube Müdürlüğü - Obi Portföy Yönetmeni", "İstanbul (Tümü)"),
        ilan(2, "Ankara Balgat Şube - Gişe Yetkilisi", "Ankara"),
        ilan(3, "Cyber Security Engineer", "İstanbul(Asya) (Ümraniye)"),
        ilan(4, "DevOps Mühendisi", "İstanbul(Asya)"),
    ]
    ist, bildirici = calistir(cfg, ilk)
    # Tek özet mesajı, yalnızca İstanbul + uygun pozisyonlu ilan
    assert len(bildirici.mesajlar) == 1
    ozet = bildirici.mesajlar[0]
    assert "Takip başladı" in ozet and "Karaköy Şube" in ozet
    assert "Ankara" not in ozet and "Cyber" not in ozet and "DevOps" not in ozet
    assert ist.ozet == 1 and ist.dislanan == 1
    d = durum(cfg)
    assert d["ilanlar"]["kariyernet-1"]["durum"] == "ozet"
    assert "sahte:1" in d["baslatilan_kaynaklar"]
    with open(cfg.DISLANAN_DOSYASI, encoding="utf-8") as f:
        dislanan = json.load(f)["ilanlar"]
    assert dislanan["kariyernet-3"]["pozisyon"] == "Cyber Security Engineer"
    assert "cyber" in dislanan["kariyernet-3"]["terimler"]

    # İkinci çalışma: yeni ilan tek mesaj olarak, istenen biçimde gelir
    yeni = ilk + [ilan(5, "Müfettiş Yardımcısı", "İstanbul(Avr.) (Şişli)")]
    detaylar = {"kariyernet-5": {"aciklama": "Teftiş Kurulu bünyesinde şube denetimleri."}}
    ist, bildirici = calistir(cfg, yeni, detaylar=detaylar)
    assert ist.gonderilen == 1 and ist.detay == 1
    assert bildirici.mesajlar == [
        "🏦 <b>Türkiye Finans</b>\n"
        "📌 Müfettiş Yardımcısı\n"
        "📍 İstanbul / Şişli\n"
        '🔗 <a href="https://www.kariyer.net/is-ilani/x-5">Başvuru Linki</a> · kariyer.net'
    ]
    # Üçüncü çalışma: hiçbir şey yeni değil
    ist, bildirici = calistir(cfg, yeni, detaylar=detaylar)
    assert bildirici.mesajlar == [] and ist.gonderilen == 0


def _baslat(cfg, ilanlar=()):
    """Kaynağı 'başlatılmış' duruma getirir (ilk çalışma özetini geçer)."""
    calistir(cfg, list(ilanlar))


def test_detay_kapali_dislama_ve_tekrar(cfg):
    _baslat(cfg)
    ilanlar = [
        ilan(10, "Operasyon Yetkilisi", "İstanbul(Avr.)"),
        ilan(11, "Operasyon Yetkilisi", "İstanbul(Avr.)"),          # aynı ilan, farklı link → tekrar
        ilan(12, "Gişe Yetkilisi", "İstanbul(Asya)"),               # kapalı
        ilan(13, "Kredi Tahsis Uzmanı", "İstanbul(Asya)"),          # açıklamada siber → dışla
        ilan(14, "Hazine Uzmanı", "Bursa +3 il daha"),              # detayda konum netleşir
        ilan(15, "Satış Trainee", "Bursa +3 il daha"),              # detayda İstanbul yok → elenir
    ]
    detaylar = {
        "kariyernet-12": {"kapali": True},
        "kariyernet-13": {"aciklama": "Siber güvenlik ekibimizde kredi risk modelleri."},
        "kariyernet-14": {"konum": "Bursa, İstanbul(Avr.) (Beşiktaş), İzmir, Ankara"},
        "kariyernet-15": {"konum": "Bursa, İzmir, Ankara, Antalya"},
    }
    ist, bildirici = calistir(cfg, ilanlar, detaylar=detaylar)
    metin = "\n".join(bildirici.mesajlar)
    assert ist.gonderilen == 2 and ist.tekrar == 1 and ist.kapali == 1 and ist.dislanan == 1
    assert "Operasyon Yetkilisi" in metin and "İstanbul / Beşiktaş" in metin
    assert "Gişe" not in metin and "Kredi" not in metin and "Trainee" not in metin
    kayit = durum(cfg)["ilanlar"]
    assert kayit["kariyernet-11"]["durum"] == "tekrar"
    assert kayit["kariyernet-12"]["durum"] == "kapali"
    assert kayit["kariyernet-13"]["durum"] == "dislandi"
    assert kayit["kariyernet-15"]["durum"] == "elendi"
    # Elenen/kapalı/dışlanan ilanlar ikinci çalışmada tekrar detay isteği yapmaz
    ist2, _ = calistir(cfg, ilanlar, detaylar=detaylar)
    assert ist2.detay == 0 and ist2.gonderilen == 0


def test_maks_bildirim_ve_telegram_hatasi_sonraya_kalir(cfg):
    _baslat(cfg)
    cfg.MAKS_BILDIRIM = 1
    ilanlar = [ilan(20, "Portföy Yönetmeni", "İstanbul(Asya)"), ilan(21, "Gişe Yetkilisi", "Kocaeli")]
    ist, b = calistir(cfg, ilanlar)
    assert ist.gonderilen == 1 and ist.ertelenen == 1
    ist, b = calistir(cfg, ilanlar)
    assert ist.gonderilen == 1 and "Kocaeli" in b.mesajlar[0]
    # Telegram çalışmazsa ilan kaydedilmez, sonraki çalışmada gönderilir
    ilanlar.append(ilan(22, "Kredi Uzmanı", "İstanbul(Avr.)"))
    ist, b = calistir(cfg, ilanlar, bildirici=SahteBildirici(basarili=False))
    assert ist.gonderilen == 0 and "kariyernet-22" not in durum(cfg)["ilanlar"]
    ist, b = calistir(cfg, ilanlar)
    assert ist.gonderilen == 1 and "Kredi Uzmanı" in b.mesajlar[0]


def test_tekrar_penceresi_dolunca_yeniden_bildirir(cfg):
    _baslat(cfg)
    calistir(cfg, [ilan(30, "Gişe Yetkilisi", "İstanbul(Asya)")])
    ist, _ = calistir(cfg, [ilan(31, "Gişe Yetkilisi", "İstanbul(Asya)")], bugun=BUGUN + timedelta(days=10))
    assert ist.tekrar == 1 and ist.gonderilen == 0
    ist, _ = calistir(cfg, [ilan(32, "Gişe Yetkilisi", "İstanbul(Asya)")], bugun=BUGUN + timedelta(days=45))
    assert ist.gonderilen == 1


def test_haberler_tekillesir_ve_konumsuz_gelir(cfg):
    _baslat(cfg, [])
    haberler = [
        ilan(40, "Halkbank 700 personel alımı yapacak", "", banka="Halkbank", tur=HABER, detay=False),
        ilan(41, "Halkbank personel alımı ne zaman? Başvuru ekranı", "", banka="Halkbank", tur=HABER, detay=False),
        ilan(42, "Halkbank müfettiş yardımcısı alımı başladı", "", banka="Halkbank", tur=HABER, detay=False),
    ]
    ist, b = calistir(cfg, haberler)
    assert ist.gonderilen == 2 and ist.tekrar == 1
    assert "📍 Belirtilmemiş (sınav/alım duyurusu)" in b.mesajlar[0]
    assert "(haber)" in b.mesajlar[0]


def test_filtre_degisince_ozet(cfg):
    ilanlar = [ilan(50, "Çağrı Merkezi Müşteri Temsilcisi", "İstanbul(Asya)"),
               ilan(51, "Gişe Yetkilisi", "İstanbul(Asya)")]
    calistir(cfg, ilanlar)  # ilk çalışma: yalnızca gişe özete girer
    cfg.POZISYON_ANAHTAR_KELIMELERI = cfg.POZISYON_ANAHTAR_KELIMELERI + ["çağrı merkezi"]
    ist, b = calistir(cfg, ilanlar)
    assert len(b.mesajlar) == 1 and "Filtreleriniz güncellendi" in b.mesajlar[0]
    assert "Çağrı Merkezi" in b.mesajlar[0] and "Gişe" not in b.mesajlar[0]
    ist, b = calistir(cfg, ilanlar)
    assert b.mesajlar == []


def test_sessiz_ilk_calisma(cfg):
    cfg.ILK_CALISMA_MODU = "sessiz"
    ist, b = calistir(cfg, [ilan(60, "Gişe Yetkilisi", "İstanbul(Asya)")])
    assert len(b.mesajlar) == 1 and "sessizce kaydedildi" in b.mesajlar[0]
    assert durum(cfg)["ilanlar"]["kariyernet-60"]["durum"] == "sessiz"


def test_kaynak_hata_uyarisi_bir_kez_ve_duzelme(cfg):
    _baslat(cfg)
    for _ in range(2):
        ist, b = calistir(cfg, [], hata="HTTP 403 (bot koruması)")
        assert b.mesajlar == []
    ist, b = calistir(cfg, [], hata="HTTP 403 (bot koruması)")
    assert len(b.mesajlar) == 1 and "ulaşılamıyor" in b.mesajlar[0]
    ist, b = calistir(cfg, [], hata="HTTP 403 (bot koruması)")
    assert b.mesajlar == []  # aynı uyarı tekrar gönderilmez
    ist, b = calistir(cfg, [])
    assert len(b.mesajlar) == 1 and "yeniden çalışıyor" in b.mesajlar[0]


def test_detay_alinamazsa_liste_bilgisiyle_devam(cfg):
    _baslat(cfg)
    ilanlar = [ilan(70, "Portföy Yönetmeni", "İstanbul(Asya)"), ilan(71, "Gişe Yetkilisi", "Bursa +3 il daha")]
    detaylar = {"kariyernet-70": KaynakHatasi("HTTP 500"), "kariyernet-71": KaynakHatasi("HTTP 500")}
    ist, b = calistir(cfg, ilanlar, detaylar=detaylar)
    assert ist.gonderilen == 1 and ist.ertelenen == 1  # konumu belli olan gönderilir, belirsiz bekler
    assert "kariyernet-71" not in durum(cfg)["ilanlar"]


def test_kuru_calisma_dosyaya_yazmaz(cfg, tmp_path):
    c = Calistirici(cfg, kuru=True, bildirici=SahteBildirici(), http=SahteHttp({}), bugun=BUGUN,
                    kaynak_uretici=lambda b: [SahteKaynak(b, banka(cfg), [ilan(80, "Gişe Yetkilisi")])])
    c.calistir()
    assert not (tmp_path / "seen_jobs.json").exists()


def test_haber_kategorileri_kayittan_okunur(cfg):
    """Birden çok parmak izi (liste) dosyaya yazılır, sonraki çalışmada dosyadan okunup kullanılır."""
    _baslat(cfg)

    def h(no, baslik):
        return ilan(no, baslik, "", banka="Halkbank", tur=HABER, detay=False)

    ist, _ = calistir(cfg, [h(90, "Halkbank personel alımı: müfettiş yardımcısı başvuruları başladı")])
    assert ist.gonderilen == 1
    iz = durum(cfg)["ilanlar"]["kariyernet-90"]["iz"]
    assert isinstance(iz, list) and len(iz) == 2
    # Aynı alımı anlatan başka siteler tekrar sayılır
    ist, b = calistir(cfg, [h(91, "Halkbank müfettiş yardımcısı alımı ne zaman?"),
                            h(92, "Halkbank personel alımı 2027 başvuru ekranı")])
    assert ist.tekrar == 2 and b.mesajlar == []
    # Ayrı bir sınav (kontrolör) ve farklı bir alım türü (uzman) yeni sayılır
    ist, b = calistir(cfg, [h(93, "Halkbank kontrolör yardımcısı alımı yapacak"),
                            h(94, "Halkbank uzman yardımcısı alımı")])
    assert ist.gonderilen == 2
