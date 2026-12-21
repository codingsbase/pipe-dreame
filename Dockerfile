# Pipe Dreame without Home Assistant's Supervisor: plain Docker, HA Container or HA Core (docs/DOCKER.md).
# The Home Assistant add-on is built from addon/Dockerfile instead.
# python:3.13-alpine, pinned; update the digest on purpose
FROM python:3.13-alpine@sha256:758d04216452bb905dc25d2c34792b88c111eb4306b754a4cabb655293fca8a5

# Stdlib only, no pip. ffmpeg remuxes camera clips; openssl decrypts the robot's album (album_export).
# The hub's TLS-PSK broker needs PSK support in Python's ssl module; the build fails here otherwise.
RUN apk add --no-cache ffmpeg openssl \
 && python3 -c 'import ssl, sys; assert sys.version_info >= (3, 13), sys.version; assert hasattr(ssl.SSLContext, "set_psk_server_callback"), "no TLS-PSK"'

WORKDIR /app
COPY pipe_dreame/ /app/pipe_dreame/
# PIPE_DREAME_STANDALONE: without the Supervisor, loopback may use the setup page, and only with a loopback Host
# (docs/DOCKER.md). Never set SUPERVISOR_TOKEN: it turns the Supervisor's 172.30.32.x trust back on.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIPE_DREAME_STANDALONE=1

# /data: options.json (written by you) and the add-on's state.
VOLUME ["/data"]
CMD ["python3", "-m", "pipe_dreame", "/data/options.json", "/data"]
