# Vision Coach

Kamera görüntüsünden egzersiz tekrarlarını sayan, kol formunu kontrol eden ve yorgunluğu izleyen bilgisayarla görü projesi. Python, OpenCV ve MediaPipe ile yazıldı. Yerel çalıştırıldığında görüntü bilgisayarınızda işlenir ve kaydedilmez.

> Bu proje bir öğrenme prototipidir. Güvenlik ya da sağlık amaçlı bir ürün değildir, araç kullanırken güvenilmemelidir.

## Modüller

| Modül | Dosya | Ne yapar | Kamera konumu |
|---|---|---|---|
| Bicep curl | `bicep_curl.py` | Sol ve sağ kolu ayrı sayar, kol kadrajda değilse saymaz ve uyarır | Karşıdan, iki kol da görünür |
| Omuz press | `shoulder_press.py` | Tekrar sayar, ilerleme çubuğu gösterir, kollar eşit itilmiyorsa uyarır | Karşıdan, kollar ve omuzlar görünür |
| Uyku dedektörü | `drowsiness_detector.py` | Gözler 2 saniyeden uzun kapalı kalırsa ya da yüz 2 saniyeden uzun görünmezse alarm verir | Yüz kameraya dönük |

## Çalışma mantığı

Üç modül de aynı iskeleti kullanır: kareyi al, MediaPipe ile noktaları bul, ölçümü hesapla, duruma göre karar ver, ekrana yaz.

> Aşağıdaki GIF'ler **çizimle hazırlanmış illüstrasyonlardır**, gerçek ekran kaydı değildir. Programın mantığını anlatmak için kullanılmıştır.

### Bicep curl
![Bicep curl](docs/bicep_curl_illustrasyon.gif)

Omuz, dirsek ve bilek noktalarından dirsek açısı hesaplanır. Basit bir durum makinesi çalışır: açı 150°'nin üstündeyse kol `ASAGI`, açı 60°'nin altına inerse ve kol daha önce `ASAGI` idiyse `YUKARI` olur ve sayaç bir artar. Böylece her tekrar yalnızca bir kez sayılır. Üç noktadan biri kadrajda görünmüyorsa (MediaPipe `visibility` değeri 0.6'nın altında) o kol sayılmaz ve durumu sıfırlanır; kol kadraja geri dönünce yanlışlıkla tekrar sayılmaz.

### Omuz press
![Omuz press](docs/shoulder_press_illustrasyon.gif)

İki kolun dirsek açısı ortalaması alınır ve son birkaç karede yumuşatılır. Dirsekler omuz hizasında değilse (örneğin bicep curl yapılıyorsa) sayım yapılmaz. İki kol arasındaki açı farkı büyükse "Kollar esit itilmiyor" uyarısı çıkar.

### Uyku dedektörü
![Uyku dedektörü](docs/drowsiness_illustrasyon.gif)

Face Mesh ile göz kapaklarının noktaları bulunur ve göz açıklık oranı hesaplanır: dikey açıklık bölü yatay genişlik. Program ilk 3 saniyede açık gözün oranını ölçer (medyan) ve eşiği kişiye göre belirler. Oran eşiğin altında 2 saniyeden uzun kalırsa alarm verir. Süre kontrolü sayesinde normal göz kırpmaları alarm üretmez. Yüz 2 saniyeden uzun görünmezse (örneğin baş öne düştüğünde) ayrı bir uyarı verir.

## Kurulum

**Gereksinimler:** Python **3.11** ve çalışan bir kamera. Python 3.12 ve üstünde MediaPipe'ın bu projede kullanılan sürümü kurulamayabilir.

```bash
git clone https://github.com/ismeteren7/vision-coach.git
cd vision-coach

python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate

pip install -r requirements.txt
```

`requirements.txt` bütün paketlerin sürümlerini sabitler (örneğin `mediapipe==0.10.21`, `numpy==1.26.4`). Daha yeni MediaPipe sürümlerinde `mp.solutions` bulunmadığı için bu sürümler önemlidir.

## Arayüz (Streamlit)

Üç modül, tarayıcıda açılan tek bir arayüzde birleştirilmiştir. Komutu `app.py` ile aynı klasörde çalıştırın:

```bash
streamlit run app.py
```

1. Sol menüden modülü seçin: **Bicep Curl**, **Omuz Press** veya **Uyku Tespiti**.
2. **START** düğmesine basın ve tarayıcının kamera iznini verin.
3. Görüntünün üzerinde çizimler, altında sayaç, durum ve uyarı bilgileri görünür.
4. **Sıfırla** düğmesi sayacı sıfırlar (Uyku Tespiti'nde kalibrasyonu yeniden başlatır).

Notlar:

- Görüntü tarayıcıdan alınır (`streamlit-webrtc`). Bu yüzden arayüzde `KAMERA` ayarı kullanılmaz, tarayıcının seçtiği kamera kullanılır.
- Bağlantı kurulurken Google'ın herkese açık STUN sunucusu kullanılır. Uygulama yerel çalıştırıldığında kareler bilgisayarınızda işlenir.
- Uyku Tespiti'nde sesli alarm, uygulamanın çalıştığı bilgisayarda `winsound` ile çalınır (yalnızca Windows). Diğer sistemlerde yalnızca ekran uyarısı gösterilir.
- Kare işlenirken bir hata olursa arayüzde gösterilir.
- Yeni bir modül eklemek için sınıfın `reset()` ve `process(frame)` metodları olması ve `app.py` içindeki `EGZERSIZLER` sözlüğüne bir satır eklenmesi yeterlidir.

## Modülleri tek başına çalıştırma

Her modül kendi penceresinde de çalışır:

```bash
python bicep_curl.py
python shoulder_press.py
python drowsiness_detector.py
```

| Tuş | İşlev |
|---|---|
| `q` | Çıkış |
| `r` | Sayacı sıfırla (uyku dedektöründe kalibrasyonu yeniden başlat) |

### Kamera ayarı

Bu ayar yalnızca modülleri tek başına çalıştırırken geçerlidir. Her dosyanın başında `KAMERA = 0` yazar, yani varsayılan olarak bilgisayarın kamerası kullanılır. Kamera açılmazsa `1` deneyin.

Telefon kamerası için (Android) IP Webcam uygulamasını kurup aynı Wi-Fi ağında şunu yazın:

```python
KAMERA = "http://TELEFON_IP_ADRESI:8080/video"
```

## Ayarlar

Eşikler her dosyanın en üstünde sabit olarak durur.

| Sabit | Anlamı | Varsayılan |
|---|---|---|
| `ASAGI_ESIK` / `YUKARI_ESIK` | Tekrar sayma açıları | Bicep: 150 / 60 |
| `GORUNURLUK_ESIK` | Bir nokta bunun altında görünürse sayılmaz | 0.6 (bicep) |
| `SURE_LIMITI` | Göz kaç saniye kapalı kalırsa alarm | 2 |
| `YUZ_YOK_SURESI` | Yüz kaç saniye görünmezse alarm | 2 |
| `KALIBRASYON_SURESI` | Açık göz ölçüm süresi | 3 |

## Bilinen sınırlar

- **Işık ve kamera açısı** doğruluğu etkiler. Loş ışıkta nokta tespiti zayıflar.
- **Eşikler kişiye göre değişebilir.** Uyku dedektörü kalibrasyonla bunu kısmen çözer, açı eşikleri ise elle ayar gerektirebilir.
- **Aşağı bakmak** göz oranını düşürebilir ve yanlış alarma yol açabilir.
- **Sol/sağ etiketleri:** Kamera görüntüsü ayna gibi geliyorsa `SAG` ve `SOL` yazıları yer değiştirir.
- **Sesli alarm** `winsound` ile çalışır, yalnızca Windows'ta ses verir. Diğer sistemlerde program çalışır ama bip çalmaz.
- Tek bir ölçüme (göz oranı ya da dirsek açısı) dayanır. Gerçek ürünler birden fazla sinyali birleştirir.

## Kullanılan teknolojiler

Python, OpenCV, MediaPipe (Pose, Face Mesh), NumPy, Streamlit, streamlit-webrtc.

## Lisans

MIT Lisansı. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.
