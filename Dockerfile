# Una sola vez, para el FROM y para la etiqueta que dice qué base es esta
ARG BASE_IMAGE=alpine:3.25.1
FROM ${BASE_IMAGE}
ARG BASE_IMAGE

ARG VERSION=2.0.0

# Las etiquetas OCI estándar. La versión sale del mismo VERSION que elige el tag
# que se descarga, y es lo que permite a docker-controller-bot (y a Watchtower,
# Diun, Portainer…) avisar de una actualización con números y no con fechas
LABEL org.opencontainers.image.title="wakebot" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.source="https://github.com/dgongut/wakebot" \
      org.opencontainers.image.url="https://hub.docker.com/r/dgongut/wakebot" \
      org.opencontainers.image.licenses="GPL-3.0" \
      org.opencontainers.image.description="Wake, shut down and reboot the devices of your network from Telegram." \
      org.opencontainers.image.documentation="https://github.com/dgongut/wakebot#readme" \
      org.opencontainers.image.authors="dgongut" \
      org.opencontainers.image.base.name="${BASE_IMAGE}"

# Sin PYTHONUNBUFFERED, docker logs se queda vacío si el contenedor no lleva tty
ENV TZ=UTC \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Lo que hay en src/ va a /app, sin src/: ver ENTRYPOINT
RUN apk add --no-cache python3 py3-pip tzdata openssh-client && \
    wget -q "https://github.com/dgongut/wakebot/archive/refs/tags/v${VERSION}.tar.gz" -O /tmp/wakebot.tar.gz && \
    tar -xf /tmp/wakebot.tar.gz -C /tmp && \
    mv /tmp/wakebot-${VERSION}/src/* /tmp/wakebot-${VERSION}/requirements.txt /tmp/wakebot-${VERSION}/LICENSE /app/ && \
    rm -rf /tmp/wakebot.tar.gz /tmp/wakebot-${VERSION} && \
    pip3 install --no-cache-dir --break-system-packages --root-user-action=ignore -r requirements.txt

# Mal si Telegram lleva 10 minutos sin contestar: con menos saltaría en los cortes
# de unos minutos que tiene casi todas las noches. El bot toca el fichero en cada
# consulta (HEARTBEAT_PATH, en config.py)
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD [ $(($(date +%s) - $(stat -c %Y /tmp/wakebot.heartbeat 2>/dev/null || echo 0))) -lt 600 ]

# No puede cambiar, ni wakebot.py moverse de /app: al actualizar recreando el
# contenedor sin su compose, como hace docker-controller-bot, se puede quedar la
# orden de arranque del antiguo
ENTRYPOINT ["python3", "wakebot.py"]

# Cuándo y de qué commit, pasados al construir:
#   --build-arg BUILD_DATE=$(date -u +%Y-%m-%dT%H:%M:%SZ) --build-arg VCS_REF=$(git rev-parse HEAD)
# Al final a propósito: cambian en cada construcción, y lo que fuera detrás se
# reconstruiría siempre en vez de salir de la caché
ARG BUILD_DATE
ARG VCS_REF
LABEL org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.revision="${VCS_REF}"
