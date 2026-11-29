import threading
import cv2
import mediapipe as mp
import math
import time
import statistics

try:
    import winsound          # sadece Windows'ta var
except ImportError:
    winsound = None

KAMERA = 0
ISLEME_GENISLIK = 640        # MediaPipe'a verilen küçük kopyanın genişliği (hız için)

SURE_LIMITI = 2              # göz kaç saniye kapalı kalırsa alarm
YUZ_YOK_SURESI = 2           # yüz kaç saniye görünmezse alarm
ALARM_ARALIGI = 0.8          # iki alarm arasındaki süre (saniye)

KALIBRASYON_SURESI = 3
VARSAYILAN_ESIK = 0.23       # kalibrasyon bitene kadar yedek değer
MIN_ACIK_ORAN = 0.25         # kalibrasyonda açık göz oranı bunun altındaysa reddet
ESIK_ALT, ESIK_UST = 0.17, 0.25   # hesaplanan eşik bu aralığa sıkıştırılır

mp_face = mp.solutions.face_mesh


def mesafe(a, b, w, h):
    """İki yüz noktası arasındaki mesafe (piksel cinsinden)."""
    return math.hypot((a.x - b.x) * w, (a.y - b.y) * h)


def yaz(frame, metin, x, y, boyut, renk, kalinlik, olcek):
    """Yazıyı kare boyutuna göre ölçekleyerek çizer."""
    cv2.putText(frame, metin, (int(x * olcek), int(y * olcek)),
                cv2.FONT_HERSHEY_SIMPLEX, boyut * olcek, renk,
                max(1, int(round(kalinlik * olcek))))


def bip_cal():
    """Bip sesini arka planda çalar (sadece Windows)."""
    if winsound is not None:
        threading.Thread(target=winsound.Beep, args=(1000, 300), daemon=True).start()


class SonKare:
    """Kameradan sürekli okur, sadece en son kareyi saklar (gecikmeyi önler)."""
    def __init__(self, kaynak):
        self.cap = cv2.VideoCapture(kaynak)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.ok, self.frame = self.cap.read()
        self.calisiyor = True
        threading.Thread(target=self._oku, daemon=True).start()

    def _oku(self):
        while self.calisiyor:
            ok, frame = self.cap.read()
            if not ok:
                self.ok = False
                break
            self.frame, self.ok = frame, True

    def isOpened(self):
        return self.cap.isOpened()

    def read(self):
        return self.ok, self.frame

    def release(self):
        self.calisiyor = False
        self.cap.release()


class UykuDedektoru:
    def __init__(self, ses=True):
        self.ses = ses
        self.face = mp_face.FaceMesh(max_num_faces=1)
        self.reset()

    def reset(self):
        """Tüm hafızayı sıfırlar, kalibrasyon baştan başlar."""
        self.esik = VARSAYILAN_ESIK
        self.kapali_baslangic = None      # göz kapanınca kronometrenin başladığı saat
        self.yuz_yok_baslangic = None     # yüz kaybolunca başlayan kronometre
        self.son_alarm = 0                # son alarmın saati
        self.kalibre_edildi = False
        self.kalibrasyon_baslangic = None
        self.kalibrasyon_olcumleri = []
        self.uyari_bitis = 0              # "yeterince açık değil" yazısının son görüneceği an

    def _alarm_zamani_mi(self):
        """Son alarmdan yeterli süre geçtiyse True döndürür ve saati günceller."""
        if time.time() - self.son_alarm > ALARM_ARALIGI:
            self.son_alarm = time.time()
            if self.ses:
                bip_cal()
            return True
        return False

    def _goz_orani(self, lm, w, h):
        sol = mesafe(lm[159], lm[145], w, h) / mesafe(lm[33], lm[133], w, h)
        sag = mesafe(lm[386], lm[374], w, h) / mesafe(lm[263], lm[362], w, h)
        return (sol + sag) / 2

    def process(self, frame):
        """BGR kare alır; (işlenmiş kare, bilgi sözlüğü) döndürür.
        MediaPipe küçük kopyada çalışır, çizim orijinal karede yapılır."""
        h, w = frame.shape[:2]
        olcek = max(w / 1280.0, 0.6)

        oran_k = ISLEME_GENISLIK / w
        kucuk = cv2.resize(frame, (ISLEME_GENISLIK, int(h * oran_k)))
        rgb = cv2.cvtColor(kucuk, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        result = self.face.process(rgb)

        durum = "NORMAL"
        oran = None
        alarm = False
        uyari = None

        if result.multi_face_landmarks:
            self.yuz_yok_baslangic = None
            lm = result.multi_face_landmarks[0].landmark
            oran = self._goz_orani(lm, w, h)

            # ---------- Kalibrasyon ----------
            if not self.kalibre_edildi:
                if self.kalibrasyon_baslangic is None:
                    self.kalibrasyon_baslangic = time.time()

                self.kalibrasyon_olcumleri.append(oran)
                kalan = KALIBRASYON_SURESI - (time.time() - self.kalibrasyon_baslangic)

                if kalan > 0:
                    yaz(frame, f"Gozlerini ac: {kalan:.0f}", 20, 60, 1.2, (0, 255, 255), 3, olcek)
                    if time.time() < self.uyari_bitis:
                        yaz(frame, "Gozler yeterince acik degil!", 20, 110, 1.0, (0, 0, 255), 3, olcek)
                    bilgi = {"durum": "KALIBRASYON", "oran": oran, "esik": self.esik,
                             "alarm": False, "uyari": "Gozlerini ac"}
                    return frame, bilgi

                medyan = statistics.median(self.kalibrasyon_olcumleri)
                if medyan < MIN_ACIK_ORAN:
                    # Kalibrasyon geçersiz: baştan başla, uyarıyı 2 sn göster
                    self.kalibrasyon_baslangic = None
                    self.kalibrasyon_olcumleri = []
                    self.uyari_bitis = time.time() + 2
                    bilgi = {"durum": "KALIBRASYON", "oran": oran, "esik": self.esik,
                             "alarm": False, "uyari": "Gozler yeterince acik degil"}
                    return frame, bilgi

                self.esik = max(ESIK_ALT, min(medyan * 0.75, ESIK_UST))
                self.kalibre_edildi = True

            # ---------- Normal çalışma ----------
            yaz(frame, f"Oran: {oran:.2f}", 20, 60, 1.2, (0, 255, 0), 3, olcek)

            if oran < self.esik:
                if self.kapali_baslangic is None:
                    self.kapali_baslangic = time.time()
                gecen = time.time() - self.kapali_baslangic
                yaz(frame, f"Sure: {gecen:.1f}", 20, 200, 1.0, (255, 255, 0), 2, olcek)

                if gecen > SURE_LIMITI:
                    durum = "GOZ_KAPALI"
                    uyari = "UYAN!"
                    yaz(frame, uyari, 20, 130, 2.0, (0, 0, 255), 4, olcek)
                    alarm = self._alarm_zamani_mi()
            else:
                self.kapali_baslangic = None

        else:
            self.kapali_baslangic = None

            if self.yuz_yok_baslangic is None:
                self.yuz_yok_baslangic = time.time()

            if time.time() - self.yuz_yok_baslangic > YUZ_YOK_SURESI:
                durum = "YUZ_YOK"
                uyari = "YUZ GORUNMUYOR!"
                yaz(frame, uyari, 20, 130, 2.0, (0, 0, 255), 4, olcek)
                alarm = self._alarm_zamani_mi()

            if not self.kalibre_edildi:
                self.kalibrasyon_baslangic = None
                self.kalibrasyon_olcumleri = []

        yaz(frame, f"Esik: {self.esik:.2f}", 20, 260, 1.0, (0, 255, 255), 3, olcek)

        bilgi = {"durum": durum, "oran": oran, "esik": self.esik,
                 "alarm": alarm, "uyari": uyari}
        return frame, bilgi


def main():
    dedektor = UykuDedektoru(ses=True)
    cap = SonKare(KAMERA)

    if not cap.isOpened():
        print("Kamera acilamadi:", KAMERA)
        return

    cv2.namedWindow("Drowsiness Detector", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Drowsiness Detector", 960, 540)

    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break

        frame, _ = dedektor.process(frame.copy())

        cv2.imshow("Drowsiness Detector", frame)
        tus = cv2.waitKey(1) & 0xFF
        if tus == ord("q"):
            break
        if tus == ord("r"):      # r: kalibrasyonu yeniden başlat
            dedektor.reset()

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()