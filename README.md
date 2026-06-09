# is-garage-blocked

Sistema de vigilancia con cámara IP que detecta personas y vehículos en tiempo real usando YOLOv8, y envía alertas por Telegram.

## Funcionalidades

- Detección de **vehículos en una ROI** configurable: alerta con foto + video si permanecen más de 10 segundos
- Detección de **merodeo**: alerta si una persona está más de 30 segundos en la zona restringida (mitad inferior del frame)
- **Control de luz IR** automático al detectar vehículo, y manual por Telegram
- **Grabación de video** de 15 segundos enviada por Telegram ante cada evento
- Reconexión automática al stream RTSP

## Requisitos

- Python 3.10+
- Cámara IP con soporte ONVIF y stream RTSP
- Bot de Telegram (obtener token en [@BotFather](https://t.me/BotFather))

```
pip install opencv-python ultralytics supervision python-onvif-zeep python-dotenv requests
```

## Configuración

Copiá `.env.example` a `.env` y completá tus valores:

```bash
cp .env.example .env
```

| Variable | Descripción |
|----------|-------------|
| `BOT_TOKEN` | Token del bot de Telegram |
| `CHAT_ID` | ID del chat donde llegan las alertas |
| `CAM_IP` | IP de la cámara en la red local |
| `CAM_PORT` | Puerto ONVIF (default: 8899) |
| `CAM_USER` | Usuario de la cámara |
| `CAM_PASS` | Contraseña de la cámara |
| `RTSP` | URL del stream RTSP |

### ROI de vehículos

Editá `roi.json` con las coordenadas en píxeles de la zona a monitorear:

```json
{"x1": 96, "y1": 358, "x2": 557, "y2": 504}
```

## Uso

```bash
python camera_ptz.py
```

Se abre una ventana de preview con las detecciones anotadas. Presioná `ESC` para salir.

**Comandos de consola:**
- `l` — encender/apagar luz IR
- `q` — salir

## Comandos Telegram

| Comando | Acción |
|---------|--------|
| `/foto` | Captura instantánea |
| `/estado` | Estado actual del sistema |
| `/luz` | Toggle luz IR |
| `/pausar_vehiculo [min]` | Pausar alertas de vehículo (default 30 min) |
| `/reanudar_vehiculo` | Reactivar alertas de vehículo |
| `/ayuda` | Lista de comandos |

## Modelo

Usa `yolov8n.pt` (descargado automáticamente por Ultralytics al primer uso). No está incluido en el repositorio.
