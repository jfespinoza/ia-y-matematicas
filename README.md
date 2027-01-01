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

## Piloto y revisión de calidad

El modo piloto habilita los dos horarios. Se pueden observar turnos previos a la primera publicación válida. El reloj de 14 días comienza al terminar con éxito el trabajo de verificación HTTP de la primera edición archivada. La verificación se concilia al leer el cierre, en la siguiente ejecución o al generar el informe. Una prueba vacía, un despliegue fallido o el sitio inicial no abren ese plazo. El corte impide iniciar llamadas nuevas una vez cumplidos 14 días. Después se conservan el histórico y los informes. No hay transición automática a consumo regular.

| Etapa | Salida máxima con razonamiento | Llamadas web máximas por intento |
| --- | ---: | ---: |
| Cada investigación | 16000 | 7 |
| Selección | 12000 | 0 |
| Redacción | 24000 | 0 |
| Revisión independiente | 16000 | 12 |

Son máximos técnicos. No hay obligación de agotarlos. Un segundo intento durante el piloto requiere presupuesto, espera de 15 segundos y respuesta contabilizada e incompleta, formato no utilizable, ausencia de anotaciones necesarias o rechazo de frecuencia 429 identificado expresamente. Se conserva el resto de las áreas y las etapas válidas. No se repite el turno completo. Una negativa científica expresa, una búsqueda válida sin noticias y una llamada ambigua no se reenvían. Si faltan datos de uso, queda una reserva abierta hasta conciliar el cargo con la consola. No se vuelve a ejecutar a ciegas una solicitud que pudo completarse en el servidor. El modo regular no usa los reintentos del experimento.

## Control privado

Nunca publique valores del control ni datos de facturación. No use el repositorio, el chat, argumentos de comandos o registros para entregar secretos. La credencial dedicada OPENAI_API_KEY solo se utiliza en el paso de investigación de Edición, en la rama principal. Se requieren permisos para Responses y búsqueda web. Los trabajos no se activan con secretos en pull requests ni bifurcaciones. Las acciones se fijan por SHA y se usan ejecutores estándar de GitHub.

Mantenga CONTROL_EDITORIAL como secreto de custodia. Contiene un objeto JSON con clave, 32 bytes independientes en 64 cifras hexadecimales para AES-GCM, e inicio, el número anterior a la serie. No reemplace ese secreto al renovar. La clave de auditoría nunca es la clave API. El secreto PERIODO_EDITORIAL contiene un objeto JSON separado, sin claves, con los siguientes campos.

| Campo | Contenido |
| --- | --- |
| modo | piloto durante el experimento o regular solo con autorización posterior |
| confirmado, exclusivo, conciliado | Booleanos verdaderos al verificar autorización, margen promocional protegido, tarifas y compromisos anteriores |
| inicio | Número de la primera ejecución de Edición de la serie, constante durante renovaciones |
| verificado, vence | Instantes ISO 8601 con zona. Use la menor vigencia del crédito incluido, la autorización y la credencial |
| promocional | Saldo promocional utilizable neto de otros compromisos y tramos que caduquen antes del periodo |
| presupuesto | Asignación total autorizada para la serie, constante durante renovaciones |
| margen | Colchón promocional excluido de la asignación, no inferior a la reserva de un turno |
| reserva | Presupuesto operativo máximo estimado para un turno completo |

Todos los importes son enteros en millonésimas de USD. El control aparta una reserva común antes de cualquier petición. Usa límites de salida, longitud del texto local, herramientas y una previsión de 8000 tokens por herramienta para controlar la concurrencia. Después de cada respuesta, sustituye la proyección por la medición. El cargo conservador trata toda la entrada como escritura de caché y no descuenta lecturas. La estimación desglosa lecturas, escrituras, entrada normal, salida y acciones web. El coste de razonamiento está incluido en la salida. Se aplican las tarifas de contexto largo cuando corresponde. El proveedor controla la cantidad de tokens web. Las llamadas ya iniciadas pueden superar la previsión. Si ocurre, se detiene el proceso. La API de investigación no certifica el saldo de la organización ni limita consumos de terceros.

Primero verifique en privado el crédito promocional, los vencimientos, la recarga desactivada, la ausencia de cargos pagados y el gasto de otros proyectos. Sin margen protegido deje el servicio detenido. La variable ACTIVAR_BOLETIN debe coincidir con el modo. Los turnos programados no requieren aprobación por edición. La autorización de piloto no es autorización para facturar saldo pagado.

### Mantenimiento

Revise el control a los cinco días de cada comprobación y antes de cualquier vencimiento aplicable. El límite de antigüedad es siete días, con tres horas para ejecución. También se exige un día adicional de margen antes de vence. Un aviso de Actions señala la proximidad del corte. La renovación requiere verificación reciente de la consola por el operador, no una nueva aprobación de cada edición. No avance artificialmente verificado. Si no hay datos nuevos el servicio se frena.

Espere a que no haya turnos pendientes. Concilie el cierre cifrado, los cargos pendientes y el saldo neto. Actualice únicamente PERIODO_EDITORIAL manteniendo inicio, presupuesto y modo. Indique una verificación posterior al cierre precedente y marque conciliado solo después de verificarlo. El acumulado anterior se conserva y también se descuenta del saldo neto nuevo, por prudencia. No se reinicia el techo al cambiar de mes. La presencia de un cierre no basta si sigue pendiente la conciliación. Si falta un cierre consecutivo o hay un cargo incierto, no cambie el número inicial para saltar el bloqueo. Resuelva la discrepancia mediante revisión privada antes de autorizar una recuperación.

### Informe privado

Las reservas y cierres se guardan cifrados fuera del sitio durante 30 días. El flujo Informe privado prepara un corte cifrado a las 05:25 y 17:25 UTC. Al cumplirse el plazo, genera un cierre con consumo por etapa y turno, media, mediana, percentiles, máximo, tasas de éxito, proyección a 44 turnos y alternativas de optimización. Los preparativos se separan de la ventana de estudio. Las cifras en dinero son estimaciones sobre tokens y búsquedas observados. Contrástelas con el gasto facturado del proyecto. No hay lectura automática de facturación.

Para que el propietario reciba una copia legible, desde una máquina de confianza con gh autenticado ejecute

    python3 scripts/recibir.py ../informe-privado

El destino debe ser nuevo y ajeno al repositorio. El programa solicita una lectura en main, no una edición. Solo envía una clave pública efímera. La clave privada permanece en memoria mientras se recibe el archivo. La copia privada incluye informe.md y turnos.json. Si la cola tarda demasiado puede repetir la lectura sin consumir API. El informe no accede a OPENAI_API_KEY. No coloque los archivos generados en Pages, logs o repositorios públicos.

## Referencias operativas

- [Modelo y modalidades](https://developers.openai.com/api/docs/models/gpt-6.3-astra)
- [Anotaciones y consultas web](https://developers.openai.com/api/docs/guides/tools-web-search/)
- [Tarifas](https://developers.openai.com/api/docs/pricing/)
- [Programación de Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

### Retrasos al iniciar un turno

Si el ejecutor se asigna después de cerrar la ventana solicitada, se registra la omisión en el cierre cifrado. Se conserva el intervalo no cubierto hasta la primera publicación válida. Un disparo tardío del calendario y un despacho manual para el mismo turno no pueden reservar dos veces. El historial conserva los turnos ya investigados y sus costes. La recuperación inicial comprueba además la revisión del control, la hora de la solicitud, la hora de cierre y la ausencia de actividad antes de reconstruir una ventana anterior. No modifica el artefacto original.

### Medición y conciliación excepcional

Cada respuesta aporta los totales de entrada y salida, el desglose de caché y razonamiento que entregue el servicio, el tiempo y las acciones web. Una apertura de página o una búsqueda dentro de ella se conserva en el registro de acciones y se distingue de una búsqueda facturable. El límite solicitado al proveedor se mantiene en la petición. No se descarta una respuesta por el mero número de marcadores de actividad devueltos. Se aplica la tarifa de escritura de caché correspondiente a la duración reportada. Ante un desglose incoherente con totales válidos se usa la cota más conservadora, identificada en el registro. Sin totales válidos se conserva la reserva.

El cierre cifrado conserva las consultas, anotaciones y texto final para diagnóstico, sin cadenas de razonamiento. El informe por turno excluye textos, direcciones y respuestas. Ante una incidencia distingue conexión, recepción y medición. Una consulta ambigua nunca se reintenta automáticamente.

Para un lote inicial de siete investigaciones fallidas por validación, sin otras etapas, el operador puede aportar un cotejo privado mediante CONCILIACION_EDITORIAL. Se comprueban serie, turno, ejecución, intentos, sumas de tokens, tarifas y coincidencia del importe al centavo. Solo procede si la consola permite aislar ese lote completo en contexto corto y sin escritura de larga duración. El informe muestra el total conciliado sin atribuir cifras inexistentes a las áreas. El ajuste queda incorporado una vez al siguiente cierre, manteniendo el original y el bloqueo de duplicados. Cualquier otro cargo incierto sigue requiriendo revisión. Esta vía no modifica el techo, la vigencia ni las credenciales.

Véanse la [medición de caché](https://developers.openai.com/api/docs/guides/prompt-caching/) y los [tipos de acción web](https://developers.openai.com/api/docs/guides/tools-web-search/).

### Fechas de preprints

Después de reservar, una etapa sin credenciales lee una vez el [índice RSS público de arXiv](https://info.arxiv.org/help/rss.html). Las pistas de descubrimiento contienen título, enlace y fecha del anuncio. Se omiten los resúmenes, las sustituciones y los anuncios cruzados. Si el índice está indisponible, las siete investigaciones siguen su curso con búsqueda web. Los temas del índice son complementarios y no agotan las fuentes posibles.

Para trabajos nuevos cuyo identificador coincide con una cita nativa de la ficha inicial, se usa el campo pubDate según la [especificación de arXiv](https://info.arxiv.org/help/rss_specifications.html). El instante declarado se convierte a Hermosillo para comparar los cortes. La fecha que se muestra conserva el día del registro de origen. Este criterio no confunde el envío del manuscrito con su anuncio oficial ni infiere la hora exacta de primera disponibilidad en internet. La verificación de enlaces respeta las pausas indicadas en robots.txt.

### Continuación de un turno ya investigado

El propietario puede elegir reanudar en el flujo manual de Edición para terminar un turno fallido del mismo día hábil. El programa comprueba que el archivo no contiene la edición, que el cierre autenticado solo contiene investigaciones y que no hay cargos inciertos ni una reanudación anterior. Conserva una sola cuenta por turno, descuenta lo ya consumido y reutiliza los textos finales y las citas nativas como pistas. Solo investiga áreas que faltaban. La selección utiliza el corte original y la última edición archivada. La fecha de cierre y la etiqueta de recuperación indican que se elaboró más tarde. El calendario ordinario no puede solicitar esta excepción.

La revisión crítica admite dictamen separado por nota autónoma. Una nota objetada queda excluida sin pedir otro veredicto. Solo se publica una selección que el revisor identifica de forma expresa como completa y coherente por sí sola, con anotaciones de todas sus referencias, después de volver a validar el conjunto. Un rechazo general siempre impide publicar.

## Simulación y tipografía

La portada muestra el 2-esqueleto del complejo de Čech de discos cerrados de igual radio sobre una nube móvil. Las aristas satisfacen la cota de dos radios. Para las caras se calcula el disco mínimo de tres centros. Las componentes se obtienen por unión de conjuntos y el primer número de Betti por reducción de la matriz de fronteras sobre el cuerpo de dos elementos. Si se congela el movimiento, el control de radio recorre una filtración. En movimiento se recalcula el complejo para cada configuración. El dibujo deja de animarse fuera de la vista y atiende la preferencia de movimiento reducido del dispositivo.

Se solicita Palatino en toda la interfaz. Cuando el sistema no dispone de ella se usan Palatino Linotype, Book Antiqua o la copia local de TeX Gyre Pagella 2.501. Los cuatro archivos OpenType se distribuyen sin modificaciones con licencia, créditos y manifiesto en vendor/pagella, procedentes de fonts-texgyre 20180621-6 de Debian. Las fórmulas utilizan los glifos matemáticos de MathJax local. Se puede probar la geometría sin navegador mediante node tests/cech.cjs.

En caso de fallo de redacción o revisión, el propietario puede añadir --diagnostico al comando de lectura privada. Se recupera también el material editorial de la última ejecución sin publicar para identificar incompatibilidades de formato o revisar las objeciones. La opción exige un receptor efímero, no se habilita en el informe programado y no incluye el texto de las investigaciones ni el razonamiento interno. Mantenga el diagnóstico en un directorio privado fuera del repositorio.

Si el primer intento de continuación produjo una selección y textos completos, pero el formato impidió iniciar la crítica, el propietario puede continuar solo hasta la revisión. El cierre anterior debe acreditar que no hubo un dictamen. Se reconstruyen las fuentes por el orden original del catálogo y se conservan el gasto y las fechas. La reconstrucción termina si no se valida una versión ya escrita. No se vuelve a pedir la investigación, la selección ni la redacción. Los esquemas opcionales completos pueden omitirse para mantener el tiempo de lectura sin recortar hipótesis ni argumentos. Se reúnen las vistas equivalentes de una misma obra y se revisan grupos de notas de acuerdo con la cantidad de fuentes. El importe acumulado del turno sigue sujeto a la reserva original.

Como pistas adicionales se consultan los metadatos públicos de las propuestas de Mathlib. Se conservan únicamente URL, título y fecha de apertura dentro del intervalo. Una propuesta abierta es distinta de una incorporación aceptada y de una verificación formal. No se admite como fuente sin anotación directa y contraste independiente.

Si la reserva disponible impide abrir otro bloque de crítica, solo se pueden consolidar notas autónomas con dictamen favorable explícito y citas completas. Los bloques pendientes no se publican. Un cierre que ya contiene esos dictámenes puede consolidarse desde el flujo manual utilizando la reserva y el cierre autenticados correspondientes. Esta rama se ejecuta antes de cargar la clave de investigación, prohíbe nuevas llamadas y conserva el cargo histórico. El código vuelve a comprobar la identidad de la edición, las fuentes de cada nota, las longitudes y el dictamen. Los enlaces públicos y la presentación deben superar las mismas pruebas que en una edición ordinaria.

### Respaldo del calendario

Además de los inicios ordinarios de las 04:30 y 16:30 en Hermosillo, Actions comprueba a las 04:53 y 16:53 de lunes a viernes si falta el turno. Los dos disparos comparten identificador, corte y exclusión mutua. Si el primero ya procesó el turno, el segundo deja constancia de la omisión sin solicitar investigaciones. Si el primero no se inició, el segundo puede realizar la investigación bajo el mismo control. Las horas objetivo no cambian. Al salir de la cola se lee main actualizado para reconocer lo que se acaba de publicar. Este respaldo está sujeto a los mismos retrasos de GitHub. No garantiza puntualidad. Tras la primera edición verificada se vuelven a ejecutar las siete investigaciones en paralelo. En un arranque sin ninguna publicación previa, la primera investigación sirve también para comprobar la compatibilidad de la respuesta antes de abrir las otras seis.
