# IA y matemáticas

[Boletín científico en español](https://jfespinoza.github.io/ia-y-matematicas/). El archivo está vacío hasta que se publique la primera edición revisada.

Con Python 3.12 o 3.13 y Quarto 1.11.9, ejecute desde la raíz

    python3 scripts/boletin.py test
    python3 scripts/boletin.py build

Abra build/site/index.html. El destino debe ser nuevo. Para navegadores use --browser con Chrome y playwright-core 1.62.1 disponibles. Las pruebas no usan la API. El sitio se sirve sin CDN. Los ejemplos se generan en un directorio temporal y no se publican.

El archivo vendor/tex-svg.js.gz contiene MathJax 3.2.2, es5/tex-svg.js de la distribución npm mathjax, sin modificaciones y comprimido con gzip. Véase vendor/LICENSE-MathJax.txt.
