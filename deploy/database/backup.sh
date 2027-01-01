#!/bin/bash
# Makes backups of the whole assistant, proves that they work, and brings one back.
#
#   backup create            prepare the folder for backups, once
#   backup now               make a backup and test it
#   backup every-day         the same each day at BACKUP_TIME. The container does this
#   backup list              show which ones there are. Those that work have the tag "tested"
#   backup clean             delete the old ones now, for example when the disk is full
#   backup restore [number]  bring one back, without a number the newest that works. docs/INCIDENTS.md
#
# One backup has the database and the folder with the handbook. restic encrypts it, and stores only
# what is new, so 30 of them are not 30 times as large. It counts only after the test: we read it
# back, build a whole new database from it, and compare the number of rows in each table.
#
# It needs the password in the secret "backup_password". Without this password, nobody can read a
# backup, also not you.
set -euo pipefail

export RESTIC_REPOSITORY=/backups RESTIC_PASSWORD_FILE=/run/secrets/backup_password
export RESTIC_CACHE_DIR=/work/cache RESTIC_PROGRESS_FPS=0.01
export PGHOST=database PGDATABASE=handbook PGUSER=${DATABASE_USER:-}
# Who may use the database. They are not in a backup, because they belong to the whole PostgreSQL.
accounts="handbook_server handbook_worker handbook_backup"

say() { echo "$(date --utc +%FT%TZ) $*"; }

stop() {
    say "FAILED: $*" >&2
    exit 1
}

# Begin the work with the database. Only one at a time, because they use the same folder /work.
begin() {
    PGPASSWORD=$(cat /run/secrets/database_password)
    export PGPASSWORD
    exec 9> /work/lock
    flock --nonblock 9 || {
        say "Another backup is running. Waiting for it"
        flock --timeout 7200 9 || stop "The other backup does not end. docker compose restart backup"
    }
    # At the end, also after a problem, no readable copy of anything stays behind.
    trap clean_up EXIT
    clean_up
    check_folder
}

clean_up() {
    [ ! -d /work/test/data ] || pg_ctl --pgdata /work/test/data --mode immediate stop > /dev/null 2>&1 || true
    rm -rf /work/copy /work/test /work/restore
}

check_folder() {
    local code=0
    restic cat config > /dev/null 2> /tmp/problem || code=$?
    # We never create a new folder for backups by ourselves. If a network drive is missing one day,
    # we would fill the wrong disk, and nobody would notice.
    [ "$code" != 10 ] || stop "No backups in this folder yet. Is the right disk connected?" \
        "If this is a new installation: docker compose run --rm backup create"
    [ "$code" = 0 ] || stop "The folder for backups cannot be opened: $(tail -n 1 /tmp/problem)"
}

ask() { psql --no-psqlrc --quiet --tuples-only --no-align --set ON_ERROR_STOP=1 "$@"; }

# The same for the database that exists only for the test.
ask_test() { ask --host /work/test --username handbook "$@"; }

# How many rows each table has. The same words for the real database and for the one in the test.
count_rows="
    SELECT tablename, (xpath('/row/n/text()', query_to_xml(
        format('SELECT count(*) AS n FROM %I', tablename), false, true, '')))[1]
    FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"

# The test needs room for the copy, the handbook and a second database. The copy can be three times as
# large as the database, because numbers are written as text in it. The real database is often on the
# same disk, and it stops when nothing is left. So better no backup today, and an alert.
check_room() {
    local database handbook free
    database=$(ask --command "SELECT pg_database_size('handbook')")
    handbook=$(du --summarize --bytes /handbook | cut -f 1)
    free=$(df --output=avail --block-size 1 /work | tail -n 1)
    [ "$free" -gt $((4 * database + 2 * handbook + 2000000000)) ] ||
        stop "Not enough room for the test on the disk of the volume backup-work"
}

make_backup() {
    local snapshot number
    begin
    check_room
    # A backup that was interrupted leaves a lock. This removes only locks of programs that are gone.
    restic unlock --quiet
    mkdir /work/copy

    # The dump and the count must see the same moment, while people go on working. So one connection
    # stays open and holds this moment for both.
    coproc moment { ask; }
    exec 3<&"${moment[0]}" 4>&"${moment[1]}"
    echo "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY; SELECT pg_export_snapshot();" >&4
    read -r -t 60 snapshot <&3 || stop "The database does not answer"
    # Without compression, because restic compresses, and finds what is the same as yesterday.
    pg_dump --snapshot "$snapshot" --format custom --compress 0 --file /work/copy/database.dump
    printf '%s;\n\\q\n' "$count_rows" >&4
    cat <&3 > /work/rows
    exec 3<&- 4>&-
    grep --quiet . /work/rows || stop "The rows could not be counted"

    # Always the same name of the computer. Otherwise restic would not know that they belong together.
    number=$(restic backup --json --host handbook /work/copy/database.dump /handbook |
        grep --only-matching '"snapshot_id":"[0-9a-f]*"' | cut -d '"' -f 4)
    rm -rf /work/copy
    test_backup "$number"
    # From now on, "restore" can take it.
    restic tag --quiet --add tested "$number"

    clean
    # Look at the stored data of the older ones too, each day at another part. After 30 days,
    # everything was read.
    restic check --quiet --read-data-subset "$(($(date +%-j) % 30 + 1))/30"

    # Only now it counts. The server tells the monitoring when this was.
    ask --command "INSERT INTO backups DEFAULT VALUES"
    touch /work/last
    rm -f /work/failed
    say "Backup made and tested: $(grep --count . /work/rows) tables," \
        "$(awk -F'|' '{ rows += $2 } END { print rows }' /work/rows) rows"
}

# Like in an emergency, but inside this container: read the backup back, and build a database.
test_backup() {
    local code=0
    restic restore "$1" --target /work/test > /dev/null
    [ -f /work/test/handbook/access.toml ] || stop "The handbook in the backup has no access.toml"
    diff --recursive --brief /handbook /work/test/handbook > /work/changed || code=$?
    # 1 means a difference: somebody has uploaded something in between. 2 is a real problem.
    [ "$code" -lt 2 ] || stop "The handbook in the backup cannot be compared"
    [ "$code" = 0 ] || say "Changed in the handbook during the backup: $(wc -l < /work/changed)"

    initdb --pgdata /work/test/data --username handbook --auth trust > /dev/null
    # It is reachable only inside this container. Nothing in it must last, so it need not wait for
    # the disk. "9>&-": it must not hold the lock from above, if this script is stopped hard.
    pg_ctl --pgdata /work/test/data --log /work/test/log --wait start --options \
        "-c listen_addresses='' -c unix_socket_directories=/work/test -c fsync=off" > /dev/null 9>&-
    for account in $accounts; do ask_test --dbname postgres --command "CREATE ROLE $account"; done
    createdb --host /work/test --username handbook handbook
    pg_restore --host /work/test --username handbook --dbname handbook --exit-on-error \
        --no-privileges /work/test/work/copy/database.dump
    ask_test --command "$count_rows" > /work/rows-again
    diff /work/rows /work/rows-again || stop "The restored database has other rows"
    clean_up
}

# What people have deleted disappears from the backups too, after this time.
clean() {
    [ "$KEEP_BACKUPS_DAYS" = 0 ] ||
        restic forget --quiet --host handbook --group-by host --keep-within "${KEEP_BACKUPS_DAYS}d" \
            --prune "$@"
}

every_day() {
    local planned
    if [ "$KEEP_BACKUPS_DAYS" = 0 ]; then
        say "Backups are turned off: KEEP_BACKUPS_DAYS is 0"
        exec sleep infinity
    fi
    [[ "$KEEP_BACKUPS_DAYS" =~ ^[0-9]+$ ]] || stop "KEEP_BACKUPS_DAYS must be a number of days"
    [[ "$BACKUP_TIME" =~ ^([01][0-9]|2[0-3]):[0-5][0-9]$ ]] || stop "BACKUP_TIME must look like 02:30"
    while true; do
        planned=$(date --utc --date "$BACKUP_TIME" +%s)
        [ "$planned" -le "$(date +%s)" ] || planned=$((planned - 86400))
        # Is the last good one older than the last time for a backup, or is there none? So we also
        # catch up after the server was turned off.
        if [ "$(stat --format %Y /work/last 2> /dev/null || echo 0)" -lt "$planned" ]; then
            # In a process of its own, so that a problem does not end this loop.
            if ! "$0" now; then
                # The container becomes "unhealthy". And there is no new time in the table "backups",
                # so the monitoring notices it too.
                touch /work/failed
                say "Next attempt in an hour"
                sleep 3540 & wait $!
            fi
        fi
        sleep 60 & wait $!
    done
}

# A restore has failed. Nothing half finished stays, because it has personal data in it.
undo_restore() {
    clean_up
    rm -rf "/restored/${old:?}"
    ask --dbname postgres --command "DROP DATABASE IF EXISTS handbook_restored" || true
}

restore() {
    local busy number=${1:-latest}
    begin
    busy=$(ask --dbname postgres --command "SELECT count(*) FROM pg_stat_activity WHERE datname = 'handbook'")
    [ "$busy" = 0 ] || stop "Somebody still uses the database. First: docker compose stop server worker backup"
    # Without a number, only one that has passed its test.
    if [ "$number" = latest ]; then
        restic restore latest --host handbook --tag tested --target /work/restore
    else
        restic restore "$number" --target /work/restore
    fi

    # Build everything beside the old one. If something goes wrong here, nothing has changed.
    old=handbook_before_$(date --utc +%Y%m%d_%H%M%S)
    trap undo_restore EXIT
    cp --recursive --no-target-directory /work/restore/handbook "/restored/$old"
    for account in $accounts; do
        ask --dbname postgres --command \
            "DO \$\$ BEGIN CREATE ROLE $account; EXCEPTION WHEN duplicate_object THEN NULL; END \$\$"
    done
    ask --dbname postgres --command "DROP DATABASE IF EXISTS handbook_restored" \
        --command "CREATE DATABASE handbook_restored"
    pg_restore --dbname handbook_restored --exit-on-error --no-privileges /work/restore/work/copy/database.dump
    # Who was signed in then must sign in again. Perhaps they have left the company since.
    ask --dbname handbook_restored --command "DELETE FROM sessions"
    # The last step: both names at once, or none.
    ask --dbname postgres --single-transaction --command "ALTER DATABASE handbook RENAME TO $old" \
        --command "ALTER DATABASE handbook_restored RENAME TO handbook"
    trap clean_up EXIT

    say "The database is back. The one before is still there, as $old."
    say "The handbook of that time is in the folder restored/$old. Go on with docs/INCIDENTS.md"
}

case "${1:-}" in
    create) restic init ;;
    now) make_backup ;;
    every-day) every_day ;;
    list) check_folder; restic snapshots --host handbook ;;
    # "tags": count the days for those that work on their own. Otherwise newer ones that have failed
    # their test would push out the last good one. And without the last option, restic would first
    # need more room to put the rest together in a new way.
    clean) check_folder; restic unlock --quiet; clean --group-by host,tags --max-repack-size 0 ;;
    restore) restore "${2:-}" ;;
    *) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0" ;;
esac
