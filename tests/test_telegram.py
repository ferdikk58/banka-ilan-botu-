"""Telegram mesaj biçimi ve gönderim davranışı (ağ çağrıları taklit edilir)."""
import pytest

from bot import notifier
from bot.models import DUYURU, ILAN, Ilan
from bot.notifier import MESAJ_SINIRI, TelegramBildirici, ilan_mesaji, ozet_mesajlari


def ilan(baslik="Kurumsal & Ticari <Bankacılık> Yöneticisi", tur=ILAN, link="https://www.kariyer.net/is-ilani/a-1?x=1&y=2"):
    return Ilan(banka="Odeabank", baslik=baslik, link=link, kaynak="Kariyer.net", ilan_id="1", tur=tur)


def test_html_kacis_ve_bicim():
    m = ilan_mesaji(ilan(), "İstanbul / Ataşehir")
    assert m.splitlines() == [
        "🏦 <b>Odeabank</b>",
        "📌 Kurumsal &amp; Ticari &lt;Bankacılık&gt; Yöneticisi",
        "📍 İstanbul / Ataşehir",
        '🔗 <a href="https://www.kariyer.net/is-ilani/a-1?x=1&amp;y=2">Başvuru Linki</a> · kariyer.net',
    ]


def test_duyuru_konumsuz():
    m = ilan_mesaji(ilan("Uzman Yardımcısı İşe Alım İlanı", tur=DUYURU, link="https://www.ziraatbank.com.tr/x.pdf"), "")
    assert "📍 Belirtilmemiş (sınav/alım duyurusu)" in m and "(resmi duyuru)" in m and "Duyuruya Git" in m


def test_ozet_bolunur():
    gruplar = [(f"Banka {i}", [(ilan(f"Pozisyon {i}-{j} " + "x" * 60), "İstanbul") for j in range(15)]) for i in range(8)]
    mesajlar = ozet_mesajlari(gruplar, "Başlık", "Açıklama")
    assert len(mesajlar) > 1
    assert all(len(m) <= MESAJ_SINIRI for m in mesajlar)
    birlesik = "\n".join(mesajlar)
    assert birlesik.count("• <a href") == 120
    assert "Toplam: <b>120</b>" in mesajlar[0]


class _Yanit:
    def __init__(self, kod, veri):
        self.status_code = kod
        self._veri = veri

    def json(self):
        return self._veri


@pytest.fixture
def sahte_post(monkeypatch):
    cagrilar = []
    yanitlar = []

    def post(url, json=None, timeout=None):
        cagrilar.append(dict(json))
        return yanitlar.pop(0)

    monkeypatch.setattr(notifier.requests, "post", post)
    monkeypatch.setattr(notifier.time, "sleep", lambda s: None)
    return cagrilar, yanitlar


def test_gonder_429_sonra_basari(sahte_post):
    cagrilar, yanitlar = sahte_post
    yanitlar += [_Yanit(429, {"ok": False, "parameters": {"retry_after": 3}}), _Yanit(200, {"ok": True})]
    b = TelegramBildirici("TOKEN", "123", sessiz_saatler=None)
    assert b.gonder("<b>x</b>") is True
    assert len(cagrilar) == 2
    assert cagrilar[0]["link_preview_options"] == {"is_disabled": True}
    assert cagrilar[0]["parse_mode"] == "HTML" and cagrilar[0]["disable_notification"] is False


def test_gonder_html_hatasinda_duz_metin(sahte_post):
    cagrilar, yanitlar = sahte_post
    yanitlar += [_Yanit(400, {"ok": False, "description": "Bad Request: can't parse entities"}),
                 _Yanit(200, {"ok": True})]
    b = TelegramBildirici("TOKEN", "123", sessiz_saatler=None)
    assert b.gonder("<b>Kredi</b> &amp; Hazine") is True
    assert "parse_mode" not in cagrilar[1] and cagrilar[1]["text"] == "Kredi & Hazine"


def test_gonder_chat_bulunamadi(sahte_post):
    _, yanitlar = sahte_post
    yanitlar += [_Yanit(400, {"ok": False, "description": "Bad Request: chat not found"})]
    assert TelegramBildirici("TOKEN", "123", sessiz_saatler=None).gonder("x") is False


def test_token_yoksa_gondermez():
    assert TelegramBildirici("", "", sessiz_saatler=None).gonder("x") is False


def test_kuru_mod_yazdirir(capsys):
    b = TelegramBildirici(None, None, kuru=True)
    assert b.gonder("<b>Merhaba</b>") is True
    assert "Merhaba" in capsys.readouterr().out
