<p align="center">
  <img src="readme-logo.png" alt="logotipo de usage" width="128">
</p>

# usage

### Tu cuota de Claude Code, Codex, Antigravity, Grok CLI y Muse Code, siempre en pantalla.

`usage` pone tus límites de 5 horas y semanales en la barra de menús de macOS o en la bandeja del sistema de Windows, y vuelve roja una cuota cuando se acerca a su límite. Alcanzar el límite a mitad de una refactorización larga es una mala forma de enterarte de que te estabas quedando sin cuota. Ahora lo ves venir. No hay nada que ejecutar ni ninguna página que abrir.

[繁體中文](README.zh-TW.md) · [简体中文](README.zh-CN.md) · [English](../README.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · Español &nbsp;|&nbsp; [Discussions](https://github.com/aqua5230/usage/discussions) &nbsp;|&nbsp; [Página principal](https://getusage.app/) &nbsp;|&nbsp; [Blog](https://getusage.app/blog/)

[Instalación](#instalación) · [Funciones](#qué-obtienes) · [Panel lateral](#panel-lateral-de-claude-code) · [Temas](#galería-de-temas) · [Comparación](#comparación) · [Privacidad](#privacidad-y-fuentes-de-datos) · [Solución de problemas](#solución-de-problemas)

[![GitHub stars](https://img.shields.io/github/stars/aqua5230/usage?style=flat)](https://github.com/aqua5230/usage/stargazers)
[![CI](https://github.com/aqua5230/usage/actions/workflows/check.yml/badge.svg)](https://github.com/aqua5230/usage/actions/workflows/check.yml)
[![Latest Release](https://img.shields.io/github/v/release/aqua5230/usage)](https://github.com/aqua5230/usage/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/usage-cli)](https://pypi.org/project/usage-cli/)
[![Python](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey.svg)](https://github.com/aqua5230/usage/releases/latest)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](../LICENSE)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/13538/badge)](https://www.bestpractices.dev/projects/13538)

<p align="center">
  <img src="showcase-v3.en.png" alt="usage — cuota de Claude Code, Codex y Antigravity fijada a la barra de menús de macOS" width="820">
</p>

- **Cada cuota de un vistazo:** límites de sesión y semanales de Claude Code, Codex, Antigravity y Muse Code con cuentas atrás hasta el restablecimiento, además del crédito semanal de Grok CLI.
- **Lee lo que ya está en tu máquina:** los tokens y el costo de Claude Code, Codex, Grok CLI y Muse Code vienen de registros locales. Para la cuota de Antigravity, usage prueba primero la CLI, luego la aplicación de escritorio en ejecución en este computador y después el punto de acceso oficial de Google usando el inicio de sesión guardado de la CLI. Estas comprobaciones no hacen llamadas al modelo. La cuota de Muse viene de `muse usage --json` (sin llamada al modelo, Muse 1.4.13+), o de una pequeña llamada al modelo en segundo plano a través de `muse exec` en una carpeta vacía cuando eso no da ninguna lectura.
- **Avisa antes de que los tokens se desperdicien:** la línea de estado de Claude Code señala una ventana de contexto que se hincha y una caché de instrucciones fría. Una pancarta muestra las caídas de Claude o Codex.
- **Ayudantes dentro de Claude Code:** un panel lateral, respuestas que entiendes a la primera lectura, un traspaso de progreso para sesiones nuevas y planificación consciente de la cuota. Todo opcional.
- **Informes y 26 temas:** informes HTML de tendencias de tokens y costo, y 26 temas de panel para elegir.

## Instalación

Funciona en macOS 12 o posterior y en Windows 10/11.

### macOS (Homebrew, recomendado)

```bash
brew install --cask aqua5230/usage/usage
```

`brew upgrade --cask usage` lo mantiene al día. ¿Prefieres una descarga directa? Obtén `usage.app.zip` de la [última versión](https://github.com/aqua5230/usage/releases/latest), descomprímelo y arrastra `usage.app` a Aplicaciones.

### Windows (portable)

Descarga `usage-windows.zip` de la [última versión](https://github.com/aqua5230/usage/releases/latest), descomprímelo y ejecuta `usage.exe`. No se necesita instalador. Consulta [Compatibilidad con Windows](#compatibilidad-con-windows).

### Linux y solo terminal (uvx)

```bash
uvx usage-cli
```

Abre la interfaz de terminal sin nada que instalar; uv prepara Python 3.13 por sí solo. Para un comando `usage` persistente, ejecuta `uv tool install usage-cli`. En Linux, `usage setup` también instala la línea de estado de Claude Code. Esta ruta no tiene aplicación de barra de menús ni de bandeja.

<details>
<summary>¿Gatekeeper de macOS o SmartScreen de Windows bloquearon el primer inicio?</summary>

- **macOS 15 o posterior:** abre Ajustes del Sistema → Privacidad y seguridad, desplázate hacia abajo y haz clic en **Abrir de todos modos**.
- **macOS 14 o anterior:** haz clic derecho en `usage.app` en Finder → **Abrir** una vez.
- **Windows:** si SmartScreen muestra **Windows protegió tu PC**, haz clic en **Más información** → **Ejecutar de todas formas**.

Luego haz clic en el icono de la barra de menús o de la bandeja.

</details>

`usage` necesita datos de al menos uno de Claude Code, Codex, Antigravity, Grok CLI o Muse Code, o una aplicación Claude Desktop en ejecución.

## Primer inicio: configura la línea de estado

Si has usado Codex, `usage` recoge su historial automáticamente. Para Claude Code, haz clic en el botón **«Set Up Status Line»** en la ventana emergente de la aplicación para instalar el hook de sincronización.
Reinicia la herramienta correspondiente después (en macOS, cierra por completo Claude Code con Cmd+Q y vuelve a abrirlo; en Windows, reinicia tu terminal o empieza una sesión nueva).

El mismo botón también configura una línea de estado para la CLI de Antigravity y para Grok CLI cuando están instaladas en tu máquina, y no hace nada en absoluto cuando no lo están. Cualquier línea de estado que hayas configurado tú mismo allí se respalda primero y se restaura cuando apagas el interruptor. El interruptor es **⚙ Settings → Claude Code → Sync quota via status line**; con él apagado, la cuota de Claude deja de actualizarse.

En macOS y Windows con Codex 0.172 o posterior, el interruptor también convierte a usage en el proveedor de la línea de estado de Codex: el pie de Codex muestra la misma línea de cuota, sesión, modelo, caché y contexto que Claude Code, unida en una sola fila porque Codex le da a un proveedor solo una. Desde Codex 0.174 la línea se divide a izquierda y derecha, y la advertencia de contexto, una ventana de cuota agotada y el aviso de actualización se muestran como insignias de colores. Esto activa la **Custom status line** experimental de Codex. Si eliges otro proveedor o el predeterminado de Codex en `/statusline`, usage deja esa elección en paz.

Una vez configurada, la parte inferior de la ventana de Claude Code mostrará una línea de estado como esta:

<p align="center">
  <img src="statusline.en.gif" alt="Presentación de la statusLine de Claude Code (en inglés)" width="900">
</p>

## Qué obtienes

### En pantalla

- **Monitor en la barra de menús:** una cuota se vuelve roja cuando se acerca a su límite. Haz clic para ver el desglose completo de sesión, semana y por proyecto. En macOS, la barra de menús conserva como máximo tres herramientas con el mayor uso de Session, en el orden Claude → Codex → Antigravity → Grok → Muse; el panel sigue mostrando todas las herramientas. Cuando una cuota se agota, la barra de menús y la línea de estado cuentan hacia atrás hasta su recuperación.
- **Barras de cuota que se leen de un vistazo:** cada cuota muestra una cuenta atrás y la hora en que se restablece («Resets in 2h 15m», 13:40). Una línea fina en la barra marca cuánto de la ventana ha pasado; si la barra está más allá de la línea, estás usando cuota más rápido de lo que pasa el tiempo. Mientras esa IA está trabajando, las barras laten, o el panel reproduce su propia animación en su lugar.
- **Tarjeta de Antigravity:** muestra el grupo Gemini por defecto. Toca la etiqueta `Gemini ⇄` para cambiar entre Gemini y Claude / GPT. La tarjeta recuerda tu elección. Ambos grupos tienen límites semanales y de 5 horas.
- **Tarjeta de Grok CLI:** el porcentaje de crédito semanal del registro de depuración local de Grok CLI. Sus tokens también cuentan para el costo y los totales por proyecto.
- **Tarjeta de Muse Code:** muestra la cuota de 5 horas (Session) y semanal con cuentas atrás hasta el restablecimiento. Disponible en todos los temas excepto World Cup 2026, con un elemento en la barra de menús y notificaciones opcionales de cuota baja, agotada y recuperada. Se oculta automáticamente cuando Muse no está instalado. Los tokens y el costo siguen contando para el costo de hoy, los totales por proyecto, los informes y la CLI.
- **Alertas de caída:** una pancarta naranja rojiza cuando Claude Code, la API de Claude o la API de Codex están caídas o degradadas, leída de sus páginas públicas de estado.
- **Restablecimientos anticipados y restablecimientos de uso de Codex:** cuando una cuota semanal se restablece antes de su hora programada, su línea de restablecimiento dice «Reset early · Next in …» durante 24 horas. Cuando el uso semanal de Codex llega al 80 %, o a un restablecimiento de uso de Codex sin usar le faltan tres días para caducar, la fila semanal de Codex muestra cuántos restablecimientos de uso tienes («Usage reset ×1»).
- **Advertencias de contexto y caché:** la línea de estado te sugiere `/clear` o `/compact` antes de que la ventana de contexto se hinche, y dice por qué falló la caché de instrucciones.
- **Oculta lo que no usas:** oculta la sección de Claude Code, Codex, Grok CLI, Antigravity o Muse Code de la barra de menús y los paneles con un clic.

### Dentro de Claude Code

| Función | Qué hace | Predeterminado · uso de cuota |
|---------|--------------|---------------------|
| **Progress Concierge** (**Resume Last Session** en el menú) | Una sesión nueva empieza con tu última petición, los cambios sin confirmar y las tareas pendientes sin terminar ya entregados a la IA. Sin `/resume`, sin resumen. | Apagado · sin llamadas extra al modelo |
| **Clear Replies** | Claude y Codex responden como lo harían después de que dijeras «no lo entiendo»: primero la conclusión, unas pocas frases sencillas, detalles solo cuando los pides y una explicación sencilla de cualquier término que no puedan evitar. El código, los comandos y los mensajes de error quedan como están escritos. | Apagado · sin llamadas extra al modelo |
| **Panel lateral** | Cuotas, otras conversaciones y trabajos en segundo plano junto a tu trabajo. [Consulta el panel lateral](#panel-lateral-de-claude-code). | Apagado · sin llamadas extra al modelo |
| **Beginner Mode** | Para personas que aprenden a programar y se atascan con los términos de las respuestas de la IA. Después de que Claude Code responde, hasta tres términos técnicos aparecen sobre la instrucción, cada uno con una línea sencilla; los términos que marcas como entendidos vuelven como un cuestionario de opción múltiple 7 días después. Tu historial se queda en tu computador y se abre con `/terms`; se pausa por sí solo una vez que la cuota de 5 horas pasa del 90 %. Cuando Claude edita archivos, Haiku recibe hasta 4.000 caracteres de los cambios y destaca uno. Cuando un comando falla, una tarjeta cita el error y dice qué significa. | Apagado · un poco de cuota de Claude |
| **Quota-Aware Mode** | Cuando una cuota escasea, Claude te avisa antes de una tarea grande que la usaría, y te deja hacer una parte más pequeña o esperar al restablecimiento. Claude también recibe un breve resumen de cuota al inicio de cada conversación. | Apagado · sin llamadas extra al modelo |
| **Auto-start 5-hour timer** | Justo después de que una cuota de 5 horas se restablece, envía a cada herramienta un mensaje diminuto para que la siguiente ventana empiece a contar de inmediato. | Apagado · cuota insignificante |
| **Token-waste health check** | Un escaneo diario de tus registros en busca de lecturas repetidas de archivos y salida ruidosa. Di «show me» y la IA te guía por las correcciones. | Viene con Progress Concierge · sin llamadas extra al modelo |

### Informes y más

- **Informes HTML:** tendencias diarias y semanales de tokens, clasificaciones por proyecto, costo y un Year in Review con un mapa de calor de contribuciones. Exporta .html, .csv o .png completamente sin conexión, con enmascaramiento opcional de nombres de proyecto. Si entregas trabajo de Claude Code a Codex o Antigravity, el informe muestra qué conversaciones usaron cuánto de cada cuota semanal.
- **Integración con la terminal:** `usage status --json` entrega tu cuota de Claude Code, Codex, Antigravity, Grok y Muse a Starship, tmux o tus propios scripts. [Fragmentos listos para usar](DEVELOPMENT.md#quota-status-for-other-tools-usage-status).
- **Notas de versión de herramientas de IA:** una [página](https://getusage.app/blog/updates/) pública, actualizada a diario, de cambios en Claude Code, Codex, Antigravity, Grok Build, Muse Code, GitHub CLI y el propio usage, con resúmenes en lenguaje sencillo en inglés y chino tradicional.
- **Tu disposición:** arrastra el panel a cualquier parte y arrastra las tarjetas de cuota para reordenarlas. **⚙ Settings → Switch Panel…** abre una lista de nombres junto al panel. Haz clic en un nombre o usa las teclas de flecha arriba y abajo para cambiar de panel de inmediato. Los paneles nuevos no vistos se marcan **New** y aparecen arriba. La interfaz sigue el idioma de tu sistema (chino tradicional, chino simplificado, inglés, japonés o coreano), o elige uno del menú **Language**. Con cuatro o más tarjetas de cuota visibles, todas las tarjetas cambian a una disposición compacta; tres o menos conservan la disposición habitual.
- **Colección Plush Pals:** el tema Plush Pals oculta 12 compañeros extra. Desde el 1 de diciembre, uno se desbloquea cada semana y salta a la fila la próxima vez que abres el panel. Cada compañero que conoces se archiva en un libro de coleccionista.
- **Tarjetas para compartir (macOS):** convierte el uso de hoy, o un compañero oculto que hayas encontrado, en una tarjeta con imagen para Threads, X, el portapapeles o Descargas. La tarjeta de uso deja fuera los nombres de proyecto y los costos, y funciona en todos los paneles excepto World Cup 2026.

<details>
<summary>Umbrales, versiones y letra pequeña</summary>

- **Colores de contexto:** la cifra de contexto se vuelve amarilla al 50 % o 200K tokens y roja al 80 % o 400K tokens, lo que ocurra primero. La sugerencia aparece al 70 %, o antes cuando el contexto se llena rápido; en una ventana de 1M aparece a los 500K tokens. Si Claude Code está configurado para compactar automáticamente antes de que la ventana se llene (400K por defecto en modelos de 1M), la cifra se queda amarilla hasta 400K y una advertencia amarilla aparece al 80 % de ese punto. Cuando el color cambia, la línea de estado muestra el conteo de imágenes y la proporción estimada de archivos y salida de comandos.
- **Caché de instrucciones:** la tasa de aciertos necesita Claude Code 2.1.251 o posterior. Durante 10 minutos después de un fallo, la línea de estado dice por qué: el modelo cambió, las herramientas cambiaron, estuviste inactivo más allá del TTL de 5 minutos, y así sucesivamente; eso necesita 2.1.260 o posterior. En versiones anteriores esas partes no aparecen.
- **Notificaciones:** acepta notificaciones del sistema para límites de cuota y recuperaciones. Elige los niveles de alerta en **Usage Alert Notifications → Alert thresholds**: 50 %, 70 %, 80 %, 90 % o 95 % (90 % por defecto). También se te avisa una vez cuando una cuota semanal se restablece antes de tiempo, y tres días antes de que caduque un restablecimiento de uso de Codex sin usar.
- **Tarjeta de Antigravity:** se actualiza cada pocos minutos. Aparece en todos los temas excepto World Cup 2026, que sigue siendo un HUD de dos equipos.
- **Alertas de caída:** Antigravity no está cubierto; no tiene página pública de estado.
- **Token-waste health check:** también señala directorios contaminantes y salida ruidosa de Bash.
- **Linux:** CI verifica `usage setup` en Ubuntu.
- **Progress Concierge:** cuando haces `/resume` de una conversación que estuvo el tiempo suficiente para que su caché caducara, avisa cuántos tokens reenviará el siguiente mensaje y sugiere `/compact` primero.
- **Beginner Mode (macOS y Windows):** los términos aparecen sobre la instrucción en el idioma de tu interfaz. Pulsa 4–6 para marcar un término como entendido, o 9 para los tres; los términos saltados vuelven después de 1, 3 y luego 7 días. Los términos entendidos vuelven como un cuestionario de una pregunta de opción múltiple 7, 21 y luego 60 días después, como máximo uno al día, y una respuesta incorrecta devuelve el término a las pistas. `/terms` abre tu historial de términos y destacados. Elegir términos pregunta a Claude Haiku a través de tu Claude Code, y se pausa mientras tu cuota de 5 horas está al 90 % o más. Si Claude edita archivos, la misma petición envía hasta 4.000 caracteres de esos cambios a Haiku para explicar un cambio o hacer una pregunta corta. Pulsa 7 para ver u ocultar el código. Puedes saltar el destacado o pulsar 0 para descartarlo.
- **Quota-Aware Mode (macOS y Windows):** Claude Code recibe una línea con lo que queda y cuándo se restablece cuando una cuota de 5 horas pasa del 80 %, 90 % o 95 %, o una cuota semanal pasa del 95 %. Cubre Claude Code, Codex, Antigravity y Muse, dice cada nivel una vez por conversación, le dice a Claude una vez cuando una cuota sobre la que advirtió se restablece, y trata cada cuota y grupo de modelos por separado, así que una agotada solo importa para el trabajo que corre en ella. Los incidentes oficiales de Claude Code / API de Claude o API de Codex y su recuperación también notifican a Claude, una vez por cambio de estado en cada conversación. Claude también recibe un breve resumen de cuota al inicio de cada conversación. Después de que `/login` cambia de cuenta, Claude oye una vez que los avisos anteriores de cuota de Claude Code ya no se aplican. Los modelos nuevos y los grupos de cuota de Antigravity de los últimos siete días también se comparten una vez por conversación, junto con si la tabla de precios los conoce.
- **Auto-start 5-hour timer:** Claude recibe Haiku, Antigravity recibe Gemini 4 Hydrogen Low y Codex recibe su modelo más barato. La cuota usada es insignificante. Los pings de Claude y Codex se saltan tus propios hooks y se quedan fuera de `claude --resume` y `codex resume`.
- **Panel:** se queda quieto cuando otra aplicación toma el foco; un segundo clic en el icono de la barra de menús, o Escape, lo cierra. El orden de las tarjetas se comparte entre todos los temas con tarjetas de cuota (todos excepto World Cup 2026) y sobrevive a los reinicios.
- **Informes HTML:** consulta qué conversaciones usaron la mayor parte de cada cuota semanal, enumeradas por los nombres que Claude Code les dio. El enmascaramiento cubre también esos títulos.
- **Notas de versión de herramientas de IA:** los elementos no revisados muestran el texto original de la fuente. Se conserva todo el historial.
- **Notas de la versión:** el primer inicio después de una actualización muestra qué cambió en esa versión, una vez, en el idioma de tu interfaz. Las instalaciones nuevas se lo saltan.

</details>

## Panel lateral de Claude Code

Consulta tu cuota, otras conversaciones y trabajos en segundo plano sin salir de Claude Code. Disponible en macOS y Windows.

<p align="center"><img src="side-pane.en.png" alt="Panel lateral de Claude Code que muestra cuotas, conversaciones y trabajos en segundo plano" width="626"></p>

**Qué verás**

- **Cuotas:** tus límites de 5 horas y semanales.
- **Conversaciones de Claude:** las conversaciones que esperan tu permiso o entrada MCP se marcan en amarillo.
- **Notificaciones de conversación:** aparece una notificación, que empieza con el nombre del proyecto, cuando otra conversación de Claude termina o empieza a esperarte.
- **Última respuesta:** cada fila de conversación muestra la última respuesta del asistente en su segunda línea.
- **Cuenta atrás de la caché:** cada conversación inactiva o en espera muestra cuánto tiempo se mantiene caliente su caché de instrucciones (por ejemplo, «cache 3:42»), en amarillo en el último minuto y «cache cold» una vez que caduca.
- **Trabajos en segundo plano:** incluye los subagentes iniciados por Claude con la herramienta Agent y su estado.

**Cómo activarlo**

1. En el menú de la barra de menús de usage (macOS) o en el menú de la bandeja del sistema (Windows), abre el submenú **Claude Code** y marca **Side pane**.
2. Abre una conversación nueva o ejecuta `/reload-plugins`.
3. Con anchos de terminal ≥144 columnas, el panel se abre a la derecha automáticamente. En terminales más estrechas, escribe `/usage-dash`.

<details>
<summary>Compatibilidad y actualizaciones</summary>

- Requiere un Claude Code reciente con compatibilidad con mods; probado con 2.1.354.
- El panel se acopla a la derecha solo en la disposición de pantalla completa de Claude Code; en caso contrario aparece sobre la instrucción. En Windows, activar el panel también activa la disposición de pantalla completa, y apagar el panel la vuelve a cambiar.
- La Terminal integrada de macOS solo admite 256 colores y puede mostrar un fondo gris. Selecciona un tema oscuro ANSI en `/config`.
- Cuando la aplicación usage se inicia, actualiza automáticamente un panel activado a la versión incluida.

</details>

## Galería de temas

Cambia entre **26 temas visuales** directamente desde la interfaz:

<p align="center">
  <img src="gallery.en.png" alt="Tema Christmas Eve · Tema Phoenix · Tema World Cup 2026 · Tema Sketchbook" />
</p>

<details>
<summary>Consulta los otros 22 temas</summary>

<p align="center">
  <img src="classic.en.png" width="24%" align="top" alt="Tema Classic" />
  <img src="matrix.en.png" width="24%" align="top" alt="Tema Matrix" />
  <img src="win95.en.png" width="24%" align="top" alt="Tema Windows 95" />
  <img src="newspaper.en.png" width="24%" align="top" alt="Tema Newspaper" />
  <img src="cloud_observation.en.png" width="24%" align="top" alt="Tema Cloud Observation" />
  <img src="aquarium.en.png" width="24%" align="top" alt="Tema Midnight Aquarium" />
  <img src="prism_arcade.en.png" width="24%" align="top" alt="Tema Prism Arcade" />
  <img src="stained_glass.en.png" width="24%" align="top" alt="Tema Stained Glass" />
  <img src="origami.en.png" width="24%" align="top" alt="Tema Origami" />
  <img src="black_hole.en.png" width="24%" align="top" alt="Tema Black Hole" />
  <img src="lepidoptera.en.png" width="24%" align="top" alt="Tema Lepidoptera" />
  <img src="migration.en.png" width="24%" align="top" alt="Tema Migration" />
  <img src="catppuccin.en.png" width="24%" align="top" alt="Tema Catppuccin" />
  <img src="heart_monitor.en.png" width="24%" align="top" alt="Tema Heart Monitor" />
  <img src="maple.en.png" width="24%" align="top" alt="Tema Maple Dusk" />
  <img src="felt.en.png" width="24%" align="top" alt="Tema Plush Pals" />
  <img src="skyline.en.png" width="24%" align="top" alt="Tema Skyline" />
  <img src="snow_village.en.png" width="24%" align="top" alt="Tema Snow Village" />
  <img src="firefly_forest.en.png" width="24%" align="top" alt="Tema Firefly Forest" />
  <img src="sun_moon_lake.en.png" width="24%" align="top" alt="Tema Sun Moon Lake" />
  <img src="sky_lanterns.en.png" width="24%" align="top" alt="Tema Sky Lanterns" />
  <img src="shoji.en.png" width="24%" align="top" alt="Tema Shoji" />
</p>

</details>

## Comparación

A diciembre de 2026. ccusage y TokenTracker leen muchas más herramientas de IA; `usage` se centra en cinco y en sus cuotas.

| Función | usage | ccusage | TokenTracker |
|---------|:-----:|:-------:|:------------:|
| Aplicación de barra de menús o bandeja del sistema | macOS, Windows | — | macOS, Windows, Linux |
| Informes de tokens y costo | ✅ | ✅ | ✅ |
| Cuota en vivo de 5 horas y semanal | ✅ | Solo bloques estimados de 5 horas de Claude | ✅ |
| Cuota de Muse Code | ✅ | — | ✅ |
| Estado del servicio desde páginas oficiales de estado | Claude, Codex | — | 8 proveedores |
| Ayudantes de Claude Code (Clear Replies, Progress Concierge, modos Beginner y Quota-Aware, panel lateral, health check) | ✅ | — | — |
| Notas de versión de herramientas de IA | ✅ | — | — |
| Licencia de código abierto | AGPL-3.0 | MIT | MIT |

## Cuando usage no es la opción adecuada

- Solo vives en la terminal y no quieres otro icono en la barra de menús corriendo en segundo plano: una comprobación puntual por CLI encaja mejor.
- No usas Claude Code, Codex, Antigravity, Grok CLI, Muse Code ni Claude Desktop: no hay datos de uso que `usage` pueda leer.
- Quieres una barra de menús en Linux. Hoy solo macOS y Windows tienen una, aunque la interfaz de terminal (`uvx usage-cli`) corre en Linux.

## Compatibilidad con Windows

Windows tiene la experiencia central completa: la interfaz de la bandeja del sistema con los mismos 26 temas que macOS, el hook de línea de estado de Claude Code y el análisis del historial de Codex funcionan de forma nativa. La interfaz de la bandeja requiere Microsoft Edge WebView2 Runtime, que normalmente viene incluido con Windows 10 y 11.

<details>
<summary>Icono de la bandeja, etiqueta en la barra de tareas y otras diferencias</summary>

El icono de la bandeja del sistema muestra el porcentaje de cuota de sesión restante para Claude o Codex. Elige **Tray Display Source → Claude Code / Codex** en el menú del clic derecho o en el menú del panel; el cambio se aplica de inmediato y sobrevive a los reinicios (predeterminado: Claude). Si Codex no tiene ventana de sesión, el icono usa en su lugar su cuota semanal y la información sobre herramientas identifica esa ventana. Los datos de cuota que faltan muestran `--`. La información sobre herramientas enumera las herramientas cuyas tarjetas se muestran, con la fuente seleccionada primero y siempre incluida; Windows limita una información sobre herramientas a 127 caracteres, así que una lista larga se corta. Haz clic izquierdo para abrir los temas de cuota en WebView2. El clic derecho también ofrece **Switch Panel…**, Reset Panel Position y Quit. Refresh, launch at login y las comprobaciones de actualización están en el menú del panel.

Activa **Show Taskbar Quota** en cualquiera de los dos menús para obtener una etiqueta transparente `Codex: 92% left` dentro de la barra de tareas, inmediatamente a la izquierda del área de notificación. Sigue la posición de la barra de tareas, la escala y el tema claro/oscuro, y se oculta durante el uso en pantalla completa o el ocultamiento automático de la barra de tareas. Haz clic en la etiqueta para abrir el panel. Si los botones dejan espacio insuficiente, se mueve justo fuera de la barra de tareas. El icono normal de la aplicación sigue siendo un punto de entrada al menú; la etiqueta sigue la fuente y la ventana de cuota seleccionadas. Haz clic derecho en la etiqueta para abrir el mismo menú que el icono de la bandeja. **Taskbar Services** muestra hasta cuatro servicios a la vez, y **Tray Number** cambia entre cuota restante y cuota usada. Cuando la cuota se agota, la etiqueta cuenta hacia atrás hasta su recuperación.

El panel se abre en la parte inferior derecha del área de trabajo en lugar de junto al icono de la bandeja, y las indicaciones de actualización usan un cuadro de diálogo Sí/No del sistema.

Windows PowerShell 5.1 estropea el texto no ASCII cuando guardas la salida de un comando con `>`. Ejecuta primero `[Console]::OutputEncoding = [Text.Encoding]::UTF8` en esa ventana.

</details>

## Solución de problemas

Si la barra de menús muestra `--`, normalmente no está roto: solo que aún no hay datos locales.

| Síntoma | Causa probable | Solución |
|---------|--------------|-----|
| La barra de menús muestra `--` | Aún no hay datos, o el hook de Claude Code no se ha actualizado | Ejecuta una conversación de Codex. Para Claude Code, haz clic en «Set Up Status Line» (desde el código fuente: `python3 main.py --setup`) |
| `ImportError` de `main.py` dentro de `usage.app` | El `main.py` incluido necesita el intérprete propio del paquete y no puede ejecutarse a mano | No ejecutes esa copia. Haz clic en «Set Up Status Line» en la aplicación, o clona el repositorio para ejecutar desde el código fuente |
| Pulsaste «Quit» por accidente | Proceso terminado | Vuelve a iniciar `usage.app` desde Spotlight o Aplicaciones. (`launchctl start com.lollapalooza.usage` solo funciona si activaste Launch at Login.) |
| El estado dice «N minutes stale» | Claude Code no está en ejecución | Abre Claude Code y déjalo correr |
| La sección de Codex está vacía | No se encontró historial de Codex | Ejecuta una conversación de Codex para generar registros |
| El costo de hoy muestra $0.00 | Falta el precio del modelo | Borra `~/.usage/pricing_cache.json` o consulta `USAGE_DEBUG=1` |
| Falta la tarjeta de Antigravity | La aplicación de escritorio está cerrada y la CLI no está disponible | Abre Antigravity y déjala en ejecución, o instala la CLI e inicia sesión en ella |

## Privacidad y fuentes de datos

- **Registros locales:** las cifras de tokens y costo de Claude Code, Codex, Grok CLI y Muse Code se leen de archivos de registro en tu máquina. Su contenido nunca se sube.
- **Claude Desktop:** sin la CLI de Claude Code ni una línea de estado, mantén Claude Desktop abierto y `usage` lee su historial local de uso del plan. No se necesitan cookies, tokens de inicio de sesión ni llamadas a la API. Las horas de restablecimiento aparecen solo cuando su caché local las confirma; nunca se estiman.
- **Antigravity**, solo si lo usas, necesita acceso a la red. Para su cuota, usage primero ejecuta `agy -p /usage` sin llamar a un modelo. Si la CLI no está disponible o la consulta falla, usage pregunta a la aplicación de escritorio de Antigravity en ejecución a través de `127.0.0.1`, una dirección que se queda en tu computador. Si eso también falla, usage se conecta al punto de acceso oficial de cuota de Google con la credencial OAuth que la CLI guardó al iniciar sesión. Según la versión de la CLI, usage lee la credencial del llavero de macOS, del Administrador de credenciales de Windows o de un archivo local de token. `usage` nunca vuelve a escribir esa credencial y conserva cualquier token de acceso actualizado solo en memoria; la llamada en sí lee metadatos de cuota.
- **Cuota de Muse:** Muse no guarda ningún archivo de cuota localmente. `usage` primero ejecuta `muse usage --json` (compatible desde Muse 1.4.13, sin llamada al modelo) y guarda la cuota devuelta en `~/.usage/muse_quota.json`. Si no hay ninguna lectura disponible, recurre a `muse exec` en una carpeta vacía con `--no-session-log` a través del propio inicio de sesión de Muse, lo que se conecta a Muse y hace una pequeña llamada al modelo usando un poco de cuota de Muse. Con Muse instalado y una conversación disponible, obtiene la primera instantánea. Una vez que la instantánea tiene más de 5 minutos, vuelve a ejecutar `muse usage --json`, como máximo cada 5 minutos; solo una instantánea de más de 30 minutos con una conversación de Muse más reciente puede llevar a la alternativa de `muse exec`. Después de una comprobación fallida con `muse exec`, espera al menos 30 minutos y requiere un uso nuevo de Muse antes de reintentarlo. Cuando `muse usage --json` informa de que la cuenta no tiene asignación de suscripción, `usage` borra la instantánea y la tarjeta desaparece. Oculta su tarjeta en **Hide Sections**.
- **Cuota de Codex y restablecimientos de uso:** si la CLI de Codex está instalada, `usage` inicia `codex app-server` como máximo cada 30 minutos, o cuando haces clic en Refresh Now o abres un informe, y le pregunta por tu cuota actual y tus restablecimientos de uso (`account/rateLimits/read`), que lee de tu cuenta de Codex. La cuota incluye el uso de tus otros computadores y de la web. No se usa ninguna llamada al modelo ni ninguna cuota. El resultado se guarda en `~/.usage/codex_reset_credits.json`.
- **Otra actividad de red en segundo plano:** páginas públicas de estado de Claude y Codex para señalar caídas, una tabla pública de precios de modelos para estimar el costo (sin conexión se usan los precios integrados) y una comprobación ocasional en GitHub de una versión nueva.
- **Beginner Mode**, solo si lo activas, envía la última respuesta de Claude Code a Claude Haiku a través de tu propio inicio de sesión de Claude Code para elegir términos. Para elegir un destacado, Haiku también recibe los cambios de código de ese turno (hasta 4.000 caracteres) y los comandos no de solo lectura que Claude ejecutó (hasta 1.500 caracteres), cuando están disponibles. Si Claude editó archivos o ejecutó cualquiera de esos comandos, Haiku también recibe hasta 6.000 caracteres de tu petición. Cuando un comando falla, Haiku recibe una línea del error (hasta 200 caracteres), como máximo dos por turno. Tu lista de términos, tu historial de destacados y los conteos de tokens de Haiku se quedan en `~/.usage/glossary.json`.
- **Historial a largo plazo:** Claude Code borra las transcripciones de más de 30 días por defecto. Mientras la aplicación corre, `usage` guarda totales diarios en `~/.usage/usage_snapshot.json` y `~/.usage/year_ledger.json` cada 6 horas, para que los informes conserven días más antiguos. Nada sale de tu máquina. Cuando te muevas a un computador nuevo, copia también toda la carpeta `~/.usage/`.

<details>
<summary>Cómo se lee la cuota de Claude Desktop</summary>

Cuando los archivos de cuota de Claude Code no están disponibles, `usage` lee el `plan-usage-history.json` local de Claude Desktop, incluidas las instalaciones de Microsoft Store en Windows. Cuando una respuesta reciente en su caché HTTP local de Chromium coincide con la organización, `usage` también lee las horas exactas de restablecimiento de sesión y semanal. Se leen tres formatos de caché de Chromium: la caché de archivos por bloques, la caché simple que usan las versiones actuales de Desktop para macOS y la caché SQL que usan las versiones actuales para Windows, que Desktop puede bloquear mientras está abierto. Si falta el archivo de historial, `usage` lee la cuota solo de esa caché, pero solo para la organización en la que Claude Code ha iniciado sesión y solo de una respuesta de menos de 24 horas. Las observaciones en caché más recientes tienen prioridad sobre las muestras de historial limitadas; la caché más antigua debe coincidir con los porcentajes. Los datos de caché que faltan, no son compatibles, están caducados o son incoherentes dejan la cuenta atrás como desconocida.

Las muestras de Desktop normalmente se actualizan cada 5–15 minutos. El panel muestra la edad de la observación, la marca como obsoleta después de 30 minutos y deja de mostrarla después de 24 horas. Una lectura de 5 horas de más de 5 horas sin hora de restablecimiento conocida se oculta. Cuando Claude Code ha iniciado sesión, solo se usan las muestras de su organización; en caso contrario se usa la muestra más reciente. Los perfiles de escritorio personalizados no se descubren. Estas cachés de cuota no contienen conteos de tokens por proyecto. Las sesiones de Desktop que también escriben registros compatibles de Claude Code en `~/.claude/projects/` se cuentan en los informes existentes de proyecto/tokens.

</details>

### Política de firma de código

Firma de código gratuita proporcionada por [SignPath.io](https://about.signpath.io/), certificado de [SignPath Foundation](https://signpath.org/).

Roles del equipo:

- Confirmadores y revisores: [aqua5230](https://github.com/aqua5230)
- Aprobadores: [aqua5230](https://github.com/aqua5230)

Política de privacidad: este programa no transferirá ninguna información a otros sistemas de red a menos que lo solicite específicamente el usuario o la persona que lo instala u opera. Consulta [Privacidad y fuentes de datos](#privacidad-y-fuentes-de-datos) para ver las llamadas de red que `usage` hace en tu nombre y cómo evitarlas.

## Desarrollo

¿Compilas desde el código fuente, configuras agentes personalizados o ejecutas la TUI de terminal? Consulta la **[documentación de desarrollo](DEVELOPMENT.md)**.

## Licencia

Con licencia AGPL-3.0-only (consulta [LICENSE](../LICENSE)). Si bifurcas o redistribuyes una versión modificada, por favor acredita al autor original y enlaza de vuelta a:
https://github.com/aqua5230/usage
