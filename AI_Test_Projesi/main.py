# -*- coding: utf-8 -*-
"""
main.py - AI destekli otomatik unittest üretici (Gemini / Google AI Studio)

Akış: kaynak kodu oku -> sözdizimi kontrol -> AI ile unittest üret -> testleri
çalıştır -> sonucu analiz et -> AI ile hata analizi -> rapor.txt

Kurulum:
    pip install google-genai
API anahtarı (koda gömülmez, ortam değişkeninden okunur):
    Windows (PowerShell): $env:GEMINI_API_KEY="anahtarin"
    Linux / macOS       : export GEMINI_API_KEY="anahtarin"
Anahtarı ücretsiz almak için: https://aistudio.google.com/apikey

Kullanım:
    python main.py              (dosyayı menüden 10 ile seçersiniz)
    python main.py hesapla.py   (dosyayı doğrudan verebilirsiniz)
"""

import ast
import glob
import os
import re
import subprocess
import sys
from datetime import datetime

from google import genai
from google.genai import types
from google.genai import errors as genai_errors

# ---------------------------------------------------------------------------
# Ayarlar
# ---------------------------------------------------------------------------
MODEL_ADI = "gemini-2.5-flash"
TEST_DOSYASI = "test_uretilen.py"
RAPOR_DOSYASI = "rapor.txt"
MIN_TEST_SAYISI = 8
TEST_ZAMAN_ASIMI = 60  # saniye; sonsuz döngüye giren testleri keser
RAPOR_BASLANGIC = "##### RAPOR BAŞLANGICI #####"
RAPOR_SONU = "##### RAPOR SONU #####"

# Türkçe karakterlerin konsolda bozulmaması için
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# Windows terminalinde ANSI renk kodlarını etkinleştirir
if os.name == "nt":
    os.system("")


# ---------------------------------------------------------------------------
# Terminal renk kodları ve durum etiketleri
# ---------------------------------------------------------------------------
class Renk:
    RESET = "\033[0m"
    KALIN = "\033[1m"
    KIRMIZI = "\033[91m"
    YESIL = "\033[92m"
    SARI = "\033[93m"
    MAVI = "\033[94m"
    MOR = "\033[95m"
    CYAN = "\033[96m"
    GRI = "\033[90m"


ETIKETLER = {
    "OK": (Renk.YESIL, "[OK]"),
    "UYARI": (Renk.SARI, "[UYARI]"),
    "HATA": (Renk.KIRMIZI, "[HATA]"),
    "AI": (Renk.MOR, "[AI]"),
    "BILGI": (Renk.CYAN, "[BILGI]"),
}


def durum_yaz(durum, mesaj):
    """Konsola renkli durum etiketiyle mesaj basar. durum: OK, UYARI, HATA, AI, BILGI"""
    renk, etiket = ETIKETLER.get(durum.upper(), (Renk.RESET, f"[{durum.upper()}]"))
    print(f"{renk}{Renk.KALIN}{etiket}{Renk.RESET} {mesaj}")


# ---------------------------------------------------------------------------
# Menü
# ---------------------------------------------------------------------------
MENU = [
    ("1", "Kaynak kodu göster"),
    ("2", "Sözdizimi kontrolü yap"),
    ("3", "AI ile test üret"),
    ("4", "Üretilen testleri göster"),
    ("5", "Testleri çalıştır"),
    ("6", "Test sonuçlarını analiz et"),
    ("7", "AI ile hata analizi yap"),
    ("8", "Rapor oluştur / göster"),
    ("9", "Tüm işlemleri sırayla otomatik çalıştır"),
    ("10", "Klasördeki .py dosyalarını listele ve dosya seç"),
    ("0", "Çıkış"),
]


def baslik_yaz(aktif_dosya):
    """Program başlığını, aktif dosyayı ve 0-10 arası menüyü düzenli gösterir."""
    cizgi = "=" * 62
    print()
    print(f"{Renk.CYAN}{cizgi}{Renk.RESET}")
    print(f"{Renk.KALIN}{Renk.CYAN}   AI DESTEKLİ OTOMATİK UNITTEST ÜRETİCİ  (Gemini){Renk.RESET}")
    print(f"{Renk.CYAN}{cizgi}{Renk.RESET}")

    if aktif_dosya:
        print(f"  Aktif dosya : {Renk.YESIL}{aktif_dosya}{Renk.RESET}")
    else:
        print(f"  Aktif dosya : {Renk.SARI}(seçilmedi - 10 ile seçebilirsiniz){Renk.RESET}")

    anahtar_durumu = (
        f"{Renk.YESIL}tanımlı{Renk.RESET}"
        if os.environ.get("GEMINI_API_KEY")
        else f"{Renk.KIRMIZI}tanımlı değil{Renk.RESET}"
    )
    print(f"  Model       : {MODEL_ADI}   |   API anahtarı: {anahtar_durumu}")
    print(f"{Renk.GRI}{'-' * 62}{Renk.RESET}")

    for numara, aciklama in MENU:
        print(f"  {Renk.KALIN}{numara:>2}{Renk.RESET}) {aciklama}")
    print(f"{Renk.CYAN}{cizgi}{Renk.RESET}")


def dosya_sec():
    """
    Menü 10 için yardımcı: çalışma klasöründeki .py dosyalarını listeler,
    klavyeden numara ile seçtirir. Seçilen dosya adını döndürür (iptalse None).
    """
    dislanan = {"main.py", TEST_DOSYASI}
    dosyalar = sorted(
        d for d in glob.glob("*.py") if os.path.basename(d) not in dislanan
    )

    if not dosyalar:
        durum_yaz("UYARI", "Bu klasörde test edilebilecek .py dosyası bulunamadı.")
        return None

    print(f"\n{Renk.KALIN}Klasördeki Python dosyaları:{Renk.RESET}")
    for i, d in enumerate(dosyalar, start=1):
        print(f"  {i:>2}) {d}")

    try:
        giris = input("\nSeçim numarası (iptal için boş bırakın): ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None

    if not giris:
        durum_yaz("BILGI", "Dosya seçimi iptal edildi.")
        return None
    if not giris.isdigit() or not (1 <= int(giris) <= len(dosyalar)):
        durum_yaz("HATA", f"Geçersiz seçim: '{giris}'. 1-{len(dosyalar)} arası bir sayı girin.")
        return None

    secilen = dosyalar[int(giris) - 1]
    durum_yaz("OK", f"Aktif dosya: {secilen}")
    return secilen


# ---------------------------------------------------------------------------
# FONKSİYON 2: Kaynak kodu okuma
# ---------------------------------------------------------------------------
def kaynak_kodu_oku(dosya_yolu):
    """Dosyanın varlığını kontrol eder, UTF-8 ile güvenli okuyup metin döndürür.
    Hata durumunda None döner."""
    if not dosya_yolu:
        durum_yaz("HATA", "Dosya yolu belirtilmedi.")
        return None
    if not os.path.exists(dosya_yolu):
        durum_yaz("HATA", f"Dosya bulunamadı: {dosya_yolu}")
        return None
    if not os.path.isfile(dosya_yolu):
        durum_yaz("HATA", f"Bu bir dosya değil: {dosya_yolu}")
        return None

    try:
        # utf-8-sig: BOM'lu UTF-8 dosyalarını da sorunsuz okur
        with open(dosya_yolu, "r", encoding="utf-8-sig") as f:
            metin = f.read()
    except UnicodeDecodeError as e:
        durum_yaz("HATA", f"Dosya UTF-8 olarak okunamadı: {e}")
        return None
    except OSError as e:
        durum_yaz("HATA", f"Dosya okunamadı: {e}")
        return None

    if not metin.strip():
        durum_yaz("UYARI", f"Dosya boş: {dosya_yolu}")
        return None

    satir_sayisi = metin.count("\n") + 1
    durum_yaz("OK", f"'{dosya_yolu}' okundu ({satir_sayisi} satır, {len(metin)} karakter).")
    return metin


# ---------------------------------------------------------------------------
# FONKSİYON 3: Sözdizimi kontrolü
# ---------------------------------------------------------------------------
def kod_kontrol(kod, dosya_adi):
    """ast.parse() ile Python sözdizimini kontrol eder. Geçerliyse True döner.
    SyntaxError durumunda satır numarasını ve hata mesajını gösterir."""
    try:
        ast.parse(kod, filename=dosya_adi)
    except SyntaxError as e:
        satir = e.lineno if e.lineno is not None else "?"
        durum_yaz("HATA", f"{dosya_adi} içinde sözdizimi hatası! Satır {satir}: {e.msg}")
        if e.text:
            print(f"    {Renk.KIRMIZI}{e.text.rstrip()}{Renk.RESET}")
            if e.offset:
                print(f"    {' ' * max(e.offset - 1, 0)}{Renk.KIRMIZI}^{Renk.RESET}")
        return False
    except (ValueError, RecursionError, MemoryError) as e:
        durum_yaz("HATA", f"{dosya_adi} ayrıştırılamadı: {e}")
        return False

    durum_yaz("OK", f"{dosya_adi} sözdizimi geçerli.")
    return True


# ---------------------------------------------------------------------------
# Gemini yardımcıları (istemci, AI çağrısı, çıktı temizleme)
# ---------------------------------------------------------------------------
_ISTEMCI = None


def _istemci_getir():
    """GEMINI_API_KEY ortam değişkeninden istemci oluşturur (tek sefer). Hata -> None."""
    global _ISTEMCI
    if _ISTEMCI is not None:
        return _ISTEMCI

    anahtar = os.environ.get("GEMINI_API_KEY")
    if not anahtar:
        durum_yaz("HATA", "GEMINI_API_KEY ortam değişkeni bulunamadı.")
        durum_yaz("BILGI", "Anahtarı https://aistudio.google.com/apikey adresinden ücretsiz alın.")
        durum_yaz("BILGI", 'Windows PowerShell: $env:GEMINI_API_KEY="anahtarin"  |  Linux/macOS: export GEMINI_API_KEY="anahtarin"')
        return None

    try:
        _ISTEMCI = genai.Client(api_key=anahtar)
    except Exception as e:
        durum_yaz("HATA", f"Gemini istemcisi oluşturulamadı: {e}")
        return None
    return _ISTEMCI


def _ai_cagir(sistem_mesaji, icerik):
    """Gemini'ye istek atar. API/bağlantı/kota hatalarını yakalar, çökmez; hata -> None."""
    istemci = _istemci_getir()
    if istemci is None:
        return None

    try:
        yanit = istemci.models.generate_content(
            model=MODEL_ADI,
            contents=icerik,
            config=types.GenerateContentConfig(
                system_instruction=sistem_mesaji,
                temperature=0.2,
            ),
        )
    except genai_errors.APIError as e:
        kod = getattr(e, "code", None)
        ayrinti = str(getattr(e, "message", None) or e)[:300]
        if kod == 429:
            durum_yaz("HATA", "Kota/oran sınırı aşıldı (429). Biraz bekleyip tekrar deneyin.")
        elif kod in (400, 401, 403):
            durum_yaz("HATA", f"İstek reddedildi ({kod}). API anahtarı geçersiz veya yetkisiz olabilir.")
        elif kod in (500, 502, 503, 504):
            durum_yaz("HATA", f"Gemini sunucusu şu an yanıt veremiyor ({kod}). Daha sonra tekrar deneyin.")
        else:
            durum_yaz("HATA", f"Gemini API hatası ({kod}).")
        print(f"    {Renk.GRI}{ayrinti}{Renk.RESET}")
        return None
    except Exception as e:
        durum_yaz("HATA", f"Bağlantı veya beklenmeyen hata: {type(e).__name__}: {str(e)[:300]}")
        return None

    metin = getattr(yanit, "text", None)
    if not metin or not metin.strip():
        durum_yaz("HATA", "AI boş yanıt döndürdü (içerik filtresine takılmış olabilir).")
        return None
    return metin


def _kod_temizle(metin):
    """AI yanıtından Markdown (```) ve açıklama metnini temizleyip salt Python kodu bırakır."""
    if not metin:
        return ""

    metin = metin.strip()
    blok = re.search(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", metin, re.DOTALL | re.IGNORECASE)
    if blok:
        metin = blok.group(1)
    else:
        # Kapanmamış veya tek satırlık çitleri temizle
        metin = re.sub(r"```(?:python|py)?", "", metin, flags=re.IGNORECASE)

    satirlar = metin.strip().splitlines()
    # İlk kod satırından önceki giriş açıklamalarını at
    for i, satir in enumerate(satirlar):
        if satir.startswith(("import ", "from ", "#", '"""', "'''")):
            satirlar = satirlar[i:]
            break

    sonuc = "\n".join(satirlar).strip()
    return sonuc + "\n" if sonuc else ""


# ---------------------------------------------------------------------------
# FONKSİYON 4: AI ile test kodu üretimi
# ---------------------------------------------------------------------------
def test_kodu_uret(kaynak_kod, modul_adi):
    """Gemini'den unittest kodu üretir; ast.parse ile doğrular, bozuksa 1 kez düzelttirir.
    Başarılıysa temiz Python kodunu, değilse None döndürür."""
    sistem_mesaji = f"""Sen kıdemli bir Python test mühendisisin.
Sana verilen kaynak kod için YALNIZCA standart `unittest` kütüphanesini kullanarak test kodu yaz.

Kurallar:
- Testi test edilecek modülden içe aktar: `from {modul_adi} import ...` (yalnızca kaynak kodda GERÇEKTEN var olan fonksiyon/sınıf adlarını kullan, isim uydurma).
- Beklenen değerleri kaynak kodun gerçek mantığına bakarak hesapla; kodun davranışını tahmin etme, oku.
- EN AZ {MIN_TEST_SAYISI} anlamlı test metodu üret (her biri `test_` ile başlasın, tek bir `unittest.TestCase` sınıfı veya birden fazla sınıf olabilir).
- Şu senaryoları mutlaka kapsa:
  * normal durum (tipik fiyat, adet ve indirim)
  * sınır değerler: %0 indirim, %100 indirim, kargo ücretsiz eşiği (eşiğin hemen altı, tam eşik, hemen üstü)
  * hatalı girdi: negatif fiyat, adet = 0
  * geçersiz oran (örneğin %0'ın altı veya %100'ün üstü)
  * ondalıklı ve büyük değerler (float karşılaştırmalarında `assertAlmostEqual` kullan)
  * `ValueError` istisna testleri (`with self.assertRaises(ValueError):`) - yalnızca kaynak kod bu durumlarda gerçekten ValueError fırlatıyorsa
- Dosyanın sonuna `if __name__ == "__main__": unittest.main()` ekle.
- Yanıtında SADECE çalıştırılabilir Python kodu olsun. Açıklama, giriş/kapanış cümlesi ve Markdown (```) kesinlikle olmasın. Açıklamaları yalnızca kod içi `#` yorumlarıyla yap."""

    icerik = f"Modül adı: {modul_adi}\n\nTest edilecek kaynak kod:\n\n{kaynak_kod}"

    durum_yaz("AI", f"{MODEL_ADI} ile test kodu üretiliyor...")
    ham = _ai_cagir(sistem_mesaji, icerik)
    if ham is None:
        return None

    test_kodu = _kod_temizle(ham)
    if not test_kodu:
        durum_yaz("HATA", "AI yanıtından geçerli kod çıkarılamadı.")
        return None

    # Sözdizimi kontrolü: bozuksa 1 kez otomatik düzeltme iste
    try:
        ast.parse(test_kodu)
    except SyntaxError as e:
        durum_yaz("UYARI", f"AI kodunda sözdizimi hatası (satır {e.lineno}): {e.msg}")
        durum_yaz("AI", "Otomatik düzeltme isteniyor (1 deneme)...")

        duzeltme_sistemi = (
            "Sen bir Python düzeltme uzmanısın. Sana verilen unittest kodundaki sözdizimi "
            "hatasını düzelt. Testlerin kapsamını ve sayısını koru. Yanıtında SADECE düzeltilmiş "
            "tam Python kodu olsun; açıklama ve Markdown (```) olmasın."
        )
        duzeltme_icerigi = (
            f"Hata: satır {e.lineno}: {e.msg}\n\nHatalı kod:\n\n{test_kodu}"
        )
        ham2 = _ai_cagir(duzeltme_sistemi, duzeltme_icerigi)
        if ham2 is None:
            return None

        test_kodu = _kod_temizle(ham2)
        try:
            ast.parse(test_kodu)
        except SyntaxError as e2:
            durum_yaz("HATA", f"Düzeltme sonrası da sözdizimi hatası var (satır {e2.lineno}): {e2.msg}")
            return None
        durum_yaz("OK", "AI kodu otomatik olarak düzeltildi.")
    except (ValueError, RecursionError, MemoryError) as e:
        durum_yaz("HATA", f"Üretilen kod ayrıştırılamadı: {e}")
        return None

    test_sayisi = len(re.findall(r"^\s*def\s+test_\w+\s*\(", test_kodu, flags=re.MULTILINE))
    if test_sayisi < MIN_TEST_SAYISI:
        durum_yaz("UYARI", f"Yalnızca {test_sayisi} test metodu üretildi (hedef: en az {MIN_TEST_SAYISI}).")
    else:
        durum_yaz("OK", f"{test_sayisi} test metodu üretildi, sözdizimi geçerli.")

    return test_kodu


# ---------------------------------------------------------------------------
# FONKSİYON 5: Test dosyasını kaydetme
# ---------------------------------------------------------------------------
def test_dosyasini_kaydet(test_kodu):
    """Üretilen kodu test_uretilen.py dosyasına kaydeder ve dosyanın boş olmadığını doğrular.
    Başarılıysa True, değilse False döner."""
    if not test_kodu or not test_kodu.strip():
        durum_yaz("HATA", "Kaydedilecek test kodu boş.")
        return False

    try:
        with open(TEST_DOSYASI, "w", encoding="utf-8", newline="\n") as f:
            f.write(test_kodu)
    except OSError as e:
        durum_yaz("HATA", f"Test dosyası yazılamadı: {e}")
        return False

    # Doğrulama: dosya gerçekten yazıldı mı ve boş değil mi?
    try:
        if os.path.getsize(TEST_DOSYASI) == 0:
            durum_yaz("HATA", f"{TEST_DOSYASI} oluşturuldu ancak boş!")
            return False
        with open(TEST_DOSYASI, "r", encoding="utf-8") as f:
            if not f.read().strip():
                durum_yaz("HATA", f"{TEST_DOSYASI} yalnızca boşluk içeriyor!")
                return False
    except OSError as e:
        durum_yaz("HATA", f"Kaydedilen dosya doğrulanamadı: {e}")
        return False

    boyut = os.path.getsize(TEST_DOSYASI)
    durum_yaz("OK", f"Test kodu '{TEST_DOSYASI}' dosyasına kaydedildi ({boyut} bayt).")
    return True


# ===========================================================================
# 2. BÖLÜM: test çalıştırma, sonuç analizi, AI hata analizi, rapor, menü
# ===========================================================================

def _metne(deger):
    """subprocess çıktısını (None / bytes / str) güvenle str'e çevirir."""
    if deger is None:
        return ""
    if isinstance(deger, bytes):
        return deger.decode("utf-8", errors="replace")
    return str(deger)


def _kisalt(metin, sinir=12000):
    """Çok uzun metinleri başını ve sonunu koruyarak kısaltır (AI isteği için)."""
    if len(metin) <= sinir:
        return metin
    yarim = sinir // 2
    return metin[:yarim] + "\n... [ortası kısaltıldı] ...\n" + metin[-yarim:]


def _markdown_temizle(metin):
    """AI yanıtına sızan Markdown işaretlerini konsol için temizler."""
    satirlar = [s for s in metin.splitlines() if not s.strip().startswith("```")]
    return "\n".join(satirlar).replace("**", "").strip()


# ---------------------------------------------------------------------------
# FONKSİYON 6: Testleri çalıştırma
# ---------------------------------------------------------------------------
def testleri_calistir():
    """test_uretilen.py dosyasını subprocess.run() ile çalıştırır.
    {'stdout', 'stderr', 'returncode', 'zaman_asimi'} sözlüğü döndürür;
    dosya yok/boşsa uyarı verip None döndürür."""
    if not os.path.isfile(TEST_DOSYASI):
        durum_yaz("UYARI", f"'{TEST_DOSYASI}' bulunamadı. Önce 3 numaralı seçenekle test üretin.")
        return None

    try:
        with open(TEST_DOSYASI, "r", encoding="utf-8") as f:
            icerik = f.read()
    except (OSError, UnicodeDecodeError) as e:
        durum_yaz("HATA", f"'{TEST_DOSYASI}' okunamadı: {e}")
        return None

    if not icerik.strip():
        durum_yaz("UYARI", f"'{TEST_DOSYASI}' boş. Önce 3 numaralı seçenekle test üretin.")
        return None

    # -m unittest: dosyadaki `unittest.main()` olsa da olmasa da testleri bulup çalıştırır.
    modul = os.path.splitext(TEST_DOSYASI)[0]
    komut = [sys.executable, "-B", "-m", "unittest", "-v", modul]

    # AI'nın ürettiği kod API anahtarını görmesin
    ortam = dict(os.environ)
    ortam.pop("GEMINI_API_KEY", None)
    ortam["PYTHONIOENCODING"] = "utf-8"
    ortam["PYTHONDONTWRITEBYTECODE"] = "1"

    durum_yaz("BILGI", f"Testler çalıştırılıyor ({TEST_DOSYASI}, zaman aşımı {TEST_ZAMAN_ASIMI} sn)...")
    try:
        p = subprocess.run(
            komut,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TEST_ZAMAN_ASIMI,
            env=ortam,
        )
    except subprocess.TimeoutExpired as e:
        durum_yaz("HATA", f"Testler {TEST_ZAMAN_ASIMI} saniyede bitmedi (sonsuz döngü olabilir), durduruldu.")
        return {
            "stdout": _metne(e.stdout),
            "stderr": _metne(e.stderr),
            "returncode": -1,
            "zaman_asimi": True,
        }
    except OSError as e:
        durum_yaz("HATA", f"Test süreci başlatılamadı: {e}")
        return None

    sonuc = {
        "stdout": p.stdout or "",
        "stderr": p.stderr or "",
        "returncode": p.returncode,
        "zaman_asimi": False,
    }
    if p.returncode == 0:
        durum_yaz("OK", "Test süreci tamamlandı (returncode=0).")
    else:
        durum_yaz("UYARI", f"Test süreci tamamlandı (returncode={p.returncode}).")
    return sonuc


# ---------------------------------------------------------------------------
# FONKSİYON 7: Test sonucunu analiz etme
# ---------------------------------------------------------------------------
def _ek(sayi):
    """Sayıya gelen 3. tekil iyelik/belirtme eki: 8'i, 2'si, 10'u, 3'ü ..."""
    n = abs(int(sayi))
    son = n % 10
    if son:
        return {1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u"}[son]
    onlar = (n // 10) % 10
    if onlar:
        return {1: "u", 2: "si", 3: "u", 4: "ı", 5: "si", 6: "ı", 7: "i", 8: "i", 9: "ı"}[onlar]
    if n == 0:
        return "ı"
    return "i" if n % 1000 == 0 else "ü"


def test_sonucu_analiz_et(sonuc):
    """returncode ve çıktıyı inceleyip toplam / başarılı / başarısız / hatalı / atlanan
    test sayılarını ve kısa Türkçe özet metnini içeren bir sözlük döndürür."""
    bos = {
        "toplam": 0, "basarili": 0, "basarisiz": 0, "hatali": 0, "atlanan": 0,
        "calisti": False, "yukleme_hatasi": False,
        "ozet": "Test sonucu bulunamadı.",
    }
    if not sonuc:
        return bos

    stdout = sonuc.get("stdout", "") or ""
    stderr = sonuc.get("stderr", "") or ""
    returncode = sonuc.get("returncode")
    metin = stderr + "\n" + stdout  # unittest özeti normalde stderr'e yazar

    ran = re.search(r"^Ran (\d+) tests? in", metin, flags=re.MULTILINE)
    if not ran:
        satirlar = [s.strip() for s in stderr.splitlines() if s.strip()]
        ipucu = f" Son hata satırı: {satirlar[-1]}" if satirlar else ""
        bos["ozet"] = f"Testler çalıştırılamadı veya sonuç okunamadı (returncode={returncode}).{ipucu}"
        return bos

    toplam = int(ran.group(1))

    # Son "OK" / "FAILED (failures=2, errors=1, skipped=1, ...)" satırı
    ayrintilar = {}
    finaller = re.findall(r"^(OK|FAILED)\s*(?:\((.*?)\))?\s*$", metin, flags=re.MULTILINE)
    if finaller:
        for ad, deger in re.findall(r"([A-Za-z ]+?)=(\d+)", finaller[-1][1] or ""):
            ayrintilar[ad.strip().lower()] = int(deger)

    basarisiz = ayrintilar.get("failures", 0) + ayrintilar.get("unexpected successes", 0)
    hatali = ayrintilar.get("errors", 0)
    atlanan = ayrintilar.get("skipped", 0)
    basarili = max(toplam - basarisiz - hatali - atlanan, 0)
    yukleme_hatasi = "_FailedTest" in metin or "Failed to import test module" in metin

    if basarisiz == 0 and hatali == 0 and atlanan == 0:
        ozet = f"{toplam} testin tamamı geçti."
    else:
        parcalar = [f"{basarili}'{_ek(basarili)} geçti"]
        if basarisiz:
            parcalar.append(f"{basarisiz}'{_ek(basarisiz)} başarısız")
        if hatali:
            parcalar.append(f"{hatali}'{_ek(hatali)} hata verdi")
        if atlanan:
            parcalar.append(f"{atlanan}'{_ek(atlanan)} atlandı")
        ozet = f"{toplam} testin " + ", ".join(parcalar) + "."
    if yukleme_hatasi:
        ozet += " (Test dosyası yüklenemedi: içe aktarma veya sözdizimi hatası olabilir.)"

    return {
        "toplam": toplam, "basarili": basarili, "basarisiz": basarisiz,
        "hatali": hatali, "atlanan": atlanan, "calisti": True,
        "yukleme_hatasi": yukleme_hatasi, "ozet": ozet,
    }


# ---------------------------------------------------------------------------
# FONKSİYON 8: Gemini ile hata analizi
# ---------------------------------------------------------------------------
def hata_analizi(kaynak_kod, test_kodu, test_ciktisi):
    """Başarısız test çıktısını, kaynak kod ve test koduyla birlikte Gemini'ye gönderir.
    'Hata kaynak kodda mı, test kodunda mı?' değerlendirmesi ve çözüm önerisi döndürür.
    Hata durumunda None döner."""
    sistem_mesaji = """Sen kıdemli bir Python yazılım test mühendisisin.
Sana (1) test edilen kaynak kod, (2) bu kod için yapay zekâ tarafından üretilmiş unittest kodu ve (3) testlerin çıktısı verilecek.
Görevin, başarısız olan veya hata veren HER test için sorunun nerede olduğunu belirlemek.

Her test için şu formatta, Türkçe ve düz metin olarak yaz:
TEST: <test adı>
HATA KAYNAĞI: KAYNAK KODDA / TEST KODUNDA / BELİRSİZ
GEREKÇE: <beklenen ve gerçek değeri karşılaştıran kısa açıklama>
ÇÖZÜM ÖNERİSİ: <neyin nasıl değiştirileceği; gerekirse kısa kod parçası>

Sonunda şu başlıkla genel bir değerlendirme ver:
GENEL DEĞERLENDİRME: Hata kaynak kodda mı, yoksa üretilen test kodunda mı? (kısa ve net)

Kurallar:
- Kaynak kodu gerçekten oku. Testin beklentisi kodun amacına ve iş kurallarına göre mantıklıysa ama kod farklı davranıyorsa hata KAYNAK KODDA'dır.
- Testin beklentisi hatalı hesaplanmışsa, kodun açık davranışıyla çelişiyorsa, olmayan bir fonksiyon/istisna varsayıyorsa veya içe aktarma hatası varsa hata TEST KODUNDA'dır.
- Emin değilsen BELİRSİZ de ve nedenini açıkla; tahmin yürütüp kesinmiş gibi sunma.
- Markdown (``` veya **) kullanma, düz metin yaz."""

    icerik = (
        "### KAYNAK KOD\n" + _kisalt(kaynak_kod or "(yok)", 20000) +
        "\n\n### ÜRETİLEN TEST KODU\n" + _kisalt(test_kodu or "(yok)", 20000) +
        "\n\n### TEST ÇIKTISI\n" + _kisalt(test_ciktisi or "(yok)", 12000)
    )

    durum_yaz("AI", f"{MODEL_ADI} ile hata analizi yapılıyor...")
    yanit = _ai_cagir(sistem_mesaji, icerik)
    if yanit is None:
        return None

    durum_yaz("OK", "AI hata analizi tamamlandı.")
    return _markdown_temizle(yanit)


# ---------------------------------------------------------------------------
# FONKSİYON 9: Rapor oluşturma (rapor.txt'ye ekleme, önceki raporları ezmez)
# ---------------------------------------------------------------------------
def rapor_olustur(aktif_dosya, sonuc, analiz, ai_analiz=None):
    """rapor.txt dosyasına ("a" modu) tarih/saat, test özeti, ham çıktı ve AI analizini ekler."""
    if not sonuc or not analiz:
        durum_yaz("UYARI", "Rapor için test sonucu yok. Önce testleri çalıştırın (5).")
        return False

    zaman = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    ai_metni = ai_analiz if ai_analiz else "(AI hata analizi yapılmadı veya gerekmedi.)"

    satirlar = [
        RAPOR_BASLANGIC,
        f"Çalışma tarihi/saati : {zaman}",
        f"Test edilen dosya    : {aktif_dosya or '(bilinmiyor)'}",
        f"AI modeli            : {MODEL_ADI}",
        "",
        "--- TEST ÖZETİ ---",
        analiz.get("ozet", ""),
        f"Toplam: {analiz.get('toplam', 0)} | Başarılı: {analiz.get('basarili', 0)} | "
        f"Başarısız: {analiz.get('basarisiz', 0)} | Hata veren: {analiz.get('hatali', 0)} | "
        f"Atlanan: {analiz.get('atlanan', 0)}",
        "",
        "--- HAM TEST ÇIKTISI ---",
        f"returncode: {sonuc.get('returncode')}",
        "[stdout]",
        (sonuc.get("stdout") or "").rstrip() or "(boş)",
        "[stderr]",
        (sonuc.get("stderr") or "").rstrip() or "(boş)",
        "",
        "--- AI HATA ANALİZİ ---",
        ai_metni,
        RAPOR_SONU,
        "",
        "",
    ]

    try:
        with open(RAPOR_DOSYASI, "a", encoding="utf-8") as f:
            f.write("\n".join(satirlar))
    except OSError as e:
        durum_yaz("HATA", f"Rapor yazılamadı: {e}")
        return False

    durum_yaz("OK", f"Rapor '{RAPOR_DOSYASI}' dosyasına eklendi ({zaman}).")
    return True


def _son_raporu_goster():
    """rapor.txt içindeki en son raporu konsolda gösterir."""
    if not os.path.isfile(RAPOR_DOSYASI):
        durum_yaz("UYARI", f"'{RAPOR_DOSYASI}' henüz yok. Önce rapor oluşturun.")
        return False
    try:
        with open(RAPOR_DOSYASI, "r", encoding="utf-8", errors="replace") as f:
            metin = f.read()
    except OSError as e:
        durum_yaz("HATA", f"Rapor okunamadı: {e}")
        return False

    adet = metin.count(RAPOR_BASLANGIC)
    if adet == 0:
        durum_yaz("UYARI", f"'{RAPOR_DOSYASI}' içinde rapor bulunamadı.")
        return False

    son = metin[metin.rfind(RAPOR_BASLANGIC):]
    print(f"\n{Renk.GRI}--- {RAPOR_DOSYASI}: son rapor (toplam {adet} rapor kayıtlı) ---{Renk.RESET}")
    print(son.rstrip())
    return True


# ---------------------------------------------------------------------------
# Oturum durumu ve menü işleyicileri
# ---------------------------------------------------------------------------
def _yeni_durum(aktif_dosya=None):
    return {
        "aktif_dosya": aktif_dosya,
        "kaynak_kod": None,
        "test_kodu": None,
        "sonuc": None,
        "analiz": None,
        "ai_analiz": None,
    }


def _sonuclari_sifirla(durum):
    """Yeni test üretilince eski sonuçlar geçersiz olur."""
    durum["sonuc"] = None
    durum["analiz"] = None
    durum["ai_analiz"] = None


def _aktif_dosya_gerekli(durum):
    if not durum["aktif_dosya"]:
        durum_yaz("UYARI", "Önce bir dosya seçmelisiniz. Menüden 10 numaralı seçeneği kullanın.")
        return False
    return True


def _modul_adi(dosya):
    """Dosya adından içe aktarılabilir modül adını çıkarır; geçersizse None döner."""
    ad = os.path.splitext(os.path.basename(dosya))[0]
    if not ad.isidentifier():
        durum_yaz("HATA", f"'{ad}' geçerli bir Python modül adı değil (tire, boşluk veya rakamla başlama olmamalı).")
        durum_yaz("BILGI", "Dosyayı örneğin 'fiyat_hesapla.py' gibi bir adla yeniden adlandırın.")
        return None
    return ad


def _kaynagi_oku_ve_kontrol_et(durum):
    """Aktif dosyayı okur ve sözdizimini kontrol eder. Geçerli kaynak kodu döndürür, aksi halde None."""
    dosya = durum["aktif_dosya"]
    kod = kaynak_kodu_oku(dosya)
    if kod is None:
        return None
    durum["kaynak_kod"] = kod
    if not kod_kontrol(kod, dosya):
        return None
    return kod


def _test_uret_ve_kaydet(durum, kod):
    """Sözdizimi doğrulanmış kaynak kod için test üretir ve kaydeder."""
    modul = _modul_adi(durum["aktif_dosya"])
    if modul is None:
        return False

    durum["test_kodu"] = None
    _sonuclari_sifirla(durum)

    test_kodu = test_kodu_uret(kod, modul)
    if test_kodu is None:
        durum_yaz("HATA", "Test kodu üretilemedi.")
        return False
    if not test_dosyasini_kaydet(test_kodu):
        return False

    durum["test_kodu"] = test_kodu
    return True


def _testi_diskten_yukle(durum):
    """Bu oturumda test üretilmediyse diskteki test_uretilen.py'yi (aktif modüle aitse) yükler."""
    if not os.path.isfile(TEST_DOSYASI) or os.path.getsize(TEST_DOSYASI) == 0:
        durum_yaz("UYARI", "Henüz test üretilmedi. Önce 3 numaralı seçenekle test üretin.")
        return False
    try:
        with open(TEST_DOSYASI, "r", encoding="utf-8") as f:
            metin = f.read()
    except (OSError, UnicodeDecodeError) as e:
        durum_yaz("HATA", f"'{TEST_DOSYASI}' okunamadı: {e}")
        return False

    modul = os.path.splitext(os.path.basename(durum["aktif_dosya"] or ""))[0]
    if modul and not re.search(rf"\b(?:from|import)\s+{re.escape(modul)}\b", metin):
        durum_yaz("UYARI", f"Diskteki '{TEST_DOSYASI}' aktif dosya ('{modul}') için üretilmemiş görünüyor.")
        durum_yaz("BILGI", "Önce 3 numaralı seçenekle bu dosya için test üretin.")
        return False

    durum["test_kodu"] = metin
    durum_yaz("BILGI", f"Bu oturumda test üretilmedi; diskteki '{TEST_DOSYASI}' yüklendi.")
    return True


def _satir_numarali_yaz(metin):
    for i, satir in enumerate(metin.splitlines(), start=1):
        print(f"{Renk.GRI}{i:>4}{Renk.RESET} | {satir}")


def _sonuc_ozeti_yaz(analiz):
    """Analiz sözlüğünü renkli özet ve döküm olarak yazar."""
    if not analiz["calisti"]:
        durum_yaz("HATA", analiz["ozet"])
        return
    if analiz["basarisiz"] == 0 and analiz["hatali"] == 0:
        durum_yaz("OK", analiz["ozet"])
    else:
        durum_yaz("UYARI", analiz["ozet"])
    print(f"    Toplam     : {analiz['toplam']}")
    print(f"    {Renk.YESIL}Başarılı   : {analiz['basarili']}{Renk.RESET}")
    print(f"    {Renk.KIRMIZI}Başarısız  : {analiz['basarisiz']}{Renk.RESET}")
    print(f"    {Renk.KIRMIZI}Hata veren : {analiz['hatali']}{Renk.RESET}")
    print(f"    {Renk.SARI}Atlanan    : {analiz['atlanan']}{Renk.RESET}")


def _basarisiz_var_mi(sonuc, analiz):
    """AI hata analizi gerekli mi? (başarısız/hatalı test veya sıfırdan farklı returncode)"""
    return bool(analiz["basarisiz"] or analiz["hatali"] or sonuc.get("returncode") not in (0, None))


# --- Menü 1 ---
def secenek_kaynak_goster(durum):
    if not _aktif_dosya_gerekli(durum):
        return False
    kod = kaynak_kodu_oku(durum["aktif_dosya"])
    if kod is None:
        return False
    durum["kaynak_kod"] = kod
    print(f"\n{Renk.GRI}--- {durum['aktif_dosya']} ---{Renk.RESET}")
    _satir_numarali_yaz(kod)
    return True


# --- Menü 2 ---
def secenek_sozdizimi_kontrol(durum):
    if not _aktif_dosya_gerekli(durum):
        return False
    kod = kaynak_kodu_oku(durum["aktif_dosya"])
    if kod is None:
        return False
    durum["kaynak_kod"] = kod
    return kod_kontrol(kod, durum["aktif_dosya"])


# --- Menü 3 ---
def secenek_test_uret(durum):
    if not _aktif_dosya_gerekli(durum):
        return False
    kod = _kaynagi_oku_ve_kontrol_et(durum)
    if kod is None:
        durum_yaz("UYARI", "Sözdizimi hatalı veya okunamayan kaynak kod AI'ya gönderilmedi. Önce dosyadaki hatayı düzeltin.")
        return False
    return _test_uret_ve_kaydet(durum, kod)


# --- Menü 4 ---
def secenek_testleri_goster(durum):
    if durum["test_kodu"] is None and not _testi_diskten_yukle(durum):
        return False
    print(f"\n{Renk.GRI}--- {TEST_DOSYASI} ---{Renk.RESET}")
    _satir_numarali_yaz(durum["test_kodu"])
    return True


# --- Menü 5 ---
def secenek_testleri_calistir(durum):
    if not _aktif_dosya_gerekli(durum):
        return False
    if durum["test_kodu"] is None and not _testi_diskten_yukle(durum):
        return False

    sonuc = testleri_calistir()
    if sonuc is None:
        return False

    durum["sonuc"] = sonuc
    durum["analiz"] = None
    durum["ai_analiz"] = None

    print(f"\n{Renk.GRI}--- Test çıktısı ---{Renk.RESET}")
    cikti = (sonuc["stdout"] + "\n" + sonuc["stderr"]).strip()
    print(cikti if cikti else "(çıktı yok)")
    durum_yaz("BILGI", "Sayısal özet için 6, AI hata analizi için 7 numaralı seçeneği kullanın.")
    return not sonuc["zaman_asimi"]


# --- Menü 6 ---
def secenek_sonuc_analiz(durum):
    if durum["sonuc"] is None:
        durum_yaz("UYARI", "Analiz edilecek test sonucu yok. Önce 5 numaralı seçenekle testleri çalıştırın.")
        return False
    durum["analiz"] = test_sonucu_analiz_et(durum["sonuc"])
    _sonuc_ozeti_yaz(durum["analiz"])
    return durum["analiz"]["calisti"]


# --- Menü 7 ---
def secenek_hata_analizi(durum):
    if durum["sonuc"] is None:
        durum_yaz("UYARI", "Önce testleri çalıştırmalısınız (5). Hata analizi test çıktısına dayanır.")
        return False
    if durum["analiz"] is None:
        durum["analiz"] = test_sonucu_analiz_et(durum["sonuc"])
    analiz, sonuc = durum["analiz"], durum["sonuc"]

    if analiz["calisti"] and not _basarisiz_var_mi(sonuc, analiz):
        durum_yaz("OK", "Tüm testler geçti; AI hata analizine gerek yok.")
        return True

    if durum["kaynak_kod"] is None:
        durum["kaynak_kod"] = kaynak_kodu_oku(durum["aktif_dosya"])
        if durum["kaynak_kod"] is None:
            return False
    if durum["test_kodu"] is None and not _testi_diskten_yukle(durum):
        return False

    cikti = (sonuc["stdout"] + "\n" + sonuc["stderr"]).strip()
    metin = hata_analizi(durum["kaynak_kod"], durum["test_kodu"], cikti)
    if metin is None:
        durum_yaz("HATA", "AI hata analizi alınamadı.")
        return False

    durum["ai_analiz"] = metin
    print(f"\n{Renk.MOR}{Renk.KALIN}--- AI HATA ANALİZİ ---{Renk.RESET}")
    print(metin)
    return True


# --- Menü 8 ---
def secenek_rapor(durum):
    while True:
        print(f"\n{Renk.KALIN}Rapor menüsü{Renk.RESET}")
        print("  1) Mevcut sonuçlarla yeni rapor oluştur (rapor.txt'ye eklenir)")
        print("  2) rapor.txt içindeki son raporu göster")
        print("  0) Geri")
        try:
            secim = input("Seçim: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return False

        if secim == "0":
            return True
        if secim == "1":
            if durum["sonuc"] is None:
                durum_yaz("UYARI", "Rapor için test sonucu yok. Önce 5 numaralı seçenekle testleri çalıştırın.")
                continue
            if durum["analiz"] is None:
                durum["analiz"] = test_sonucu_analiz_et(durum["sonuc"])
            if (durum["ai_analiz"] is None and durum["analiz"]["calisti"]
                    and _basarisiz_var_mi(durum["sonuc"], durum["analiz"])):
                durum_yaz("UYARI", "AI hata analizi (7) yapılmadığı için raporda yer almayacak.")
            rapor_olustur(durum["aktif_dosya"], durum["sonuc"], durum["analiz"], durum["ai_analiz"])
        elif secim == "2":
            _son_raporu_goster()
        else:
            durum_yaz("UYARI", f"Geçersiz seçim: '{secim}'. 0, 1 veya 2 girin.")


# --- Menü 9 ---
def tum_islemleri_calistir(durum):
    """Tüm adımları sırayla çalıştırır; kritik hatada kalan adımları durdurur."""
    def durdur(neden):
        durum_yaz("HATA", f"Otomatik akış durduruldu: {neden}")
        return False

    print(f"\n{Renk.KALIN}{Renk.CYAN}>>> Otomatik akış başlıyor <<<{Renk.RESET}")

    if not _aktif_dosya_gerekli(durum):
        return False

    durum_yaz("BILGI", "Adım 1/7: Kaynak kod okunuyor ve sözdizimi kontrol ediliyor...")
    kod = _kaynagi_oku_ve_kontrol_et(durum)
    if kod is None:
        return durdur("kaynak kod okunamadı veya sözdizimi hatalı (AI'ya gönderilmedi).")

    durum_yaz("BILGI", "Adım 2/7: AI ile test üretiliyor ve kaydediliyor...")
    if not _test_uret_ve_kaydet(durum, kod):
        return durdur("test üretilemedi veya kaydedilemedi.")

    durum_yaz("BILGI", "Adım 3/7: Testler çalıştırılıyor...")
    sonuc = testleri_calistir()
    if sonuc is None:
        return durdur("testler çalıştırılamadı.")
    durum["sonuc"] = sonuc
    if sonuc["zaman_asimi"]:
        return durdur("testler zaman aşımına uğradı.")

    durum_yaz("BILGI", "Adım 4/7: Test sonuçları analiz ediliyor...")
    analiz = test_sonucu_analiz_et(sonuc)
    durum["analiz"] = analiz
    _sonuc_ozeti_yaz(analiz)
    if not analiz["calisti"]:
        cikti = (sonuc["stderr"] or sonuc["stdout"]).strip()
        if cikti:
            print(f"{Renk.GRI}{_kisalt(cikti, 1500)}{Renk.RESET}")
        return durdur("test sonucu okunamadı (testler hiç çalışmamış).")

    if _basarisiz_var_mi(sonuc, analiz):
        durum_yaz("BILGI", "Adım 5/7: AI hata analizi yapılıyor...")
        cikti = (sonuc["stdout"] + "\n" + sonuc["stderr"]).strip()
        metin = hata_analizi(kaynak_kod=kod, test_kodu=durum["test_kodu"], test_ciktisi=cikti)
        if metin:
            durum["ai_analiz"] = metin
            print(f"\n{Renk.MOR}{Renk.KALIN}--- AI HATA ANALİZİ ---{Renk.RESET}")
            print(metin)
        else:
            durum_yaz("UYARI", "AI hata analizi alınamadı; rapor bu bölüm olmadan hazırlanacak.")
    else:
        durum_yaz("OK", "Adım 5/7: Tüm testler geçti, AI hata analizi atlandı.")

    durum_yaz("BILGI", "Adım 6/7: Rapor oluşturuluyor...")
    if not rapor_olustur(durum["aktif_dosya"], sonuc, analiz, durum["ai_analiz"]):
        return durdur("rapor yazılamadı.")

    durum_yaz("OK", "Adım 7/7: Otomatik akış tamamlandı.")
    return True


# --- Menü 10 ---
def secenek_dosya_sec(durum):
    yeni = dosya_sec()
    if not yeni:
        return False
    if yeni != durum["aktif_dosya"]:
        # Farklı dosyaya geçildi: eski kod, test ve sonuçlar artık geçersiz
        durum.update(_yeni_durum(yeni))
    return True


# ---------------------------------------------------------------------------
# FONKSİYON 10: menu() ve main()
# ---------------------------------------------------------------------------
def menu(aktif_dosya):
    """Başlığı ve menüyü gösterir, kullanıcının seçimini (metin olarak) döndürür."""
    baslik_yaz(aktif_dosya)
    try:
        return input(f"{Renk.KALIN}Seçiminiz (0-10): {Renk.RESET}").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return "0"


def _devam_et():
    try:
        input(f"\n{Renk.GRI}Menüye dönmek için Enter'a basın...{Renk.RESET}")
    except (EOFError, KeyboardInterrupt):
        print()


def main():
    durum = _yeni_durum()

    # İsteğe bağlı: python main.py hesapla.py
    if len(sys.argv) > 1:
        aday = sys.argv[1]
        if aday.endswith(".py") and os.path.isfile(aday):
            durum["aktif_dosya"] = aday
            if os.path.dirname(os.path.abspath(aday)) != os.getcwd():
                durum_yaz("UYARI", "Dosya çalışma klasöründe değil; üretilen testin içe aktarması başarısız olabilir.")
        else:
            durum_yaz("UYARI", f"'{aday}' geçerli bir .py dosyası değil, yok sayıldı. Menüden 10 ile seçebilirsiniz.")

    islemler = {
        "1": secenek_kaynak_goster,
        "2": secenek_sozdizimi_kontrol,
        "3": secenek_test_uret,
        "4": secenek_testleri_goster,
        "5": secenek_testleri_calistir,
        "6": secenek_sonuc_analiz,
        "7": secenek_hata_analizi,
        "8": secenek_rapor,
        "9": tum_islemleri_calistir,
        "10": secenek_dosya_sec,
    }

    while True:
        secim = menu(durum["aktif_dosya"])

        if secim == "0":
            durum_yaz("BILGI", "Programdan çıkılıyor. Görüşmek üzere!")
            break

        islem = islemler.get(secim)
        if islem is None:
            durum_yaz("UYARI", f"Geçersiz seçim: '{secim}'. Lütfen 0 ile 10 arasında bir sayı girin.")
            continue

        try:
            islem(durum)
        except KeyboardInterrupt:
            print()
            durum_yaz("UYARI", "İşlem kullanıcı tarafından iptal edildi.")
        except Exception as e:  # Hiçbir beklenmeyen hata programı kapatmasın
            durum_yaz("HATA", f"Beklenmeyen hata: {type(e).__name__}: {e}")

        _devam_et()


if __name__ == "__main__":
    main()
