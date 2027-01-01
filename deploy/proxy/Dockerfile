# Caddy, the program at the door, with two changes: it runs without the rights of an administrator,
# and we build it ourselves. The ready image had serious known problems in the packages that Caddy
# uses, and they were repaired long before there was a new version of Caddy. Dependabot watches go.mod.

FROM golang:1.27.5-alpine@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build
WORKDIR /build
COPY go.mod go.sum main.go ./
# go.sum has a checksum for each package. If one of them was changed, this stops.
RUN CGO_ENABLED=0 go build -mod=readonly -trimpath -ldflags "-s -w" -o caddy .

FROM alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
# Repaired programs of Linux reach us here before there is a new image of it.
RUN apk upgrade --no-cache
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/
COPY --from=build /build/caddy /usr/bin/caddy
# Here Caddy keeps the certificate.
ENV XDG_DATA_HOME=/data XDG_CONFIG_HOME=/config
RUN mkdir /data /config && chown 10001 /data /config
USER 10001
CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile"]
