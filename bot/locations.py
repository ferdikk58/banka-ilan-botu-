"""Konum çözümleme: bir ilanın İstanbul / Kocaeli'de olup olmadığını bulur.

Öncelik sırası:
  1) İlanın konum alanı (ör. Kariyer.net: "İstanbul(Asya) (Ümraniye)")
  2) Başlık ve (varsa) açıklama metni (ör. "Kadıköy Şube - Gişe Yetkilisi")
  3) "Genel Müdürlük" ifadesi (ayar açıksa İstanbul sayılır)

Diğer illerin adları yalnızca birebir kelime olarak aranır; böylece
"Müşteri" -> Muş, "Aydınlatma Metni" -> Aydın gibi yanlış eşleşmeler olmaz.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import normalize

ESLESTI = "eslesti"          # İstanbul/Kocaeli bulundu
DIGER_SEHIR = "diger_sehir"  # Yalnızca başka il(ler) bulundu
BELIRSIZ = "belirsiz"        # "Bursa +3 il daha" gibi, listenin tamamı görünmüyor
BILINMIYOR = "bilinmiyor"    # Hiç konum bilgisi yok

ILLER = [
    "Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Aksaray", "Amasya", "Ankara", "Antalya",
    "Ardahan", "Artvin", "Aydın", "Balıkesir", "Bartın", "Batman", "Bayburt", "Bilecik",
    "Bingöl", "Bitlis", "Bolu", "Burdur", "Bursa", "Çanakkale", "Çankırı", "Çorum",
    "Denizli", "Diyarbakır", "Düzce", "Edirne", "Elazığ", "Erzincan", "Erzurum", "Eskişehir",
    "Gaziantep", "Giresun", "Gümüşhane", "Hakkari", "Hatay", "Iğdır", "Isparta", "İstanbul",
    "İzmir", "Kahramanmaraş", "Karabük", "Karaman", "Kars", "Kastamonu", "Kayseri", "Kilis",
    "Kırıkkale", "Kırklareli", "Kırşehir", "Kocaeli", "Konya", "Kütahya", "Malatya", "Manisa",
    "Mardin", "Mersin", "Muğla", "Muş", "Nevşehir", "Niğde", "Ordu", "Osmaniye",
    "Rize", "Sakarya", "Samsun", "Siirt", "Sinop", "Sivas", "Şanlıurfa", "Şırnak",
    "Tekirdağ", "Tokat", "Trabzon", "Tunceli", "Uşak", "Van", "Yalova", "Yozgat", "Zonguldak",
]

IL_TAKMA_ADLARI = {
    "Afyon": "Afyonkarahisar", "Antep": "Gaziantep", "Urfa": "Şanlıurfa",
    "Maraş": "Kahramanmaraş", "K.Maraş": "Kahramanmaraş", "Kmaraş": "Kahramanmaraş",
    "İçel": "Mersin", "Antakya": "Hatay", "İskenderun": "Hatay", "Adapazarı": "Sakarya",
}

# Hedef dışı illerin, ilan başlıklarında il adı olmadan geçebilen büyük ilçeleri.
DIGER_ILCELER = {
    "Çankaya": "Ankara", "Keçiören": "Ankara", "Yenimahalle": "Ankara", "Etimesgut": "Ankara",
    "Sincan": "Ankara", "Polatlı": "Ankara", "Balgat": "Ankara", "Kızılay": "Ankara",
    "Ostim": "Ankara", "Ümitköy": "Ankara",
    "Karşıyaka": "İzmir", "Bornova": "İzmir", "Buca": "İzmir", "Konak": "İzmir",
    "Bayraklı": "İzmir", "Çiğli": "İzmir", "Alsancak": "İzmir", "Torbalı": "İzmir",
    "Nilüfer": "Bursa", "Osmangazi": "Bursa", "Yıldırım": "Bursa", "İnegöl": "Bursa",
    "Gemlik": "Bursa", "Mudanya": "Bursa",
    "Muratpaşa": "Antalya", "Konyaaltı": "Antalya", "Kepez": "Antalya", "Alanya": "Antalya",
    "Manavgat": "Antalya",
    "Selçuklu": "Konya", "Meram": "Konya", "Karatay": "Konya",
    "Seyhan": "Adana", "Çukurova": "Adana", "Yüreğir": "Adana",
    "Bodrum": "Muğla", "Fethiye": "Muğla", "Marmaris": "Muğla",
    "Çorlu": "Tekirdağ", "Çerkezköy": "Tekirdağ", "Süleymanpaşa": "Tekirdağ",
    "Bandırma": "Balıkesir", "Edremit": "Balıkesir",
    "Serdivan": "Sakarya", "Akyazı": "Sakarya",
    "Tepebaşı": "Eskişehir", "Odunpazarı": "Eskişehir",
    "Şehitkamil": "Gaziantep", "Şahinbey": "Gaziantep",
    "Melikgazi": "Kayseri", "Kocasinan": "Kayseri",
    "Atakum": "Samsun", "İlkadım": "Samsun",
    "Pamukkale": "Denizli", "Merkezefendi": "Denizli",
    "Ortahisar": "Trabzon", "Mezitli": "Mersin", "Tarsus": "Mersin",
}

# İstanbul / Kocaeli'de ilan başlıklarında sık geçen semtler -> bağlı oldukları ilçe.
VARSAYILAN_SEMTLER = {
    "İstanbul": {
        "Karaköy": "Beyoğlu", "Taksim": "Beyoğlu", "Galata": "Beyoğlu", "Kasımpaşa": "Beyoğlu",
        "Levent": "Beşiktaş", "Etiler": "Beşiktaş", "Gayrettepe": "Beşiktaş", "Ortaköy": "Beşiktaş",
        "Maslak": "Sarıyer", "İstinye": "Sarıyer", "Tarabya": "Sarıyer",
        "Mecidiyeköy": "Şişli", "Nişantaşı": "Şişli", "Osmanbey": "Şişli", "Esentepe": "Şişli",
        "Kozyatağı": "Kadıköy", "Caddebostan": "Kadıköy", "Bostancı": "Kadıköy",
        "Suadiye": "Kadıköy", "Göztepe": "Kadıköy", "Erenköy": "Kadıköy", "Koşuyolu": "Kadıköy",
        "Bağdat Caddesi": "Kadıköy",
        "Altunizade": "Üsküdar", "Kısıklı": "Üsküdar", "Beylerbeyi": "Üsküdar", "Çengelköy": "Üsküdar",
        "Sultanhamam": "Fatih", "Eminönü": "Fatih", "Laleli": "Fatih", "Sirkeci": "Fatih",
        "Beyazıt": "Fatih", "Sultanahmet": "Fatih", "Unkapanı": "Fatih",
        "Merter": "Güngören", "Halkalı": "Küçükçekmece", "Sefaköy": "Küçükçekmece",
        "İkitelli": "Başakşehir", "Kuyumcukent": "Bahçelievler", "Yenibosna": "Bahçelievler",
        "Florya": "Bakırköy", "Ataköy": "Bakırköy", "Yeşilköy": "Bakırköy",
        "Hadımköy": "Arnavutköy", "Kavacık": "Beykoz", "Dudullu": "Ümraniye",
        "İçerenköy": "Ataşehir", "Küçükyalı": "Maltepe", "İdealtepe": "Maltepe",
        "Soğanlık": "Kartal", "Kurtköy": "Pendik",
    },
    "Kocaeli": {
        "Hereke": "Körfez", "Yuvacık": "Başiskele", "Köseköy": "Kartepe", "Değirmendere": "Gölcük",
    },
}

ISTANBUL_TAKMA_ADLARI = ["İst", "Istanbul", "Avrupa Yakası", "Anadolu Yakası"]
_YAKA_AVRUPA = {"avr", "avrupa"}
_YAKA_ANADOLU = {"asya", "anadolu"}

_TURKIYE_GENELI = ["turkiye geneli", "tum turkiye", "tum iller", "turkiye nin her", "81 il", "tum subeler"]
_IL_DAHA = re.compile(r"(?<![a-z0-9])(\d{1,2})\s+il\s+daha(?![a-z0-9])")


@dataclass
class KonumSonucu:
    durum: str
    sehirler: list = field(default_factory=list)
    ilceler: dict = field(default_factory=dict)   # şehir -> [ilçe, ...]
    yakalar: set = field(default_factory=set)      # {"Avrupa", "Anadolu"}
    not_: str = ""
    diger_sehirler: list = field(default_factory=list)

    @property
    def eslesti(self) -> bool:
        return self.durum == ESLESTI

    def goruntu(self) -> str:
        """Telegram mesajındaki '📍 Şehir / İlçe' satırı."""
        if self.durum != ESLESTI:
            if self.diger_sehirler:
                return ", ".join(self.diger_sehirler)
            return "Belirtilmemiş"
        if self.not_ == "turkiye_geneli" and not self.sehirler:
            return "Türkiye geneli (İstanbul ve Kocaeli dahil)"
        parcalar = []
        for sehir in self.sehirler:
            ilceler = self.ilceler.get(sehir) or []
            if ilceler:
                parcalar.append(f"{sehir} / {', '.join(ilceler)}")
            elif sehir == "İstanbul" and self.yakalar:
                if len(self.yakalar) == 2:
                    parcalar.append("İstanbul (Avrupa ve Anadolu Yakası)")
                else:
                    parcalar.append(f"İstanbul ({next(iter(self.yakalar))} Yakası)")
            else:
                parcalar.append(sehir)
        metin = ", ".join(parcalar)
        if self.not_ == "genel_mudurluk":
            metin += " (Genel Müdürlük)"
        elif self.not_ == "turkiye_geneli":
            metin += " (Türkiye geneli ilan)"
        return metin


class KonumCozucu:
    def __init__(
        self,
        hedef_ilceler: dict,
        ek_semtler: dict | None = None,
        turkiye_geneli_dahil: bool = True,
        genel_mudurluk_istanbul: bool = True,
    ):
        """hedef_ilceler: {"İstanbul": [...ilçeler], "Kocaeli": [...ilçeler]}"""
        self.hedef_sehirler = list(hedef_ilceler.keys())
        self.turkiye_geneli_dahil = turkiye_geneli_dahil
        self.genel_mudurluk_istanbul = genel_mudurluk_istanbul and "İstanbul" in hedef_ilceler

        # normalize ad -> (şehir, ilçe|None)
        self._hedef: dict[str, tuple[str, str | None]] = {}
        for sehir, ilceler in hedef_ilceler.items():
            self._hedef[normalize(sehir)] = (sehir, None)
            for ilce in ilceler:
                self._hedef[normalize(ilce)] = (sehir, ilce)
        if "İstanbul" in hedef_ilceler:
            for ad in ISTANBUL_TAKMA_ADLARI:
                self._hedef.setdefault(normalize(ad), ("İstanbul", None))
        semtler = {k: dict(v) for k, v in VARSAYILAN_SEMTLER.items()}
        for sehir, harita in (ek_semtler or {}).items():
            semtler.setdefault(sehir, {}).update(harita)
        for sehir, harita in semtler.items():
            if sehir not in hedef_ilceler:
                continue
            for semt, ilce in harita.items():
                self._hedef.setdefault(normalize(semt), (sehir, ilce))

        hedef_norm = {normalize(s) for s in hedef_ilceler}
        self._diger: dict[str, str] = {}
        for il in ILLER:
            n = normalize(il)
            if n not in hedef_norm:
                self._diger[n] = il
        for takma, il in IL_TAKMA_ADLARI.items():
            if normalize(il) not in hedef_norm:
                self._diger[normalize(takma)] = il
        for ilce, il in DIGER_ILCELER.items():
            if normalize(il) not in hedef_norm:
                self._diger.setdefault(normalize(ilce), il)
        # Hedef adlarla çakışan girdileri çıkar (hedef öncelikli)
        for ad in list(self._diger):
            if ad in self._hedef:
                del self._diger[ad]

        # Uzun (çok kelimeli) adlar önce denensin
        self._hedef_liste = sorted(self._hedef.items(), key=lambda kv: (-len(kv[0].split()), -len(kv[0])))
        self._diger_liste = sorted(self._diger.items(), key=lambda kv: (-len(kv[0].split()), -len(kv[0])))
        self._serbest_desen = {
            ad: re.compile(r"(?<![a-z0-9])" + re.escape(ad) + (r"[a-z]{0,4}" if len(ad) >= 5 and " " not in ad else "") + r"(?![a-z0-9])")
            for ad in self._hedef
        }

    # ------------------------------------------------------------------ yardımcılar
    @staticmethod
    def _gecer(norm: str, ad: str) -> bool:
        return f" {ad} " in f" {norm} "

    def _tara(self, metin: str, serbest: bool):
        norm = normalize(metin)
        hedefler: list[tuple[str, str | None]] = []
        if not norm:
            return norm, hedefler, [], set()
        kalan = f" {norm} "
        for ad, deger in self._hedef_liste:
            if serbest:
                bulundu = bool(self._serbest_desen[ad].search(kalan))
            else:
                bulundu = f" {ad} " in kalan
            if bulundu:
                hedefler.append(deger)
                if " " in ad:  # çok kelimeli adı tekrar saymamak için çıkar
                    kalan = kalan.replace(f" {ad} ", "  ")
        digerleri: list[str] = []
        for ad, il in self._diger_liste:
            if f" {ad} " in kalan and il not in digerleri:
                digerleri.append(il)
        tokenler = set(norm.split())
        yakalar = set()
        if hedefler and any(s == "İstanbul" for s, _ in hedefler):
            if tokenler & _YAKA_AVRUPA:
                yakalar.add("Avrupa")
            if tokenler & _YAKA_ANADOLU:
                yakalar.add("Anadolu")
        return norm, hedefler, digerleri, yakalar

    def _sonuc(self, hedefler, yakalar, not_="", ek_ilceler=()) -> KonumSonucu:
        sonuc = KonumSonucu(durum=ESLESTI, not_=not_)
        for sehir, ilce in list(hedefler) + list(ek_ilceler):
            if sehir not in sonuc.sehirler:
                sonuc.sehirler.append(sehir)
            if ilce:
                liste = sonuc.ilceler.setdefault(sehir, [])
                if ilce not in liste:
                    liste.append(ilce)
        sonuc.sehirler.sort(key=lambda s: self.hedef_sehirler.index(s) if s in self.hedef_sehirler else 99)
        sonuc.yakalar = set(yakalar)
        return sonuc

    # ------------------------------------------------------------------ ana fonksiyon
    def coz(self, konum: str = "", baslik: str = "", ek_metin: str = "") -> KonumSonucu:
        baslik_hedef: list = []
        if baslik:
            _, baslik_hedef, _, _ = self._tara(baslik, serbest=True)

        belirsiz = False
        diger_alan: list[str] = []
        if konum:
            norm, hedefler, digerleri, yakalar = self._tara(konum, serbest=False)
            if hedefler:
                # Konum alanı şehri verir; ilçe bilgisi başlıktan da tamamlanabilir.
                sehirler = {s for s, _ in hedefler}
                ek = [h for h in baslik_hedef if h[0] in sehirler and h[1]]
                return self._sonuc(hedefler, yakalar, ek_ilceler=ek)
            if self.turkiye_geneli_dahil and any(self._gecer(norm, p) for p in _TURKIYE_GENELI):
                return KonumSonucu(durum=ESLESTI, not_="turkiye_geneli")
            m = _IL_DAHA.search(norm)
            if m:
                if self.turkiye_geneli_dahil and int(m.group(1)) >= 79:
                    return KonumSonucu(durum=ESLESTI, not_="turkiye_geneli")
                belirsiz = True
            elif digerleri:
                # Konum alanı yalnızca başka il(ler) içeriyorsa karar kesindir.
                return KonumSonucu(durum=DIGER_SEHIR, diger_sehirler=digerleri)
            diger_alan = digerleri

        for metin in (baslik, ek_metin):
            if not metin:
                continue
            norm, hedefler, digerleri, yakalar = self._tara(metin, serbest=True)
            if hedefler:
                return self._sonuc(hedefler, yakalar)
            if self.turkiye_geneli_dahil and any(self._gecer(norm, p) for p in _TURKIYE_GENELI):
                return KonumSonucu(durum=ESLESTI, not_="turkiye_geneli")
            if digerleri and not belirsiz and not diger_alan:
                diger_alan = digerleri

        if belirsiz:
            return KonumSonucu(durum=BELIRSIZ, diger_sehirler=diger_alan)
        if diger_alan:
            return KonumSonucu(durum=DIGER_SEHIR, diger_sehirler=diger_alan)
        if self.genel_mudurluk_istanbul:
            birlesik = normalize(" ".join([konum or "", baslik or "", ek_metin or ""]))
            if self._gecer(birlesik, "genel mudurluk") or self._gecer(birlesik, "genel mudurlugu"):
                return KonumSonucu(durum=ESLESTI, sehirler=["İstanbul"], not_="genel_mudurluk")
        return KonumSonucu(durum=BILINMIYOR)

    _KONUM_YARDIMCI = {"avr", "asya", "tumu", "il", "daha", "turkiye", "geneli", "tum", "iller",
                       "ve", "yakasi", "avrupa", "anadolu", "merkez"}

    def konum_metni_mi(self, metin: str) -> bool:
        """Bir metin parçası konum satırına benziyor mu? (kart ayrıştırma için)

        "İstanbul(Asya) (Ümraniye)", "Adana +81 il daha" -> evet
        "İstanbul Avrupa Yakası Şubeleri - Gişe Uzmanı" -> hayır (çoğu kelime yer adı değil)
        """
        norm = normalize(metin)
        if not norm or len(norm) > 220:
            return False
        if not hasattr(self, "_yer_tokenleri"):
            yer = set()
            for ad in list(self._hedef) + list(self._diger):
                yer.update(ad.split())
            self._yer_tokenleri = yer
        tokenler = norm.split()
        yer_sayisi = sum(
            1 for t in tokenler if t.isdigit() or t in self._KONUM_YARDIMCI or t in self._yer_tokenleri
        )
        il_var = any(t in self._yer_tokenleri for t in tokenler) or bool(_IL_DAHA.search(norm))
        return il_var and yer_sayisi / len(tokenler) >= 0.5
