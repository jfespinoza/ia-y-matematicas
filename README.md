# IA y matemáticas

[Boletín científico en español](https://jfespinoza.github.io/ia-y-matematicas/). El archivo está vacío hasta que se publique la primera edición revisada.

Con Python 3.12 o 3.13 y Quarto 1.11.9, ejecute desde la raíz

    python3 scripts/boletin.py test
    python3 scripts/boletin.py build

Abra build/site/index.html. El destino debe ser nuevo. Para navegadores use --browser con Chrome y playwright-core 1.62.1 disponibles. Las pruebas no usan la API. El sitio se sirve sin CDN. Los ejemplos se generan en un directorio temporal y no se publican.

El archivo vendor/tex-svg.js.gz contiene MathJax 3.2.2, es5/tex-svg.js de la distribución npm mathjax, sin modificaciones y comprimido con gzip. Véase vendor/LICENSE-MathJax.txt.

## Operación

La raíz es una skill. Para instalarla, clone el repositorio en el directorio ia-y-matematicas de sus skills, o cree un enlace simbólico allí a una copia de confianza. No duplique el código. Para pruebas locales use una copia actualizada de main y un destino de salida nuevo, por ejemplo

    python3 scripts/boletin.py test --browser
    python3 scripts/boletin.py build --output build/lectura --browser

En Ubuntu se usa Python 3.12 o 3.13 con zoneinfo, tzdata y cryptography del sistema, Node 22 o posterior y Google Chrome. El navegador se puede indicar con CHROME y la carpeta de módulos con NODE_PATH. scripts/tools.sh prepara Quarto y Playwright para Actions con versiones y SHA-256 fijados. En las pruebas sin navegador se omiten Node y Playwright. No se descarga nada al abrir las páginas locales.

La publicación usa Pages en modo GitHub Actions. Sitio valida, compila y despliega main, sin leer secretos del boletín. El destino se reconstruye a partir de ediciones/*.json. Una edición tiene un enlace permanente AAAA-MM-DD-AM.html o AAAA-MM-DD-PM.html. El historial inicialmente vacío es deliberado. Para corregir una edición conserve el identificador, documente fecha, motivo y cambio en correcciones y revise fuentes y fórmulas. No cambie silenciosamente la evidencia ni reemplace una edición por otra.

## Flujo editorial

1. Edición comienza a las 11:30 y 23:30 UTC de lunes a viernes, 04:30 y 16:30 en America/Hermosillo. Los objetivos son las 06:00 y 18:00. Si termina antes, se espera al objetivo. Si termina después, se publica solo tras validar el mismo día. El sistema cierra el turno cuando empieza el otro turno o al terminar el día local. Los cortes se miden desde el último publicado para recuperar intervalos omitidos. El primer lunes AM comienza en el corte del viernes PM.
2. Con la ejecución autorizada, una reserva cifrada precede a las llamadas. Siete investigaciones concurrentes usan Responses API, web_search, gpt-6.3-astra, prioridad estándar y razonamiento high. Se conservan las acciones de búsqueda disponibles, sus fuentes y las anotaciones de URL, sin copiar los artículos. Cada área puede quedar vacía.
3. Dos llamadas separadas seleccionan y redactan. Solo se admiten referencias de las anotaciones originales. Fechas sin hora verificable o fuentes que impidan confirmar la novedad pueden dejar fuera noticias relevantes. Se excluyen fuentes principales ya cubiertas, incluso versiones arXiv del mismo identificador. Una revisión independiente contrasta de nuevo las citas, la evidencia, las fórmulas, la autoría y las figuras. No es revisión por pares ni una certificación formal.
4. Se verifican los enlaces públicos HTTPS, restricciones de robots, intervalos, estructura, duplicados y longitud. Solo se permite texto escapado, TeX limitado y esquemas propios. Se comprueba la lectura en Chrome. El coste de lectura se estima a 170 palabras/minuto. La revisión semántica es falible y la comprobación de enlaces no asegura disponibilidad futura.
5. Se agrega únicamente el JSON aprobado. El permiso de escritura en contenidos está separado del de Pages y de la credencial de la API. El push del bot invoca Sitio como flujo reutilizable. Una edición vacía o rechazada no sustituye a la anterior.

Los cron de GitHub pueden retrasarse o perderse. La inactividad de 60 días puede desactivarlos. Revise el estado en Actions. No se generan commits de mantenimiento artificiales. Si falla el despliegue después de archivar, ejecute solo Sitio sobre main, sin repetir la investigación. El historial de Git permite auditar correcciones. La orquestación desde una estación de trabajo se hace despachando el mismo flujo en GitHub. No se requiere ningún equipo encendido.

## Activación privada

Inicialmente no defina ACTIVAR_BOLETIN. No se autoriza gasto por defecto. Un administrador debe comprobar acceso del proyecto dedicado al modelo, Responses y búsqueda web, verificar créditos exclusivamente promocionales, su vencimiento más próximo, descuentos pendientes y consumos de otros proyectos. Si no se puede aislar el crédito comprometido o evitar recurrir a saldo pagado, mantenga el servicio detenido. La aplicación no modifica facturación. No imprima secretos, no los envíe por mensajería ni los escriba en archivos de configuración.

Use Settings, Secrets and variables, Actions del repositorio. OPENAI_API_KEY es una clave de proyecto restringida a la escritura de respuestas. CONTROL_EDITORIAL es un segundo secreto JSON privado, sin la clave API. El operador autorizado prepara los siguientes campos

| Campo | Contenido |
| --- | --- |
| modo | piloto para un solo despacho manual del propietario o regular para producción autorizada |
| confirmado, exclusivo | Booleanos verdaderos que acreditan autorización, vigencia, tarifas revisadas y margen promocional apartado de otros usos |
| verificado, vence | Instantes ISO 8601 con zona. Use el primer vencimiento aplicable. No se admiten capturas de más de siete días. Hay un día de margen y tres horas adicionales para ejecución |
| inicio | Número entero del primer run del flujo Edición bajo esta autorización, incluido el efecto de ejecuciones omitidas |
| promocional | Crédito promocional disponible neto y protegido, en millonésimas de USD enteras |
| presupuesto | Asignación total acordada para este período, en la misma unidad |
| reserva | Asignación operativa por edición, en la misma unidad |
| clave | 32 bytes aleatorios independientes en 64 cifras hexadecimales minúsculas para AES-GCM, bajo custodia privada del operador |

Solo después de la autorización correspondiente defina la variable ACTIVAR_BOLETIN con el mismo modo. Despache Edición en main con AM o PM en la ventana activa. Para pausar, retire la variable y compruebe si hay una ejecución en curso. Nunca utilice Re-run para una edición de pago. Si cambia el control, concilie primero todos los cargos y reservas anteriores, compruebe otra vez la promoción y el presupuesto remanente, y fije un inicio nuevo. Una autorización de piloto no se convierte automáticamente en programación regular.

La contabilidad usa una reserva común antes de comenzar y comprueba cada etapa. No se resta el descuento de caché. La previsión operativa de tokens web no es una cuota del proveedor. El consumo de una solicitud en curso puede superar esa previsión. Por separado se exige respaldo promocional suficiente para el máximo de contexto y salida de cada llamada a las tarifas previstas en scripts/ledger.py. El margen de seguridad no autoriza gastar esa cantidad. El programa no consulta el saldo en vivo ni controla otros clientes de la organización. Si hay un límite contractual estricto, no active un presupuesto que dependa solo de una previsión.

Se guardan artefactos cifrados reserva-N y cierre-N durante 30 días fuera del sitio. El archivo cierre.bin contiene contabilidad acumulada, métricas por solicitud, búsquedas y citas. Para revisar localmente en un entorno privado use la función unseal de scripts/ledger.py sobre los bytes descargados con la clave de auditoría de ese período. No use la clave API para ello. Un cierre ausente, alterado, no consecutivo o incierto bloquea el siguiente turno. Una llamada ambigua nunca se repite automáticamente. Solo se reintentan lecturas de fuentes con fallos transitorios. Una URL bloqueada, una caída o un resultado sin respaldo puede impedir toda la edición.

## Referencias operativas

- [Modelo y modalidades](https://developers.openai.com/api/docs/models/gpt-6.3-astra)
- [Anotaciones y consultas web](https://developers.openai.com/api/docs/guides/tools-web-search/)
- [Tarifas vigentes](https://developers.openai.com/api/docs/pricing/)
- [Programación de Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
