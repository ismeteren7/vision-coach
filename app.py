import threading
import time
import traceback

import av
import streamlit as st
from streamlit_webrtc import VideoProcessorBase, WebRtcMode, webrtc_streamer

from bicep_curl import BicepCurl
from shoulder_press import OmuzPress
from drowsiness_detector import UykuDedektoru

# Yeni modül eklemek için: sınıfı import et ve buraya bir satır ekle.
# Sınıfın process(frame) -> (frame, bilgi_sozlugu) ve reset() metodları olmalı.
EGZERSIZLER = {
    "Bicep Curl": BicepCurl,
    "Omuz Press": OmuzPress,
    "Uyku Tespiti": lambda: UykuDedektoru(ses=True),
}

ACIKLAMALAR = {
    "Bicep Curl": "Kamerayı önden koy, iki kol ve dirsekler kadrajda olsun.",
    "Omuz Press": "Kamerayı önden koy, omuzlardan ellere kadar her şey kadrajda olsun.",
    "Uyku Tespiti": "Yüzün kadrajda olsun. Başlangıçta 3 saniye gözlerini açık tut (kalibrasyon). "
                    "Sıfırla düğmesi kalibrasyonu yeniden başlatır.",
}

# Bilgi sözlüğündeki anahtarların ekranda görünen adları
ETIKETLER = {
    "toplam": "Toplam",
    "sayac": "Sayaç",
    "sayac_sag": "Sağ kol",
    "sayac_sol": "Sol kol",
    "durum": "Durum",
    "oran": "Göz oranı",
    "esik": "Eşik",
}

ALARM_DURUMLARI = {"GOZ_KAPALI", "YUZ_YOK"}

st.set_page_config(page_title="AI Coach", page_icon="🏋️", layout="wide")
st.title("AI Coach")
st.caption("Kamera ile egzersiz sayacı, duruş analizi ve uyku dedektörü")

secim = st.sidebar.selectbox("Modül", list(EGZERSIZLER.keys()))
st.sidebar.info(ACIKLAMALAR.get(secim, ""))
sifirla_butonu = st.sidebar.button("Sıfırla")


def bicim(deger):
    if deger is None:
        return "-"
    if isinstance(deger, float):
        return f"{deger:.2f}"
    return deger


class EgzersizIsleyici(VideoProcessorBase):
    """Tarayıcıdan gelen her kareyi seçili modüle verir."""

    def __init__(self):
        self.kilit = threading.Lock()
        self.secili = None
        self.modeller = {}          # her modül bir kere oluşturulur, hafızası korunur
        self.sifirla_istegi = False
        self.bilgi = {}
        self.hata = None

    def ayarla(self, isim):
        with self.kilit:
            self.secili = isim

    def sifirla(self):
        with self.kilit:
            self.sifirla_istegi = True

    def recv(self, frame):
        img = frame.to_ndarray(format="bgr24")

        with self.kilit:
            isim = self.secili
            sifirla = self.sifirla_istegi
            self.sifirla_istegi = False

        if isim is not None:
            try:
                if isim not in self.modeller:
                    self.modeller[isim] = EGZERSIZLER[isim]()
                model = self.modeller[isim]
                if sifirla:
                    model.reset()
                img, self.bilgi = model.process(img)
                self.hata = None
            except Exception:
                hata = traceback.format_exc()
                if hata != self.hata:
                    print(hata)          # terminalde bir kere göster
                self.hata = hata

        return av.VideoFrame.from_ndarray(img, format="bgr24")


ctx = webrtc_streamer(
    key="ai-coach",
    mode=WebRtcMode.SENDRECV,
    video_processor_factory=EgzersizIsleyici,
    rtc_configuration={"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]},
    media_stream_constraints={"video": {"width": 640, "height": 480}, "audio": False},
    async_processing=True,
)

if ctx.video_processor:
    ctx.video_processor.ayarla(secim)
    if sifirla_butonu:
        ctx.video_processor.sifirla()

    yer = st.empty()
    while ctx.state.playing:
        if ctx.video_processor.hata:
            with yer.container():
                st.error("Kare işlenirken hata oluştu:")
                st.code(ctx.video_processor.hata)
            time.sleep(0.5)
            continue

        bilgi = ctx.video_processor.bilgi or {}
        gorunen = [(ETIKETLER[k], v) for k, v in bilgi.items() if k in ETIKETLER]

        with yer.container():
            if gorunen:
                sutunlar = st.columns(len(gorunen))
                for sutun, (etiket, deger) in zip(sutunlar, gorunen):
                    sutun.metric(etiket, bicim(deger))
            uyari = bilgi.get("uyari")
            if uyari:
                if bilgi.get("durum") in ALARM_DURUMLARI:
                    st.error(uyari)
                else:
                    st.warning(uyari)

        time.sleep(0.3)
else:
    st.info("Başlatmak için **START** düğmesine bas ve kamera iznini ver.")
