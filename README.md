# Yapay Zekâ Destekli Kurumsal RAG Bilgi Sistemi

## Projenin Amacı

Kurgusal kurum **Orion Uzay ve Uydu Teknolojileri A.Ş.** için hazırlanmış personel, laboratuvar ve bilgi güvenliği yönetmeliğini (`kurum_belgesi.txt`) sorgulayan basit bir RAG (Retrieval-Augmented Generation) uygulamasıdır.

Sistem şu adımlarla çalışır:

1. Belge satır satır parçalara (chunk) ayrılır.
2. Kullanıcının sorusu, kelime eşleşmesine dayalı bir benzerlik puanıyla her parçaya karşı puanlanır.
3. En ilgili en fazla 3 parça seçilir.
4. Yalnızca bu parçalar ve soru Gemini'ye gönderilir. Model sadece bu bağlama göre cevap verir.
5. Belgede cevap yoksa model şu cevabı verir: `Bu bilgi kurum belgesinde bulunmamaktadır.`
6. Her soru ve cevap `rag_log.txt` dosyasına tarih/saat ile kaydedilir.

## Dosyalar

| Dosya | Açıklama |
|---|---|
| `rag_sistemi.py` | Ana program |
| `kurum_belgesi.txt` | Kurum yönetmeliği (21 madde) |
| `requirements.txt` | Gerekli Python kütüphaneleri |
| `.env.example` | API anahtarı şablonu |
| `rag_log.txt` | Program çalışınca otomatik oluşur (soru-cevap kaydı) |

## Kullanılan Teknolojiler

- **Python:** 3.9 veya üzeri
- **google-genai:** 1.0.0 veya üzeri (Gemini API istemcisi, `from google import genai`)
- **python-dotenv:** 1.0.0 veya üzeri (`.env` dosyasından API anahtarını okur)
- **Gemini modeli:** `gemini-2.5-flash` (`temperature=0`)

Kurulu sürümleri görmek için: `pip show google-genai python-dotenv`

## `.env` Dosyasını Oluşturma

API anahtarı koda yazılmaz, `.env` dosyasından okunur.

1. [Google AI Studio](https://aistudio.google.com/apikey) sayfasından bir Gemini API anahtarı alın.
2. `.env.example` dosyasını `.env` adıyla kopyalayın:
   - Windows (PowerShell): `copy .env.example .env`
   - macOS / Linux: `cp .env.example .env`
3. `.env` dosyasını açıp anahtarınızı yazın:
   ```
   GEMINI_API_KEY=sizin_anahtariniz
   ```
4. `.env` dosyasını kimseyle paylaşmayın ve ödev teslimine eklemeyin.

## Adım Adım Çalıştırma

1. Tüm dosyaları aynı klasöre koyun ve terminalde o klasöre geçin:
   ```
   cd proje_klasoru_yolu
   ```
2. (İsteğe bağlı) Sanal ortam oluşturun:
   ```
   python -m venv venv
   venv\Scripts\activate        # Windows
   source venv/bin/activate     # macOS / Linux
   ```
3. Kütüphaneleri kurun:
   ```
   pip install -r requirements.txt
   ```
4. `.env` dosyasını yukarıdaki gibi oluşturun.
5. Programı başlatın:
   ```
   python rag_sistemi.py
   ```
6. `Sorunuz:` satırına sorunuzu yazın. Çıkmak için `q` yazın.

Her sorguda ekranda sistem başlığı, soru, toplam parça sayısı, bulunan parçalar (numara ve benzerlik puanıyla) ve Gemini'nin cevabı gösterilir.

## Test Soruları

### Belge İçi (5 soru)

| # | Soru | Beklenen cevap | İlgili madde |
|---|---|---|---|
| 1 | Fırlatma dönemindeki fazla mesai ücreti normal saatlik ücretin yüzde kaçı oranında ödenir? | Yüzde 150 | Madde 3 |
| 2 | Şifreler kaç karakter olmalı ve kaç günde bir değiştirilmelidir? | En az 14 karakter, 90 günde bir | Madde 11 |
| 3 | Kurum cihazı kaybolursa ne kadar süre içinde bildirilmelidir? | En geç 1 saat içinde Bilgi Güvenliği Ofisine | Madde 13 |
| 4 | Hangi ekipler uzaktan çalışabilir? | Yazılım ve veri analizi ekipleri, haftada en fazla 2 gün | Madde 9 |
| 5 | Sağlık raporu kaç iş günü içinde İnsan Kaynakları birimine iletilmelidir? | En geç 2 iş günü içinde | Madde 8 |

### Belge Dışı (3 soru)

Üçünde de beklenen cevap birebir: `Bu bilgi kurum belgesinde bulunmamaktadır.`

| # | Soru |
|---|---|
| 1 | Şirketin kantininde bugün hangi yemek çıkıyor? |
| 2 | Orion'un yeni uydusu hangi yörüngeye gönderilecek? |
| 3 | Çalışanlara yıllık ne kadar maaş zammı yapılır? |

Not: 1. soruda hiç ilgili parça bulunmaz ve Gemini'ye gidilmeden sabit cevap döner. 2. ve 3. sorularda zayıf eşleşen parçalar bağlam olarak gönderilir. Model sistem kuralı gereği aynı cevabı vermelidir.

## Hata Yönetimi

Program şu durumlarda çökmek yerine anlaşılır bir mesaj gösterir:

- Belge dosyası bulunamadı veya UTF-8 olarak okunamadı
- `google-genai` kütüphanesi kurulu değil
- `GEMINI_API_KEY` eksik veya geçersiz
- API kotası doldu ya da bağlantı hatası oluştu
- Log dosyasına yazılamadı
