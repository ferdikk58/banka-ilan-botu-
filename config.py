# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  BANKA İLAN TAKİP BOTU — AYAR DOSYASI                                 ║
║  Botu kişiselleştirmek için yalnızca bu dosyayı düzenlemeniz yeterli. ║
╚══════════════════════════════════════════════════════════════════════╝

Anahtar kelime yazım kuralları (pozisyon, dışlama, haber listeleri için):
  • Büyük/küçük harf ve Türkçe karakter fark etmez ("GİŞE" = "gise").
  • 5+ harfli kelimeler ek alabilir: "müfettiş yardımcısı" → "Müfettiş Yardımcılığı"nı da yakalar.
  • 4 ve daha kısa kelimeler birebir aranır ("soc", "gişe", "iam").
  • Kısa bir kelimenin devamını da yakalamak için sonuna * koyun: "bireysel bank*"
    → "Bireysel Bank.", "Bireysel Bankacılık", "Bireysel Bankacılığı".
  • Birebir kelime için tırnak kullanın: '"soc"' (SOC yakalanır, "social" yakalanmaz).
"""
from urllib.parse import quote_plus


# ═════════════════════════════════════════════════════════════════════
# 1) BANKALAR
# ═════════════════════════════════════════════════════════════════════
# Her banka kaydının alanları:
#   "ad"               : Telegram mesajında görünecek ad (🏦 satırı)
#   "aktif"            : False → banka hiç taranmaz
#   "isimler"          : Haber başlıklarında ve Kariyer.net kartlarında bankayı tanımak için adlar
#   "kariyernet"       : Kariyer.net firma profil numara(ları). Profil adresinin SONUNDAKİ sayıdır:
#                        kariyer.net/firma-profil/turkiye-finans-katilim-bankasi-4594-29477 → 29477
#   "kariyernet_arama" : (isteğe bağlı) Profil numarası bilinmiyorsa Kariyer.net'te aranacak ad
#   "kaynaklar"        : (isteğe bağlı) Ek kaynaklar → aşağıdaki "KAYNAK TİPLERİ" bölümüne bakın
#
# Not: Kariyer.net numaraları Aralık 2026'da kontrol edildi. Bir banka profilini
# değiştirirse README'deki "Profil numarası nasıl bulunur?" adımlarıyla güncelleyin.

# Bu grubu tamamen kapatmak için False yapın.
DIGER_BILINEN_BANKALAR_AKTIF = True

KATILIM_BANKALARI = [
    {"ad": "Ziraat Katılım", "aktif": True, "isimler": ["Ziraat Katılım"], "kariyernet": [93218]},
    {"ad": "Vakıf Katılım", "aktif": True, "isimler": ["Vakıf Katılım"], "kariyernet": [46624]},
    {"ad": "Emlak Katılım", "aktif": True, "isimler": ["Emlak Katılım", "Türkiye Emlak Katılım"],
     "kariyernet": [226055]},
    {"ad": "Kuveyt Türk", "aktif": True, "isimler": ["Kuveyt Türk", "KuveytTürk"], "kariyernet": [11495],
     "kaynaklar": [
         # Kuveyt Türk başvuruları katilbize.com üzerinden alıyor. Site JavaScript ile yükleniyorsa
         # "js": True yapıp açabilirsiniz (README → JavaScript gerektiren siteler).
         {"tip": "kariyer_sayfasi", "aktif": False, "ad": "Katıl Bize", "url": "https://www.katilbize.com/",
          "js": True},
     ]},
    {"ad": "Türkiye Finans", "aktif": True, "isimler": ["Türkiye Finans"], "kariyernet": [29477]},
    {"ad": "Albaraka Türk", "aktif": True, "isimler": ["Albaraka Türk", "Albaraka"], "kariyernet": [17235]},
    {"ad": "Dünya Katılım", "aktif": True, "isimler": ["Dünya Katılım"], "kariyernet": [421514]},
    {"ad": "Hayat Finans Katılım", "aktif": True, "isimler": ["Hayat Finans"], "kariyernet": [361409]},
    {"ad": "T.O.M. Katılım Bankası", "aktif": True,
     "isimler": ["T.O.M. Katılım", "TOM Katılım", "TOM Bank", "Tombank"], "kariyernet": [320538]},
    # — Yeni / diğer katılım bankaları —
    {"ad": "İktisat Katılım", "aktif": True, "isimler": ["İktisat Katılım"], "kariyernet": [514709]},
    {"ad": "Adil Katılım", "aktif": True, "isimler": ["Adil Katılım"], "kariyernet_arama": "Adil Katılım"},
    # Aşağıdakiler yalnızca kuruluş izni aldı (faaliyete geçince aktif yapın):
    {"ad": "Dost Katılım", "aktif": False, "isimler": ["Dost Katılım"], "kariyernet_arama": "Dost Katılım"},
    {"ad": "Fuzul Katılım", "aktif": False, "isimler": ["Fuzul Katılım"], "kariyernet_arama": "Fuzul Katılım"},
]

ORTA_OLCEKLI_DIJITAL_YATIRIM_BANKALARI = [
    {"ad": "Şekerbank", "aktif": True, "isimler": ["Şekerbank"], "kariyernet": [5108]},
    {"ad": "Burgan Bank", "aktif": True, "isimler": ["Burgan Bank", "Burgan"], "kariyernet": [8735]},
    {"ad": "Anadolubank", "aktif": True, "isimler": ["Anadolubank"], "kariyernet": [22380]},
    {"ad": "Fibabanka", "aktif": True, "isimler": ["Fibabanka"], "kariyernet": [40309]},
    {"ad": "Alternatif Bank", "aktif": True, "isimler": ["Alternatif Bank", "ABank"],
     "kariyernet": [2667, 225997]},
    {"ad": "Odeabank", "aktif": True, "isimler": ["Odeabank", "Odea Bank"], "kariyernet": [28158]},
    {"ad": "ICBC Turkey", "aktif": True, "isimler": ["ICBC Turkey", "ICBC"], "kariyernet": [10978]},
    {"ad": "Turkland Bank (T-Bank)", "aktif": True, "isimler": ["Turkland Bank", "Turklandbank", "T-Bank"],
     "kariyernet": [3491]},
    {"ad": "Turkish Bank", "aktif": True, "isimler": ["Turkish Bank", "TurkishBank"], "kariyernet": [34153]},
    {"ad": "Enpara Bank", "aktif": True, "isimler": ["Enpara"], "kariyernet": [439506]},
    {"ad": "Ziraat Dinamik Banka", "aktif": True, "isimler": ["Ziraat Dinamik"],
     "kariyernet_arama": "Ziraat Dinamik"},
    {"ad": "Aktif Bank", "aktif": True, "isimler": ["Aktif Bank", "Aktif Yatırım Bankası"],
     "kariyernet": [18116]},
    {"ad": "Nurol Yatırım Bankası", "aktif": True, "isimler": ["Nurol Yatırım", "Nurolbank", "Nurol Bank"],
     "kariyernet": [226199, 142300]},
    {"ad": "BankPozitif", "aktif": True, "isimler": ["BankPozitif", "Bank Pozitif"], "kariyernet": [19138]},
    # — İsteğe bağlı ekstralar (listede yoktu, isterseniz açın) —
    {"ad": "Türkbank", "aktif": False, "isimler": ["Türkbank", "Türk Ticaret Bankası"], "kariyernet": [240902]},
    {"ad": "Kalkınma Yatırım Bankası", "aktif": False, "isimler": ["Kalkınma Yatırım Bankası", "TKYB"],
     "kariyernet": [225844]},
]

DIGER_BILINEN_BANKALAR = [
    {"ad": "Ziraat Bankası", "aktif": True, "isimler": ["Ziraat Bankası", "T.C. Ziraat Bankası", "Ziraat"],
     "kariyernet": [16728],
     "kaynaklar": [
         {"tip": "sayfa_izleme", "ad": "İK Duyuruları",
          "url": "https://www.ziraatbank.com.tr/tr/bankamiz/insan-kaynaklari/duyurular"},
         {"tip": "sayfa_izleme", "ad": "Açık Pozisyonlar",
          "url": "https://www.ziraatbank.com.tr/tr/bankamiz/insan-kaynaklari/acik-pozisyonlar"},
     ]},
    {"ad": "VakıfBank", "aktif": True, "isimler": ["VakıfBank", "Vakıflar Bankası", "Türkiye Vakıflar Bankası"],
     "kariyernet": [8065]},
    {"ad": "Halkbank", "aktif": True, "isimler": ["Halkbank", "Halk Bankası", "Türkiye Halk Bankası"],
     "kariyernet": [31971],
     "kaynaklar": [
         {"tip": "sayfa_izleme", "ad": "Kariyer · Yeni Mezunum",
          "url": "https://kariyer.halkbank.com.tr/tr/sende-aramiza-katil/yeni-mezunum.html"},
         {"tip": "sayfa_izleme", "ad": "Kariyer · Tecrübeliyim",
          "url": "https://kariyer.halkbank.com.tr/tr/sende-aramiza-katil/tecrubeliyim.html"},
     ]},
    {"ad": "İş Bankası", "aktif": True, "isimler": ["İş Bankası", "Türkiye İş Bankası", "İşbank"],
     "kariyernet": [12015],
     "kaynaklar": [
         # Resmi ilan listesi. Yapısı doğrulanamadı; açıp "--kaynak 'İş Bankası' --hepsini-goster"
         # ile deneyin, ilan gelmezse "js": True yapın.
         {"tip": "kariyer_sayfasi", "aktif": False, "ad": "İK İlanları",
          "url": "https://ik.isbank.com.tr/is-ilanlari-listesi", "link_deseni": r"/(ilan|pozisyon)-detayi/"},
     ]},
    {"ad": "Garanti BBVA", "aktif": True, "isimler": ["Garanti BBVA", "Garanti Bankası"], "kariyernet": [29983]},
    {"ad": "Akbank", "aktif": True, "isimler": ["Akbank"], "kariyernet": [1299, 231412]},
    {"ad": "Yapı Kredi", "aktif": True, "isimler": ["Yapı Kredi", "Yapı ve Kredi Bankası"], "kariyernet": [12166]},
    {"ad": "QNB", "aktif": True, "isimler": ["QNB", "QNB Finansbank", "Finansbank"], "kariyernet": [1359]},
    {"ad": "DenizBank", "aktif": True, "isimler": ["DenizBank"], "kariyernet": [16410]},
    {"ad": "TEB", "aktif": True, "isimler": ["TEB", "Türk Ekonomi Bankası"], "kariyernet": [225993]},
    {"ad": "ING", "aktif": True, "isimler": ["ING Türkiye", "ING Bank", "ING"], "kariyernet": [10526]},
    {"ad": "HSBC", "aktif": True, "isimler": ["HSBC"], "kariyernet": [28820]},
]

BANKA_GRUPLARI = [
    {"ad": "Katılım Bankaları", "aktif": True, "bankalar": KATILIM_BANKALARI},
    {"ad": "Orta Ölçekli / Dijital / Yatırım Bankaları", "aktif": True,
     "bankalar": ORTA_OLCEKLI_DIJITAL_YATIRIM_BANKALARI},
    {"ad": "Diğer Bilinen Bankalar", "aktif": DIGER_BILINEN_BANKALAR_AKTIF, "bankalar": DIGER_BILINEN_BANKALAR},
]

# ─────────────────────────────────────────────────────────────────────
# KAYNAK TİPLERİ (bankanın "kaynaklar" listesine veya EK_KAYNAKLAR'a eklenir)
# ─────────────────────────────────────────────────────────────────────
#  {"tip": "kariyer_sayfasi", "ad": "...", "url": "...",
#     "link_deseni": r"/ilan/",       # ilan bağlantılarını tanıyan regex (isteğe bağlı)
#     "kart_secici": "div.job-card",  # CSS seçiciler (isteğe bağlı; yoksa otomatik bulunur)
#     "baslik_secici": "h3", "konum_secici": ".location", "aciklama_secici": ".job-desc",
#     "js": False,                    # JavaScript ile yüklenen sayfalar için True (Playwright)
#     "detay": False}                 # True → yeni ilanların detay sayfası da açılır
#
#  {"tip": "sayfa_izleme", "ad": "...", "url": "...", "secici": None}
#     Sayfada YENİ bir satır/bağlantı belirdiğinde (ör. "Müfettiş Yardımcısı Sınav İlanı")
#     haber verir. İlanları tek tek listelemeyen duyuru sayfaları için idealdir.
#
#  {"tip": "rss", "ad": "...", "url": "...", "tur": "ilan" | "haber", "banka": "Kuveyt Türk"}
#     Google Alerts, rss.app, FetchRSS gibi servislerin beslemeleri buraya eklenebilir.
#
#  {"tip": "json_api", "ad": "...", "url": "...", "method": "GET", "govde": None,
#     "liste_yolu": "data.jobs", "alanlar": {"id": "id", "baslik": "title",
#     "konum": "location.city", "link": "url"}, "link_sablonu": "https://site/jobs/{id}"}
#     Tarayıcının Geliştirici Araçları → Ağ (Network) sekmesinde bulduğunuz JSON uç noktaları için.

# Bankaya bağlı olmayan ek kaynaklar (her birine "banka": "Banka Adı" ekleyin)
EK_KAYNAKLAR = [
    # {"tip": "rss", "ad": "Google Alerts · Kuveyt Türk", "banka": "Kuveyt Türk", "tur": "ilan",
    #  "url": "https://www.google.com/alerts/feeds/00000000000000000000/0000000000000000000"},
]


# ═════════════════════════════════════════════════════════════════════
# 2) HABER / SINAV DUYURUSU BESLEMELERİ (RSS)
# ═════════════════════════════════════════════════════════════════════
# Müfettiş / uzman yardımcılığı gibi sınavla alımlar çoğu zaman önce haber olarak duyurulur.
# Başlıkta yukarıdaki bankalardan biri geçen ve HABER_ANAHTAR_KELIMELERI'nden biriyle eşleşen
# haberler bildirilir. Aynı alım için farklı sitelerin haberleri tek bildirime indirgenir.

def google_haber_rss(sorgu: str, gun: int = 7) -> str:
    """Google Haberler arama beslemesi (son 'gun' gün)."""
    return ("https://news.google.com/rss/search?q=" + quote_plus(f"{sorgu} when:{gun}d")
            + "&hl=tr&gl=TR&ceid=TR:tr")


HABER_BESLEMELERI_AKTIF = True
RSS_KAYNAKLARI = [
    {"ad": "Google Haberler · Müfettiş Yardımcılığı", "tur": "haber",
     "url": google_haber_rss('"müfettiş yardımcısı" banka')},
    {"ad": "Google Haberler · Kontrolör Yardımcılığı", "tur": "haber",
     "url": google_haber_rss('"kontrolör yardımcısı" banka')},
    {"ad": "Google Haberler · Uzman Yardımcılığı", "tur": "haber",
     "url": google_haber_rss('"uzman yardımcısı" banka alım')},
    {"ad": "Google Haberler · Banka Personel Alımı", "tur": "haber",
     "url": google_haber_rss('banka "personel alımı"')},
    {"ad": "Google Haberler · Katılım Bankası Alımı", "tur": "haber",
     "url": google_haber_rss('"katılım bankası" "personel alımı"')},
]

# Haber başlığında bunlardan biri yoksa bildirilmez (kredi kampanyası vb. haberleri eler).
HABER_ANAHTAR_KELIMELERI = [
    "personel alımı", "işe alım", "alım ilanı", "alım yapacak", "alım yapıyor", "memur alımı",
    "müfettiş yardımcısı", "kontrolör yardımcısı", "uzman yardımcısı", "iç denetçi", "iç kontrolör",
    "denetçi yardımcısı", "servis görevlisi", "giriş sınavı", "sınav ilanı", "management trainee",
]
# Duyuru/haber başlığında bunlar varsa bildirilmez (sonuç, mülakat takvimi vb.).
DUYURU_HARIC_KELIMELER = ["sonuç", "mülakat planı", "mülakat sonuç", "tebligat", "sorgulama"]
RSS_MAKS_YAS_GUN = 7           # Bundan eski RSS kayıtları yok sayılır
HABER_TEKRAR_PENCERESI_GUN = 14  # Aynı banka + aynı alım türü için bu süre içinde tek bildirim


# ═════════════════════════════════════════════════════════════════════
# 3) POZİSYON FİLTRESİ
# ═════════════════════════════════════════════════════════════════════
POZISYON_FILTRESI_AKTIF = True
POZISYON_ACIKLAMADA_DA_ARA = False  # True → başlıkta yoksa açıklamada da aranır (daha çok bildirim)

POZISYON_ANAHTAR_KELIMELERI = [
    # — Denetim / Teftiş / İç Kontrol —
    "müfettiş", "teftiş", "denetçi", "iç denetim", "iç kontrol", "kontrolör", "uyum",
    "audit", "internal control",
    # — Uzman yardımcılığı / yeni mezun programları —
    "uzman yardımcısı", "uzman yrd", "yönetici adayı", "management trainee", "trainee",
    "yetenek programı", "yeni mezun",
    # — Operasyon / Gişe —
    "operasyon", "operations", "gişe", "servis görevlisi", "banko",
    # — Portföy / Satış —
    "portföy", "portfolio", "satış", '"sales"', "müşteri ilişkileri", "relationship manager",
    "finansal danışman", "bireysel danışman",
    # — Kurumsal / Ticari / Bireysel ve diğer bankacılık iş kolları —
    "kurumsal bank*", "ticari bank*", "bireysel bank*", "kobi bank*", "işletme bank*",
    "özel bank*", "perakende bank*", "girişimci bank*", "tarım bank*",
    "corporate banking", "commercial banking", "retail banking",
    # — Kredi / Tahsis —
    "kredi", "tahsis", "istihbarat", "credit",
    # — Hazine / Finans —
    "hazine", "treasury", "finans", "finance", "bütçe", "nakit yönetimi", "fon yönetimi",
    # — Genel başvuru —
    "genel başvuru", "havuz kadro",
]

# Başlıkta bunlardan biri geçen ilanlar bildirilmez (boş liste → hiçbiri elenmez).
ISTENMEYEN_POZISYONLAR = [
    "staj*", "internship",
    # "çağrı merkezi", "iletişim merkezi", "part time", "güvenlik görevlisi", "şoför",
]


# ═════════════════════════════════════════════════════════════════════
# 4) DIŞLAMA LİSTESİ — Siber güvenlik / bilgi güvenliği ilanları
# ═════════════════════════════════════════════════════════════════════
# Bu ilanlar bu bota HİÇ gönderilmez; DISLANANLARI_KAYDET açıksa excluded_jobs.json
# dosyasına (banka, pozisyon, konum, link, eşleşen terim) kaydedilir. Ayrı siber güvenlik
# botunuz bu dosyayı okuyabilir veya aynı listeyi kullanabilir.
DISLAMA_KELIMELERI = [
    "siber", "cyber", "bilgi güvenliği", "information security", "infosec",
    "bt güvenlik", "it security", "ağ güvenliği", "network security",
    "uygulama güvenliği", "application security", "appsec", "devsecops",
    "güvenlik operasyon merkezi", "security operations", '"soc"', '"siem"',
    "sızma test*", "penetrasyon", "pentest", "penetration", "red team", "blue team",
    "zafiyet", "vulnerability", "tehdit istihbaratı", "threat intelligence",
    "zararlı yazılım", "malware", '"dlp"', '"iam"', "kimlik ve erişim yönetimi", "identity and access",
    "bgys", "iso 27001", '"ciso"', "güvenlik mühendisi", "security engineer", "security analyst",
    "security specialist", "kriptografi",
    # BT denetimini (BT müfettişliği vb.) de ayırmak isterseniz aşağıdakileri açın:
    # "bt müfettiş", "bt denetim", "bilgi sistemleri denetim", "it audit",
]
DISLAMA_BASLIKTA_ARA = True
DISLAMA_ACIKLAMADA_ARA = True
# Açıklamada en az kaç FARKLI dışlama terimi geçerse ilan elensin.
# 1 = istediğiniz gibi tek bir geçiş bile yeterli. Operasyon/satış ilanlarının kalıp
# metinlerinde "bilgi güvenliği politikalarına uyum" gibi ifadeler geçebildiği için
# ilan kaçırdığınızı düşünürseniz 2 yapın.
ACIKLAMA_DISLAMA_ESIGI = 1
DISLANANLARI_KAYDET = True


# ═════════════════════════════════════════════════════════════════════
# 5) KONUM FİLTRESİ — İstanbul ve Kocaeli
# ═════════════════════════════════════════════════════════════════════
ISTANBUL_ILCELERI = [
    "Adalar", "Arnavutköy", "Ataşehir", "Avcılar", "Bağcılar", "Bahçelievler", "Bakırköy",
    "Başakşehir", "Bayrampaşa", "Beşiktaş", "Beykoz", "Beylikdüzü", "Beyoğlu", "Büyükçekmece",
    "Çatalca", "Çekmeköy", "Esenler", "Esenyurt", "Eyüpsultan", "Fatih", "Gaziosmanpaşa",
    "Güngören", "Kadıköy", "Kağıthane", "Kartal", "Küçükçekmece", "Maltepe", "Pendik",
    "Sancaktepe", "Sarıyer", "Silivri", "Sultanbeyli", "Sultangazi", "Şile", "Şişli", "Tuzla",
    "Ümraniye", "Üsküdar", "Zeytinburnu",
]
KOCAELI_ILCELERI = [
    "Başiskele", "Çayırova", "Darıca", "Derince", "Dilovası", "Gebze", "Gölcük", "İzmit",
    "Kandıra", "Karamürsel", "Kartepe", "Körfez",
]
HEDEF_KONUMLAR = {"İstanbul": ISTANBUL_ILCELERI, "Kocaeli": KOCAELI_ILCELERI}

# Başlıklarda geçen semtleri ilçeye bağlamak için ek eşleşmeler (hazır liste bot/locations.py'de).
EK_SEMT_ILCE_ESLESMELERI = {
    # "İstanbul": {"Finans Merkezi": "Ataşehir"},
}

# Konumu hiç belirtilmemiş ilanlar: "atla" (yalnızca İstanbul/Kocaeli eşleşenler) veya "gonder"
KONUM_BILINMEYEN_ILANLAR = "atla"
# "Türkiye geneli" / "+81 il" gibi tüm illeri kapsayan ilanlar İstanbul'u da kapsar → dahil et
TURKIYE_GENELI_ILANLARI_DAHIL = True
# Konum yerine yalnızca "Genel Müdürlük" yazan ilanlar İstanbul sayılsın mı?
# (Listedeki bankaların genel müdürlükleri İstanbul'da.)
GENEL_MUDURLUK_ISTANBUL_SAY = True
# Haber ve resmi sınav duyurularında (müfettiş yrd. sınavı vb.) konum çoğu zaman yazmaz.
# False → bunlar konumsuz da bildirilir ("📍 Belirtilmemiş (duyuru)"); True → onlar da elenir.
HABER_DUYURU_KONUM_ZORUNLU = False


# ═════════════════════════════════════════════════════════════════════
# 6) BİLDİRİM AYARLARI (Telegram)
# ═════════════════════════════════════════════════════════════════════
# Bot token ve sohbet kimliği GÜVENLİK için burada değil, ortam değişkenlerinde/
# GitHub Secrets'ta tutulur: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
MESAJDA_KAYNAK_GOSTER = True   # 🔗 satırının sonuna "· kariyer.net" gibi kaynak eklenir
SESSIZ_SAATLER = (0, 8)        # Bu saatler arasında (TR saati) mesajlar sessiz bildirimle gelir; None = kapalı
MAKS_BILDIRIM = 40             # Bir çalışmada en fazla kaç ilan mesajı (kalanlar sonraki çalışmaya)
# İlk çalışmada (veya yeni bir kaynak eklendiğinde) mevcut ilanlar ne olsun?
#   "ozet"    → banka banka gruplanmış tek/az sayıda özet mesaj (önerilen)
#   "sessiz"  → hiçbirini göndermeden kaydet, yalnızca yenileri bildir
#   "tek_tek" → hepsini ayrı mesaj olarak gönder (MAKS_BILDIRIM sınırıyla, birkaç çalışmaya yayılır)
ILK_CALISMA_MODU = "ozet"
# Filtre listelerini değiştirdiğinizde yeni eşleşenler toplu özet olarak gelsin mi?
FILTRE_DEGISINCE_OZET = True
# Bir kaynak arka arkaya bu kadar çalışmada hata verirse Telegram'a uyarı gönderilir (0 = kapalı)
HATA_BILDIRIM_ESIGI = 3


# ═════════════════════════════════════════════════════════════════════
# 7) TARAMA AYARLARI
# ═════════════════════════════════════════════════════════════════════
KARIYERNET_AKTIF = True
KARIYERNET_MAKS_SAYFA = 3        # Firma başına en fazla kaç sonuç sayfası (sayfa başına ~50 kart)
DETAY_SAYFASI_KONTROLU = True    # Yeni adayların detay sayfası açılır: açıklamada siber/BG kontrolü,
                                 # kapanmış ilan kontrolü ve eksik konum tamamlama
MAKS_DETAY_ISTEGI = 40           # Bir çalışmada açılacak en fazla detay sayfası

HTTP_ZAMAN_ASIMI = 25            # saniye
ALAN_ADI_BEKLEME_SN = 1.5        # Aynı siteye art arda istekler arasındaki bekleme (nezaket)
ROBOTS_TXT_UYULSUN = True        # Sitelerin robots.txt kurallarına uy
HTTP_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


# ═════════════════════════════════════════════════════════════════════
# 8) KAYIT DOSYALARI
# ═════════════════════════════════════════════════════════════════════
KAYIT_DOSYASI = "seen_jobs.json"
DISLANAN_DOSYASI = "excluded_jobs.json"
KAYIT_SAKLAMA_GUN = 120          # Bu kadar gündür görülmeyen kayıtlar silinir (dosya şişmesin)
TEKRAR_ENGELLEME_GUN = 30        # Aynı banka+pozisyon+şehir farklı linkle yeniden gelirse bu süre içinde atla
