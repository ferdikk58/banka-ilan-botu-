"""Kaynak adaptörlerinin örnek (offline) sayfalarla testleri."""
import pytest
from conftest import SahteHttp, fixture_oku, google_news_fixture

from bot.filters import BankaEslestirici, FiltreMotoru
from bot.http import RobotsKurallari
from bot.models import DUYURU, HABER
from bot.sources.base import Baglam
from bot.sources.html_page import KariyerSayfasiKaynagi
from bot.sources.json_api import JsonApiKaynagi, yol_degeri
from bot.sources.kariyernet import KariyerNetKaynagi, detay_ayristir, kartlari_ayristir
from bot.sources.page_watch import SayfaIzlemeKaynagi
from bot.sources.rss import RssKaynagi, rss_ayristir
from bot.storage import Depo


def baglam(cfg, tmp_path, harita):
    return Baglam(cfg, SahteHttp(harita), BankaEslestirici(cfg.aktif_bankalar()),
                  FiltreMotoru(cfg).konum_cozucu, Depo(tmp_path / "s.json"))


def banka(cfg, ad):
    return next(b for b in cfg.aktif_bankalar() if b["ad"] == ad)


# ───────────────────────── Kariyer.net ─────────────────────────
def test_kariyernet_kartlari(cfg):
    kc = FiltreMotoru(cfg).konum_cozucu
    kartlar = {k["no"]: k for k in kartlari_ayristir(fixture_oku("kariyernet_liste.html"), kc)}
    assert "9999999" not in kartlar  # script içindeki sahte bağlantı alınmaz
    k = kartlar["4520712"]
    assert k["baslik"] == "Karaköy Şube Müdürlüğü - Obi Portföy Yönetmeni"
    assert k["firma"] == "Türkiye Finans Katılım Bankası"
    assert k["konum"] == "İstanbul (Tümü)"
    assert k["link"] == ("https://www.kariyer.net/is-ilani/turkiye-finans-katilim-bankasi-"
                         "karakoy-sube-mudurlugu-obi-portfoy-yonetmeni-4520712")
    b = kartlar["4600001"]  # varyant B (başlık bağlantısı + kardeş öğeler)
    assert b["baslik"] == "Gebze Şube - Ticari Portföy Yönetmeni"
    assert b["konum"] == "Kocaeli (Gebze)"
    assert b["firma"] == "Türkiye Finans Katılım Bankası"
    assert kartlar["4606414"]["sponsorlu"] is True


def test_kariyernet_kaynagi_banka_disi_kartlari_eler(cfg, tmp_path):
    b = baglam(cfg, tmp_path, {"https://www.kariyer.net/is-ilanlari?fpi=29477": fixture_oku("kariyernet_liste.html")})
    k = KariyerNetKaynagi(b, banka(cfg, "Türkiye Finans"), fpi=29477)
    ilanlar = {i.ilan_id: i for i in k.topla()}
    assert "kariyernet-4606414" not in ilanlar  # sponsorlu, başka firma
    assert len(ilanlar) == 6
    assert all(i.banka == "Türkiye Finans" and i.detay_destekli for i in ilanlar.values())
    assert k.anahtar == "kariyernet:29477"
    assert b.http.istekler == ["https://www.kariyer.net/is-ilanlari?fpi=29477&hc=T&scj=true"]


def test_kariyernet_arama_kaynagi_url(cfg, tmp_path):
    b = baglam(cfg, tmp_path, {})
    k = KariyerNetKaynagi(b, banka(cfg, "Adil Katılım"), arama="Adil Katılım")
    assert k._url(1) == "https://www.kariyer.net/is-ilanlari?kw=Adil+Kat%C4%B1l%C4%B1m"
    assert k._url(2).endswith("&cp=2")
    assert k.anahtar == "kariyernet-ara:adil-katilim"


def test_kariyernet_detay(cfg):
    kc = FiltreMotoru(cfg).konum_cozucu
    acik = detay_ayristir(fixture_oku("kariyernet_detay.html"), kc)
    assert acik["kapali"] is False
    assert acik["konum"] == "İstanbul(Asya) (Ümraniye)"
    assert "Müfettiş Yardımcıları arıyoruz" in acik["aciklama"]
    # Altbilgi ve "Şirket Hakkında" bölümündeki 'bilgi güvenliği' ifadeleri açıklamaya girmemeli
    assert "güvenli" not in acik["aciklama"].lower()
    kapali = detay_ayristir(fixture_oku("kariyernet_detay_kapali.html"), kc)
    assert kapali["kapali"] is True


# ───────────────────────── RSS ─────────────────────────
def test_google_haberler_rss(cfg, tmp_path):
    url = "https://news.google.com/rss/search?q=x"
    b = baglam(cfg, tmp_path, {url: google_news_fixture()})
    k = RssKaynagi(b, None, {"ad": "Haber", "url": url, "tur": "haber"})
    ilanlar = k.topla()
    basliklar = [i.baslik for i in ilanlar]
    assert "Halkbank 700 personel alımı yapacak: Müfettiş yardımcısı başvuru şartları" in basliklar
    assert not any("zabıta" in x for x in basliklar)        # banka yok
    assert not any("Eski haber" in x for x in basliklar)    # 400 gün önce
    halk = next(i for i in ilanlar if i.baslik.startswith("Halkbank 700"))
    assert halk.banka == "Halkbank" and halk.tur == HABER and halk.ekstra["yayinci"] == "Milliyet"
    assert next(i for i in ilanlar if "Ziraat Katılım" in i.baslik).banka == "Ziraat Katılım"


def test_atom_beslemesi():
    ogeler = rss_ayristir(fixture_oku("atom.xml"))
    assert len(ogeler) == 1
    o = ogeler[0]
    assert o.baslik == "Kuveyt Türk <b>Operasyon</b> Yetkilisi - Kadıköy Şube"
    assert o.link.startswith("https://www.google.com/url")
    assert "Kadıköy" in o.ozet and o.tarih is not None


# ───────────────────────── Sayfa izleme ─────────────────────────
def test_sayfa_izleme_yeni_satirlari_bulur(cfg, tmp_path):
    url = "https://www.ziraatbank.com.tr/tr/bankamiz/insan-kaynaklari/duyurular"
    b = baglam(cfg, tmp_path, {url: fixture_oku("duyuru_v1.html")})
    k = SayfaIzlemeKaynagi(b, banka(cfg, "Ziraat Bankası"), {"ad": "İK", "url": url})
    assert k.topla() == []  # ilk tarama: yalnızca kaydet
    assert k.topla() == []  # değişiklik yok
    b.http.harita[url] = fixture_oku("duyuru_v2.html")
    yeniler = k.topla()
    basliklar = {i.baslik for i in yeniler}
    assert "Ziraat Bankası Müfettiş Yardımcısı İşe Alım İlanı" in basliklar
    assert "KYK Burs/Kredi 2027 Ödeme Takvimi" in basliklar  # yeni ama pozisyon filtresi eleyecek
    assert "Ziraat Bankası İşe Alım Mülakat Planı" not in basliklar
    mufettis = next(i for i in yeniler if "Müfettiş" in i.baslik)
    assert mufettis.tur == DUYURU
    assert mufettis.link.endswith("/Documents/mufettis-yardimcisi-2026.pdf")


# ───────────────────────── Genel kariyer sayfası ─────────────────────────
def test_kariyer_sayfasi_otomatik(cfg, tmp_path):
    url = "https://ornekbanka.com.tr/kariyer/acik-pozisyonlar"
    b = baglam(cfg, tmp_path, {url: fixture_oku("kariyer_sayfasi.html")})
    k = KariyerSayfasiKaynagi(b, banka(cfg, "Şekerbank"), {"ad": "Site", "url": url, "link_deseni": r"/ilan-detay/"})
    ilanlar = {i.baslik: i for i in k.topla()}
    assert set(ilanlar) == {"Kredi Tahsis Uzman Yardımcısı", "Hazine Uzmanı", "Genel Başvuru"}
    assert ilanlar["Kredi Tahsis Uzman Yardımcısı"].konum == "İstanbul / Ümraniye"
    assert ilanlar["Kredi Tahsis Uzman Yardımcısı"].link == "https://ornekbanka.com.tr/kariyer/ilan-detay/1234"
    assert ilanlar["Hazine Uzmanı"].konum == "Ankara"


def test_kariyer_sayfasi_seciciler(cfg, tmp_path):
    url = "https://ornekbanka.com.tr/k"
    b = baglam(cfg, tmp_path, {url: fixture_oku("kariyer_sayfasi.html")})
    ayar = {"ad": "Site", "url": url, "kart_secici": "li.job-item", "baslik_secici": "h3", "konum_secici": "span"}
    ilanlar = KariyerSayfasiKaynagi(b, banka(cfg, "Şekerbank"), ayar).topla()
    assert [i.baslik for i in ilanlar][:2] == ["Kredi Tahsis Uzman Yardımcısı", "Hazine Uzmanı"]


def test_kariyer_sayfasi_jsonld(cfg, tmp_path):
    html = b"""<html><head><script type="application/ld+json">
    {"@context":"https://schema.org","@graph":[{"@type":"JobPosting","title":"Ticari Portf\\u00f6y Y\\u00f6neticisi",
     "url":"/ilan/9","description":"<p>Kadikoy subesi</p>",
     "jobLocation":{"@type":"Place","address":{"addressLocality":"Kad\\u0131k\\u00f6y","addressRegion":"\\u0130stanbul"}}}]}
    </script></head><body></body></html>"""
    url = "https://ornek.com/kariyer"
    b = baglam(cfg, tmp_path, {url: html})
    ilan = KariyerSayfasiKaynagi(b, banka(cfg, "Fibabanka"), {"ad": "S", "url": url}).topla()[0]
    assert ilan.baslik == "Ticari Portföy Yöneticisi"
    assert ilan.konum == "İstanbul, Kadıköy"
    assert ilan.link == "https://ornek.com/ilan/9"


# ───────────────────────── JSON API ─────────────────────────
def test_yol_degeri():
    veri = {"data": {"items": [{"t": "A", "loc": [{"c": "İstanbul"}, {"c": "Kocaeli"}]}]}}
    assert yol_degeri(veri, "data.items.0.t") == "A"
    assert yol_degeri(veri, "data.items.0.loc.c") == ["İstanbul", "Kocaeli"]
    assert yol_degeri(veri, "data.yok") is None


def test_json_api_kaynagi(cfg, tmp_path):
    url = "https://api.ornek.com/jobs"
    veri = {"data": {"items": [{"id": 7, "title": "Operasyon Yetkilisi", "city": "İstanbul", "slug": "op-7"}]}}
    b = baglam(cfg, tmp_path, {url: veri})
    ayar = {"ad": "API", "url": url, "liste_yolu": "data.items",
            "alanlar": {"id": "id", "baslik": "title", "konum": "city", "link": "slug"},
            "link_sablonu": "https://ornek.com/ilan/{link}"}
    ilan = JsonApiKaynagi(b, banka(cfg, "Odeabank"), ayar).topla()[0]
    assert (ilan.baslik, ilan.konum, ilan.link) == ("Operasyon Yetkilisi", "İstanbul", "https://ornek.com/ilan/op-7")


# ───────────────────────── robots.txt ─────────────────────────
@pytest.mark.parametrize("yol,izin", [
    ("/is-ilanlari?fpi=29477&hc=T&scj=true", True),
    ("/is-ilani/turkiye-finans-katilim-bankasi-x-123", True),
    ("/filtre/abc", False),
    ("/is-ilanlari?ckw=banka", False),
    ("/is-ilanlari/+tum+turkiye-banka", False),
    ("/ozel/izinli", True),
    ("/ozel/gizli", False),
])
def test_robots(yol, izin):
    metin = """
User-agent: Baiduspider
Disallow: /

User-agent: *
Disallow: /filtre
Disallow: /*?ckw
Disallow: /is-ilanlari/+tum+turkiye-
Disallow: /ozel/
Allow: /ozel/izinli
"""
    assert RobotsKurallari(metin).izinli(yol) is izin


def test_sayfa_izleme_baglantiyi_saran_satir_tek_kayit():
    from bot.sources.page_watch import satirlari_cikar
    icerik = """<html><body><ul>
      <li><a href="/belgeler/mufettis-yardimcisi.pdf">Müfettiş Yardımcısı İşe Alım İlanı</a></li>
      <li>Başvurular 15 Aralık'ta sona erecektir.</li>
    </ul></body></html>"""
    ogeler = sorted(satirlari_cikar(icerik, "https://www.banka.com.tr/duyurular").values())
    assert ogeler == [
        ("Başvurular 15 Aralık'ta sona erecektir.", ""),
        ("Müfettiş Yardımcısı İşe Alım İlanı", "https://www.banka.com.tr/belgeler/mufettis-yardimcisi.pdf"),
    ]
