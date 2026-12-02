"""Ortak veri modelleri."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

ILAN = "ilan"      # Bir iş ilanı (Kariyer.net, kariyer sayfası, JSON API, RSS-ilan)
HABER = "haber"    # Haber başlığı (ör. "Halkbank 700 personel alacak")
DUYURU = "duyuru"  # Resmi sayfada beliren yeni duyuru satırı (sayfa izleme)


@dataclass
class Ilan:
    banka: str
    baslik: str
    link: str
    kaynak: str                       # Görünen kaynak adı (ör. "Kariyer.net")
    ilan_id: str                      # Kalıcı benzersiz anahtar (ör. "kariyernet-4520712")
    konum: str = ""                   # Ham konum metni (ör. "İstanbul(Asya) (Ümraniye)")
    aciklama: str = ""                # Detay sayfasından gelen açıklama (yalnızca iş tanımı bölümü)
    tur: str = ILAN
    tarih: datetime | None = None
    kaynak_anahtari: str = ""         # Durum kaydı için kaynağın kimliği
    detay_destekli: bool = False      # Kaynağın detay sayfası okunabiliyor mu?
    kapali: bool = False              # Detay sayfasında "başvuru kabul etmiyor" görüldü
    ekstra: dict = field(default_factory=dict)

    def kisa(self) -> str:
        return f"[{self.banka}] {self.baslik} — {self.konum or '?'}"


class KaynakHatasi(Exception):
    """Bir kaynaktan veri alınamadığında (erişim, ayrıştırma, robots.txt)."""
