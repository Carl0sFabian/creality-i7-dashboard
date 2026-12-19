# Panel Creality SparkX i7

Panel web con modelos 3D para monitorear impresoras **Creality SparkX i7** (con CFS Lite): estado, progreso, temperaturas, filamento por slot, historial y totales. Funciona con 2 o más impresoras.

## Ver la demo
Abre la página de GitHub Pages de este repositorio. Sin servidor local muestra **datos de demostración** (`?demo` fuerza este modo).

## Usarlo con tus impresoras
Las impresoras están en tu red local, así que un servidor pequeño (Python 3, sin dependencias) lee su API Moonraker (puerto 7125):

1. Edita `config.json` con la IP de cada impresora (Ajustes > Red en la pantalla).
2. Ejecuta `python server.py` (en Windows, doble clic en `iniciar.bat`).
3. Abre `http://localhost:8765`.

La página publicada en GitHub Pages también se conecta a tu servidor local si lo tienes corriendo en el mismo equipo (`http://localhost:8765`); también puedes indicar otra dirección con `?api=http://IP:8765`.

`python server.py --demo` ejecuta el servidor con datos simulados.

## Modo directo (sin servidor)
En la página publicada, el navegador intenta leer las impresoras directamente (Moonraker, puerto 7125). Chrome pide un permiso de "red local" la primera vez, y la impresora debe permitir el sitio en `cors_domains`. El botón ⚙ cambia las IP. Si no es posible, usa el servidor local (`iniciar.bat`) o muestra la demo.

## Cámaras
El servidor detecta la cámara de cada impresora (MJPEG, foto o WebRTC), la retransmite al panel y la muestra en cada tarjeta. Si no la encuentra, pon su URL en `camera_url` dentro de `config.json`.

## Notas
- Los slots del CFS se detectan automáticamente; si no aparecen, abre `/api/raw` y revisa los nombres de objetos que reporta tu firmware.
- Probado con la estructura de Klipper/Moonraker de la SparkX i7 (firmware 1.1.5.10).
