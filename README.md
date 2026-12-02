# 🏦 Banka İlan Takip Botu

Bankacılık sektöründeki iş ilanlarını **2 saatte bir** tarayan, yalnızca **İstanbul ve Kocaeli**'deki,
**istediğiniz pozisyonlardaki** yeni ilanları **Telegram**'a gönderen; **siber güvenlik / bilgi
güvenliği** ilanlarını ise ayrı bir listeye ayıran otomasyon. Bilgisayarınız kapalıyken de
**GitHub Actions** üzerinde ücretsiz çalışır.

```
🏦 Türkiye Finans
📌 Core Teftiş - Müfettiş Yardımcısı Yeni Mezun Programı
📍 İstanbul / Ümraniye
🔗 Başvuru Linki · kariyer.net
```

---

## İçindekiler
1. [Nasıl çalışır?](#1-nasıl-çalışır)
2. [Dosya yapısı](#2-dosya-yapısı)
3. [Kurulum — adım adım](#3-kurulum--adım-adım)
4. [Kendi bilgisayarınızda deneme](#4-kendi-bilgisayarınızda-deneme)
5. [Ayarları özelleştirme (config.py)](#5-ayarları-özelleştirme-configpy)
6. [Yeni kaynak ekleme](#6-yeni-kaynak-ekleme)
7. [Siber güvenlik ilanları ve ayrı botunuz](#7-siber-güvenlik-ilanları-ve-ayrı-botunuz)
8. [Sorun giderme](#8-sorun-giderme)
9. [Bilinen sınırlamalar](#9-bilinen-sınırlamalar)

---

## 1. Nasıl çalışır?

```mermaid
flowchart LR
  A[GitHub Actions<br/>2 saatte bir] --> B1[Kariyer.net<br/>banka profilleri]
  A --> B2[Resmi duyuru sayfaları<br/>Ziraat · Halkbank]
  A --> B3[Google Haberler RSS<br/>sınav / alım haberleri]
  B1 & B2 & B3 --> C{Siber / bilgi<br/>güvenliği mi?}
  C -- evet --> X[(excluded_jobs.json)]
  C -- hayır --> D{Pozisyon<br/>uygun mu?}
  D -- evet --> E{İstanbul /<br/>Kocaeli mi?}
  E -- evet --> F[Detay sayfası:<br/>kapalı mı? açıklamada<br/>siber/BG var mı?]
  F --> G{Daha önce<br/>bildirildi mi?}
  G -- hayır --> H[📲 Telegram]
  H --> I[(seen_jobs.json<br/>depoya commit)]
```

### Kaynaklar

| Kaynak | Ne yapar | Kapsam |
|---|---|---|
| **Kariyer.net firma sayfaları** (ana kaynak) | Her bankanın Kariyer.net profilindeki açık ilanları okur. Kartlarda konum bilgisi (ör. `İstanbul(Asya)`) olduğu için filtre güvenilirdir. | 37 aktif banka (profil numaraları Aralık 2026'da doğrulandı) |
| **Resmi duyuru sayfaları** (`sayfa_izleme`) | Sayfada **yeni** bir satır belirince (ör. *"Müfettiş Yardımcısı İşe Alım İlanı"*) haber verir. | Ziraat Bankası İK duyuruları + açık pozisyonlar, Halkbank kariyer sayfaları |
| **Google Haberler RSS** | Kamu bankalarının sınavla alımları (müfettiş / kontrolör / uzman yardımcılığı) çoğu zaman önce haberlere düşer. Aynı alım için onlarca sitenin haberi **tek bildirime** indirgenir. | 5 arama beslemesi |
| **Eklenebilir kaynaklar** | Bankanın kendi kariyer sayfası, Google Alerts / rss.app beslemeleri, JSON API'ler, JavaScript ile yüklenen siteler (Playwright). | [6. bölüm](#6-yeni-kaynak-ekleme) |

### Filtre sırası
1. **Dışlama:** Başlıkta (detay sayfası açıldıysa açıklamada da) *siber, cyber, bilgi güvenliği, SOC, SIEM, sızma testi…* geçen ilanlar bu bota **hiç** gönderilmez; `excluded_jobs.json`'a kaydedilir.
2. **Pozisyon:** Başlık, `POZISYON_ANAHTAR_KELIMELERI` listesinden birini içermeli (müfettiş, uzman yardımcısı, iç kontrol, operasyon, gişe, portföy, satış, kurumsal/ticari/bireysel bankacılık, kredi/tahsis, hazine/finans, genel başvuru…).
3. **Konum:** İstanbul'un 39, Kocaeli'nin 12 ilçesi + sık geçen semtler (Karaköy → Beyoğlu, Maslak → Sarıyer…). Diğer iller elenir.
4. **Detay kontrolü:** Yeni adayların ilan sayfası açılır → başvuruya kapalıysa, açıklamada siber/BG geçiyorsa veya konum listesi (ör. *"Bursa +3 il daha"*) İstanbul/Kocaeli içermiyorsa elenir.
5. **Tekrar engeli:** Aynı ilan farklı bir linkle yeniden yayımlanırsa 30 gün boyunca tekrar bildirilmez.

### İlk çalışma
İlk çalışmada (ve sonradan yeni bir banka/kaynak eklediğinizde) o an açık olan ilanlar **tek tek değil**,
banka banka gruplanmış **tek bir özet mesajı** olarak gelir. Böylece telefonunuz 200 bildirimle dolmaz.
Sonraki çalışmalarda yalnızca **yeni** ilanlar tek tek gelir.

---

## 2. Dosya yapısı

```
banka-ilan-botu/
├── .github/workflows/scraper.yml   ← GitHub Actions (2 saatte bir çalışır, kayıtları commit eder)
├── config.py                       ← TÜM AYARLAR (bankalar, pozisyonlar, dışlama, konumlar)
├── main.py                         ← Giriş noktası ve komut satırı araçları
├── seen_jobs.json                  ← Bildirilen/elenen ilanların kaydı (bot günceller)
├── excluded_jobs.json              ← Siber/BG nedeniyle ayrılan ilanlar (bot günceller)
├── requirements.txt                ← requests, beautifulsoup4, lxml
├── requirements-js.txt             ← (isteğe bağlı) Playwright
├── requirements-dev.txt            ← testler için pytest
├── .env.example                    ← yerel test için örnek gizli bilgiler
├── bot/
│   ├── pipeline.py                 ← Ana akış: tara → filtrele → detay → tekrar → bildir → kaydet
│   ├── filters.py                  ← Pozisyon / dışlama / konum kararları, banka tanıma
│   ├── locations.py                ← İl-ilçe-semt çözümleme (81 il, İstanbul/Kocaeli ilçeleri)
│   ├── notifier.py                 ← Telegram mesajları (biçim, hız sınırı, özet bölme)
│   ├── storage.py                  ← seen_jobs.json / excluded_jobs.json yönetimi
│   ├── http.py                     ← İstekler: yeniden deneme, site başına bekleme, robots.txt
│   ├── text.py                     ← Türkçe metin normalleştirme ve anahtar kelime eşleşmesi
│   ├── settings.py                 ← config.py yükleyici (eksik ayarlara varsayılan)
│   └── sources/                    ← Kaynak adaptörleri (modüler)
│       ├── kariyernet.py           ←   Kariyer.net firma ilanları
│       ├── html_page.py            ←   Genel kariyer sayfası (JSON-LD / CSS seçici / otomatik)
│       ├── page_watch.py           ←   Duyuru sayfası değişiklik izleme
│       ├── rss.py                  ←   RSS / Atom (Google Haberler, Google Alerts, rss.app…)
│       └── json_api.py             ←   Genel JSON API
└── tests/                          ← 143 test + örnek sayfalar (internet gerektirmez)
```

---

## 3. Kurulum — adım adım

### Adım 1 — Telegram botunu oluşturun
1. Telegram'da **@BotFather**'ı açın → `/newbot` yazın.
2. Bota bir ad verin (ör. *Banka İlanlarım*), sonra sonu `bot` ile biten bir kullanıcı adı (ör. `ferdi_banka_ilan_bot`).
3. BotFather size bir **token** verir: `123456789:AAH...` → bunu bir yere kaydedin. **Kimseyle paylaşmayın.**
4. Oluşan botun sohbetini açıp **Başlat** (`/start`) deyin. *Bunu yapmazsanız bot size mesaj gönderemez.*

### Adım 2 — Sohbet kimliğinizi (Chat ID) bulun
**Seçenek A (tarayıcı):** Adım 1'deki `/start`'tan sonra şu adresi açın (TOKEN yerine kendi token'ınız):
```
https://api.telegram.org/botTOKEN/getUpdates
```
Çıkan metinde `"chat":{"id":123456789` kısmındaki sayı sizin **Chat ID**'nizdir.

**Seçenek B (komut):** Bilgisayarınızda [4. bölümdeki](#4-kendi-bilgisayarınızda-deneme) kurulumu yapın, `.env` dosyasına yalnızca token'ı yazın ve `python main.py --chat-id-bul` çalıştırın.

> Bildirimlerin bir gruba/kanala gitmesini isterseniz botu oraya ekleyip yönetici yapın; grup kimlikleri eksi ile başlar (`-100…`).

### Adım 3 — GitHub deposunu oluşturun ve dosyaları yükleyin
1. <https://github.com/new> → depo adı (ör. `banka-ilan-botu`) → **Private** → *Create repository*.
   - **Private (önerilir):** GitHub Free'de özel depolar için ayda **2.000 dakika** ücretsiz. Bir çalışmanın tahminen 2–4 dakika süreceği hesaplandı (2 saatte bir → ayda ~360 çalışma, yaklaşık 700–1.400 dakika). İlk birkaç günden sonra gerçek kullanımı *Settings → Billing* altından kontrol edin; sınıra yaklaşırsanız aralığı 3 saate çıkarın ([7. adım](#adım-7--bitti-)).
   - **Public:** Dakika sınırı yok, ama `seen_jobs.json` (ilan başlıkları) herkese açık olur. Public depolarda **60 gün** hiç etkinlik olmazsa zamanlanmış iş durdurulur; bot her gün ilanların "son görülme" tarihini güncelleyip commit ettiği için normalde bu olmaz.
2. Dosyaları yükleyin — iki yoldan biri:

   **Yol A — Web arayüzü:** Depo sayfasında *uploading an existing file* bağlantısına tıklayın, zip'ten çıkan klasörün **içindeki** tüm dosya ve klasörleri sürükleyip bırakın → *Commit changes*.
   > ⚠️ `.github` klasörü gizli olabilir (Windows: Görünüm → Gizli öğeler; macOS: Finder'da `Cmd + Shift + .`). `.github/workflows/scraper.yml` yüklenmezse bot **otomatik çalışmaz**. Yüklenmediyse GitHub'da *Add file → Create new file* deyip dosya adına `.github/workflows/scraper.yml` yazın ve içeriği yapıştırın.

   **Yol B — git:**
   ```bash
   cd banka-ilan-botu
   git init -b main
   git add .
   git commit -m "Banka ilan botu"
   git remote add origin https://github.com/KULLANICI_ADINIZ/banka-ilan-botu.git
   git push -u origin main
   ```

### Adım 4 — Gizli bilgileri (Secrets) ekleyin
Depoda **Settings → Secrets and variables → Actions → New repository secret**:

| Name | Secret |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Adım 1'deki token |
| `TELEGRAM_CHAT_ID` | Adım 2'deki sayı |

### Adım 5 — Yazma iznini kontrol edin
**Settings → Actions → General → Workflow permissions → "Read and write permissions" → Save.**
(Workflow dosyası bu izni zaten istiyor; hesap/kuruluş varsayılanı kısıtlıysa bu ayar gerekir. Bot bu izinle yalnızca `seen_jobs.json` ve `excluded_jobs.json` dosyalarını günceller.)

### Adım 6 — İlk deneme
1. **Actions** sekmesine girin. İş akışlarını etkinleştirmenizi isteyen bir uyarı/düğme görürseniz onaylayın.
2. Soldan **Banka İlan Takip** → **Run workflow** → **"Kuru çalıştırma"** kutusunu işaretleyin → **Run workflow**.
3. Çalışma bitince içine girin: *Botu çalıştır* adımının kayıtlarında her kaynağın kaç ilan döndürdüğünü ve varsa **Hatalar** listesini görürsünüz; sayfanın altında özet tablo da olur.
4. Sorun yoksa **kutuyu işaretlemeden** bir kez daha çalıştırın → Telegram'a **"Takip başladı — şu an açık ilanlar"** özeti gelir ve `seen_jobs.json` depoya işlenir.

### Adım 7 — Bitti 🎉
Bot artık her 2 saatte bir kendiliğinden çalışır. Saat aralığını değiştirmek için `scraper.yml` içindeki cron satırını düzenleyin (**saatler UTC'dir, Türkiye = UTC+3**):

| İstek | cron |
|---|---|
| 2 saatte bir (varsayılan) | `23 */2 * * *` |
| 3 saatte bir | `23 */3 * * *` |
| Yalnızca TR 08:00–22:00 arası, 2 saatte bir | `23 5-19/2 * * *` |

> Gece saatlerinde (TR 00:00–08:00) gelen mesajlar varsayılan olarak **sessiz bildirimle** gelir (`SESSIZ_SAATLER`).

---

## 4. Kendi bilgisayarınızda deneme

```bash
cd banka-ilan-botu
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env  → sonra .env'yi doldurun
```

| Komut | Ne yapar |
|---|---|
| `python main.py --test-telegram` | Telegram'a test mesajı gönderir |
| `python main.py --chat-id-bul` | Bota yazmış sohbetlerin kimliklerini listeler |
| `python main.py --kaynaklari-listele` | Taranacak tüm kaynakları gösterir |
| `python main.py --dry-run` | Her şeyi çalıştırır ama **göndermez ve kaydetmez**; mesajları ekrana yazar |
| `python main.py --dry-run --hepsini-goster --kaynak "Halkbank"` | Tek bankayı tarar, **her ilan için filtre kararını** gösterir (ayar yaparken çok işe yarar) |
| `python -m pytest` | 143 testi çalıştırır (internet gerekmez) |

> Yerelde `--dry-run` **olmadan** çalıştırırsanız yerel `seen_jobs.json` değişir ve GitHub'daki kopyayla çakışabilir. Yerelde yalnızca `--dry-run` kullanmanız önerilir.

---

## 5. Ayarları özelleştirme (`config.py`)

Değişikliği GitHub'da doğrudan yapabilirsiniz: `config.py` → ✏️ (Edit) → *Commit changes*. Sonraki çalışmada geçerli olur.

### Bankalar
- Bir bankayı kapatmak: `"aktif": True` → `False`.
- "Diğer Bilinen Bankalar" grubunun tamamını kapatmak: `DIGER_BILINEN_BANKALAR_AKTIF = False`.
- Yeni banka eklemek: ilgili listeye yeni bir sözlük ekleyin (`ad`, `isimler`, `kariyernet`).

**Kariyer.net profil numarası nasıl bulunur?**
1. Kariyer.net'te bankanın herhangi bir ilanını açın → firma adına tıklayın.
2. Adres çubuğu: `kariyer.net/firma-profil/turkiye-finans-katilim-bankasi-4594-29477` → **son sayı (29477)** profil numarasıdır.
3. Bazı bankaların birden fazla profili var (ör. Akbank: `[1299, 231412]`); hepsini listeye yazabilirsiniz.
4. Numara bilinmiyorsa `"kariyernet_arama": "Banka Adı"` yazın: bot Kariyer.net'te arar ve yalnızca o bankanın kartlarını alır.

### Pozisyon anahtar kelimeleri — yazım kuralları
| Yazım | Anlamı | Örnek |
|---|---|---|
| `"müfettiş yardımcısı"` | 5+ harfli kelimeler ek alabilir | *Müfettiş Yardımcılığı* da yakalanır |
| `"gişe"` | 4 ve daha kısa kelimeler birebir aranır | *Gişe Yetkilisi* ✓, *Girişimci* ✗ |
| `"bireysel bank*"` | `*` → devamını da yakala | *Bireysel Bank.*, *Bireysel Bankacılığı* |
| `'"soc"'` | Tırnak → birebir kelime | *SOC Analisti* ✓, *Social Media* ✗ |

- `ISTENMEYEN_POZISYONLAR` (varsayılan: `staj*`, `internship`): başlıkta geçerse ilan gönderilmez. Çağrı merkezi, part-time gibi ilanları da istemiyorsanız listedeki yorum satırlarını açın.
- `POZISYON_ACIKLAMADA_DA_ARA = True`: başlıkta yoksa açıklamada da arar (daha çok bildirim, daha çok istek).

### Dışlama (siber / bilgi güvenliği)
- `DISLAMA_KELIMELERI` listesini istediğiniz gibi genişletin.
- `ACIKLAMA_DISLAMA_ESIGI = 1`: açıklamada **tek bir** terim bile ilanı eler (istediğiniz davranış). Operasyon/satış ilanlarının kalıp metinlerinde *"bilgi güvenliği politikalarına uyum"* gibi cümleler geçebildiği için **ilan kaçırdığınızı düşünürseniz `2` yapın.**
- BT denetimi (BT müfettişliği) ilanlarını da ayırmak isterseniz listedeki yorum satırını açın.

### Konum
- `ISTANBUL_ILCELERI` / `KOCAELI_ILCELERI`: verdiğiniz listeler.
- `KONUM_BILINMEYEN_ILANLAR = "atla"`: konumu hiç yazmayan ilanlar gönderilmez (`"gonder"` → gönderilir).
- `GENEL_MUDURLUK_ISTANBUL_SAY = True`: konum yerine yalnızca "Genel Müdürlük" yazan ilanlar İstanbul sayılır (listedeki bankaların genel müdürlükleri İstanbul'da).
- `HABER_DUYURU_KONUM_ZORUNLU = False`: müfettiş yardımcılığı gibi **sınav duyurularında** konum çoğu zaman yazmaz; bunlar `📍 Belirtilmemiş (sınav/alım duyurusu)` olarak gelir. Yalnızca konumu kesin olanları istiyorsanız `True` yapın.

### Bildirim
| Ayar | Varsayılan | Açıklama |
|---|---|---|
| `ILK_CALISMA_MODU` | `"ozet"` | `"ozet"` tek özet mesaj · `"sessiz"` hiç göndermeden kaydet · `"tek_tek"` hepsini ayrı mesaj |
| `FILTRE_DEGISINCE_OZET` | `True` | Pozisyon/konum listelerini değiştirince yeni eşleşenler özet olarak gelir |
| `MAKS_BILDIRIM` | `40` | Bir çalışmada en fazla mesaj; fazlası sonraki çalışmaya kalır |
| `SESSIZ_SAATLER` | `(0, 8)` | Bu saatlerde mesajlar sessiz bildirimle gelir; `None` → kapalı |
| `HATA_BILDIRIM_ESIGI` | `3` | Bir kaynak 3 çalışma üst üste hata verirse Telegram'a **bir kez** uyarı gelir; düzelince "yeniden çalışıyor" mesajı gelir |

---

## 6. Yeni kaynak ekleme

Kaynaklar bankanın `"kaynaklar"` listesine eklenir. Tüm tipler `--dry-run --hepsini-goster --kaynak "..."` ile denenebilir.

**Bankanın kendi kariyer sayfası**
```python
{"tip": "kariyer_sayfasi", "ad": "Resmi Site", "url": "https://banka.com.tr/kariyer/ilanlar",
 "link_deseni": r"/ilan-detay/",   # ilan bağlantılarını tanıyan parça (isteğe bağlı)
 "detay": True}                     # yeni ilanların detay sayfasını da aç (açıklama kontrolü için)
```
Bot önce sayfadaki *JobPosting* işaretlemesini, sonra (verdiyseniz) CSS seçicileri (`kart_secici`, `baslik_secici`, `konum_secici`), en son otomatik bağlantı taramasını dener.

**Duyuru sayfasını izleme** — ilanları tek tek listelemeyen "İK Duyuruları" sayfaları için:
```python
{"tip": "sayfa_izleme", "ad": "İK Duyuruları", "url": "https://banka.com.tr/insan-kaynaklari/duyurular"}
```
İlk taramada sayfanın mevcut hali kaydedilir; sonra yeni beliren ve alım/ilan içeren satırlar bildirilir.

**Google Alerts → RSS** (ör. resmi sitesi taranamayan bir banka için):
1. <https://www.google.com/alerts> → arama: `"Kuveyt Türk" "iş ilanı"` gibi.
2. *Seçenekleri göster* → **Şuraya gönder: RSS beslemesi** → *Uyarı oluştur*.
3. Uyarının yanındaki RSS simgesine sağ tıklayıp bağlantıyı kopyalayın ve ekleyin:
```python
EK_KAYNAKLAR = [
    {"tip": "rss", "ad": "Google Alerts · Kuveyt Türk", "banka": "Kuveyt Türk", "tur": "ilan",
     "url": "https://www.google.com/alerts/feeds/..../...."},
]
```
JavaScript ile yüklenen ve doğrudan okunamayan sayfalar için **rss.app** veya **FetchRSS** gibi servislerle sayfadan RSS üretip aynı şekilde ekleyebilirsiniz.

**JSON API** — sayfa ilanları arka planda bir JSON adresinden çekiyorsa: tarayıcıda *F12 → Network (Ağ) → Fetch/XHR* sekmesini açıp sayfayı yenileyin, ilan listesini döndüren isteği bulun:
```python
{"tip": "json_api", "ad": "Kariyer API", "url": "https://banka.com.tr/api/jobs?page=1",
 "liste_yolu": "data.items",
 "alanlar": {"id": "id", "baslik": "title", "konum": "location.city", "link": "slug"},
 "link_sablonu": "https://banka.com.tr/kariyer/ilan/{link}"}
```

**JavaScript ile yüklenen siteler** — herhangi bir kaynağa `"js": True` ekleyin. GitHub Actions bunu fark edip Playwright (Chromium) kurar; çalışma süresi ~1 dakika uzar. Örnek olarak `config.py`'de Kuveyt Türk'ün *katilbize.com* kaynağı bu ayarla, kapalı halde hazır bekliyor.

---

## 7. Siber güvenlik ilanları ve ayrı botunuz

Dışlanan ilanlar `excluded_jobs.json`'da şu biçimde birikir (yalnızca İstanbul/Kocaeli'dekiler):
```json
"kariyernet-4446683": {
  "banka": "İktisat Katılım",
  "pozisyon": "Cyber Security Engineer",
  "konum": "İstanbul / Ataşehir",
  "link": "https://www.kariyer.net/is-ilani/...",
  "terimler": ["cyber", "security engineer"],
  "ilk": "2026-12-02", "son": "2026-12-02"
}
```
Ayrı siber güvenlik botunuz için iki kolay yol:
- **Bu projeyi kopyalayın** ve yeni kopyada `DISLAMA_KELIMELERI`'ni `POZISYON_ANAHTAR_KELIMELERI`'ne taşıyıp dışlama listesini boşaltın. Bankalar, konum filtresi ve tüm altyapı hazır gelir.
- Ya da diğer botunuz bu deponun `excluded_jobs.json` dosyasını okusun.

---

## 8. Sorun giderme

| Belirti | Olası neden → Çözüm |
|---|---|
| Telegram'a hiçbir şey gelmiyor, kayıtlarda `chat not found` | Bota `/start` yazmadınız ya da Chat ID yanlış → Adım 1–2 |
| Kayıtlarda `401` | Token yanlış → Secret'ı yeniden girin |
| İş kırmızı: *"TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID tanımlı değil"* | Secret adları birebir aynı olmalı → Adım 4 |
| Telegram'da **"⚠️ Bazı kaynaklara ulaşılamıyor"**, `HTTP 403` / *Cloudflare* | Site GitHub'ın sunucu IP'lerini engelliyor olabilir. Geçici olabilir; sürerse botu kendi bilgisayarınızda (Windows Görev Zamanlayıcı / Linux-macOS cron) `python main.py` ile çalıştırabilirsiniz; ev bağlantınızdan gelen istekler genelde engellenmez. |
| Kayıtlarda `robots.txt bu adrese izin vermiyor` | Site o sayfanın otomatik okunmasını yasaklıyor; bot kurala uyup kaynağı atlar. O kaynağı `"aktif": False` yapın ve bankayı Kariyer.net / haber beslemeleri / Google Alerts ile takip edin. |
| *Kayıt dosyalarını depoya işle* adımı `403` ile düşüyor | Adım 5'teki yazma izni |
| Zamanlanmış çalışma hiç başlamıyor | Actions etkin mi? `scraper.yml` tam olarak `.github/workflows/` altında ve varsayılan dalda (`main`) mı? Public depoda 60 gün etkinliksizlik olduysa Actions → workflow → *Enable workflow* |
| Çalışma birkaç dakika geç başlıyor | Normal: GitHub zamanlanmış işleri yoğunlukta geciktirebilir |
| Bir bankadan hiç ilan gelmiyor | `python main.py --dry-run --hepsini-goster --kaynak "Banka"` ile bakın. "0 kayıt" ise bankanın o an açık ilanı olmayabilir ya da Kariyer.net profil numarası değişmiş olabilir ([5. bölüm](#bankalar)) |
| Aynı pozisyon iki kez geldi | Başlık veya konum farklı yazılmıştır; tekrar engeli birebir aynı banka+başlık+konumu yakalar |
| Her şeye baştan başlamak istiyorum | `seen_jobs.json` dosyasını reponun ilk halindeki boş içerikle değiştirin; sonraki çalışmada yeni özet gelir |

---

## 9. Bilinen sınırlamalar

- **Ayrıştırıcılar canlı sitede denenmedi.** Bu proje hazırlanırken bankaların sitelerine doğrudan erişim yoktu; Kariyer.net ayrıştırıcısı, sayfaların Aralık 2026'daki içeriği incelenerek yazıldı ve örnek sayfalarla test edildi. Sınıf adlarına bağlı kalmayan, metin ve bağlantı yapısına dayalı bir yöntem kullanıldığı için küçük tasarım değişikliklerine dayanıklıdır; yine de ilk kurulumda **Adım 6'daki kuru çalıştırmanın** kayıtlarını mutlaka kontrol edin.
- **Kariyer.net firma listesinde kapanmış ilanlar da görünebiliyor.** Yeni ilanlarda detay sayfası açılıp kontrol edilir; ancak ilk özet mesajı hız için detay açmadan hazırlanır, içinde birkaç kapanmış ilan olabilir.
- **İş Bankası (ik.isbank.com.tr) ve Kuveyt Türk (katilbize.com) resmi siteleri doğrulanamadı**; bu kaynaklar `config.py`'de kapalı olarak hazır bekliyor. Bu bankalar şimdilik Kariyer.net ve haber beslemeleriyle takip ediliyor.
- **Kuveyt Türk'ün Kariyer.net profilinde bu proje hazırlanırken açık ilan yoktu**; banka ilanlarını ağırlıkla kendi kariyer sitesinden yayımlıyor olabilir. Kuveyt Türk sizin için önemliyse `config.py`'deki *katilbize.com* kaynağını `"aktif": True` yapıp kuru çalıştırmayla deneyin ya da [Google Alerts beslemesi](#6-yeni-kaynak-ekleme) ekleyin.
- **Haber bildirimleri ilan değil, haberdir:** link haber sitesine gider; başvuru adresi haberin içindedir.
- **Nezaket kuralları:** Bot `robots.txt` kurallarına uyar, aynı siteye art arda istekler arasında 1,5 sn bekler ve 2 saatte bir çalışır. Kişisel kullanım için tasarlanmıştır; sitelerin kullanım koşullarını gözden geçirmek kullanıcının sorumluluğundadır.
