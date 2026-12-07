"""
Yapay Zekâ Destekli Kurumsal RAG Bilgi Sistemi
==============================================
Orion Uzay ve Uydu Teknolojileri A.Ş. yönetmeliği üzerinde çalışan basit bir
RAG (Retrieval-Augmented Generation) uygulaması.

Akış:
  1) Belge okunur ve parçalara (chunk) ayrılır.
  2) Kullanıcının sorusu ile her parça kelime tabanlı olarak puanlanır.
  3) En ilgili en fazla 3 parça seçilir.
  4) Yalnızca bu parçalar + sorular Gemini'ye bağlam olarak gönderilir.
  5) Soru ve cevap rag_log.txt dosyasına kaydedilir.
"""

import os
import re
import sys
from datetime import datetime

from dotenv import load_dotenv

# google-genai kütüphanesi kurulu değilse program çökmesin, anlaşılır mesaj versin.
try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None

# ----------------------------------------------------------------------------
# Sabitler
# ----------------------------------------------------------------------------
BELGE_YOLU = "kurum_belgesi.txt"
LOG_YOLU = "rag_log.txt"
MODEL_ADI = "gemini-3.5-flash-lite"
BULUNAMADI_CEVABI = "Bu bilgi kurum belgesinde bulunmamaktadır."

# Modele verilen sistem kuralı: yalnızca bağlama dayanarak cevap ver.
SISTEM_KURALI = (
    "Sen bir kurumsal bilgi asistanısın. SADECE sana verilen BAĞLAM metnine göre, "
    "kısa ve net bir cevap ver. Kendi genel bilgini, tahminini veya bağlam dışı "
    "hiçbir bilgiyi ASLA ekleme. Cevap bağlamda yoksa ya da ilgili parça "
    f"bulunamadıysa birebir şu cevabı ver: \"{BULUNAMADI_CEVABI}\""
)

# Basit Türkçe stop-word listesi (anlam taşımayan sık kelimeler).
STOP_WORDS = {
    "ve", "veya", "ile", "bir", "bu", "şu", "o", "için", "de", "da", "ki",
    "mi", "mı", "mu", "mü", "ne", "nedir", "nasıl", "kaç", "kaçtır", "hangi",
    "kadar", "gibi", "daha", "olan", "olarak", "ise", "ama", "fakat", "ya",
    "her", "tüm", "madde", "var", "mıdır", "midir", "kim", "neden", "nerede",
    "ben", "biz", "siz", "mı", "ise", "den", "dan", "ın", "in", "un", "ün",
}


# ----------------------------------------------------------------------------
# 1) Belgeyi parçalara ayırma
# ----------------------------------------------------------------------------
def belgeyi_parcala(dosya_yolu):
    """Belgeyi okur; her dolu satırı (madde) bir parça olarak liste halinde döner.

    '#' ile başlayan satırlar (başlık) parça sayılmaz.
    Hata olursa mesaj basar ve boş liste döner.
    """
    try:
        with open(dosya_yolu, "r", encoding="utf-8") as dosya:
            satirlar = dosya.readlines()
    except FileNotFoundError:
        print(f"[HATA] '{dosya_yolu}' dosyası bulunamadı. Dosyanın program ile aynı klasörde olduğundan emin olun.")
        return []
    except UnicodeDecodeError:
        print(f"[HATA] '{dosya_yolu}' dosyası UTF-8 olarak okunamadı. Dosyayı UTF-8 kodlamasıyla kaydedin.")
        return []
    except OSError as hata:
        print(f"[HATA] '{dosya_yolu}' dosyası okunurken bir sorun oluştu: {hata}")
        return []

    parcalar = []
    for satir in satirlar:
        satir = satir.strip()
        # Boş satırları ve başlık satırlarını atla
        if satir and not satir.startswith("#"):
            parcalar.append(satir)
    return parcalar


# ----------------------------------------------------------------------------
# 2) Metni kelimelere ayırma
# ----------------------------------------------------------------------------
def kelimelere_ayir(metin):
    """Metni küçük harfe çevirir, noktalama işaretlerini temizler, stop-word'leri atar.

    Türkçe'de 'I' harfi 'ı', 'İ' harfi 'i' olmalıdır; Python'un lower() fonksiyonu
    bunu doğru yapmadığı için bu harfleri önce elle çeviriyoruz.
    """
    metin = metin.replace("İ", "i").replace("I", "ı").lower()
    # Harf, rakam ve boşluk dışındaki her şeyi (noktalama, ':' '.' ',' vb.) boşluğa çevir
    metin = re.sub(r"[^\w\s]|_", " ", metin)
    kelimeler = metin.split()
    # Çok kısa (tek karakter) kelimeleri ve stop-word'leri ele
    return [k for k in kelimeler if len(k) > 1 and k not in STOP_WORDS]


# ----------------------------------------------------------------------------
# 3) Benzerlik hesabı
# ----------------------------------------------------------------------------
def _kelimeler_ilgili_mi(a, b):
    """İki kelime aynı kökten geliyorsa True döner (Türkçe ekleri için basit çözüm).

    Örnek: 'saat' - 'saatleri', 'izin' - 'izinli'. Ortak ön ek en az 4 harf
    ve kısa kelimenin en az %75'i kadar olmalıdır.
    """
    ortak = len(os.path.commonprefix([a, b]))
    return ortak >= 4 and ortak >= 0.75 * min(len(a), len(b))


def benzerlik_hesapla(soru, parca):
    """Soru ile parça arasındaki benzerliği 0 ile 1 arasında bir puanla döner.

    - Birebir ortak kelime: 1 puan
    - Aynı kökten (ek farkı olan) kelime: 0.5 puan
    - Toplam puan, sorudaki anlamlı kelime sayısına bölünür.
    """
    soru_kelimeleri = set(kelimelere_ayir(soru))
    parca_kelimeleri = set(kelimelere_ayir(parca))
    if not soru_kelimeleri or not parca_kelimeleri:
        return 0.0

    toplam = 0.0
    for kelime in soru_kelimeleri:
        if kelime in parca_kelimeleri:
            toplam += 1.0
        elif any(_kelimeler_ilgili_mi(kelime, p) for p in parca_kelimeleri):
            toplam += 0.5
    return round(toplam / len(soru_kelimeleri), 3)


# ----------------------------------------------------------------------------
# 4) En ilgili parçaları getirme
# ----------------------------------------------------------------------------
def ilgili_parcalari_getir(soru, parcalar, ust_sinir=3):
    """Tüm parçaları puanlar, büyükten küçüğe sıralar, puanı 0 olanları eler.

    Her sonuç: {"parca_no": 1 tabanlı numara, "metin": parça metni, "puan": benzerlik}
    """
    puanlilar = []
    for sira, parca in enumerate(parcalar, start=1):
        puan = benzerlik_hesapla(soru, parca)
        if puan > 0:  # puanı 0 olanlar elenir
            puanlilar.append({"parca_no": sira, "metin": parca, "puan": puan})

    puanlilar.sort(key=lambda p: p["puan"], reverse=True)
    return puanlilar[:ust_sinir]


# ----------------------------------------------------------------------------
# 5) Gemini'ye sorma
# ----------------------------------------------------------------------------
def geminiye_sor(soru, ilgili_parcalar):
    """Seçilen bağlamı ve soruyu Gemini'ye gönderir; cevabı metin olarak döner.

    Hata durumunda mesaj basar ve None döner.
    """
    # İlgili parça yoksa modele hiç gitmeden sabit cevabı döneriz.
    if not ilgili_parcalar:
        return BULUNAMADI_CEVABI

    if genai is None:
        print("[HATA] 'google-genai' kütüphanesi kurulu değil. Çözüm: pip install -r requirements.txt")
        return None

    # API anahtarı kodda değil, .env dosyasında tutulur.
    load_dotenv()
    api_anahtari = os.getenv("GEMINI_API_KEY")
    if not api_anahtari or api_anahtari.startswith("buraya_"):
        print("[HATA] GEMINI_API_KEY bulunamadı. '.env.example' dosyasını '.env' olarak kopyalayıp anahtarınızı yazın.")
        return None

    # Yalnızca seçilen parçalar bağlam olarak gönderilir.
    baglam = "\n".join(f"[Parça {p['parca_no']}] {p['metin']}" for p in ilgili_parcalar)
    icerik = f"BAĞLAM:\n{baglam}\n\nSORU: {soru}"

    try:
        istemci = genai.Client(api_key=api_anahtari)
        yanit = istemci.models.generate_content(
            model=MODEL_ADI,
            contents=icerik,
            config=types.GenerateContentConfig(
                system_instruction=SISTEM_KURALI,
                temperature=0,
            ),
        )
        cevap = (yanit.text or "").strip()
        if not cevap:
            print("[UYARI] Gemini boş yanıt döndürdü (içerik filtresine takılmış olabilir).")
            return None
        return cevap
    except Exception as hata:  # Bağlantı, kota, geçersiz anahtar vb. tüm API hataları
        mesaj = str(hata)
        if "API key" in mesaj or "API_KEY" in mesaj or "401" in mesaj or "403" in mesaj:
            print("[HATA] API anahtarı geçersiz veya yetkisiz. Anahtarınızı kontrol edin.")
        elif "429" in mesaj or "quota" in mesaj.lower():
            print("[HATA] API kotası doldu veya çok fazla istek gönderildi. Biraz bekleyip tekrar deneyin.")
        else:
            print(f"[HATA] Gemini API'ye bağlanılamadı: {mesaj}")
        return None


# ----------------------------------------------------------------------------
# 6) Sorguyu kaydetme
# ----------------------------------------------------------------------------
def sorguyu_kaydet(soru, cevap):
    """Tarih/saat, soru ve cevabı rag_log.txt dosyasına (UTF-8) ekler."""
    zaman = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(LOG_YOLU, "a", encoding="utf-8") as log:
            log.write(f"[{zaman}]\n")
            log.write(f"SORU : {soru}\n")
            log.write(f"CEVAP: {cevap}\n")
            log.write("-" * 60 + "\n")
    except OSError as hata:
        print(f"[UYARI] Log dosyasına yazılamadı: {hata}")


# ----------------------------------------------------------------------------
# 7) Ana döngü
# ----------------------------------------------------------------------------
def rag_sistemi_calistir():
    """Kullanıcı 'q' girene kadar soru alır ve RAG akışını çalıştırır."""
    baslik = "ORION UZAY VE UYDU TEKNOLOJİLERİ A.Ş. — KURUMSAL RAG BİLGİ SİSTEMİ"
    cizgi = "=" * 70

    print(cizgi)
    print(baslik)
    print(cizgi)

    parcalar = belgeyi_parcala(BELGE_YOLU)
    if not parcalar:
        print("Belge yüklenemediği için sistem kapatılıyor.")
        return

    print(f"Belge yüklendi. Toplam parça sayısı: {len(parcalar)}")
    print("Çıkmak için 'q' yazın.\n")

    while True:
        try:
            soru = input("Sorunuz: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nÇıkış yapılıyor...")
            break

        if soru.lower() == "q":
            print("Sistem kapatıldı. İyi günler!")
            break
        if not soru:
            print("Lütfen bir soru yazın.\n")
            continue

        try:
            ilgili = ilgili_parcalari_getir(soru, parcalar)

            print("\n" + cizgi)
            print(baslik)
            print(cizgi)
            print(f"Soru                : {soru}")
            print(f"Belgedeki toplam parça: {len(parcalar)}")
            print("\nBulunan en ilgili parçalar:")
            if ilgili:
                for p in ilgili:
                    print(f"  - Parça #{p['parca_no']} | Benzerlik puanı: {p['puan']}")
                    print(f"    {p['metin']}")
            else:
                print("  (İlgili parça bulunamadı)")

            cevap = geminiye_sor(soru, ilgili)
            if cevap is None:
                print("\nCevap alınamadı; lütfen yukarıdaki hata mesajını kontrol edin.\n")
                continue

            print("\nGemini'nin cevabı:")
            print(f"  {cevap}")
            print(cizgi + "\n")

            sorguyu_kaydet(soru, cevap)
        except Exception as hata:  # Beklenmeyen bir hata döngüyü bozmasın
            print(f"[HATA] Beklenmeyen bir sorun oluştu: {hata}\n")


if __name__ == "__main__":
    # Windows konsolunda Türkçe karakterlerin düzgün görünmesi için
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass
    rag_sistemi_calistir()
