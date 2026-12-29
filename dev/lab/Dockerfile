# Un equipo del laboratorio: ver machine.py
FROM alpine:3.25.1
RUN apk add --no-cache python3 openssh-server sudo iproute2 procps-ng && \
    passwd -u root 2>/dev/null; \
    adduser -D ana && echo 'ana:ana' | chpasswd && echo 'ana ALL=(ALL) ALL' > /etc/sudoers.d/ana && \
    for order in poweroff reboot; do \
        rm -f /sbin/$order /usr/sbin/$order; \
        printf '#!/bin/sh\n[ "$(id -u)" = 0 ] || { echo "%s: must be superuser." >&2; exit 1; }\necho %s > /run/power\n' $order $order > /usr/sbin/$order; \
        chmod 755 /usr/sbin/$order; [ -e /sbin/$order ] || ln -s /usr/sbin/$order /sbin/$order; \
    done
COPY machine.py /
CMD ["python3", "/machine.py"]
