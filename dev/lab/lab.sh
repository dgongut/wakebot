#!/bin/sh
# El laboratorio: una casa de mentira con equipos que se apagan y se despiertan.
#
#   dev/lab/lab.sh check          prueba el bot entero contra ella, sin Telegram
#   dev/lab/lab.sh up             la monta y conecta el bot del .env
#   dev/lab/lab.sh log            lo que le va pasando a cada equipo
#   dev/lab/lab.sh shell equipo   entra en uno (servidor, pc-salon…) como ana
#   dev/lab/lab.sh down           lo desmonta todo
#
# nas y pi-taller ya dejan entrar al bot. En los demás hay que autorizarlo con lo
# que él mismo diga, en lab.sh shell; la contraseña de ana para sudo es «ana».
set -eu
cd "$(dirname "$0")"
MACHINES="nas servidor raspberry pc-salon pi-taller pc-taller"

inside() { docker compose run --rm -T --no-deps "$@"; }

seed() {
	# El bot empieza con unos cuantos ya guardados. raspberry no, para encontrarla
	mkdir -p data
	[ -f data/devices ] || cat > data/devices <<-'JSON'
		[
		    {"name": "NAS", "mac": "02:77:01:00:00:10", "ip": "10.77.1.10", "ssh": "root@10.77.1.10"},
		    {"name": "Servidor", "mac": "02:77:01:00:00:20", "ip": "10.77.1.20"},
		    {"name": "PC del salón", "mac": "02:77:01:00:00:35", "ip": "10.77.1.35"},
		    {"name": "Pi del taller", "mac": "02:77:20:00:00:10", "ip": "10.77.20.10", "ssh": "root@10.77.20.10"},
		    {"name": "PC del taller", "mac": "02:77:20:00:00:15", "ip": "10.77.20.15"}
		]
	JSON
	authorize=$(inside --entrypoint python3 wakebot -c "import power; print(power.authorize_command(power.public_key()))" 2>/dev/null)
	for machine in nas pi-taller; do docker exec "lab-$machine" sh -c "$authorize"; done
}

case "${1:-}" in
	up)
		docker compose up -d --build router $MACHINES
		seed
		docker compose up -d --build wakebot ;;
	check)
		export BOOT_SECONDS=4
		docker compose down -t 1 >/dev/null 2>&1 || true
		docker compose build -q 2>/dev/null
		docker compose up -d router $MACHINES >/dev/null 2>&1
		shared=$(mktemp -d)
		trap 'rm -rf "$shared"' EXIT
		docker compose run --rm -T --no-deps -v "$PWD/../..:/repo:ro" -v "$shared:/shared" -e PYTHONDONTWRITEBYTECODE=1 \
			--entrypoint "sh -c 'ip route replace 10.77.20.0/24 via 10.77.1.254; exec python3 /repo/dev/lab/check.py'" wakebot &
		running=$!
		# Lo que el bot pide ejecutar en un equipo se ejecuta en él, como haría su dueño
		while kill -0 $running 2>/dev/null; do
			for asked in "$shared"/*.sh; do
				[ -f "$asked" ] || continue
				name=$(basename "$asked" .sh)
				docker exec -i -u "${name#*.}" -e HOME="$([ "${name#*.}" = root ] && echo /root || echo "/home/${name#*.}")" "lab-${name%.*}" sh < "$asked" || echo "(ha fallado en ${name%.*})"
				mv "$asked" "$asked.done"
			done
			sleep 0.3
		done
		wait $running && result=0 || result=$?
		[ $result = 0 ] || { echo "== Lo que les ha pasado a los equipos"; docker compose logs --no-log-prefix $MACHINES | sort; }
		docker compose down -t 1 >/dev/null 2>&1
		exit $result ;;
	log) docker compose logs -f --no-log-prefix --tail 20 $MACHINES ;;
	shell) docker exec -it "lab-$2" su - ana ;;
	down) docker compose down -t 1; echo "Los datos del bot siguen en dev/lab/data" ;;
	*) sed -n '2,12s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
