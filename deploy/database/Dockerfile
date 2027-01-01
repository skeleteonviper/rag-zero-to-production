# PostgreSQL 18 with pgvector, with one change: the programs of Linux in it are up to date. The ready
# image is renewed only now and then, so it had serious known problems that were repaired already.
# The number is the same as in ../../compose.yaml.
FROM pgvector/pgvector:1.0.0-pg18@sha256:63e9cea029fb69c2afb405eadc3e39e40d0619028d7745d203c04fd3352d3f2d
RUN apt-get update && apt-get upgrade --yes && rm -rf /var/lib/apt/lists/*
