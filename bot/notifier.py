"""Telegram bildirimleri (Bot API, HTML biçimi)."""
from __future__ import annotations

import html
import logging
import re
import time
from urllib.parse import urlsplit

import requests

from .models import DUYURU, HABER, Ilan
from .storage import simdi_tr

log = logging.getLogger("bot.telegram")

API = "https://api.telegram.org/bot{token}/{metod}"
MESAJ_SINIRI = 3900  # Telegram sınırı 4096 karakter; HTML etiketleri için pay bırakılır


def _e(metin) -> str:
    return html.escape(str(metin or ""), quote=False)


def _ea(metin) -> str:
    return html.escape(str(metin or ""), quote=True)


def alan_adi(url: str) -> str:
    try:
        ad = urlsplit(url).netloc.lower()
    except ValueError:
        return ""
    return ad[4:] if ad.startswith("www.") else ad


def ilan_mesaji(ilan: Ilan, konum: str, kaynak_goster: bool = True) -> str:
    """İstenen biçim:  🏦 Banka / 📌 Pozisyon / 📍 Şehir / İlçe / 🔗 Başvuru Linki"""
    pozisyon = _e(ilan.baslik)
    if ilan.tur == HABER:
        pozisyon += " <i>(haber)</i>"
        link_adi = "Habere / Duyuruya Git"
    elif ilan.tur == DUYURU:
        pozisyon += " <i>(resmi duyuru)</i>"
        link_adi = "Duyuruya Git"
    else:
        link_adi = "Başvuru Linki"
    if not konum or konum == "Belirtilmemiş":
        konum = "Belirtilmemiş (sınav/alım duyurusu)" if ilan.tur in (HABER, DUYURU) else "Belirtilmemiş"
    link_satiri = f'🔗 <a href="{_ea(ilan.link)}">{link_adi}</a>'
    if kaynak_goster:
        kaynak = ilan.ekstra.get("yayinci") or alan_adi(ilan.link) or ilan.kaynak
        link_satiri += f" · {_e(kaynak)}"
    return "\n".join([
        f"🏦 <b>{_e(ilan.banka)}</b>",
        f"📌 {pozisyon}",
        f"📍 {_e(konum)}",
        link_satiri,
    ])


def ozet_mesajlari(gruplar: list[tuple[str, list[tuple[Ilan, str]]]], baslik: str, aciklama: str) -> list[str]:
    """Banka banka gruplanmış ilan listesini Telegram sınırına göre bölünmüş mesajlara çevirir."""
    toplam = sum(len(liste) for _, liste in gruplar)
    giris = f"📋 <b>{_e(baslik)}</b>\n{_e(aciklama)}\nToplam: <b>{toplam}</b> ilan / duyuru\n"
    mesajlar: list[str] = []
    mevcut = giris
    for banka, liste in gruplar:
        blok = [f"\n🏦 <b>{_e(banka)}</b>"]
        for ilan, konum in liste:
            etiket = " (haber)" if ilan.tur == HABER else (" (duyuru)" if ilan.tur == DUYURU else "")
            blok.append(f'• <a href="{_ea(ilan.link)}">{_e(ilan.baslik[:140])}</a>{etiket} — {_e(konum)}')
        for satir in blok:
            if len(mevcut) + len(satir) + 1 > MESAJ_SINIRI:
                mesajlar.append(mevcut)
                mevcut = f"📋 <i>(devam)</i>\n🏦 <b>{_e(banka)}</b>" if satir != blok[0] else ""
            mevcut += ("\n" if mevcut else "") + satir
    if mevcut.strip():
        mesajlar.append(mevcut)
    return mesajlar


def _etiketsiz(metin: str, linkleri_goster: bool = False) -> str:
    if linkleri_goster:
        metin = re.sub(r'<a href="([^"]*)">(.*?)</a>', r"\2 (\1)", metin)
    return html.unescape(re.sub(r"<[^>]+>", "", metin))


class TelegramBildirici:
    def __init__(self, token: str | None, chat_id: str | None, kuru: bool = False,
                 sessiz_saatler=(0, 8), kaynak_goster: bool = True):
        self.token = (token or "").strip()
        self.chat_id = (chat_id or "").strip()
        self.kuru = kuru
        self.sessiz_saatler = sessiz_saatler
        self.kaynak_goster = kaynak_goster
        # Özel sohbette ~1 mesaj/sn, gruplarda ~20 mesaj/dk sınırı var.
        self.aralik = 3.2 if self.chat_id.startswith("-") else 1.1
        self.gonderilen = 0
        self.kuru_mesajlar: list[str] = []

    @property
    def hazir(self) -> bool:
        return bool(self.token and self.chat_id)

    def sessiz_mi(self) -> bool:
        if not self.sessiz_saatler:
            return False
        bas, bit = self.sessiz_saatler
        saat = simdi_tr().hour
        return bas <= saat < bit if bas <= bit else (saat >= bas or saat < bit)

    def gonder(self, metin: str, sessiz: bool | None = None) -> bool:
        if self.kuru:
            self.kuru_mesajlar.append(metin)
            print("\n" + "─" * 60 + "\n" + _etiketsiz(metin, linkleri_goster=True))
            return True
        if not self.hazir:
            log.error("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID tanımlı değil; mesaj gönderilemedi.")
            return False
        yuk = {
            "chat_id": self.chat_id,
            "text": metin,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
            "disable_notification": self.sessiz_mi() if sessiz is None else sessiz,
        }
        url = API.format(token=self.token, metod="sendMessage")
        for deneme in range(5):
            try:
                r = requests.post(url, json=yuk, timeout=20)
            except requests.RequestException as e:
                log.warning("Telegram bağlantı hatası (%s), tekrar deneniyor…", e.__class__.__name__)
                time.sleep(2 * (deneme + 1))
                continue
            try:
                veri = r.json()
            except ValueError:
                veri = {}
            if r.status_code == 200 and veri.get("ok"):
                self.gonderilen += 1
                time.sleep(self.aralik)
                return True
            aciklama = str(veri.get("description", ""))
            if r.status_code == 429:
                bekle = int((veri.get("parameters") or {}).get("retry_after", 5)) + 1
                log.warning("Telegram hız sınırı: %s sn bekleniyor.", bekle)
                time.sleep(bekle)
                continue
            if r.status_code == 400 and "parse" in aciklama.lower():
                yuk["text"] = _etiketsiz(metin)
                yuk.pop("parse_mode", None)
                continue
            if r.status_code >= 500:
                time.sleep(3 * (deneme + 1))
                continue
            ipucu = ""
            if "chat not found" in aciklama.lower():
                ipucu = " → Bota Telegram'dan en az bir mesaj (/start) gönderdiniz mi? Chat ID doğru mu?"
            elif r.status_code == 401:
                ipucu = " → Bot token hatalı."
            log.error("Telegram hatası %s: %s%s", r.status_code, aciklama, ipucu)
            return False
        return False

    def ilan_gonder(self, ilan: Ilan, konum: str) -> bool:
        return self.gonder(ilan_mesaji(ilan, konum, self.kaynak_goster))

    # ------------------------------------------------------------ yardımcı komutlar
    def test(self) -> bool:
        zaman = simdi_tr().strftime("%d.%m.%Y %H:%M")
        return self.gonder(f"✅ <b>Banka İlan Botu</b> bağlantı testi başarılı.\n🕒 {zaman}", sessiz=False)

    def chat_idleri_bul(self) -> list[tuple[str, str]]:
        if not self.token:
            raise SystemExit("Önce TELEGRAM_BOT_TOKEN ortam değişkenini (veya .env) tanımlayın.")
        r = requests.get(API.format(token=self.token, metod="getUpdates"), timeout=20)
        veri = r.json()
        if not veri.get("ok"):
            raise SystemExit(f"Telegram hatası: {veri.get('description')}")
        bulunan: dict[str, str] = {}
        for guncelleme in veri.get("result", []):
            for anahtar in ("message", "channel_post", "my_chat_member", "edited_message"):
                sohbet = (guncelleme.get(anahtar) or {}).get("chat")
                if sohbet:
                    ad = sohbet.get("title") or " ".join(
                        x for x in (sohbet.get("first_name"), sohbet.get("last_name")) if x
                    ) or sohbet.get("username", "")
                    bulunan[str(sohbet["id"])] = f"{sohbet.get('type')}: {ad}"
        return list(bulunan.items())
