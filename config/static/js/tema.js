"use strict";
// Tema claro / oscuro de MTFlow.
// Se carga SIN defer en <head>, justo después de las hojas de estilo, para aplicar la
// preferencia guardada antes del primer pintado (sin parpadeo). La CSP no permite scripts
// en línea, por eso vive en este archivo.
//
// Cómo funciona: las hojas marcadas con data-tema="oscuro" (tema-oscuro-colores.css y
// tema-oscuro.css) se desactivan en modo claro; entonces mandan los colores claros de
// design.css, pulido.css, etc. La estructura común está en tema-base.css y los retoques
// propios del modo claro en tema-claro.css (reglas bajo :root[data-tema="claro"]).
// Sin JavaScript la página se ve en oscuro, como siempre, y el botón queda oculto.
(function () {
    var CLAVE = "mtflow-tema";
    var COLOR_BARRA = { oscuro: "#0d0b12", claro: "#f6f4ef" };
    var raiz = document.documentElement;

    function guardado() {
        try {
            var valor = localStorage.getItem(CLAVE);
            return valor === "claro" || valor === "oscuro" ? valor : null;
        } catch (e) {
            return null;  // almacenamiento bloqueado (modo privado estricto, etc.)
        }
    }

    function actualizarBotones(tema) {
        var oscuro = tema === "oscuro";
        document.querySelectorAll("[data-alternar-tema]").forEach(function (boton) {
            boton.hidden = false;
            var accion = oscuro ? "Cambiar a modo claro" : "Cambiar a modo oscuro";
            boton.setAttribute("aria-label", accion);
            boton.title = accion;
            var texto = boton.querySelector(".alternar-tema-texto");
            if (texto) texto.textContent = oscuro ? "Modo claro" : "Modo oscuro";
        });
    }

    function aplicar(tema, avisar) {
        raiz.setAttribute("data-tema", tema);
        document.querySelectorAll("link[data-tema]").forEach(function (hoja) {
            hoja.disabled = hoja.getAttribute("data-tema") !== tema;
        });
        var meta = document.querySelector('meta[name="theme-color"]');
        if (meta) meta.setAttribute("content", COLOR_BARRA[tema]);
        actualizarBotones(tema);
        if (avisar) {
            // Para componentes que pintan con colores fijos (p. ej. el gráfico de Métricas).
            document.dispatchEvent(new CustomEvent("mtflow:tema", { detail: { tema: tema } }));
        }
    }

    // Oscuro es la identidad del estudio: se usa mientras la persona no elija otro.
    aplicar(guardado() || "oscuro", false);

    window.MTFlowTema = {
        actual: function () { return raiz.getAttribute("data-tema") || "oscuro"; },
    };

    document.addEventListener("DOMContentLoaded", function () {
        actualizarBotones(window.MTFlowTema.actual());
        document.querySelectorAll("[data-alternar-tema]").forEach(function (boton) {
            boton.addEventListener("click", function () {
                var nuevo = window.MTFlowTema.actual() === "oscuro" ? "claro" : "oscuro";
                try { localStorage.setItem(CLAVE, nuevo); } catch (e) { /* se aplica igual en esta página */ }
                aplicar(nuevo, true);
            });
        });
    });

    // Si se cambia el tema en otra pestaña, esta lo sigue.
    window.addEventListener("storage", function (evento) {
        if (evento.key === CLAVE && (evento.newValue === "claro" || evento.newValue === "oscuro")) {
            aplicar(evento.newValue, true);
        }
    });
})();
