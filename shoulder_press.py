import threading
import cv2
import mediapipe as mp
import numpy as np
from collections import deque

KAMERA = 0
ISLEME_GENISLIK = 640       # MediaPipe'a verilen küçük kopyanın genişliği (hız için)
ASAGI_ESIK = 100            # dirsek açısı bunun altındaysa "aşağı" pozisyon
YUKARI_ESIK = 160           # dirsek açısı bunun üstündeyse "yukarı" pozisyon
GORUNURLUK_ESIK = 0.5
YUMUSATMA_KARE = 5
ASIMETRI_ESIK = 30          # iki kol açısı arasındaki fark (derece)
DIRSEK_ESIK = 0.6           # dirsek, omuzun en fazla 0.6 üst-kol-uzunluğu altında olabilir
BILEK_ESIK = 1.0            # bilek, omuzun en az 1 üst-kol-uzunluğu üstüne çıkmalı


KOLLAR = {
    "SAG": (11, 13, 15),
    "SOL": (12, 14, 16),
}

mp_pose = mp.solutions.pose
mp_draw = mp.solutions.drawing_utils


def calculate_angle(a, b, c):
    a, b, c = np.array(a), np.array(b), np.array(c)
    radians = np.arctan2(c[1] - b[1], c[0] - b[0]) - np.arctan2(a[1] - b[1], a[0] - b[0])
    angle = abs(np.degrees(radians))
    return 360 - angle if angle > 180 else angle


def yaz(frame, metin, x, y, boyut, renk, kalinlik, olcek):
    """Yazıyı kare boyutuna göre ölçekleyerek çizer."""
    cv2.putText(frame, metin, (int(x * olcek), int(y * olcek)),
                cv2.FONT_HERSHEY_SIMPLEX, boyut * olcek, renk,
                max(1, int(round(kalinlik * olcek))))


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


class OmuzPress:
    def __init__(self):
        self.pose = mp_pose.Pose(
            model_complexity=0,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.reset()

    def reset(self):
        self.sayac = 0
        self.durum = None
        self.gecmis = deque(maxlen=YUMUSATMA_KARE)

    def _kol_verisi(self, lm, w, h):
        """Görünen kollar için (açı, görünürlük, bilek_üst, dirsek_alt) döndürür."""
        veriler = {}
        for isim, (o, d, b) in KOLLAR.items():
            gorunurluk = min(lm[o].visibility, lm[d].visibility, lm[b].visibility)
            if gorunurluk < GORUNURLUK_ESIK:
                continue
            omuz = [lm[o].x * w, lm[o].y * h]
            dirsek = [lm[d].x * w, lm[d].y * h]
            bilek = [lm[b].x * w, lm[b].y * h]
            aci = calculate_angle(omuz, dirsek, bilek)

            # Üst kol uzunluğuna göre normalize et (kameraya uzaklıktan bağımsız)
            uzunluk = max(np.hypot(dirsek[0] - omuz[0], dirsek[1] - omuz[1]), 1e-6)
            dirsek_alt = (dirsek[1] - omuz[1]) / uzunluk   # büyük = dirsek omuzun altında sarkıyor
            bilek_ust = (omuz[1] - bilek[1]) / uzunluk     # pozitif = bilek omuzdan yukarıda

            veriler[isim] = (aci, gorunurluk, bilek_ust, dirsek_alt)
        return veriler

    def process(self, frame):
        """BGR kare alır; (işlenmiş kare, bilgi sözlüğü) döndürür.
        MediaPipe küçük kopyada çalışır, çizim orijinal karede yapılır."""
        h, w = frame.shape[:2]
        olcek = max(w / 1280.0, 0.6)    # yazı boyutları kare genişliğine göre ayarlanır

        oran = ISLEME_GENISLIK / w
        kucuk = cv2.resize(frame, (ISLEME_GENISLIK, int(h * oran)))
        rgb = cv2.cvtColor(kucuk, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        result = self.pose.process(rgb)

        uyari = None
        aci = None

        if result.pose_landmarks:
            lm = result.pose_landmarks.landmark
            veriler = self._kol_verisi(lm, w, h)

            if veriler:
                acilar = [v[0] for v in veriler.values()]
                agirliklar = [v[1] for v in veriler.values()]
                ham_aci = float(np.average(acilar, weights=agirliklar))
                bilek_ust = float(np.average([v[2] for v in veriler.values()], weights=agirliklar))
                dirsek_alt = float(np.average([v[3] for v in veriler.values()], weights=agirliklar))
                fark = abs(acilar[0] - acilar[1]) if len(acilar) == 2 else 0.0

                self.gecmis.append(ham_aci)
                aci = float(np.mean(self.gecmis))

                # Durum makinesi
                if dirsek_alt > DIRSEK_ESIK:
                    # Dirsekler omuz hizasında değil: omuz press değil (ör. bicep curl)
                    self.durum = None
                    uyari = "Dirsekler omuz hizasinda degil"
                elif aci < ASAGI_ESIK:
                    self.durum = "ASAGI"
                elif aci > YUKARI_ESIK and bilek_ust > BILEK_ESIK and self.durum == "ASAGI":
                    self.durum = "YUKARI"
                    self.sayac += 1

                # Form kontrolü: iki kol eşit itilmiyor mu?
                if uyari is None and fark > ASIMETRI_ESIK:
                    uyari = "Kollar esit itilmiyor!"

                yaz(frame, f"kollar: {'+'.join(veriler.keys())}", 20, 40, 0.8, (255, 255, 0), 2, olcek)
                yaz(frame, f"aci: {int(aci)}", 20, 80, 0.8, (0, 255, 0), 2, olcek)
                yaz(frame, f"durum: {self.durum}", 20, 120, 0.8, (0, 255, 0), 2, olcek)

                # İlerleme çubuğu
                yuzde = float(np.interp(aci, [ASAGI_ESIK, YUKARI_ESIK], [0, 100]))
                bar_w, bar_h = int(25 * olcek), int(250 * olcek)
                x0, y0 = w - int(50 * olcek), int(60 * olcek)
                dolu = int(bar_h * yuzde / 100)
                cv2.rectangle(frame, (x0, y0), (x0 + bar_w, y0 + bar_h), (200, 200, 200), 2)
                cv2.rectangle(frame, (x0, y0 + bar_h - dolu), (x0 + bar_w, y0 + bar_h), (0, 255, 0), -1)
            else:
                self.gecmis.clear()
                self.durum = None
                uyari = "Kollarin gorunmuyor!"

            mp_draw.draw_landmarks(frame, result.pose_landmarks, mp_pose.POSE_CONNECTIONS)
        else:
            self.gecmis.clear()
            self.durum = None
            uyari = "Kimse bulunamadi"

        yaz(frame, f"SAYAC: {self.sayac}", 20, 170, 1.2, (0, 255, 255), 3, olcek)

        if uyari:
            yaz(frame, uyari, 20, 220, 1.0, (0, 0, 255), 3, olcek)

        return frame, {"sayac": self.sayac, "durum": self.durum, "aci": aci, "uyari": uyari}


def main():
    egzersiz = OmuzPress()
    cap = SonKare(KAMERA)

    if not cap.isOpened():
        print("Kamera acilamadi:", KAMERA)
        return

    cv2.namedWindow("Omuz Press", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Omuz Press", 960, 540)

    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break

        frame, _ = egzersiz.process(frame.copy())

        cv2.imshow("Omuz Press", frame)
        tus = cv2.waitKey(1) & 0xFF
        if tus == ord("q"):
            break
        if tus == ord("r"):
            egzersiz.reset()

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()