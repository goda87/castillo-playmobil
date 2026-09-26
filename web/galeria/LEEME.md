# Galería

Fotos y vídeos del montaje real. `scripts/web.py` los convierte para la web
(fotos a WebP de 1600 px y miniatura, vídeos a MP4 H.264 ≤ 1080p) y los pone
en `galeria.html`. El resto de ficheros de esta carpeta no se versiona
(`.gitignore`): guárdalos también en otro sitio.

- Formatos: `.jpg`, `.jpeg`, `.png`, `.webp` (fotos); `.mp4`, `.mov`,
  `.m4v`, `.webm`, `.mkv`, `.avi` (vídeos). Los demás se ignoran con un aviso.
- Orden: por nombre de fichero. Empieza el nombre por la fecha
  (`2026-10-03_torres.jpg`) para que salgan en orden cronológico.
- Pie de foto opcional: un `.txt` con el mismo nombre
  (`2026-10-03_torres.txt`).
- Otra carpeta: `CASTILLO_GALERIA=/ruta python3 scripts/build.py --solo web`.
