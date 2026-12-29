# wakebot
[![](https://badgen.net/badge/icon/github?icon=github&label)](https://github.com/dgongut/wakebot)
[![](https://badgen.net/badge/icon/docker?icon=docker&label)](https://hub.docker.com/r/dgongut/wakebot)
[![](https://badgen.net/badge/icon/telegram?icon=telegram&label)](https://t.me/dockercontrollerbotnews)
[![Docker Pulls](https://badgen.net/docker/pulls/dgongut/wakebot?icon=docker&label=pulls)](https://hub.docker.com/r/dgongut/wakebot/)
[![Docker Stars](https://badgen.net/docker/stars/dgongut/wakebot?icon=docker&label=stars)](https://hub.docker.com/r/dgongut/wakebot/)
[![Docker Image Size](https://badgen.net/docker/size/dgongut/wakebot?icon=docker&label=image%20size)](https://hub.docker.com/r/dgongut/wakebot/)
![Github stars](https://badgen.net/github/stars/dgongut/wakebot?icon=github&label=stars)
![Github forks](https://badgen.net/github/forks/dgongut/wakebot?icon=github&label=forks)
![Github last-commit](https://img.shields.io/github/last-commit/dgongut/wakebot)
![Github license](https://badgen.net/github/license/dgongut/wakebot)

<h3 align="center">
  ReadMe en Español
  <span> | </span>
  <a href="./README_EN.md">ReadMe in English</a>
</h3>

![WakeBot](assets/cover-es.png)

Despierta, apaga y reinicia desde Telegram los equipos de tu red

<!-- dockerhub:skip -->
<table>
  <tr>
    <th width="33%">⚡️ <code>/start</code></th>
    <th width="33%">📋 La ficha de cada uno</th>
    <th width="33%">➕ <code>/add</code></th>
  </tr>
  <tr>
    <td><img src="assets/panel-es.png" alt="Panel con los dispositivos y cuáles responden"></td>
    <td><img src="assets/device-es.png" alt="Ficha de un dispositivo, con botones para apagarlo y reiniciarlo"></td>
    <td><img src="assets/add-es.png" alt="Equipos encontrados en la red"></td>
  </tr>
</table>
<!-- /dockerhub:skip -->

- ✅ Despierta equipos con Wake on LAN y te dice cuándo están encendidos de verdad
- ✅ Apágalos y reinícialos por SSH, con clave y nunca con contraseña
- ✅ Encuentra solo los equipos de tu red: para añadir uno no te hace falta saber ni su MAC
- ✅ Llega a otras VLAN: por el router, o a través de otro equipo que esté en ellas
- ✅ Todo en un panel que se actualiza en su sitio, sin llenar el chat
- ✅ `/wake nombre` para ir directo, también con `/shutdown` y `/reboot`
- ✅ En privado o en un grupo, con varios administradores
- ✅ Español e inglés

<!-- dockerhub:skip -->
¿Lo buscas en [![](https://badgen.net/badge/icon/docker?icon=docker&label)](https://hub.docker.com/r/dgongut/wakebot)?
<!-- /dockerhub:skip -->
<!-- dockerhub:only
📦 Código fuente, incidencias y documentación completa en [GitHub](https://github.com/dgongut/wakebot).
-->

🖼️ Si deseas establecerle el icono al bot de telegram, te dejo [aquí](https://raw.githubusercontent.com/dgongut/pictures/main/WakeBot/WakeBot.png) el icono en alta resolución. Solo tienes que descargarlo y mandárselo al @BotFather en la opción de BotPic.

## Puesta en marcha

```yaml
services:
    wakebot:
        environment:
            - TELEGRAM_TOKEN=
            - TELEGRAM_ADMIN=
            - TZ=Europe/Madrid
            #- TELEGRAM_GROUP=
            #- TELEGRAM_THREAD=1
            #- LANGUAGE=ES
            #- TELEMETRY=false
        volumes:
            - /ruta/para/guardar/los/dispositivos:/app/data # CAMBIAR LA PARTE IZQUIERDA
        image: dgongut/wakebot:latest
        container_name: wakebot
        restart: always
        network_mode: host
```

```bash
docker compose up -d
```

Abre Telegram, envíale `/start` a tu bot y añade el primer dispositivo.

> [!IMPORTANT]
> `network_mode: host` es imprescindible. Sin él, el contenedor está en una red propia de la que no salen ni la señal para despertar ni la búsqueda de equipos.

> [!WARNING]
> Mapea siempre un volumen en `/app/data`: ahí están tus dispositivos, los ajustes y la clave SSH del bot. Sin él se pierden al actualizar. Con esa clave se entra en los equipos en los que la autorices, así que no compartas la carpeta.

> [!NOTE]
> Los mensajes llevan títulos, tablas y los botones dentro, algo que Telegram añadió durante el verano de 2026: usa una app de Telegram actualizada.

| CLAVE  | OBLIGATORIO | VALOR |
|:------------- |:---------------:| :-------------|
|TELEGRAM_TOKEN |✅| Token del bot |
|TELEGRAM_ADMIN |✅| ChatId del administrador (se puede obtener hablándole al bot Rose escribiendo /id). Admite varios separados por comas. Por ejemplo 12345,54431,55944 |
|TELEGRAM_GROUP |❌| ChatId del grupo, si el bot va a formar parte de uno. Tiene que ser administrador del grupo |
|TELEGRAM_THREAD |❌| Tema dentro de un supergrupo; valor numérico (2,3,4..). Por defecto 1. Se utiliza junto con TELEGRAM_GROUP |
|TZ |❌| Zona horaria del log, por ejemplo Europe/Madrid. Por defecto UTC |
|LANGUAGE |❌| Idioma con el que empieza, ES o EN. Por defecto ES. Después se cambia en `/settings` |
|TELEMETRY |❌| `false` para desactivar las [estadísticas anónimas](#estadísticas-anónimas) sin pasar por `/settings` |

<details>
<summary>🔄 ¿Vienes de la 0.9 o la 1.x? No tienes que cambiar nada</summary>

- Tus dispositivos siguen donde estaban, y los botones de los mensajes antiguos siguen valiendo.
- `tty: true` ya no hace falta para ver el log. Puedes quitarlo o dejarlo.
- Si le escribes al bot en privado te contesta en privado, aunque uses un grupo.
- Eliminar un dispositivo ahora pide confirmación.
- Las [estadísticas anónimas](#estadísticas-anónimas) vienen activadas. Tienes 10 minutos desde el primer arranque para apagarlas en `/settings` antes de que se envíe nada, o pon `TELEMETRY=false` antes de actualizar.

</details>

## Comandos

| COMANDO | QUÉ HACE |
|:------------- | :-------------|
| `/start` | El panel: tus dispositivos, cuáles responden y un botón para cada cosa. `/list` hace lo mismo |
| `/wake` · `/wake nombre` | Despierta un dispositivo |
| `/shutdown` · `/shutdown nombre` | Lo apaga por SSH, tras confirmarlo |
| `/reboot` · `/reboot nombre` | Lo reinicia por SSH, tras confirmarlo |
| `/add` | Añade un dispositivo |
| `/settings` | Idioma, clave SSH del bot y estadísticas anónimas |
| `/rename` · `/remove` · `/ssh` | Atajos a lo que ya está en la ficha de cada dispositivo |
| `/version` · `/donate` | La versión instalada, y cómo apoyar el proyecto |

## Añadir un dispositivo

<!-- dockerhub:skip -->
![Añadir un dispositivo buscándolo en la red](assets/new-es.png)
<!-- /dockerhub:skip -->

Con el equipo **encendido**, `/add` → *Buscar en mi red*: tócalo en la lista y ponle un nombre. Si prefieres escribir su IP, el bot averigua la MAC. Solo te la pide si el equipo está apagado o en otra red.

Para que Wake on LAN funcione, el equipo tiene que estar conectado por cable y tenerlo activado, casi siempre en dos sitios: en la BIOS/UEFI y en la tarjeta de red del sistema operativo.

> 🟢 y 🔴 dicen si el equipo contesta al ping. Windows lo bloquea de fábrica, y entonces parece apagado aunque no lo esté: se permite en su cortafuegos, en la regla *Archivos e impresoras compartidos (petición eco: ICMPv4 de entrada)*.

## Apagar y reiniciar

<!-- dockerhub:skip -->
![Pasos para configurar el SSH de un equipo, y la conexión ya probada](assets/ssh-es.png)
<!-- /dockerhub:skip -->

El bot entra en el equipo por SSH y ejecuta el comando que lo apaga. En su ficha, *🔑 Configurar el apagado*:

1. Escribe el usuario. Si es otra dirección u otro puerto, `usuario@equipo:2222`.
2. Elige el sistema: Linux o NAS, Windows, macOS, o tus propios comandos.
3. Copia el comando que te da el bot y ejecútalo **una vez** en el equipo, para que le deje entrar.
4. Pulsa *🔌 Probar la conexión*. No apaga nada: solo comprueba que entra y que tiene permiso.

La clave es del bot, se crea sola y la misma vale para todos tus equipos. Lo que necesita cada uno:

| Sistema | Qué necesita |
|:---|:---|
| Linux | El servidor SSH en marcha. Con un usuario que no sea `root`, permiso para apagar sin contraseña: el bot te da también ese comando |
| NAS | Activar SSH en su panel, y que el usuario tenga carpeta de inicio: es donde se guarda la clave. En un Synology sin el servicio de inicio de usuario no la hay, y el comando falla con `cannot create directory`. Ahí se puede usar `root`, si tu NAS le deja entrar con clave, ejecutando el comando tras un `sudo -i` |
| Windows | *Servidor de OpenSSH*, en Características opcionales, y un usuario administrador |
| macOS | *Sesión remota*, en Ajustes del Sistema → General → Compartir |

<details>
<summary>🔑 Prefiero usar mi propia clave, o la de docker-controller-bot</summary>

Monta la carpeta en la que está, en solo lectura:

```yaml
        volumes:
            - ~/.ssh:/root/.ssh:ro
```

El bot prueba también `id_ed25519`, `id_ecdsa` e `id_rsa` de esa carpeta, y respeta su `config` y su `known_hosts`. No pueden tener passphrase: no hay nadie para teclearla.

</details>

<details>
<summary>🛡️ Cómo de seguro es</summary>

- El bot nunca pide ni guarda contraseñas.
- La primera vez que entra en un equipo recuerda su clave. Si un día cambia no entra, y te avisa: es lo normal si lo has reinstalado, y si no, puede que no sea él.
- Lo más prudente es un usuario solo para esto que únicamente pueda apagar y reiniciar, que es justo lo que permite el comando de `sudo` que da el bot.
- Solo obedece a los de `TELEGRAM_ADMIN`.

</details>

## Equipos en otra VLAN

<!-- dockerhub:skip -->
![Elegir cómo se despierta un equipo de otra red](assets/vlan-es.png)
<!-- /dockerhub:skip -->

La señal que despierta a un equipo no pasa sola de una red a otra. Hay tres formas de que llegue, y las dos primeras no necesitan configurar nada en el bot:

| Forma | Qué necesita |
|:---|:---|
| **El servidor también está en esa VLAN** | Una interfaz en ella con su IP. El bot manda la señal por todas |
| **El router la deja pasar** | Permitir la difusión dirigida (*directed broadcast*) hacia esa VLAN, por UDP al puerto 9. No todos los routers pueden |
| **Otro equipo la manda por el bot** | Uno de esa VLAN, siempre encendido y con el SSH ya configurado en el bot. No hay que tocar el router, más allá de dejar pasar el SSH |

La tercera se elige en la ficha del que quieres despertar: *✏️ Editar* → *🌐 Cómo despertarlo*. El que manda la señal tiene que ser un Linux, un NAS o un router con Python, Perl, `wakeonlan` o `etherwake`. Ahí mismo puedes escribir la dirección de difusión, si esa red no acaba en `.255`.

> Si un equipo de otra VLAN despierta recién apagado pero no horas después, es que la señal no está cruzando: al principio el router aún recuerda su MAC y se la entrega. Usa una de las tres formas de arriba.

## Estadísticas anónimas

Desde la 2.0.0 el bot envía una vez al día unas cifras anónimas para saber cuánta gente lo usa y qué funciones se usan más. Son públicas: [stats.dgongut.com/wakebot](https://stats.dgongut.com/wakebot).

**Qué se envía:** cuántos dispositivos hay, cuántos tienen SSH o están en otra red, el idioma, la versión, la arquitectura, y cuántas veces se ha usado cada comando y cada botón. La lista completa está en [la página de privacidad](https://stats.dgongut.com/wakebot/privacy), y el servidor descarta cualquier dato que no esté en ella.

**Qué no se envía nunca:** nombres, IP, MAC, usuarios, comandos, IDs de Telegram ni nada de lo que escribes. Tu IP no se guarda.

**Cómo se desactiva:** desde `/settings` → *Estadísticas anónimas*, o con `TELEMETRY=false`. Al desactivarlas se borra también el identificador de la instalación. Con *👀 Ver qué se envía* ves exactamente lo que llevaría el próximo envío.

Nada se envía hasta que el bot lleva 10 minutos en marcha, ni si `/app/data` no es un volumen.

<!-- dockerhub:skip -->
---

## Solo para desarrolladores - Ejecución con código local

```
wakebot/
├── Dockerfile                  # la imagen publicada: descarga el código del tag
├── docker-compose.yaml         # para probar el código local
├── requirements.txt
├── .env-example
├── src                         # el código del bot, que en la imagen va a /app
│   ├── wakebot.py              # el arranque: no se puede mover ni renombrar
│   ├── handlers.py             # qué hace cada comando, botón y respuesta
│   ├── screens.py              # qué dice cada pantalla y qué botones lleva
│   ├── chat.py                 # mandar, cambiar y borrar mensajes
│   ├── rich_text.py            # títulos, tablas y listas
│   ├── network.py              # Wake on LAN, ping y búsqueda de equipos
│   ├── power.py                # SSH
│   ├── device_store.py         # los dispositivos guardados
│   ├── settings.py · storage.py · config.py · i18n.py · logger.py
│   ├── stats.py                # las estadísticas anónimas
│   └── locale                  # los textos
├── tests
├── dev
│   ├── Dockerfile_local
│   ├── lab                     # una casa simulada, con equipos que se apagan y se despiertan
│   └── readme_images.sh        # vuelve a dibujar las imágenes de assets/
└── assets
```

Copia `.env-example` como `.env` y rellena tus valores, con un bot distinto del que uses a diario. Git ignora `.env` y `./data`, donde se guardan los dispositivos de prueba.

```bash
docker compose up -d --build
```

Los tests no necesitan ni red ni Telegram:

```bash
pip install -r requirements.txt && python3 -m unittest discover -s tests
```

Para probar el bot sin apagar nada de verdad hay un laboratorio en Docker: dos redes unidas por un router y equipos que al apagarse se quedan sin IP y solo arrancan si les llega su señal. Sirve también en un Mac o un Windows, donde `network_mode: host` no llega a la red:

```bash
dev/lab/lab.sh check
```

prueba el ciclo completo en un minuto, sin Telegram. Con `up` se conecta el bot de tu `.env` a esa casa, con `log` se ve lo que le pasa a cada equipo y con `down` se desmonta.

Para publicar una versión se cambia en `src/config.py` y en `Dockerfile` (un test comprueba que coinciden) y se sube su tag, `v2.0.0`. GitHub Actions pasa las pruebas, construye la imagen para todas las arquitecturas, la publica en Docker Hub y actualiza allí la descripción.
<!-- /dockerhub:skip -->
