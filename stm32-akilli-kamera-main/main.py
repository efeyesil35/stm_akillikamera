import cv2
import serial
import serial.tools.list_ports
from tinydb import TinyDB
from datetime import datetime
import pygame

# 0. Ses Sistemini Başlat (alarm.mp3)
pygame.mixer.init()
try:
    pygame.mixer.music.load("alarm.mp3")
    ses_hazir = True
    print("[BİLGİ] alarm.mp3 sesi başarıyla yüklendi!")
except Exception as e:
    ses_hazir = False
    print(f"[UYARI] alarm.mp3 yüklenemedi: {e}")

# 1. NoSQL Veritabanı Bağlantısı
db = TinyDB('veritabani.json', indent=4)
print("[BİLGİ] NoSQL Veritabanı (veritabani.json) hazır.")

# 2. Gerçek STM32 Bağlantısı (Yoksa Simülasyon Modu)
def stm32_baglan():
    ports = serial.tools.list_ports.comports()
    for port in ports:
        # Sadece gerçek STM32 / ST-Link donanım kimliğini kabul et (Hayalet COM3'leri atla)
        if port.vid == 0x0483 or "STM" in port.description or "STLink" in port.description:
            try:
                ser = serial.Serial(port.device, 115200, timeout=0.1)
                print(f"[BAĞLANDI] Gerçek STM32 bulundu: {port.device}")
                return ser
            except Exception as e:
                print(f"[HATA] {port.device} açılamadı: {e}")
    print("[BİLGİ] STM32 takılı değil -> SİMÜLASYON MODUNDA çalışılıyor.")
    return None

stm32 = stm32_baglan()
simulasyon_modu = (stm32 is None)

# 3. Kamera ve Hareket Algılama
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("[HATA] Bilgisayar kamerası açılamadı!")
    exit()

ret, ilk_kare = cap.read()
onceki_gri = cv2.cvtColor(ilk_kare, cv2.COLOR_BGR2GRAY)
onceki_gri = cv2.GaussianBlur(onceki_gri, (21, 21), 0)

print("\n--- SİSTEM BAŞLADI ---")
print("Çıkmak için 'q' | Manuel NoSQL kaydı için 's' tuşuna bas.\n")

son_led_durumu = None

while True:
    ret, frame = cap.read()
    if not ret:
        break

    gri = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gri = cv2.GaussianBlur(gri, (21, 21), 0)
    fark = cv2.absdiff(onceki_gri, gri)
    esik = cv2.threshold(fark, 25, 255, cv2.THRESH_BINARY)[1]
    hareket_miktari = int(cv2.countNonZero(esik))
    onceki_gri = gri

    hareket_var = hareket_miktari > 2500

    durum_metni = "HAREKET ALGILANDI" if hareket_var else "SABIT / BEKLEMEDE"
    renk = (0, 255, 0) if hareket_var else (0, 0, 255)
    cv2.putText(frame, f"Durum: {durum_metni}", (15, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.8, renk, 2)

    if simulasyon_modu:
        cv2.putText(frame, "MOD: SIMULASYON", (15, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

    karttan_kayit_istegi = False

    try:
        # Hareket Başladığında: LED YAK + SESİ ÇAL
        if hareket_var and son_led_durumu != "ON":
            if stm32:
                stm32.write(b'1')
            if ses_hazir and not pygame.mixer.music.get_busy():
                pygame.mixer.music.play(-1)
            print("[AKTİF] Hareket görüldü -> LED YANDI (Simüle) & Ses Çalıyor!" if simulasyon_modu else "[AKTİF] Hareket görüldü -> LED YANDI & Ses Çalıyor!")
            son_led_durumu = "ON"

        # Hareket Durduğunda: LED SÖNDÜR + SESİ DURDUR
        elif not hareket_var and son_led_durumu != "OFF":
            if stm32:
                stm32.write(b'0')
            if ses_hazir:
                pygame.mixer.music.stop()
            print("[BEKLEME] Ortam sakin -> LED SÖNDÜ (Simüle) & Ses Durdu." if simulasyon_modu else "[BEKLEME] Ortam sakin -> LED SÖNDÜ & Ses Durdu.")
            son_led_durumu = "OFF"

        # Gerçek STM32 bağlıysa Mavi Buton kontrolü
        if stm32 and stm32.in_waiting > 0:
            gelen = stm32.readline().decode('utf-8', errors='ignore').strip()
            if gelen == "B":
                karttan_kayit_istegi = True

    except (serial.SerialException, OSError):
        print("\n[UYARI] STM32 bağlantısı kesildi! Sistem durduruluyor...")
        break

    tus = cv2.waitKey(1) & 0xFF
    if tus == ord('s') or karttan_kayit_istegi:
        zaman = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        dosya_adi = f"kayit_{datetime.now().strftime('%H%M%S')}.jpg"
        cv2.imwrite(dosya_adi, frame)

        kayit = {
            "tarih_saat": zaman,
            "hareket_skoru": hareket_miktari,
            "led_durumu": "ACIK" if hareket_var else "KAPALI",
            "tetikleyici": "STM32_Mavi_Buton" if karttan_kayit_istegi else "Manuel_Test_Tusu",
            "goruntu_dosyasi": dosya_adi
        }
        db.insert(kayit)
        print(f"[NoSQL KAYIT] Veritabanına eklendi -> {kayit}")

    cv2.imshow("STM32 Akilli Kamera Sistemi (Cikis: Q | Kayit: S)", frame)

    if tus == ord('q'):
        break

if ses_hazir:
    pygame.mixer.music.stop()
if stm32:
    try:
        stm32.write(b'0')
        stm32.close()
    except:
        pass
cap.release()
cv2.destroyAllWindows()
print("\n[BİLGİ] Sistem kapatıldı. NoSQL toplam kayıt sayısı:", len(db.all()))



