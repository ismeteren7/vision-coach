import threading
import cv2
import mediapipe as mp
import numpy as np
from collections import deque

KAMERA = 0
ISLEME_GENISLIK = 640       # MediaPipe'a verilen küçük kopyanın genişliği (hız için)
ASAGI_ESIK = 150            # dirsek açısı bunun üstündeyse kol "aşağıda" (düz)
YUKARI_ESIK = 60            # dirsek açısı bunun altındaysa kol "yukarıda" (bükülü)
GORUNURLUK_ESIK = 0.6
YUMUSATMA_KARE = 5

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


class BicepCurl:
    def __init__(self):
        self.pose = mp_pose.Pose(
            model_complexity=0,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.reset()

    def reset(self):
        # Her kol için ayrı hafıza
        self.kollar = {
            isim: {"noktalar": noktalar, "durum": None, "sayac": 0,
                   "gecmis": deque(maxlen=YUMUSATMA_KARE)}
            for isim, noktalar in KOLLAR.items()
        }

    def _kol_sifirla(self, kol):
        kol["durum"] = None
        kol["gecmis"].clear()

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

        if result.pose_landmarks:
            lm = result.pose_landmarks.landmark
            y_konum = 40
            gorunen_kol = 0

            for isim, kol in self.kollar.items():
                o, d, b = kol["noktalar"]
                gorunurluk = min(lm[o].visibility, lm[d].visibility, lm[b].visibility)

                if gorunurluk < GORUNURLUK_ESIK:
                    # Kol görünmüyor: saymayı atla, durumu sıfırla
                    self._kol_sifirla(kol)
                    yaz(frame, f"{isim}: GORUNMUYOR", 20, y_konum, 0.8, (0, 0, 255), 2, olcek)
                    y_konum += 40
                    continue

                gorunen_kol += 1

                # Piksel koordinatları (açı hesabı ekran oranından etkilenmesin)
                omuz = [lm[o].x * w, lm[o].y * h]
                dirsek = [lm[d].x * w, lm[d].y * h]
                bilek = [lm[b].x * w, lm[b].y * h]

                kol["gecmis"].append(calculate_angle(omuz, dirsek, bilek))
                aci = float(np.mean(kol["gecmis"]))   # titremeyi azaltır

                # Durum makinesi (her kol kendi durumunu kullanır)
                if aci > ASAGI_ESIK:
                    kol["durum"] = "ASAGI"
                if aci < YUKARI_ESIK and kol["durum"] == "ASAGI":
                    kol["durum"] = "YUKARI"
                    kol["sayac"] += 1

                yaz(frame, f"{isim}: {kol['sayac']}  aci:{int(aci)}  {kol['durum']}",
                    20, y_konum, 0.8, (0, 255, 0), 2, olcek)
                y_konum += 40

            if gorunen_kol < 2:
                uyari = "Kollarini tam goster!"

            mp_draw.draw_landmarks(frame, result.pose_landmarks, mp_pose.POSE_CONNECTIONS)
        else:
            for kol in self.kollar.values():
                self._kol_sifirla(kol)
            uyari = "Kimse bulunamadi"

        toplam = sum(kol["sayac"] for kol in self.kollar.values())
        yaz(frame, f"TOPLAM: {toplam}", 20, 120, 0.8, (0, 255, 255), 2, olcek)

        if uyari:
            yaz(frame, uyari, 20, 200, 1.0, (0, 0, 255), 3, olcek)

        bilgi = {
            "sayac_sag": self.kollar["SAG"]["sayac"],
            "sayac_sol": self.kollar["SOL"]["sayac"],
            "toplam": toplam,
            "uyari": uyari,
        }
        return frame, bilgi


def main():
    egzersiz = BicepCurl()
    cap = SonKare(KAMERA)

    if not cap.isOpened():
        print("Kamera acilamadi:", KAMERA)
        return

    cv2.namedWindow("Bicep Curl", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Bicep Curl", 960, 540)

    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break

        frame, _ = egzersiz.process(frame.copy())

        cv2.imshow("Bicep Curl", frame)
        tus = cv2.waitKey(1) & 0xFF
        if tus == ord("q"):
            break
        if tus == ord("r"):
            egzersiz.reset()

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()