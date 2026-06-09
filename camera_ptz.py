import cv2
import time
import requests
import threading
import supervision as sv
from ultralytics import YOLO
from datetime import datetime
import json
import sys
import os
import tempfile
from dotenv import load_dotenv

load_dotenv()

# =========================
# TELEGRAM CONFIG
# =========================
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID   = os.getenv("CHAT_ID")

def send_telegram_message(text):
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            data={"chat_id": CHAT_ID, "text": text},
            timeout=10
        )
    except Exception as e:
        print(f"[{datetime.now()}] Telegram msg error: {e}")

def send_image_from_frame(frame, caption=""):
    """Envia un frame directamente desde memoria, sin guardar en disco."""
    try:
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
            data={"chat_id": CHAT_ID, "caption": caption},
            files={"photo": ("foto.jpg", buf.tobytes(), "image/jpeg")},
            timeout=10
        )
        print(f"[{datetime.now()}] Imagen enviada")
    except Exception as e:
        print(f"[{datetime.now()}] Telegram error imagen: {e}")

def send_video_file(video_path, caption=""):
    """Envia video desde archivo temporal y lo borra despues."""
    try:
        with open(video_path, "rb") as vid:
            requests.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo",
                data={"chat_id": CHAT_ID, "caption": caption},
                files={"video": vid},
                timeout=60
            )
        print(f"[{datetime.now()}] Video enviado")
    except Exception as e:
        print(f"[{datetime.now()}] Telegram error video: {e}")
    finally:
        try:
            os.remove(video_path)
        except Exception:
            pass

def send_image_async(frame, caption=""):
    frame_copy = frame.copy()
    threading.Thread(target=send_image_from_frame, args=(frame_copy, caption), daemon=True).start()

def send_video_async(video_path, caption=""):
    threading.Thread(target=send_video_file, args=(video_path, caption), daemon=True).start()

# =========================
# ONVIF CONFIG
# =========================
CAM_IP   = os.getenv("CAM_IP")
CAM_PORT = int(os.getenv("CAM_PORT", 8899))
CAM_USER = os.getenv("CAM_USER", "admin")
CAM_PASS = os.getenv("CAM_PASS", "admin")

_imaging_svc = None
_media_token = None
_onvif_lock  = threading.Lock()

def get_imaging():
    global _imaging_svc, _media_token
    if _imaging_svc is None:
        from onvif import ONVIFCamera
        cam = ONVIFCamera(CAM_IP, CAM_PORT, CAM_USER, CAM_PASS)
        _imaging_svc = cam.create_imaging_service()
        media = cam.create_media_service()
        _media_token = media.GetVideoSources()[0].token
        print(f"[{datetime.now()}] ONVIF conectado (token={_media_token})")
    return _imaging_svc, _media_token

def set_ir_light(on: bool):
    with _onvif_lock:
        try:
            imaging, token = get_imaging()
            settings = imaging.GetImagingSettings({"VideoSourceToken": token})
            target = "OFF" if on else "ON"
            if settings.IrCutFilter == target:
                return
            settings.IrCutFilter = target
            imaging.SetImagingSettings({"VideoSourceToken": token, "ImagingSettings": settings})
            check = imaging.GetImagingSettings({"VideoSourceToken": token})
            ok = check.IrCutFilter == target
            print(f"[{datetime.now()}] Luz IR {'ENCENDIDA' if on else 'APAGADA'} (verificado={ok})")
        except Exception as e:
            print(f"[{datetime.now()}] Error luz IR: {e}")

def toggle_ir_async(on: bool):
    threading.Thread(target=set_ir_light, args=(on,), daemon=True).start()

# =========================
# VIDEO RECORDER
# =========================
VIDEO_DURATION  = 15
VIDEO_FPS       = 10
VIDEO_MAX_WIDTH = 640   # ancho maximo; alto se calcula manteniendo proporcion

class VideoRecorder:
    def __init__(self):
        self._writer   = None
        self._filename = None
        self._end_time = 0
        self._lock     = threading.Lock()
        self._on_done  = None

    def start(self, frame_ref, caption=""):
        with self._lock:
            if self._writer is not None:
                return
            fourcc   = cv2.VideoWriter_fourcc(*"mp4v")
            vsize    = video_size_for(frame_ref)
            self._size    = vsize
            self._caption = caption
            # archivo temporal que se borra al enviar
            tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
            tmp.close()
            self._filename = tmp.name
            self._writer   = cv2.VideoWriter(self._filename, fourcc, VIDEO_FPS, vsize)
            self._end_time = time.time() + VIDEO_DURATION
            print(f"[{datetime.now()}] Grabando video temporal {vsize}")

    def write(self, annotated_frame):
        with self._lock:
            if self._writer is None:
                return False
            small = cv2.resize(annotated_frame, self._size)
            self._writer.write(small)
            if time.time() >= self._end_time:
                self._finish()
                return False
            return True

    def _finish(self):
        self._writer.release()
        filename      = self._filename
        caption       = self._caption
        self._writer   = None
        self._filename = None
        print(f"[{datetime.now()}] Video listo, enviando...")
        send_video_async(filename, caption)

    @property
    def recording(self):
        with self._lock:
            return self._writer is not None

def resize_keep_ratio(img, max_width=VIDEO_MAX_WIDTH):
    h, w = img.shape[:2]
    if w <= max_width:
        return img
    new_w = max_width
    new_h = int(h * max_width / w)
    return cv2.resize(img, (new_w, new_h))

def video_size_for(img):
    h, w = img.shape[:2]
    new_w = min(w, VIDEO_MAX_WIDTH)
    new_h = int(h * new_w / w)
    # VideoWriter requiere dimensiones pares
    return (new_w + new_w % 2, new_h + new_h % 2)

vehicle_recorder  = VideoRecorder()
merodeo_recorder  = VideoRecorder()

# =========================
# ROI vehiculos
# =========================
with open("roi.json", "r") as f:
    roi = json.load(f)

x1, y1, x2, y2 = roi["x1"], roi["y1"], roi["x2"], roi["y2"]

# ROI2: zona restringida = mitad inferior del frame (se calcula al primer frame)
# rx1, ry1, rx2, ry2 se setean dinamicamente cuando llega el primer frame
roi2 = None  # (rx1, ry1, rx2, ry2)

# =========================
# MERODEO CONFIG
# =========================
MERODEO_SEGUNDOS = 30  # segundos continuos en zona restringida = merodeo

# =========================
# RTSP CAM (PTZ)
# =========================
RTSP = os.getenv("RTSP")

def create_cap():
    cap = cv2.VideoCapture(RTSP, cv2.CAP_FFMPEG)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap

cap = create_cap()

# =========================
# YOLO MODEL + ANNOTATORS
# =========================
model     = YOLO("yolov8n.pt")
box_ann   = sv.BoxAnnotator()
label_ann = sv.LabelAnnotator()

VEHICLE_CLASSES = {2, 3, 5, 7}
ALERT_SECONDS   = 10
CLASS_NAMES     = model.names

# =========================
# STATE (compartido con hilo Telegram)
# =========================
state_lock              = threading.Lock()
ir_on                   = False
person_in_frame         = False
vehicle_in_roi          = False
person_in_roi2          = False
frame_id                = 0
last_det                = sv.Detections.empty()
current_frame           = None
vehicle_alert_paused_until = 0  # timestamp; 0 = no pausado

# =========================
# TELEGRAM BOT — POLLING
# =========================
_last_update_id = None

def get_updates():
    global _last_update_id
    params = {"timeout": 5, "allowed_updates": ["message"]}
    if _last_update_id is not None:
        params["offset"] = _last_update_id + 1
    try:
        r = requests.get(
            f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates",
            params=params, timeout=10
        )
        return r.json().get("result", [])
    except Exception:
        return []

def handle_telegram_command(cmd, from_id, args=""):
    global ir_on, vehicle_alert_paused_until

    # solo aceptar comandos del chat autorizado
    if str(from_id) != str(CHAT_ID):
        return

    if cmd == "/ayuda":
        send_telegram_message(
            "Comandos disponibles:\n"
            "/foto — captura ahora mismo\n"
            "/estado — situacion actual\n"
            "/luz — encender/apagar luz IR\n"
            "/pausar_vehiculo [min] — pausar alertas de vehiculo (default 30 min)\n"
            "/reanudar_vehiculo — reactivar alertas de vehiculo\n"
            "/ayuda — esta lista"
        )

    elif cmd == "/pausar_vehiculo":
        try:
            minutos = int(args) if args else 30
        except ValueError:
            minutos = 30
        with state_lock:
            vehicle_alert_paused_until = time.time() + minutos * 60
        send_telegram_message(f"Alertas de vehiculo pausadas por {minutos} min.")
        print(f"[{datetime.now()}] Alertas vehiculo pausadas {minutos} min")

    elif cmd == "/reanudar_vehiculo":
        with state_lock:
            vehicle_alert_paused_until = 0
        send_telegram_message("Alertas de vehiculo reactivadas.")
        print(f"[{datetime.now()}] Alertas vehiculo reactivadas")

    elif cmd == "/foto":
        with state_lock:
            frame_copy = current_frame.copy() if current_frame is not None else None
        if frame_copy is None:
            send_telegram_message("Sin imagen disponible aun.")
            return
        send_image_async(resize_keep_ratio(frame_copy), caption=f"Snapshot {datetime.now().strftime('%H:%M:%S')}")

    elif cmd == "/estado":
        with state_lock:
            p      = person_in_frame
            p2     = person_in_roi2
            v      = vehicle_in_roi
            v_seg  = round(time.time() - v_first_seen, 1) if v_first_seen else 0
            r2_seg = round(time.time() - r2_first_seen, 1) if r2_first_seen else 0
            luz    = ir_on
            paused_until = vehicle_alert_paused_until
        lineas = [f"Estado {datetime.now().strftime('%H:%M:%S')}"]
        lineas.append(f"Persona en cuadro:        {'SI' if p else 'NO'}")
        lineas.append(f"Persona zona restringida: {'SI (' + str(r2_seg) + 's)' if p2 else 'NO'}")
        lineas.append(f"Vehiculo en ROI:          {'SI (' + str(v_seg) + 's)' if v else 'NO'}")
        lineas.append(f"Luz IR:                   {'ENCENDIDA' if luz else 'APAGADA'}")
        if paused_until > time.time():
            mins_left = round((paused_until - time.time()) / 60, 1)
            lineas.append(f"Alertas vehiculo:         PAUSADAS ({mins_left} min restantes)")
        else:
            lineas.append(f"Alertas vehiculo:         ACTIVAS")
        send_telegram_message("\n".join(lineas))

    elif cmd == "/luz":
        ir_on = not ir_on
        toggle_ir_async(ir_on)
        send_telegram_message(f"Luz IR {'encendida' if ir_on else 'apagada'}")

    else:
        send_telegram_message(f"Comando desconocido: {cmd}\nUsa /ayuda")

def telegram_polling():
    global _last_update_id
    print(f"[{datetime.now()}] Bot Telegram escuchando comandos...")
    while True:
        updates = get_updates()
        for upd in updates:
            _last_update_id = upd["update_id"]
            msg = upd.get("message", {})
            text    = msg.get("text", "").strip()
            from_id = msg.get("chat", {}).get("id")
            if text.startswith("/"):
                parts = text.split(maxsplit=1)
                cmd   = parts[0].lower()
                args  = parts[1] if len(parts) > 1 else ""
                print(f"[{datetime.now()}] Comando Telegram: {cmd} {args}")
                threading.Thread(target=handle_telegram_command, args=(cmd, from_id, args), daemon=True).start()
        time.sleep(1)

threading.Thread(target=telegram_polling, daemon=True).start()

# =========================
# HILO COMANDOS CONSOLA
# =========================
def command_listener():
    global ir_on
    print("\nComandos consola:")
    print("  l  -> encender/apagar luz IR")
    print("  q  -> salir\n")
    while True:
        try:
            cmd = input().strip().lower()
            if cmd == "l":
                ir_on = not ir_on
                toggle_ir_async(ir_on)
            elif cmd == "q":
                print(f"[{datetime.now()}] Saliendo...")
                sys.exit(0)
            else:
                print("Comandos: l (luz IR)  q (salir)")
        except EOFError:
            break

threading.Thread(target=command_listener, daemon=True).start()

print(f"[{datetime.now()}] SISTEMA CCTV INICIADO")

# =========================
# LOOP PRINCIPAL
# =========================
# variables de estado del loop (todas globales para que Telegram las lea con state_lock)
v_first_seen = r2_first_seen = None
v_last_seen = r2_last_seen = 0
v_alert_sent = False
merodeo_alerta_enviada = False
roi2 = None

while True:
    try:
        ret, frame = cap.read()

        if not ret or frame is None:
            print(f"[{datetime.now()}] RTSP reconectando...")
            cap.release()
            time.sleep(1)
            cap = create_cap()
            continue

        now = time.time()
        frame_id += 1
        fh, fw = frame.shape[:2]

        # calcular ROI2 al primer frame (mitad inferior)
        if roi2 is None:
            roi2 = (0, fh // 2, fw, fh)

        rx1, ry1, rx2, ry2 = roi2

        _vehicle_in_roi  = False
        _person_in_frame = False
        _person_in_roi2  = False
        detections       = last_det

        # =========================
        # YOLO (cada 3 frames)
        # =========================
        if frame_id % 3 == 0:
            results    = model(frame, verbose=False)[0]
            detections = sv.Detections.from_ultralytics(results)
            last_det   = detections

        _person_in_frame = any(c == 0 for c in detections.class_id)

        vehicles = detections[[c in VEHICLE_CLASSES for c in detections.class_id]]
        for bx1, by1, bx2, by2 in vehicles.xyxy:
            if bx1 < x2 and bx2 > x1 and by1 < y2 and by2 > y1:
                _vehicle_in_roi = True
                break

        persons = detections[detections.class_id == 0]
        for bx1, by1, bx2, by2 in persons.xyxy:
            cx, cy = (bx1 + bx2) / 2, (by1 + by2) / 2
            if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
                _person_in_roi2 = True
                break

        with state_lock:
            person_in_frame = _person_in_frame
            vehicle_in_roi  = _vehicle_in_roi
            person_in_roi2  = _person_in_roi2

        # =========================
        # FRAME ANOTADO
        # =========================
        annotated = frame.copy()
        if len(detections) > 0:
            labels = [
                f"{CLASS_NAMES[c]} {conf:.0%}"
                for c, conf in zip(detections.class_id, detections.confidence)
            ]
            annotated = box_ann.annotate(scene=annotated, detections=detections)
            annotated = label_ann.annotate(scene=annotated, detections=detections, labels=labels)

        roi_color = (0, 0, 255) if _vehicle_in_roi else (0, 255, 0)
        cv2.rectangle(annotated, (x1, y1), (x2, y2), roi_color, 2)

        # ROI2: linea horizontal en la mitad + label
        roi2_color = (0, 0, 255) if _person_in_roi2 else (255, 165, 0)
        cv2.line(annotated, (0, ry1), (fw, ry1), roi2_color, 2)
        cv2.putText(annotated, "ZONA RESTRINGIDA", (10, ry1 - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, roi2_color, 2)

        cv2.putText(annotated, datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        with state_lock:
            current_frame = annotated

        # =========================
        # LOGICA VEHICULO EN ROI
        # =========================
        if _vehicle_in_roi:
            v_last_seen = now
            if v_first_seen is None:
                v_first_seen = now
                print(f"[{datetime.now()}] Vehiculo en ROI -> inicio evento")

            elapsed = now - v_first_seen
            with state_lock:
                _paused = vehicle_alert_paused_until > now
            if elapsed >= ALERT_SECONDS and not v_alert_sent and not _paused:
                print(f"[{datetime.now()}] ALERTA vehiculo {ALERT_SECONDS}s")
                toggle_ir_async(True)
                send_image_async(resize_keep_ratio(annotated), caption="Vehiculo en ROI mas de 10s")
                vehicle_recorder.start(annotated, caption="Video vehiculo en ROI")
                v_alert_sent = True
            elif elapsed >= ALERT_SECONDS and not v_alert_sent and _paused:
                print(f"[{datetime.now()}] Vehiculo en ROI (alerta pausada)")
        else:
            if now - v_last_seen > 2:
                if v_first_seen is not None:
                    print(f"[{datetime.now()}] Vehiculo perdido -> reset")
                    toggle_ir_async(False)
                v_first_seen = None
                v_alert_sent = False

        # =========================
        # LOGICA ZONA RESTRINGIDA + MERODEO
        # merodeo = persona 30s continuos en zona restringida
        # =========================
        if _person_in_roi2:
            r2_last_seen = now
            if r2_first_seen is None:
                r2_first_seen = now
                print(f"[{datetime.now()}] Persona en ZONA RESTRINGIDA -> inicio")

            elapsed_roi2 = now - r2_first_seen

            if elapsed_roi2 >= MERODEO_SEGUNDOS and not merodeo_alerta_enviada:
                print(f"[{datetime.now()}] ALERTA MERODEO: {elapsed_roi2:.0f}s en zona restringida")
                msg = f"MERODEO DETECTADO\nPersona lleva {elapsed_roi2:.0f}s en zona restringida"
                threading.Thread(target=send_telegram_message, args=(msg,), daemon=True).start()
                send_image_async(resize_keep_ratio(annotated), caption=msg)
                merodeo_recorder.start(annotated, caption="Video merodeo")
                merodeo_alerta_enviada = True
        else:
            if now - r2_last_seen > 2:
                if r2_first_seen is not None:
                    print(f"[{datetime.now()}] Persona salio de zona restringida -> reset")
                r2_first_seen          = None
                merodeo_alerta_enviada = False

        # =========================
        # GRABAR FRAMES SI ACTIVO
        # =========================
        vehicle_recorder.write(annotated)
        merodeo_recorder.write(annotated)

        # =========================
        # UI DEBUG
        # =========================
        cv2.imshow("PTZ CCTV", annotated)
        if cv2.waitKey(1) == 27:
            break

        time.sleep(0.03)

    except Exception as e:
        print(f"[{datetime.now()}] ERROR LOOP: {e}")
        time.sleep(1)
        cap.release()
        cap = create_cap()

cap.release()
cv2.destroyAllWindows()
