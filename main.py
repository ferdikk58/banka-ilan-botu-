#!/usr/bin/env python3
"""Banka İlan Takip Botu — giriş noktası.

Kullanım örnekleri:
  python main.py                       # Normal çalışma (GitHub Actions bunu çalıştırır)
  python main.py --dry-run             # Telegram'a göndermeden, kayıtları değiştirmeden dene
  python main.py --dry-run --hepsini-goster --kaynak "Türkiye Finans"
                                       # Tek kaynağı ayrıntılı test et (filtre kararlarıyla)
  python main.py --test-telegram       # Telegram bağlantısını test et
  python main.py --chat-id-bul         # Bota yazdıktan sonra sohbet kimliğinizi bulun
  python main.py --kaynaklari-listele  # Taranacak tüm kaynakları göster
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent
sys.path.insert(0, str(KOK))

from bot.filters import BankaEslestirici, FiltreMotoru  # noqa: E402
from bot.http import HttpIstemci  # noqa: E402
from bot.notifier import TelegramBildirici  # noqa: E402
from bot.pipeline import Calistirici, ozet_metni  # noqa: E402
from bot.settings import Ayarlar  # noqa: E402
from bot.sources import Baglam, kaynaklari_olustur  # noqa: E402
from bot.storage import Depo, simdi_tr  # noqa: E402


def env_yukle(yol: Path) -> None:
    """Basit .env okuyucu (yerel testler için). Var olan ortam değişkenlerini ezmez."""
    if not yol.exists():
        return
    for satir in yol.read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        anahtar, deger = satir.split("=", 1)
        os.environ.setdefault(anahtar.strip(), deger.strip().strip('"').strip("'"))


def _kaynaklar(cfg):
    depo = Depo(KOK / "_gecici.json")
    baglam = Baglam(cfg, HttpIstemci(cfg), BankaEslestirici(cfg.aktif_bankalar()),
                    FiltreMotoru(cfg).konum_cozucu, depo)
    return kaynaklari_olustur(baglam)


def adim_ozeti_yaz(ist, kuru: bool) -> None:
    """GitHub Actions çalışma sayfasına özet tablo ekler."""
    yol = os.getenv("GITHUB_STEP_SUMMARY")
    if not yol:
        return
    satirlar = [
        f"## 🏦 Banka İlan Takip — {simdi_tr():%d.%m.%Y %H:%M}" + (" (kuru çalıştırma)" if kuru else ""),
        "",
        "| Ölçüm | Değer |", "|---|---|",
        f"| Kaynak (başarılı / hatalı) | {ist.basarili} / {ist.hatali} |",
        f"| Toplanan kayıt | {ist.toplanan} |",
        f"| Yeni aday | {ist.yeni_aday} |",
        f"| Telegram'a gönderilen | {ist.gonderilen} |",
        f"| Özet mesajına eklenen | {ist.ozet} |",
        f"| Siber/BG dışlanan (yeni) | {ist.dislanan} |",
        f"| Tekrar / kapalı / sonraya kalan | {ist.tekrar} / {ist.kapali} / {ist.ertelenen} |",
    ]
    if ist.hatalar:
        satirlar += ["", "### Hatalar", *[f"- **{e}**: {m}" for e, m in ist.hatalar]]
    with open(yol, "a", encoding="utf-8") as f:
        f.write("\n".join(satirlar) + "\n")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Bankacılık iş ilanlarını takip edip Telegram'a bildirir.")
    p.add_argument("--dry-run", "--kuru", action="store_true",
                   help="Telegram'a göndermez, seen_jobs.json'u değiştirmez; mesajları ekrana yazar")
    p.add_argument("--kaynak", help="Yalnızca etiketi bu metni içeren kaynakları çalıştır (ör. 'Halkbank')")
    p.add_argument("--hepsini-goster", action="store_true", help="Her ilan için filtre kararını yazdır")
    p.add_argument("--test-telegram", action="store_true", help="Telegram'a test mesajı gönder")
    p.add_argument("--chat-id-bul", action="store_true", help="Bota yazan sohbetlerin kimliklerini listele")
    p.add_argument("--js-gerekli-mi", action="store_true", help="Playwright gerekiyor mu? (true/false yazar)")
    p.add_argument("--kaynaklari-listele", action="store_true", help="Taranacak kaynakları listele")
    p.add_argument("--config", default=str(KOK / "config.py"), help="Ayar dosyası yolu")
    p.add_argument("-v", "--ayrintili-log", action="store_true", help="Hata ayıklama günlükleri")
    args = p.parse_args(argv)

    os.chdir(KOK)
    env_yukle(KOK / ".env")
    logging.basicConfig(
        level=logging.DEBUG if args.ayrintili_log else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S",
    )
    logging.getLogger("urllib3").setLevel(logging.ERROR)
    cfg = Ayarlar.yukle(args.config)
    kuru = args.dry_run or os.getenv("DRY_RUN", "0").strip().lower() in ("1", "true", "evet", "yes")

    if args.js_gerekli_mi:
        print("true" if any(k.js_gerekli for k in _kaynaklar(cfg)) else "false")
        return 0

    if args.kaynaklari_listele:
        kaynaklar = _kaynaklar(cfg)
        for k in kaynaklar:
            print(f"- [{k.tip:<15}] {k.etiket}" + ("  (JS)" if k.js_gerekli else ""))
        print(f"\nToplam {len(kaynaklar)} kaynak, {len(cfg.aktif_bankalar())} aktif banka.")
        return 0

    bildirici = TelegramBildirici(os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID"), kuru=kuru,
                                  sessiz_saatler=cfg.SESSIZ_SAATLER, kaynak_goster=cfg.MESAJDA_KAYNAK_GOSTER)
    if args.chat_id_bul:
        sohbetler = bildirici.chat_idleri_bul()
        if not sohbetler:
            print("Hiç mesaj bulunamadı. Telegram'da botunuza /start yazıp tekrar deneyin.")
        for kimlik, ad in sohbetler:
            print(f"TELEGRAM_CHAT_ID={kimlik}    ({ad})")
        return 0
    if args.test_telegram:
        ok = bildirici.test()
        print("Test mesajı gönderildi ✅" if ok else "Test mesajı gönderilemedi ❌ (yukarıdaki hataya bakın)")
        return 0 if ok else 1

    if not kuru and not bildirici.hazir:
        logging.error("TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID tanımlı değil. GitHub'da: Settings → Secrets and "
                      "variables → Actions. Yerelde: .env dosyası. (Denemek için --dry-run kullanın.)")
        return 2

    print(f"=== Banka İlan Takip — {simdi_tr():%d.%m.%Y %H:%M} (TR)" + (" — KURU ÇALIŞTIRMA" if kuru else "") + " ===")
    calistirici = Calistirici(cfg, kuru=kuru, kaynak_filtresi=args.kaynak, ayrintili=args.hepsini_goster,
                              bildirici=bildirici)
    ist = calistirici.calistir()
    print("\n" + ozet_metni(ist))
    adim_ozeti_yaz(ist, kuru)
    if ist.kaynak and ist.basarili == 0:
        logging.error("Hiçbir kaynağa ulaşılamadı.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
