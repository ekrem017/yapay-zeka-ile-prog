# -*- coding: utf-8 -*-
"""
eticaret_adim1.py
-----------------
Cyberpunk Temasında Araç Aksesuarları e-ticaret sitesi üreticisi.

Akış:
  1. Kullanıcıdan mağaza konseptini input() ile alır.
  2. Gemini (gemini-2.5-flash) modeline TEK bir istek gönderir.
  3. Model; products.json, index.html, product.html, contact.html dosyalarını
     4 ayıraç etiketiyle ayrılmış tek bir metin olarak döndürür.
  4. Yanıt ayrıştırılır, markdown çit işaretleri temizlenir,
     products.json doğrulanır ve 4 dosya UTF-8 olarak diske yazılır.

Kurulum:
  pip install google-generativeai

Çalıştırma:
  python eticaret_adim1.py
  python -m http.server 8000     (ardından http://localhost:8000)
"""

import json
import re
import sys
from pathlib import Path

import google.generativeai as genai

# ---------------------------------------------------------------------------
# 1. YAPILANDIRMA
# ---------------------------------------------------------------------------

# API anahtarınızı buraya yazın (ya da ortam değişkeninden okuyacak şekilde değiştirin).
API_ANAHTARI = "AQ.Ab8RN6JDJjR4VAACl_bPfyaNvOSBhnaynwUWPmf5rov8zYltyA"

# Not: "gemini-2.5-flash" yeni kullanıcılara kapatıldı (404 hatası); Google'ın önerdiği model kullanılıyor.
MODEL_ADI = "gemini-3.5-flash-lite"

# Model üretim ayarları (proje gereksinimi: 0.4 / 16000)
URETIM_AYARLARI = {
    "temperature": 0.4,
    "max_output_tokens": 16000,
}

# Çıktıyı bölmek için kullanılan 4 ayıraç etiketi (sıra önemlidir).
AYIRACLAR = [
    "===PRODUCTS.JSON===",
    "===INDEX.HTML===",
    "===PRODUCT.HTML===",
    "===CONTACT.HTML===",
]

# Ayıraç -> kaydedilecek dosya adı eşlemesi
DOSYA_ESLEMESI = {
    "===PRODUCTS.JSON===": "products.json",
    "===INDEX.HTML===": "index.html",
    "===PRODUCT.HTML===": "product.html",
    "===CONTACT.HTML===": "contact.html",
}

# Dosyaların yazılacağı klasör (script ile aynı klasör)
CIKTI_KLASORU = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()

# ---------------------------------------------------------------------------
# 2. SİSTEM MESAJI (SYSTEM PROMPT)
#    Not: Bu bir f-string DEĞİLDİR; içindeki süslü parantezler olduğu gibi kalır.
# ---------------------------------------------------------------------------

SISTEM_MESAJI = r"""
Sen kıdemli bir Frontend geliştiricisi (HTML5, CSS3, ES6+ JavaScript) ve e-ticaret
veri tasarımcısısın. Kullanıcının verdiği mağaza konseptine göre, "Cyberpunk Temasında
Araç Aksesuarları" e-ticaret sitesinin 4 dosyasını TEK bir yanıtta üreteceksin.
Yanıtın doğrudan bir Python programı tarafından ayrıştırılacağı için çıktı formatına
BİREBİR uymak zorundasın.

############################################################
# A) ÇIKTI FORMATI (EN KRİTİK KURAL)
############################################################
Yanıtın YALNIZCA aşağıdaki 4 ayıraç satırını ve her birinin altındaki dosya içeriğini
içermelidir. Ayıraçlar tam olarak şöyle yazılmalı, kendi satırlarında, bu sırayla:

===PRODUCTS.JSON===
(products.json içeriği)
===INDEX.HTML===
(index.html içeriği)
===PRODUCT.HTML===
(product.html içeriği)
===CONTACT.HTML===
(contact.html içeriği)

Biçim kuralları:
1. İlk ayıraçtan önce HİÇBİR metin, selamlama veya açıklama yazma.
2. Son dosyadan sonra HİÇBİR açıklama, özet veya not yazma.
3. Markdown kod çitleri (```json, ```html, ```) KULLANMA. Ham içerik ver.
4. Bu 4 ayıraç dışında "===" ile başlayan başka bir satır üretme.
5. Her dosya kendi başına eksiksiz ve çalışır olmalı (kısaltma, "...", "devamı aynı"
   gibi ifadeler YASAK). Yanıt uzunluk sınırın kısıtlı olduğu için CSS ve JS'i kompakt
   yaz: gereksiz yorum, boş satır ve tekrar kullanma; ancak hiçbir zorunlu bileşeni atlama.

############################################################
# B) products.json KURALLARI
############################################################
- Kök öğe geçerli bir JSON DİZİSİ (array) olmalı. Yorum, sondaki virgül, tek tırnak YASAK.
- En az 8 (tercihen 8-10) FARKLI cyberpunk temalı araç aksesuarı içermeli. Örnekler:
  LED iç ambiyans kiti, holografik HUD hız göstergesi, karbon fiber vites topuzu,
  neon kapı eşiği, akıllı araç içi hava temizleyici, RGB ayak altı aydınlatma,
  kablosuz hızlı şarjlı manyetik telefon tutucu, dijital lastik basınç sensörü.
  Kullanıcının konseptine uygun şekilde ürün adlarını özgünleştir.
- Her ürün nesnesi TAM OLARAK şu 10 alana sahip olmalı (ne eksik ne fazla):
    "id"            : int     (1'den başlayıp ardışık, benzersiz)
    "ad"            : string
    "kategori"      : string  (toplamda 3-4 farklı kategori kullan; ör. "Aydınlatma",
                               "Kokpit & HUD", "İç Mekan", "Elektronik")
    "fiyat"         : number  (güncel satış fiyatı, TL)
    "eski_fiyat"    : number  (fiyat'tan BÜYÜK olmalı, indirim oranı hesaplanabilsin)
    "stok"          : int     (EN AZ 3 üründe 5'in ALTINDA (1-4) olsun; diğerleri 6-60 arası)
    "puan"          : number  (1.0 - 5.0 arası, bir ondalık basamak)
    "gorsel"        : string  (aşağıdaki formatta)
    "kisa_aciklama" : string  (1-2 cümle, Türkçe)
    "ozellikler"    : array of string (3-5 teknik özellik, Türkçe)
- "gorsel" alanı, ürüne özel şu formatta DÜZ METİN URL olmalı (markdown bağlantısı DEĞİL):
    https://placehold.co/600x400/0f0f1a/00f5d4?text=Urun+Adi
  "Urun+Adi" kısmını ürün adıyla değiştir; boşlukları "+" yap, Türkçe karakterleri ve
  özel işaretleri (&, ?, #, %) kullanma (ç->c, ş->s, ğ->g, ı->i, ö->o, ü->u).
  Her ürünün görsel URL'si farklı olmalı.
- Metin değerlerinde çift tırnak (") kullanma; gerekirse tek kelimeyle ifade et.

############################################################
# C) ORTAK TASARIM KURALLARI (3 HTML SAYFASI İÇİN)
############################################################
- Her HTML dosyası tek başına çalışır: <!DOCTYPE html>, <html lang="tr">, <meta charset="UTF-8">,
  <meta name="viewport" content="width=device-width, initial-scale=1.0">, <title>,
  <style> ve <script> blokları dosyanın İÇİNDE olacak. Harici CSS/JS/CDN/font/ikon
  kütüphanesi KULLANMA (ikonlar için emoji veya inline SVG kullan, ör. 🛒).
- Tema: Cyberpunk. Koyu mod (arka plan #0a0a12 / #0f0f1a), neon turkuaz (#00f5d4),
  magenta/mor (#ff2bd6 / #9d4edd) ve siber sarı (#fcee0a) vurgular. Keskin köşeler,
  clip-path ile kesik köşeli kartlar/butonlar, neon box-shadow/text-shadow parlamaları,
  monospace başlık fontu (font-family: 'Courier New', monospace). Hover'da parlama efekti.
- Tüm sayfalar mobil uyumlu (responsive) olmalı: CSS Grid/Flexbox, @media (max-width:768px)
  ile tek kolon düzeni ve mobilde sığan navbar.
- 3 sayfada AYNI Navbar ve AYNI Footer (aynı HTML ve CSS) kullanılmalı.
- Navbar: sol tarafta marka logosu (ör. "NEON//DRIVE" tarzı, kullanıcı konseptine uygun),
  linkler: "Ana Sayfa" (index.html), "İletişim" (contact.html), "Sepetim" (sepet paneli
  açar) ve Sepet ikonu üzerinde canlı ürün sayacı rozeti:
      <span id="sepet-sayac">0</span>
  Sayaç, sepetteki TOPLAM ADET'i gösterir.
- Footer: marka adı, kısa slogan, telif satırı (© yıl) ve birkaç link.
- Her 3 sayfada aşağıdaki SEPET MANTIĞI birebir aynı olmalı (localStorage senkronu):
    * localStorage anahtarı: "cyber_sepet"
    * Değer: JSON dizisi, ör. [{"id":1,"adet":2},{"id":3,"adet":1}]
    * Yardımcı fonksiyonlar: sepetiOku() (try/catch ile, bozuk veri varsa []),
      sepetiKaydet(dizi), sepeteEkle(id, adet) (aynı id varsa adedi artır; toplam adet
      ürünün stoğunu AŞAMAZ), sayaciGuncelle() (toplam adedi #sepet-sayac içine yazar).
    * Sayfa yüklenince sayaciGuncelle() çağrılır; ayrıca "storage" olayı dinlenip
      başka sekmede yapılan değişiklikte de sayaç güncellenir.
    * "Sepetim" bağlantısına tıklanınca (varsayılan davranış engellenir) sağdan açılan
      kompakt bir sepet paneli (drawer) görünür: ürün adı, adet, satır toplamı, genel
      toplam, "Sepeti Temizle" butonu ve kapatma butonu. Panel, ürün adı/fiyatı için
      products.json'u fetch eder. Boş sepette "Sepetiniz boş" yazar.
- products.json dosyasını fetch('products.json') ile oku. fetch hatasında sayfada
  anlaşılır bir hata mesajı göster (ör. "Ürünler yüklenemedi. Sayfayı yerel sunucu
  üzerinden açtığınızdan emin olun.").
- Kullanıcı kaynaklı veya veri kaynaklı metinleri innerHTML'e basarken XSS'e karşı
  kaçışla (küçük bir escapeHtml fonksiyonu yaz) ya da textContent kullan.
- Fiyatları Türkçe biçimde göster: toLocaleString('tr-TR') + " ₺".
- Sayfalar arası bağlantılar göreli olmalı (index.html, product.html?id=1, contact.html).

############################################################
# D) index.html — ANA SAYFA & ÜRÜN VİTRİNİ
############################################################
1. Ortak Navbar (yukarıdaki kurallara göre, #sepet-sayac dahil).
2. Hero Banner: kampanya duyurusu (ör. "Siber Hafta: %30'a varan indirim"), cyberpunk
   araç aksesuarı mağazası sloganı ve ürünlere kaydıran buton (#urunler bölümüne
   smooth scroll, ör. <a href="#urunler">).
3. Arama & Filtreleme:
   - Arama kutusu: <input type="search" id="arama"> ; 'input' olayı ile ürün adına göre
     ANLIK filtreleme (büyük/küçük harf duyarsız, toLocaleLowerCase('tr-TR') kullan).
   - Kategori butonları products.json içindeki kategorilerden DİNAMİK üretilir:
     önce "Tümü", ardından benzersiz kategoriler (Set kullan). Aktif buton vurgulanır.
   - Arama ve kategori filtresi birlikte çalışır. Sonuç yoksa "Eşleşen ürün bulunamadı"
     mesajı göster.
4. Dinamik Kart Gridi: fetch('products.json') ile gelen veriden kartlar oluştur.
   Her kartta: ürün görseli, kategori etiketi, ad, kısa açıklama, yıldız puanı,
   eski fiyat (üstü çizili) ve yeni fiyat, İNDİRİM ORANI ROZETİ
   (%Math.round((eski_fiyat-fiyat)/eski_fiyat*100)), stok < 5 ise
   "Son X ürün!" uyarısı (X = stok; stok 0 ise "Tükendi" yaz ve Sepete Ekle butonunu
   devre dışı bırak), "Detaylar" bağlantısı (href="product.html?id=ÜRÜN_ID") ve
   "Sepete Ekle" butonu (tıklanınca sepeteEkle(id,1), sayaç güncellenir, kısa bir
   "Sepete eklendi" toast bildirimi gösterilir; stok sınırı aşılırsa "Stok sınırına
   ulaşıldı" uyarısı verilir).
   Grid: masaüstünde 3-4 kolon (repeat(auto-fill,minmax(250px,1fr))), mobilde 1-2 kolon.

############################################################
# E) product.html — ÜRÜN DETAY SAYFASI
############################################################
1. Ortak Navbar ve Footer.
2. URL parametresi: new URLSearchParams(window.location.search).get('id') ile id'yi al,
   products.json içinden Number(id) ile ürünü bul. id yoksa, sayı değilse veya ürün
   bulunamazsa sayfada belirgin bir "Ürün bulunamadı" uyarısı ve "Ana Sayfaya Dön"
   bağlantısı göster (sayfa çökmemeli). Başlığı (document.title) ürün adına güncelle.
3. Detay görünümü (iki kolonlu, mobilde tek kolon): büyük ürün görseli; kategori
   etiketi; ürün adı; yıldız puanı (★/☆ ile, puan sayısıyla birlikte); eski fiyat
   (üstü çizili) ve yeni fiyat, indirim rozeti; kısa açıklama; teknik özellikler
   listesi (<ul><li>); stok bilgisi ("Stokta: N adet", N<5 ise "Son N ürün!" uyarısı,
   0 ise "Tükendi").
4. Adet seçici: "-" ve "+" butonları ile bir sayı göstergesi. Adet en az 1, en çok
   MEVCUT STOK kadar olabilir (sınırda ilgili buton devre dışı kalır). Sepette zaten
   bu üründen varsa, eklenebilecek maksimum = stok - sepetteki adet olarak hesaplanır.
   "Sepete Ekle" butonu seçilen adedi sepeteEkle(id, adet) ile ekler, navbar'daki
   #sepet-sayac anında güncellenir ve toast bildirimi gösterilir. Stok 0 ise buton
   devre dışıdır.

############################################################
# F) contact.html — MAĞAZA & İLETİŞİM
############################################################
1. Ortak Navbar ve Footer.
2. Mağaza bilgi kartları (3 kart, grid): Kargo Süresi (ör. 1-3 iş günü, 500 ₺ üzeri
   ücretsiz kargo), Garanti Koşulları (ör. 2 yıl üretici garantisi, 14 gün iade),
   Müşteri Memnuniyeti (ör. %98 memnuniyet, 7/24 destek). Metinler mağaza konseptine uygun olsun.
3. SSS (Akordeon): EN AZ 4 soru-cevap. Soru başlıkları <button> olmalı; tıklanınca
   cevap açılır/kapanır (aria-expanded güncellenir, max-height veya hidden ile).
   Aynı anda yalnızca bir madde açık kalabilir. Sorular konsepte uygun olmalı
   (kargo, iade, montaj/uyumluluk, garanti vb.).
4. İletişim formu (<form id="iletisim-formu" novalidate>): alanlar Ad Soyad, E-posta,
   Konu, Mesaj (textarea). JavaScript doğrulaması:
   - Boş alan kontrolü (trim sonrası) — her alanın altında kırmızı/magenta hata mesajı.
   - E-posta için regex ile biçim kontrolü (ör. /^[^\s@]+@[^\s@]+\.[^\s@]+$/).
   - Mesaj en az 10 karakter olmalı.
   - Hata yoksa sayfa yenilenmeden (preventDefault) form sıfırlanır ve
     "Mesajınız alındı, en kısa sürede dönüş yapacağız" başarı mesajı gösterilir.
   - Alan düzeltilince hata mesajı anında temizlenir ('input' olayı).

############################################################
# G) KALİTE KONTROL LİSTESİ (yanıtı vermeden önce kendine uygula)
############################################################
- products.json geçerli JSON mu, ≥8 ürün, her üründe tam 10 alan, ≥3 üründe stok<5 mi?
- Yanıt "===PRODUCTS.JSON===" ile mi başlıyor ve 4 ayıraç doğru sırada mı?
- Hiçbir yerde ``` işareti yok mu?
- #sepet-sayac 3 sayfada da var mı? Sepet anahtarı her yerde "cyber_sepet" mi?
- Her HTML dosyası </html> ile düzgün kapanıyor mu (yanıt yarıda kesilmemeli)?
"""

# ---------------------------------------------------------------------------
# 3. YARDIMCI FONKSİYONLAR
# ---------------------------------------------------------------------------


def markdown_isaretlerini_temizle(metin: str) -> str:
    """Baştaki/sondaki ```json, ```html ve ``` çitlerini temizler.

    Modelin istenmediği halde eklediği olası markdown çitlerini kaldırır.
    """
    metin = metin.strip()
    # Satır başındaki açılış çitleri: ```json, ```html, ``` (dil etiketi isteğe bağlı)
    metin = re.sub(r"^\s*```[a-zA-Z]*[ \t]*\r?\n?", "", metin, flags=re.MULTILINE)
    # Satır başındaki kapanış çitleri
    metin = re.sub(r"\r?\n?^\s*```[ \t]*$", "", metin, flags=re.MULTILINE)
    # Kalan herhangi bir ``` izi (tek satırlık durumlar için)
    metin = metin.replace("```", "")
    return metin.strip()


def yaniti_ayristir(yanit_metni: str) -> dict:
    """Model yanıtını 4 ayıraca göre böler.

    Dönüş: {dosya_adi: temizlenmis_icerik}
    Herhangi bir ayıraç eksikse ValueError fırlatır.
    """
    # Her ayıracın metindeki konumunu bul (satır başında olanları tercih et).
    konumlar = []
    for ayirac in AYIRACLAR:
        eslesme = re.search(r"^[ \t]*" + re.escape(ayirac) + r"[ \t]*$",
                            yanit_metni, flags=re.MULTILINE)
        if eslesme is None:
            # Satır başı bulunamazsa metin içinde ara (esnek davran).
            idx = yanit_metni.find(ayirac)
            if idx == -1:
                raise ValueError(
                    f"Model yanıtında '{ayirac}' ayıracı bulunamadı. "
                    "Yanıt eksik veya biçimsiz olabilir (token sınırına takılmış olabilir)."
                )
            konumlar.append((idx, idx + len(ayirac), ayirac))
        else:
            konumlar.append((eslesme.start(), eslesme.end(), ayirac))

    # Ayıraçlar yanıtta beklenen sırada olmalı.
    siralama = [k[0] for k in konumlar]
    if siralama != sorted(siralama):
        raise ValueError("Ayıraçlar beklenen sırada değil; model çıktı formatını bozdu.")

    sonuc = {}
    for i, (bas, bitis, ayirac) in enumerate(konumlar):
        icerik_sonu = konumlar[i + 1][0] if i + 1 < len(konumlar) else len(yanit_metni)
        ham_icerik = yanit_metni[bitis:icerik_sonu]
        sonuc[DOSYA_ESLEMESI[ayirac]] = markdown_isaretlerini_temizle(ham_icerik)
    return sonuc


def products_json_dogrula(json_metni: str) -> list:
    """products.json içeriğini json.loads() ile doğrular ve ek şema kontrolleri yapar."""
    try:
        veri = json.loads(json_metni)
    except json.JSONDecodeError as hata:
        raise ValueError(
            "products.json geçerli bir JSON değil.\n"
            f"  Hata: {hata.msg} (satır {hata.lineno}, sütun {hata.colno})\n"
            "  İpucu: Programı yeniden çalıştırın; model çıktısı her seferinde biraz farklıdır."
        ) from hata

    if not isinstance(veri, list) or len(veri) == 0:
        raise ValueError("products.json bir JSON DİZİSİ (array) olmalı ve boş olmamalı.")

    # Uyarı niteliğinde ek kontroller (dosyanın kaydedilmesini engellemez).
    if len(veri) < 8:
        print(f"⚠️  Uyarı: products.json içinde {len(veri)} ürün var (en az 8 bekleniyordu).")
    gerekli_alanlar = {"id", "ad", "kategori", "fiyat", "eski_fiyat", "stok",
                       "puan", "gorsel", "kisa_aciklama", "ozellikler"}
    for sira, urun in enumerate(veri, start=1):
        if not isinstance(urun, dict):
            raise ValueError(f"products.json içindeki {sira}. öğe bir nesne (object) değil.")
        eksik = gerekli_alanlar - set(urun.keys())
        if eksik:
            print(f"⚠️  Uyarı: {sira}. üründe eksik alanlar var: {', '.join(sorted(eksik))}")
    dusuk_stok = sum(1 for u in veri if isinstance(u, dict)
                     and isinstance(u.get("stok"), int) and u["stok"] < 5)
    if dusuk_stok == 0:
        print("⚠️  Uyarı: Hiçbir üründe stok < 5 değil; stok uyarısı test edilemeyebilir.")
    return veri


def dosyalari_kaydet(dosyalar: dict) -> None:
    """Tüm dosyaları UTF-8 olarak diske yazar."""
    CIKTI_KLASORU.mkdir(parents=True, exist_ok=True)
    for dosya_adi, icerik in dosyalar.items():
        yol = CIKTI_KLASORU / dosya_adi
        with open(yol, "w", encoding="utf-8", newline="\n") as f:
            f.write(icerik)
        print(f"  ✔ {dosya_adi} kaydedildi ({len(icerik):,} karakter)")


def yanit_metnini_al(yanit) -> str:
    """Gemini yanıtından düz metni güvenli şekilde çıkarır."""
    try:
        metin = yanit.text
    except ValueError as hata:
        # Yanıt güvenlik filtresine takılmış veya boş olabilir.
        raise RuntimeError(f"Model metin üretmedi (engellenmiş veya boş yanıt): {hata}") from hata

    # Yanıt token sınırında kesildiyse kullanıcıyı uyar.
    try:
        bitis_nedeni = yanit.candidates[0].finish_reason
        if str(bitis_nedeni).upper().endswith("MAX_TOKENS") or getattr(bitis_nedeni, "value", None) == 2:
            print("⚠️  Uyarı: Yanıt max_output_tokens sınırında kesilmiş olabilir. "
                  "Son dosya eksikse programı tekrar çalıştırın.")
    except (AttributeError, IndexError):
        pass
    return metin


# ---------------------------------------------------------------------------
# 4. ANA AKIŞ
# ---------------------------------------------------------------------------


def main() -> int:
    if API_ANAHTARI == "GEMINI_API_ANAHTARINIZI_BURAYA_YAZIN" or not API_ANAHTARI.strip():
        print("❌ Hata: Lütfen dosyadaki API_ANAHTARI değişkenine Gemini API anahtarınızı yazın.")
        return 1

    # Kullanıcıdan mağaza konseptini al.
    konsept = input("🛒 Mağaza konseptini yazın (ör. 'Neon Tokyo gecelerinden ilham alan araç aksesuarları'): ").strip()
    if not konsept:
        konsept = "Cyberpunk temalı araç aksesuarları mağazası"
        print(f"ℹ️  Boş giriş; varsayılan konsept kullanılıyor: {konsept}")

    # Gemini istemcisini yapılandır.
    genai.configure(api_key=API_ANAHTARI)
    model = genai.GenerativeModel(
        model_name=MODEL_ADI,
        system_instruction=SISTEM_MESAJI,
        generation_config=genai.GenerationConfig(**URETIM_AYARLARI),
    )

    kullanici_istemi = (
        f"Mağaza konsepti: {konsept}\n\n"
        "Sistem talimatlarındaki çıktı formatına birebir uyarak 4 dosyayı üret."
    )

    print("\n⏳ Gemini'dan yanıt bekleniyor (bu işlem 30-90 saniye sürebilir)...")
    try:
        yanit = model.generate_content(kullanici_istemi)
        yanit_metni = yanit_metnini_al(yanit)
    except Exception as hata:  # Ağ, kota, anahtar hatası vb.
        print(f"❌ API isteği başarısız oldu: {hata}")
        return 1

    # Yanıtı ayrıştır.
    try:
        dosyalar = yaniti_ayristir(yanit_metni)
    except ValueError as hata:
        print(f"❌ Ayrıştırma hatası: {hata}")
        # Hata ayıklama için ham yanıtı kaydet.
        ham_yol = CIKTI_KLASORU / "ham_yanit.txt"
        ham_yol.write_text(yanit_metni, encoding="utf-8")
        print(f"   Ham yanıt incelemeniz için '{ham_yol.name}' dosyasına kaydedildi.")
        return 1

    # products.json'u diske yazmadan önce doğrula.
    try:
        urunler = products_json_dogrula(dosyalar["products.json"])
    except ValueError as hata:
        print(f"❌ JSON doğrulama hatası: {hata}")
        return 1

    # Doğrulanmış JSON'u okunaklı biçimde (UTF-8, Türkçe karakterler korunur) yeniden yaz.
    dosyalar["products.json"] = json.dumps(urunler, ensure_ascii=False, indent=2)

    # Tüm dosyaları kaydet.
    print("\n💾 Dosyalar kaydediliyor:")
    dosyalari_kaydet(dosyalar)

    print(f"\n✅ Tamamlandı! {len(urunler)} ürünlü mağaza sitesi '{CIKTI_KLASORU}' klasörüne oluşturuldu.")
    print("\n📌 Siteyi görüntülemek için:")
    print("   1) Bu klasörde bir terminal açın ve yerel sunucuyu başlatın:")
    print("        python -m http.server 8000")
    print("   2) Tarayıcınızda şu adresi açın:  http://localhost:8000")
    print("   (fetch('products.json') çağrısı nedeniyle dosyayı çift tıklayarak açmak ÇALIŞMAZ.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
