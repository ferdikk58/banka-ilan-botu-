"""HTTP istemcisi: yeniden deneme, site başına bekleme, robots.txt ve isteğe bağlı JS işleme."""
from __future__ import annotations

import logging
import re
import time
from urllib.parse import unquote, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .models import KaynakHatasi

log = logging.getLogger("bot.http")

BOT_AJANI = "BankaIlanBotu"  # robots.txt kurallarında aranan ajan adı


class RobotsKurallari:
    """robots.txt (RFC 9309) — '*' ve '$' joker karakterlerini destekler, en uzun kural kazanır."""

    def __init__(self, metin: str, ajan: str = BOT_AJANI):
        gruplar: list[tuple[list[str], list[tuple[bool, str]]]] = []
        ajanlar: list[str] = []
        kurallar: list[tuple[bool, str]] = []
        for satir in (metin or "").splitlines():
            satir = satir.split("#", 1)[0].strip()
            if ":" not in satir:
                continue
            anahtar, deger = (p.strip() for p in satir.split(":", 1))
            anahtar = anahtar.lower()
            if anahtar == "user-agent":
                if kurallar:
                    gruplar.append((ajanlar, kurallar))
                    ajanlar, kurallar = [], []
                ajanlar.append(deger.lower())
            elif anahtar in ("allow", "disallow") and ajanlar:
                kurallar.append((anahtar == "allow", deger))
        if ajanlar:
            gruplar.append((ajanlar, kurallar))

        ajan = ajan.lower()
        ozel = [k for a, k in gruplar if ajan in a]
        genel = [k for a, k in gruplar if "*" in a]
        secilen = ozel or genel
        self.kurallar = [kural for grup in secilen for kural in grup]

    @staticmethod
    def _desen(kural: str):
        regex = "".join(".*" if ch == "*" else re.escape(ch) for ch in kural.rstrip("$"))
        return re.compile(regex + ("$" if kural.endswith("$") else ""))

    def izinli(self, yol: str) -> bool:
        en_iyi = None
        for izin, kural in self.kurallar:
            if not kural:
                continue
            if self._desen(kural).match(yol):
                uzunluk = len(kural)
                if en_iyi is None or uzunluk > en_iyi[0] or (uzunluk == en_iyi[0] and izin):
                    en_iyi = (uzunluk, izin)
        return True if en_iyi is None else en_iyi[1]


class HttpIstemci:
    def __init__(self, cfg):
        self.zaman_asimi = cfg.HTTP_ZAMAN_ASIMI
        self.bekleme = cfg.ALAN_ADI_BEKLEME_SN
        self.robots_uy = cfg.ROBOTS_TXT_UYULSUN
        self.user_agent = cfg.HTTP_USER_AGENT
        self.session = requests.Session()
        tekrar = Retry(
            total=2, connect=2, read=2, backoff_factor=1.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET", "POST", "HEAD"}),
            respect_retry_after_header=True, raise_on_status=False,
        )
        adaptor = HTTPAdapter(max_retries=tekrar, pool_connections=8, pool_maxsize=8)
        self.session.mount("https://", adaptor)
        self.session.mount("http://", adaptor)
        self.session.headers.update({
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.7,en;q=0.6",
        })
        self._son_istek: dict[str, float] = {}
        self._robots: dict[str, RobotsKurallari | None] = {}
        self._pw = None
        self._tarayici = None
        self.istek_sayisi = 0

    # ------------------------------------------------------------ nezaket
    def _bekle(self, url: str) -> None:
        alan = urlsplit(url).netloc
        onceki = self._son_istek.get(alan)
        if onceki is not None:
            kalan = self.bekleme - (time.monotonic() - onceki)
            if kalan > 0:
                time.sleep(kalan)
        self._son_istek[alan] = time.monotonic()

    def izinli_mi(self, url: str) -> bool:
        if not self.robots_uy:
            return True
        parca = urlsplit(url)
        kok = f"{parca.scheme}://{parca.netloc}"
        if kok not in self._robots:
            kurallar = None
            try:
                self._bekle(kok)
                r = self.session.get(kok + "/robots.txt", timeout=min(self.zaman_asimi, 12))
                self.istek_sayisi += 1
                if r.status_code == 200 and "html" not in r.headers.get("Content-Type", "").lower():
                    kurallar = RobotsKurallari(r.text)
                # 4xx → kısıtlama yok (RFC 9309). 5xx/ağ hatası → engellemeden devam.
            except requests.RequestException as e:
                log.debug("robots.txt alınamadı (%s): %s", kok, e)
            self._robots[kok] = kurallar
        kurallar = self._robots[kok]
        if kurallar is None:
            return True
        yol = unquote(parca.path or "/") + (f"?{unquote(parca.query)}" if parca.query else "")
        return kurallar.izinli(yol)

    # ------------------------------------------------------------ istekler
    def _kontrol(self, r: requests.Response, url: str) -> requests.Response:
        if r.status_code >= 400:
            ipucu = ""
            if r.status_code in (403, 429, 503) and ("cloudflare" in r.headers.get("Server", "").lower()
                                                     or "cf-mitigated" in r.headers):
                ipucu = " (bot koruması/Cloudflare — GitHub Actions IP'leri engellenmiş olabilir)"
            raise KaynakHatasi(f"HTTP {r.status_code}{ipucu}: {url}")
        bas = r.text[:3000].lower() if "html" in r.headers.get("Content-Type", "").lower() else ""
        if bas and ("just a moment" in bas or "cf-challenge" in bas or "challenge-platform" in bas):
            raise KaynakHatasi(f"Bot doğrulama sayfası döndü (Cloudflare): {url}")
        return r

    def get(self, url: str, *, robots: bool = True, **kw) -> requests.Response:
        if robots and not self.izinli_mi(url):
            raise KaynakHatasi(f"robots.txt bu adrese izin vermiyor: {url}")
        self._bekle(url)
        try:
            r = self.session.get(url, timeout=self.zaman_asimi, **kw)
        except requests.RequestException as e:
            raise KaynakHatasi(f"Bağlantı hatası: {e.__class__.__name__}: {url}") from e
        self.istek_sayisi += 1
        return self._kontrol(r, url)

    def post(self, url: str, *, robots: bool = True, **kw) -> requests.Response:
        if robots and not self.izinli_mi(url):
            raise KaynakHatasi(f"robots.txt bu adrese izin vermiyor: {url}")
        self._bekle(url)
        try:
            r = self.session.post(url, timeout=self.zaman_asimi, **kw)
        except requests.RequestException as e:
            raise KaynakHatasi(f"Bağlantı hatası: {e.__class__.__name__}: {url}") from e
        self.istek_sayisi += 1
        return self._kontrol(r, url)

    def html(self, url: str, js: bool = False, bekle_ms: int = 3000) -> bytes | str:
        """Sayfanın HTML'i. js=True ise Playwright (Chromium) ile işlenmiş hali döner."""
        if not js:
            return self.get(url).content
        if not self.izinli_mi(url):
            raise KaynakHatasi(f"robots.txt bu adrese izin vermiyor: {url}")
        self._bekle(url)
        tarayici = self._tarayici_al()
        sayfa = tarayici.new_page(user_agent=self.user_agent, locale="tr-TR")
        try:
            sayfa.goto(url, wait_until="domcontentloaded", timeout=self.zaman_asimi * 2000)
            try:
                sayfa.wait_for_load_state("networkidle", timeout=15000)
            except Exception:  # noqa: BLE001 — bazı siteler hiç boşta kalmaz
                pass
            sayfa.wait_for_timeout(bekle_ms)
            self.istek_sayisi += 1
            return sayfa.content()
        except Exception as e:  # noqa: BLE001
            raise KaynakHatasi(f"JS ile sayfa yüklenemedi: {e.__class__.__name__}: {url}") from e
        finally:
            sayfa.close()

    def _tarayici_al(self):
        if self._tarayici is None:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as e:
                raise KaynakHatasi(
                    "Bu kaynak 'js': True ayarlı ama Playwright kurulu değil. Kurulum: "
                    "pip install -r requirements-js.txt && python -m playwright install chromium"
                ) from e
            self._pw = sync_playwright().start()
            self._tarayici = self._pw.chromium.launch(headless=True)
        return self._tarayici

    def kapat(self) -> None:
        try:
            if self._tarayici is not None:
                self._tarayici.close()
            if self._pw is not None:
                self._pw.stop()
        except Exception:  # noqa: BLE001
            pass
        self.session.close()
