"""Tema claro/oscuro: hojas, fuente e íconos locales (sin CDN por la CSP) y botón para cambiarlo."""
import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

BASE = Path(settings.BASE_DIR) / "static"


class TemaOscuro(TestCase):
    def test_paginas_cargan_el_tema_y_los_iconos_locales(self):
        for url in (reverse("web:portafolio"), reverse("cuentas:login")):
            r = self.client.get(url)
            self.assertContains(r, "css/tema-base.css")
            self.assertContains(r, "css/tema-oscuro.css")
            self.assertContains(r, "img/iconos.svg#")
            self.assertNotContains(r, "fonts.googleapis.com")

    def test_recursos_existen(self):
        for ruta in ("css/tema-base.css", "css/tema-oscuro.css", "css/tema-oscuro-colores.css", "css/tema-claro.css",
                     "js/tema.js", "img/iconos.svg", "fonts/inter-latin-wght-normal.woff2"):
            self.assertTrue((BASE / ruta).is_file(), ruta)
        sprite = (BASE / "img/iconos.svg").read_text(encoding="utf-8")
        for icono in ("inicio", "agenda", "solicitudes", "portafolio", "analitica", "pluma"):
            self.assertIn(f'id="{icono}"', sprite)


class BotonTema(TestCase):
    def test_todas_las_paginas_tienen_el_boton_y_el_script(self):
        # layout.html (sitio público, cuentas y panel) y la página de error propia.
        for url in (reverse("web:portafolio"), reverse("web:cotizacion"), reverse("cuentas:login"), "/no-existe-esta-pagina/"):
            r = self.client.get(url)
            html = r.content.decode()
            self.assertIn("data-alternar-tema", html, url)
            self.assertIn('aria-label="Cambiar a modo claro"', html, url)
            # Las dos hojas oscuras se marcan para que tema.js pueda apagarlas.
            self.assertEqual(len(re.findall(r'tema-oscuro(?:-colores)?\.css" data-tema="oscuro"', html)), 2, url)

    def test_el_script_va_en_head_sin_defer(self):
        # Debe correr antes del primer pintado para no mostrar el tema equivocado.
        html = self.client.get(reverse("web:portafolio")).content.decode()
        cabecera = html.split("</head>")[0]
        etiqueta = re.search(r'<script src="[^"]*js/tema\.js"[^>]*>', cabecera)
        self.assertIsNotNone(etiqueta)
        self.assertNotIn("defer", etiqueta.group(0))
        self.assertNotIn("async", etiqueta.group(0))

    def test_sin_javascript_el_boton_esta_oculto(self):
        html = self.client.get(reverse("web:portafolio")).content.decode()
        boton = re.search(r"<button[^>]*data-alternar-tema[^>]*>", html).group(0)
        self.assertIn("hidden", boton)

    def test_la_estructura_no_fija_colores(self):
        # Los colores van en tema-oscuro.css (oscuro) o en las hojas base (claro); si tema-base.css
        # fijara uno, se vería igual en los dos temas.
        texto = (BASE / "css/tema-base.css").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", texto))

    def test_retoques_claros_solo_actuan_en_modo_claro(self):
        texto = (BASE / "css/tema-claro.css").read_text(encoding="utf-8")
        texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
        for selector in re.findall(r"([^{}]+)\{", texto):
            for parte in selector.split(","):
                self.assertTrue(parte.strip().startswith(':root[data-tema="claro"]'), parte)
