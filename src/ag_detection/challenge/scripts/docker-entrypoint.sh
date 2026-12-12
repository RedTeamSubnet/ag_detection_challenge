#!/usr/bin/env bash
set -euo pipefail


echo "[INFO]: Running '${AGD_CHALLENGE_API_SLUG}' docker-entrypoint.sh..."


_ts()
{
	tailscale --socket="${TS_SOCKET}" "$@"
}


_running()
{
	_ts status --json 2>/dev/null | python3 -c 'import json,sys; sys.exit(json.load(sys.stdin)["BackendState"] != "Running")' 2>/dev/null
}


_start_tailscale()
{
	mkdir -p "${TS_STATE_DIR}" "$(dirname "${TS_SOCKET}")" || exit 2
	if [ ! -s "${TS_STATE_DIR}/tailscaled.state" ] && [ -z "${TS_AUTHKEY:-}" ]; then
		echo "[ERROR]: TS_AUTHKEY is required on the first start." >&2
		exit 2
	fi

	tailscaled --tun=userspace-networking --statedir="${TS_STATE_DIR}" --socket="${TS_SOCKET}" \
		>/var/log/tailscaled.log 2>&1 &
	for _ in 1 2 3 4 5 6 7 8 9 10; do [ -S "${TS_SOCKET}" ] && break; sleep 1; done

	local _args=(--hostname="${TS_HOSTNAME}")
	[ -n "${TS_AUTHKEY:-}" ] && _args+=(--authkey="${TS_AUTHKEY}")
	timeout 120 tailscale --socket="${TS_SOCKET}" up "${_args[@]}" \
		|| { echo "[ERROR]: Tailscale login failed; check TS_AUTHKEY." >&2; exit 2; }

	for _ in $(seq 1 60); do _running && break; sleep 1; done
	_running || { echo "[ERROR]: Tailscale did not reach Running state." >&2; exit 2; }

	_ts funnel reset >/dev/null 2>&1 || true
	for _p in /_web /_payload /static; do
		_out="$(_ts funnel --bg --set-path "${_p}" "http://127.0.0.1:${AGD_CHALLENGE_API_PORT}${_p}" 2>&1 || true)"
		echo "${_out}"
		echo "${_out}" | grep -q "Funnel started" \
			|| { echo "[ERROR]: Funnel is not active for ${_p}; enable HTTPS and Funnel for this tailnet." >&2; exit 2; }
	done

	local _dns
	_dns="$(_ts status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')" \
		|| { echo "[ERROR]: Could not read the Tailscale DNS name." >&2; exit 2; }
	export AGD_CHALLENGE_WEB_BASE="https://${_dns}"
	echo "[INFO]: Public web base: ${AGD_CHALLENGE_WEB_BASE}"
}


_run()
{
	_start_tailscale
	echo "[INFO]: Starting FastAPI server..."
	exec gosu "${USER}:${GROUP}" python -m api || exit 2
	# exec gosu "${USER}:${GROUP}" uvicorn api.main:app \
	# 	--host=0.0.0.0 \
	# 	--port=${AGD_CHALLENGE_API_PORT:-10001} \
	# 	--no-access-log \
	# 	--no-server-header \
	# 	--proxy-headers \
	# 	--forwarded-allow-ips='*' || exit 2
	exit 0
}


main()
{
	umask 0002 || exit 2

	find "${AGD_CHALLENGE_HOME_DIR}" \
		"${AGD_CHALLENGE_API_CONFIGS_DIR}" \
		"${AGD_CHALLENGE_API_DATA_DIR}" \
		"${AGD_CHALLENGE_API_LOGS_DIR}" \
		"${AGD_CHALLENGE_API_TMP_DIR}" \
		\( \
			-type d -name ".git" -o \
			-type d -name ".venv" -o \
			-type d -name "venv" -o \
			-type d -name "env" -o \
			-type d -name "modules" -o \
			-type d -name "volumes" -o \
			-type l -name ".env" \
		\) -prune -o -print0 | \
			xargs -0 chown -c "${USER}:${GROUP}" || exit 2

	find "${AGD_CHALLENGE_API_DIR}" "${AGD_CHALLENGE_API_CONFIGS_DIR}" "${AGD_CHALLENGE_API_DATA_DIR}" \
		\( \
			-type d -name ".git" -o \
			-type d -name ".venv" -o \
			-type d -name "venv" -o \
			-type d -name "env" -o \
			-type d -name "scripts" -o \
			-type d -name "modules" -o \
			-type d -name "volumes" \
		 \) -prune -o -type d -exec \
			chmod 770 {} + || exit 2

	find "${AGD_CHALLENGE_API_DIR}" "${AGD_CHALLENGE_API_CONFIGS_DIR}" "${AGD_CHALLENGE_API_DATA_DIR}" \
		\( \
			-type d -name ".git" -o \
			-type d -name ".venv" -o \
			-type d -name "venv" -o \
			-type d -name "env" -o \
			-type d -name "scripts" -o \
			-type d -name "modules" -o \
			-type d -name "volumes" -o \
			-type l -name ".env" \
		\) -prune -o -type f -exec \
			chmod 660 {} + || exit 2

	find "${AGD_CHALLENGE_API_DIR}" "${AGD_CHALLENGE_API_CONFIGS_DIR}" "${AGD_CHALLENGE_API_DATA_DIR}" \
		\( \
			-type d -name ".git" -o \
			-type d -name ".venv" -o \
			-type d -name "venv" -o \
			-type d -name "env" -o \
			-type d -name "scripts" -o \
			-type d -name "modules" -o \
			-type d -name "volumes" \
		\) -prune -o -type d -exec \
			chmod ug+s {} + || exit 2

	find "${AGD_CHALLENGE_API_LOGS_DIR}" "${AGD_CHALLENGE_API_TMP_DIR}" -type d -exec chmod 775 {} + || exit 2
	find "${AGD_CHALLENGE_API_LOGS_DIR}" "${AGD_CHALLENGE_API_TMP_DIR}" -type f -exec chmod 664 {} + || exit 2
	find "${AGD_CHALLENGE_API_LOGS_DIR}" "${AGD_CHALLENGE_API_TMP_DIR}" -type d -exec chmod +s {} + || exit 2

	# echo "${USER} ALL=(ALL) ALL" | tee -a "/etc/sudoers.d/${USER}" > /dev/null || exit 2
	echo ""

	## Parsing input:
	case ${1:-} in
		"" | -s | --start | start | --run | run)
			_run;;
			# shift;;
		-b | --bash | bash | /bin/bash)
			shift
			if [ -z "${*:-}" ]; then
				echo "[INFO]: Starting bash..."
				exec gosu "${USER}:${GROUP}" /bin/bash
			else
				echo "[INFO]: Executing command -> ${*}"
				exec gosu "${USER}:${GROUP}" /bin/bash -c "$@" || exit 2
			fi
			exit 0;;
		*)
			echo "[ERROR]: Failed to parsing input -> ${*}!" >&2
			echo "[INFO]: USAGE: ${0}  -s, --start, start | -b, --bash, bash, /bin/bash"
			exit 1;;
	esac
}

main "$@"
