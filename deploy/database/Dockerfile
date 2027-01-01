# PostgreSQL 18 with pgvector, with two changes.
#
# The programs of Linux in it are up to date. The ready image is renewed only now and then, so it had
# serious known problems that were repaired already.
#
# And it can make backups, in a container of its own. They need exactly the same PostgreSQL, because
# each one is tested with it. restic stores them, and we build it ourselves, like Caddy.

FROM golang:1.27.5-alpine@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build
WORKDIR /build
COPY go.mod go.sum ./
# go.sum has a checksum for each package. If one of them was changed, this stops.
RUN CGO_ENABLED=0 go build -mod=readonly -trimpath -ldflags "-s -w" -o restic github.com/restic/restic/cmd/restic

# The number is the same as in ../../compose.yaml.
FROM pgvector/pgvector:1.0.0-pg18@sha256:63e9cea029fb69c2afb405eadc3e39e40d0619028d7745d203c04fd3352d3f2d
# Nobody can answer a question during a build. So our own version of a changed setting always stays.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade --yes -o Dpkg::Options::=--force-confold \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /build/restic /usr/local/bin/restic
COPY --chmod=755 backup.sh /usr/local/bin/backup
# The backups run with the same number as the assistant. PostgreSQL wants to know a name for it.
RUN useradd --uid 10001 --no-create-home handbook \
    && install --directory --owner 10001 --group 10001 /work /backups /restored
