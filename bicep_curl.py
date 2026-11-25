import cv2
import mediapipe as mp
import numpy as np

KAMERA = 0

mp_pose = mp.solutions.pose
mp_draw = mp.solutions.drawing_utils

ASAGI_ESIK = 150
YUKARI_ESIK = 60

GORUNURLUK_ESIK = 0.6

def calculate_angle(a, b, c):
    a, b, c = np.array(a), np.array(b), np.array(c)
    radians = np.arctan2(c[1] - b[1], c[0] - b[0]) - np.arctan2(a[1] - b[1], a[0] - b[0])
    angle = abs(np.degrees(radians))
    return 360 - angle if angle > 180 else angle


pose = mp_pose.Pose()
cap = cv2.VideoCapture(KAMERA)

# Her kol için ayrı hafıza
kollar = {
    "SAG": {"noktalar": (11, 13, 15), "durum": None, "sayac": 0},
    "SOL": {"noktalar": (12, 14, 16), "durum": None, "sayac": 0},
}

toplam = 0

while True:
    ok, frame = cap.read()
    if not ok:
        break

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    result = pose.process(rgb)

    if result.pose_landmarks:
        lm = result.pose_landmarks.landmark
        y_konum = 40

        gorunen_kol = 0

        for isim, kol in kollar.items():
            o, d, b = kol["noktalar"]

            gorunurluk = min(lm[o].visibility, lm[d].visibility, lm[b].visibility)

            if gorunurluk < GORUNURLUK_ESIK:
                # Kol görünmüyor: saymayı atla, durumu sıfırla
                kol["durum"] = None
                cv2.putText(frame, f"{isim}: GORUNMUYOR", (20, y_konum),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
                y_konum += 40
                continue

            gorunen_kol += 1

            omuz = [lm[o].x, lm[o].y]
            dirsek = [lm[d].x, lm[d].y]
            bilek = [lm[b].x, lm[b].y]
            aci = calculate_angle(omuz, dirsek, bilek)

            # Durum makinesi (her kol kendi durumunu kullanır)
            if aci > ASAGI_ESIK:
                kol["durum"] = "ASAGI"
            if aci < YUKARI_ESIK and kol["durum"] == "ASAGI":
                kol["durum"] = "YUKARI"
                kol["sayac"] += 1

            cv2.putText(frame, f"{isim}: {kol['sayac']}  aci:{int(aci)}  {kol['durum']}",
                        (20, y_konum), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
            y_konum += 40

        if gorunen_kol < 2:
            cv2.putText(frame, "Kollarini tam goster!", (20, 200),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)

        toplam = kollar["SOL"]["sayac"] + kollar["SAG"]["sayac"]
        cv2.putText(frame, f"TOPLAM: {toplam}", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

        mp_draw.draw_landmarks(frame, result.pose_landmarks, mp_pose.POSE_CONNECTIONS)

    else:
        for kol in kollar.values():
            kol["durum"] = None

    cv2.imshow("Bicep Curl", frame)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()