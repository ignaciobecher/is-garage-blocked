# is-garage-blocked

Sistema de vigilancia con cámara IP que detecta personas y vehículos en tiempo real usando YOLOv8 y envía alertas por Telegram.

## Funcionalidades

* 🚗 **Detección de vehículos en una ROI configurable**

  * Envía alerta con foto y video si un vehículo permanece más de 10 segundos en la zona monitoreada.

* 🚶 **Detección de merodeo**

  * Envía alerta cuando una persona permanece más de 30 segundos en la zona restringida (mitad inferior del frame).

* 💡 **Control de luz IR**

  * Activación automática al detectar vehículos.
  * Control manual mediante comandos de Telegram.

* 🎥 **Grabación automática de evidencia**

  * Genera y envía un video de 15 segundos por Telegram ante cada evento.

* 🔄 **Reconexión automática**

  * Recupera la conexión al stream RTSP si la cámara se desconecta temporalmente.

---

## Requisitos

* Python 3.10 - 3.13 (recomendado)
* Cámara IP con soporte ONVIF
* Stream RTSP accesible
* Bot de Telegram (obtener token mediante @BotFather)

---

## Instalación

### Clonar el repositorio

```bash
git clone https://github.com/ignaciobecher/is-garage-blocked.git
cd is-garage-blocked
```

### Crear entorno virtual (recomendado)

#### Windows

```bash
python -m venv .venv
.venv\Scripts\activate
```

#### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Instalar dependencias

```bash
python -m pip install --upgrade pip
pip install opencv-python ultralytics supervision onvif-zeep python-dotenv requests
```

> **Nota:** El paquete correcto es `onvif-zeep`. Algunas dependencias pueden no ser compatibles con versiones experimentales de Python.

---

## Configuración

Copiá el archivo de ejemplo:

```bash
cp .env.example .env
```

Completá las variables:

| Variable  | Descripción                            |
| --------- | -------------------------------------- |
| BOT_TOKEN | Token del bot de Telegram              |
| CHAT_ID   | ID del chat donde llegarán las alertas |
| CAM_IP    | Dirección IP de la cámara              |
| CAM_PORT  | Puerto ONVIF (por defecto: 8899)       |
| CAM_USER  | Usuario de la cámara                   |
| CAM_PASS  | Contraseña de la cámara                |
| RTSP      | URL del stream RTSP                    |

---

## Configuración de la ROI de vehículos

Editá el archivo `roi.json` con las coordenadas en píxeles de la zona a monitorear.

Ejemplo:

```json
{
  "x1": 96,
  "y1": 358,
  "x2": 557,
  "y2": 504
}
```

---

## Uso

Ejecutar el sistema:

```bash
python camera_ptz.py
```

Se abrirá una ventana de vista previa con las detecciones anotadas en tiempo real.

### Teclas de consola

| Tecla | Acción                   |
| ----- | ------------------------ |
| l     | Encender / apagar luz IR |
| q     | Salir                    |
| ESC   | Cerrar ventana           |

---

## Comandos de Telegram

| Comando                | Acción                                           |
| ---------------------- | ------------------------------------------------ |
| /foto                  | Captura instantánea                              |
| /estado                | Estado actual del sistema                        |
| /luz                   | Encender/apagar luz IR                           |
| /pausar_vehiculo [min] | Pausar alertas de vehículos (30 min por defecto) |
| /reanudar_vehiculo     | Reactivar alertas de vehículos                   |
| /ayuda                 | Mostrar lista de comandos                        |

---

## Modelo de IA

El sistema utiliza **YOLOv8n** para detección de objetos.

El archivo `yolov8n.pt` se descarga automáticamente durante la primera ejecución mediante Ultralytics y no se incluye en el repositorio.

---

## Flujo de funcionamiento

1. El sistema recibe video desde la cámara mediante RTSP.
2. YOLOv8 detecta personas y vehículos en tiempo real.
3. Se verifica si los objetos ingresan a las zonas monitoreadas.
4. Si se cumplen las condiciones configuradas:

   * Se captura una imagen.
   * Se graba un video de evidencia.
   * Se envía una alerta por Telegram.
5. El sistema continúa monitoreando automáticamente.

---

## Estructura del proyecto

```text
is-garage-blocked/
│
├── camera_ptz.py
├── roi.json
├── .env.example
├── .gitignore
└── README.md
```

---

## Posibles mejoras futuras

* Dashboard web para monitoreo.
* Configuración visual de ROI desde interfaz gráfica.
* Múltiples cámaras simultáneas.
* Historial de eventos en base de datos.
* Notificaciones por correo electrónico.
* Integración con Home Assistant.

---

## Licencia

MIT License.

---

## Autor

Desarrollado por Ignacio Becher.

GitHub:
https://github.com/ignaciobecher

```
```
