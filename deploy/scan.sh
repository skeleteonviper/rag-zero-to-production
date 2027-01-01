#!/bin/sh
# Looks for known problems in images: in our program, and in everything that is packed with it.
#
#   sh deploy/scan.sh handbook-assistant handbook-proxy
#
# The first time takes long: the list of all known problems needs 4 GB on the disk.
#
# It fails when there is a serious problem and somebody has already repaired it. Then we need the
# newer version. A problem without a repair is left out, because nobody could do anything about it.
set -eu

# The scanner sees everything, so it is an exact version too. And it gets only the files: whoever
# may talk to Docker may do everything on this computer.
SCANNER=anchore/grype:v0.124.0@sha256:4a04a5aa499cf7b31034a7a64adc098d642ab35b76535db878503dfacf8e9a77

folder=$(mktemp -d "$PWD/scan.XXXXXX")
trap 'rm -rf "$folder"' EXIT
result=0
for image in "$@"; do
    echo "--- $image"
    docker save "$image" > "$folder/image.tar"
    chmod 644 "$folder/image.tar" # the scanner runs with another account
    # Git Bash on Windows must not change the paths inside of the container.
    MSYS_NO_PATHCONV=1 docker run --rm --volume "$folder:/images:ro" \
        --volume handbook-scanner:/db --env GRYPE_DB_CACHE_DIR=/db \
        "$SCANNER" docker-archive:/images/image.tar --quiet --only-fixed --fail-on high || result=1
done
exit $result
