"""Genel JSON API kaynağı.

Birçok kariyer sitesi ilanları arka planda bir JSON uç noktasından çeker. Tarayıcıda
Geliştirici Araçları → Ağ (Network) → Fetch/XHR sekmesinden bu adresi bulup config'e
ekleyebilirsiniz. Örnek:

    {"tip": "json_api", "ad": "Kariyer API", "url": "https://site/api/jobs?page=1",
     "liste_yolu": "data.items",
     "alanlar": {"id": "id", "baslik": "title", "konum": "location.city", "link": "slug"},
     "link_sablonu": "https://site/ilan/{link}"}
"""
from __future__ import annotations

from urllib.parse import urljoin

from ..models import ILAN, Ilan, KaynakHatasi
from ..text import kisa_hash, tek_satir
from .base import Kaynak, html_metin


def yol_degeri(veri, yol: str | None):
    """'data.items.0.title' gibi noktalı yolu çözer; liste üzerinde kalan yol her öğeye uygulanır."""
    if not yol:
        return veri
    mevcut = veri
    parcalar = yol.split(".")
    for i, p in enumerate(parcalar):
        if isinstance(mevcut, list):
            if p.isdigit():
                idx = int(p)
                mevcut = mevcut[idx] if idx < len(mevcut) else None
            else:
                kalan = ".".join(parcalar[i:])
                degerler = [yol_degeri(x, kalan) for x in mevcut]
                return [d for d in degerler if d not in (None, "", [])]
        elif isinstance(mevcut, dict):
            mevcut = mevcut.get(p)
        else:
            return None
        if mevcut is None:
            return None
    return mevcut


def _metin(deger) -> str:
    if deger is None:
        return ""
    if isinstance(deger, list):
        return ", ".join(_metin(x) for x in deger if x not in (None, ""))
    if isinstance(deger, dict):
        return ", ".join(_metin(v) for v in deger.values() if isinstance(v, (str, int, float)))
    return tek_satir(str(deger))


class JsonApiKaynagi(Kaynak):
    tip = "json_api"
    gorunen_ad = "Kariyer API"

    @property
    def anahtar(self) -> str:
        return f"json:{kisa_hash(self.ayar.get('url', ''), str(self.ayar.get('govde')))}"

    def topla(self) -> list[Ilan]:
        url = self.ayar["url"]
        basliklar = {"Accept": "application/json, text/plain, */*", **(self.ayar.get("basliklar") or {})}
        if self.ayar.get("method", "GET").upper() == "POST":
            yanit = self.b.http.post(url, json=self.ayar.get("govde"), headers=basliklar)
        else:
            yanit = self.b.http.get(url, params=self.ayar.get("parametreler"), headers=basliklar)
        try:
            veri = yanit.json()
        except ValueError as e:
            raise KaynakHatasi(f"JSON beklenirken farklı içerik geldi: {url}") from e
        liste = yol_degeri(veri, self.ayar.get("liste_yolu"))
        if not isinstance(liste, list):
            raise KaynakHatasi(f"'liste_yolu' bir liste göstermiyor: {self.ayar.get('liste_yolu')!r}")
        alanlar = self.ayar.get("alanlar") or {}
        sonuc = []
        for kayit in liste:
            baslik = _metin(yol_degeri(kayit, alanlar.get("baslik", "title")))
            if not baslik:
                continue
            kimlik = _metin(yol_degeri(kayit, alanlar.get("id", "id")))
            link = _metin(yol_degeri(kayit, alanlar.get("link"))) if alanlar.get("link") else ""
            if self.ayar.get("link_sablonu"):
                link = self.ayar["link_sablonu"].format(id=kimlik, link=link)
            link = urljoin(url, link) if link else url
            sonuc.append(Ilan(
                banka=self.banka["ad"], baslik=baslik[:200], link=link, kaynak=self.ad,
                ilan_id=f"api-{kisa_hash(url, kimlik or link or baslik)}",
                konum=_metin(yol_degeri(kayit, alanlar.get("konum"))) if alanlar.get("konum") else "",
                aciklama=html_metin(_metin(yol_degeri(kayit, alanlar.get("aciklama"))))
                if alanlar.get("aciklama") else "",
                tur=ILAN,
            ))
        return sonuc
