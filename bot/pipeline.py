"""Ana iş akışı: kaynakları tara → filtrele → (detay) → tekrarları ele → bildir → kaydet."""
from __future__ import annotations

import logging
import os
from collections import OrderedDict
from dataclasses import dataclass, field

from .filters import BankaEslestirici, FiltreMotoru
from .http import HttpIstemci
from .models import HABER, ILAN, KaynakHatasi
from .notifier import TelegramBildirici, ozet_mesajlari
from .sources import Baglam, kaynaklari_olustur
from .storage import DISLANDI, ELENDI, GONDERILDI, KAPALI, OZET, SESSIZ, TEKRAR, Depo, bugun_tr
from .text import eslesen_ifadeler, kisa_hash, normalize

log = logging.getLogger("bot")


@dataclass
class Istatistik:
    kaynak: int = 0
    basarili: int = 0
    hatali: int = 0
    toplanan: int = 0
    yeni_aday: int = 0
    detay: int = 0
    gonderilen: int = 0
    ozet: int = 0
    dislanan: int = 0
    elenen_pozisyon: int = 0
    elenen_konum: int = 0
    tekrar: int = 0
    kapali: int = 0
    ertelenen: int = 0
    hatalar: list = field(default_factory=list)


class Calistirici:
    def __init__(self, cfg, *, kuru: bool = False, kaynak_filtresi: str | None = None,
                 ayrintili: bool = False, bildirici=None, http=None, depo=None, bugun=None,
                 kaynak_uretici=None):
        self.cfg = cfg
        self.kuru = kuru
        self.ayrintili = ayrintili
        self.kaynak_filtresi = normalize(kaynak_filtresi) if kaynak_filtresi else None
        self.http = http or HttpIstemci(cfg)
        self.depo = depo or Depo(
            cfg.KAYIT_DOSYASI,
            cfg.DISLANAN_DOSYASI if cfg.DISLANANLARI_KAYDET else None,
            cfg.KAYIT_SAKLAMA_GUN,
            bugun=bugun or bugun_tr(),
        )
        self.filtre = FiltreMotoru(cfg)
        aktif = cfg.aktif_bankalar()
        self.bankalar = BankaEslestirici(aktif)
        self.banka_sirasi = {b["ad"]: i for i, b in enumerate(aktif)}
        self.bildirici = bildirici or TelegramBildirici(
            os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID"), kuru=kuru,
            sessiz_saatler=cfg.SESSIZ_SAATLER, kaynak_goster=cfg.MESAJDA_KAYNAK_GOSTER,
        )
        self.kaynak_uretici = kaynak_uretici or kaynaklari_olustur
        self.ist = Istatistik()
        self._basarili: set[str] = set()
        self._hatali: list = []

    # ------------------------------------------------------------ yardımcılar
    def _yaz(self, karar: str, ilan, ayrinti: str = "") -> None:
        if self.ayrintili:
            ek = f"  → {ayrinti}" if ayrinti else ""
            print(f"  [{karar:<11}] {ilan.banka} | {ilan.baslik[:90]} | {ilan.konum or '-'}{ek}")

    def kaynaklar(self):
        baglam = Baglam(self.cfg, self.http, self.bankalar, self.filtre.konum_cozucu, self.depo)
        liste = self.kaynak_uretici(baglam)
        if self.kaynak_filtresi:
            liste = [k for k in liste if self.kaynak_filtresi in normalize(k.etiket)]
        return liste

    @staticmethod
    def _haber_kategorisi(ifade: str) -> str:
        n = normalize(ifade)
        for kok in ("mufettis", "kontrolor", "denetci"):  # ayrı sınavlarla alınabilir → ayrı kategori
            if kok in n:
                return kok
        if "uzman" in n:
            return "uzman"
        if "servis gorevlisi" in n or "memur" in n:
            return "memur"
        if "trainee" in n:
            return "mt"
        return "genel"

    def _parmak_izleri(self, ilan, ks) -> list[str]:
        """Tekrar tespiti için parmak izleri.

        Haberlerde aynı alım için onlarca site haber yapar; bu yüzden haber parmak izi
        banka + alım kategorisidir (müfettiş / kontrolör / denetçi / uzman / memur / mt / genel). Bir haberin
        tüm kategorileri pencere içinde zaten bildirildiyse haber tekrar sayılır.
        """
        if ilan.tur == HABER:
            kategoriler = {self._haber_kategorisi(k)
                           for k in eslesen_ifadeler(ilan.baslik, self.cfg.HABER_ANAHTAR_KELIMELERI)}
            return [kisa_hash("haber", normalize(ilan.banka), k) for k in sorted(kategoriler or {"genel"})]
        return [kisa_hash(ilan.tur, normalize(ilan.banka), normalize(ilan.baslik), normalize(ks.goruntu()))]

    def _tekrar_mi(self, izler: list[str], ilan, bu_calisma: set[str]) -> bool:
        pencere = self._pencere(ilan)
        return all(iz in bu_calisma or self.depo.tekrar_mi(iz, pencere) for iz in izler)

    def _pencere(self, ilan) -> int:
        return int(self.cfg.HABER_TEKRAR_PENCERESI_GUN if ilan.tur == HABER else self.cfg.TEKRAR_ENGELLEME_GUN)

    @staticmethod
    def _konum_metni(ks) -> str:
        return ks.goruntu() if ks.eslesti else ""

    # ------------------------------------------------------------ ana akış
    def calistir(self) -> Istatistik:
        self.depo.yukle()
        imza = self.filtre.imza()
        filtre_degisti = bool(
            self.cfg.FILTRE_DEGISINCE_OZET and not self.depo.yeni_mi
            and self.depo.filtre_imzasi and self.depo.filtre_imzasi != imza
        )
        if filtre_degisti:
            log.info("Filtre ayarları değişmiş: yeni eşleşen ilanlar özet olarak gönderilecek.")
        ozet_modu = self.cfg.ILK_CALISMA_MODU in ("ozet", "sessiz")
        try:
            kaynaklar = self.kaynaklar()
            self.ist.kaynak = len(kaynaklar)
            toplanan = self._topla(kaynaklar)
            adaylar, ozet_adaylari, detay_kuyrugu = self._on_eleme(toplanan, imza, ozet_modu, filtre_degisti)
            adaylar += self._detay_asamasi(detay_kuyrugu, imza)
            self._gonder(adaylar)
            ozet_tamam = self._ozet(ozet_adaylari, filtre_degisti)
            for k in kaynaklar:
                if k.anahtar in self._basarili and ozet_tamam:
                    self.depo.kaynak_baslat(k.anahtar)
            self._uyarilar(kaynaklar)
            if ozet_tamam:
                self.depo.filtre_imzasi = imza
            self.depo.temizle()
        finally:
            if not self.kuru:
                self.depo.kaydet()
            self.http.kapat()
        return self.ist

    def _topla(self, kaynaklar) -> list:
        sonuc = []
        for k in kaynaklar:
            log.info("→ %s", k.etiket)
            try:
                ilanlar = k.topla()
            except KaynakHatasi as e:
                mesaj = str(e)
            except Exception as e:  # noqa: BLE001 — beklenmeyen ayrıştırma hataları tüm çalışmayı durdurmasın
                log.exception("   beklenmeyen hata")
                mesaj = f"{e.__class__.__name__}: {e}"
            else:
                self._basarili.add(k.anahtar)
                for i in ilanlar:
                    i.kaynak_anahtari = k.anahtar
                sonuc.extend((k, i) for i in ilanlar)
                log.info("   %d kayıt", len(ilanlar))
                continue
            log.warning("   HATA: %s", mesaj)
            self.ist.hatali += 1
            self.ist.hatalar.append((k.etiket, mesaj))
            self._hatali.append((k, mesaj))
        self.ist.basarili = len(self._basarili)
        self.ist.toplanan = len(sonuc)
        return sonuc

    def _on_eleme(self, toplanan, imza, ozet_modu, filtre_degisti):
        adaylar, ozet, detay = [], [], []
        islenen: set[str] = set()
        for kaynak, ilan in toplanan:
            if ilan.ilan_id in islenen:
                continue
            islenen.add(ilan.ilan_id)
            if self.depo.atlanmali_mi(ilan.ilan_id, imza):
                self.depo.goruldu(ilan.ilan_id)
                continue
            ilk = ozet_modu and (filtre_degisti or not self.depo.kaynak_baslatildi_mi(kaynak.anahtar))
            ks = self.filtre.konum(ilan, aciklama_kullan=(ilan.tur != ILAN or kaynak.tip == "rss"))

            terimler = self.filtre.baslik_dislama(ilan)
            if terimler:
                if (ks.eslesti or not self.filtre.konum_zorunlu(ilan)) and self.depo.dislanan_ekle(
                        ilan, terimler, ks.goruntu()):
                    self.ist.dislanan += 1
                self._yaz("DIŞLANDI", ilan, ", ".join(terimler))
                continue

            detay_mumkun = bool(self.cfg.DETAY_SAYFASI_KONTROLU and ilan.detay_destekli and not ilk)
            pk = self.filtre.pozisyon(ilan)
            pozisyon_bekliyor = False
            if not pk.gecti:
                if detay_mumkun and self.cfg.POZISYON_ACIKLAMADA_DA_ARA and ilan.tur == ILAN and not ilan.aciklama \
                        and not pk.sebep.startswith("istenmeyen"):
                    pozisyon_bekliyor = True
                else:
                    self.ist.elenen_pozisyon += 1
                    self._yaz("pozisyon ✗", ilan, pk.sebep)
                    continue

            kk = self.filtre.konum_karari(ks, ilan, detay_bekleniyor=detay_mumkun)
            if not kk.gecti and kk.sebep != "detay":
                self.ist.elenen_konum += 1
                self._yaz("konum ✗", ilan, kk.sebep)
                continue

            self.ist.yeni_aday += 1
            if ilk:
                ozet.append((kaynak, ilan, ks))
                self._yaz("ÖZET", ilan, ks.goruntu())
            elif detay_mumkun:
                ilan.ekstra["pozisyon_bekliyor"] = pozisyon_bekliyor
                detay.append((kaynak, ilan, ks))
                self._yaz("detay →", ilan)
            else:
                adaylar.append((kaynak, ilan, ks))
                self._yaz("ADAY", ilan, self._konum_metni(ks))
        return adaylar, ozet, detay

    def _detay_asamasi(self, kuyruk, imza) -> list:
        sonuc = []
        maks = max(0, int(self.cfg.MAKS_DETAY_ISTEGI))
        for sira, (kaynak, ilan, ks) in enumerate(kuyruk):
            if sira >= maks:
                self.ist.ertelenen += 1  # kaydedilmez → sonraki çalışmada tekrar denenir
                continue
            try:
                kaynak.detay(ilan)
                self.ist.detay += 1
            except Exception as e:  # noqa: BLE001
                log.warning("Detay sayfası okunamadı (%s): %s", ilan.link, e)
                kk = self.filtre.konum_karari(ks, ilan, detay_bekleniyor=False)
                if kk.gecti and not ilan.ekstra.get("pozisyon_bekliyor"):
                    sonuc.append((kaynak, ilan, ks))
                else:
                    self.ist.ertelenen += 1
                continue

            if ilan.kapali:
                self.depo.ekle(ilan, KAPALI, konum=self._konum_metni(ks))
                self.ist.kapali += 1
                self._yaz("kapalı", ilan)
                continue

            ks2 = self.filtre.konum(ilan, aciklama_kullan=True)
            terimler = self.filtre.aciklama_dislama(ilan)
            if terimler:
                if ks2.eslesti and self.depo.dislanan_ekle(ilan, terimler, ks2.goruntu()):
                    self.ist.dislanan += 1
                self.depo.ekle(ilan, DISLANDI, konum=self._konum_metni(ks2),
                               sebep="açıklamada: " + ", ".join(terimler[:3]))
                self._yaz("DIŞLANDI", ilan, "açıklama: " + ", ".join(terimler[:3]))
                continue

            if ilan.ekstra.get("pozisyon_bekliyor") and not self.filtre.pozisyon(ilan).gecti:
                self.depo.ekle(ilan, ELENDI, sebep="pozisyon (açıklama dahil)", filtre=imza)
                self.ist.elenen_pozisyon += 1
                continue

            kk = self.filtre.konum_karari(ks2, ilan, detay_bekleniyor=False)
            if not kk.gecti:
                self.depo.ekle(ilan, ELENDI, konum=ks2.goruntu(), sebep=kk.sebep, filtre=imza)
                self.ist.elenen_konum += 1
                self._yaz("konum ✗", ilan, kk.sebep)
                continue
            sonuc.append((kaynak, ilan, ks2))
            self._yaz("ADAY", ilan, self._konum_metni(ks2))
        return sonuc

    def _gonder(self, adaylar) -> None:
        adaylar.sort(key=lambda x: (self.banka_sirasi.get(x[1].banka.split(",")[0], 999), x[1].tur != ILAN))
        bu_calisma: set[str] = set()
        maks = int(self.cfg.MAKS_BILDIRIM)
        for _kaynak, ilan, ks in adaylar:
            izler = self._parmak_izleri(ilan, ks)
            if self._tekrar_mi(izler, ilan, bu_calisma):
                self.depo.ekle(ilan, TEKRAR, konum=self._konum_metni(ks), parmak_izi=izler)
                self.ist.tekrar += 1
                self._yaz("tekrar", ilan)
                continue
            if self.ist.gonderilen >= maks:
                self.ist.ertelenen += 1
                continue
            if self.bildirici.ilan_gonder(ilan, self._konum_metni(ks)):
                self.depo.ekle(ilan, GONDERILDI, konum=self._konum_metni(ks), parmak_izi=izler)
                bu_calisma.update(izler)
                self.ist.gonderilen += 1
            else:
                self.ist.ertelenen += 1  # kaydedilmez → sonraki çalışmada yeniden denenir
                if not getattr(self.bildirici, "hazir", True):
                    log.error("Telegram ayarları eksik; kalan ilanlar sonraki çalışmaya bırakıldı.")
                    break

    def _ozet(self, adaylar, filtre_degisti: bool) -> bool:
        """İlk çalışma / yeni kaynak / filtre değişikliği için toplu bildirim. Başarılıysa True."""
        if not adaylar:
            return True
        secilen, gorulen = [], set()
        for _kaynak, ilan, ks in adaylar:
            iz = self._parmak_izleri(ilan, ks)
            if self._tekrar_mi(iz, ilan, gorulen):
                self.depo.ekle(ilan, TEKRAR, konum=self._konum_metni(ks), parmak_izi=iz)
                self.ist.tekrar += 1
                continue
            gorulen.update(iz)
            secilen.append((ilan, ks, iz))
        if not secilen:
            return True

        if self.cfg.ILK_CALISMA_MODU == "sessiz":
            for ilan, ks, iz in secilen:
                self.depo.ekle(ilan, SESSIZ, konum=self._konum_metni(ks), parmak_izi=iz)
            self.ist.ozet += len(secilen)
            self.bildirici.gonder(
                f"ℹ️ <b>Banka İlan Botu</b> takibe başladı: kriterlerinize uyan {len(secilen)} mevcut "
                "ilan sessizce kaydedildi. Bundan sonra yalnızca yeni ilanlar bildirilecek.")
            return True

        gruplar: "OrderedDict[str, list]" = OrderedDict()
        for ilan, ks, _ in sorted(secilen, key=lambda x: self.banka_sirasi.get(x[0].banka.split(",")[0], 999)):
            gruplar.setdefault(ilan.banka, []).append((ilan, ks.goruntu() if ks.eslesti else "Belirtilmemiş"))
        if filtre_degisti:
            baslik = "Filtreleriniz güncellendi — yeni eşleşen ilanlar"
            aciklama = "Değişen ayarlarınıza göre şu an açık olan ve daha önce bildirilmemiş ilanlar:"
        else:
            baslik = "Takip başladı — şu an açık ilanlar"
            aciklama = ("Kriterlerinize uyan mevcut ilanlar aşağıda. Bundan sonra yeni ilanlar "
                        "tek tek bildirilecek.")
        for mesaj in ozet_mesajlari(list(gruplar.items()), baslik, aciklama):
            if not self.bildirici.gonder(mesaj, sessiz=True):
                log.error("Özet mesajı gönderilemedi; ilanlar sonraki çalışmada yeniden denenecek.")
                return False
        for ilan, ks, iz in secilen:
            self.depo.ekle(ilan, OZET, konum=self._konum_metni(ks), parmak_izi=iz)
        self.ist.ozet += len(secilen)
        return True

    def _uyarilar(self, kaynaklar) -> None:
        esik = int(self.cfg.HATA_BILDIRIM_ESIGI or 0)
        uyarilacak = []
        for k, mesaj in self._hatali:
            sayi = self.depo.kaynak_hata(k.anahtar, mesaj)
            if esik and sayi >= esik and not self.depo.kaynak_uyari_gonderildi_mi(k.anahtar):
                uyarilacak.append((k, mesaj, sayi))
        duzelen = [k for k in kaynaklar if k.anahtar in self._basarili and self.depo.kaynak_basari(k.anahtar)]

        if uyarilacak:
            satirlar = [f"• {k.etiket}: {m[:150]}" for k, m, _ in uyarilacak[:12]]
            if len(uyarilacak) > 12:
                satirlar.append(f"• … ve {len(uyarilacak) - 12} kaynak daha")
            from html import escape
            metin = ("⚠️ <b>Bazı kaynaklara ulaşılamıyor</b>\n"
                     f"(arka arkaya en az {esik} çalışmadır hata veriyor)\n"
                     + escape("\n".join(satirlar))
                     + "\n\nDiğer kaynaklar çalışmaya devam ediyor. Ayrıntılar: GitHub → Actions kayıtları.")
            if self.bildirici.gonder(metin):
                for k, _, _ in uyarilacak:
                    self.depo.kaynak_uyari_isaretle(k.anahtar)
        if duzelen:
            from html import escape
            liste = escape(", ".join(k.etiket for k in duzelen[:15]))
            self.bildirici.gonder(f"✅ Şu kaynaklar yeniden çalışıyor: {liste}", sessiz=True)


def ozet_metni(ist: Istatistik) -> str:
    satirlar = [
        f"Kaynak: {ist.kaynak} (başarılı {ist.basarili}, hatalı {ist.hatali})",
        f"Toplanan kayıt: {ist.toplanan} | Yeni aday: {ist.yeni_aday} | Detayı okunan: {ist.detay}",
        f"Gönderilen: {ist.gonderilen} | Özete eklenen: {ist.ozet} | Siber/BG dışlanan (yeni): {ist.dislanan}",
        f"Elenen → pozisyon: {ist.elenen_pozisyon}, konum: {ist.elenen_konum} | Tekrar: {ist.tekrar} | "
        f"Kapalı: {ist.kapali} | Sonraya kalan: {ist.ertelenen}",
    ]
    if ist.hatalar:
        satirlar.append("Hatalar:")
        satirlar += [f"  - {e}: {m}" for e, m in ist.hatalar]
    return "\n".join(satirlar)
