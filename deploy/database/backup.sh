#!/bin/bash
# Makes backups of the whole assistant, proves that they work, and brings one back.
#
#   backup create            prepare the folder for backups, once
#   backup now               make a backup and test it
#   backup every-day         the same each day at BACKUP_TIME. The container does this
#   backup list              show which ones there are
#   backup restore [number]  bring one back, without a number the newest. docs/INCIDENTS.md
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

# How many rows each table has. The same words for the real database and for the one in the test.
count_rows="
    SELECT tablename, (xpath('/row/n/text()', query_to_xml(
        format('SELECT count(*) AS n FROM %I', tablename), false, true, '')))[1]
    FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"

read_password() {
    PGPASSWORD=$(cat /run/secrets/database_password)
    export PGPASSWORD
}

check_folder() {
    local code=0
    restic cat config > /dev/null 2> /work/problem || code=$?
    # We never create a new folder for backups by ourselves. If a network drive is missing one day,
    # we would fill the wrong disk, and nobody would notice.
    [ "$code" != 10 ] || stop "No backups in this folder yet. Is the right disk connected?" \
        "If this is a new installation: docker compose run --rm backup create"
    [ "$code" = 0 ] || stop "The folder for backups cannot be opened: $(tail -n 1 /work/problem)"
}

make_backup() {
    read_password
    check_folder
    # A backup that was interrupted leaves a lock. This removes only locks of programs that are gone.
    restic unlock --quiet
    rm -rf /work/copy /work/test
    mkdir /work/copy

    # The dump and the count must see the same moment, while people go on working. So one connection
    # stays open and holds this moment for both.
    coproc moment { psql --no-psqlrc --quiet --tuples-only --no-align --set ON_ERROR_STOP=1; }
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
    restic backup --quiet --host handbook --tag handbook /work/copy/database.dump /handbook
    rm -rf /work/copy
    test_backup
}

# Like in an emergency, but inside this container: read the newest backup back, and build a database.
test_backup() {
    restic restore latest --host handbook --target /work/test > /dev/null
    diff --recursive --brief /handbook /work/test/handbook > /work/changed ||
        say "The handbook has changed during the backup: $(wc -l < /work/changed) files"
    build_test_database
    psql_test --dbname handbook --command "$count_rows" > /work/rows-again
    stop_test_database
    diff /work/rows /work/rows-again || stop "The restored database has other rows"
    rm -rf /work/test

    # Only now it counts. The server tells the monitoring when this was.
    psql --no-psqlrc --quiet --command "INSERT INTO backups DEFAULT VALUES"
    say "Backup made and tested: $(grep --count . /work/rows) tables," \
        "$(awk -F'|' '{ rows += $2 } END { print rows }' /work/rows) rows"

    # What people have deleted disappears from the backups too, after this time.
    [ "$KEEP_BACKUPS_DAYS" = 0 ] || restic forget --quiet --host handbook --group-by host --keep-within "${KEEP_BACKUPS_DAYS}d" --prune
    # Look at the stored data too, each day at another part. After 30 days, everything was read.
    restic check --quiet --read-data-subset "$(($(date +%-j) % 30 + 1))/30"
}

psql_test() { psql --no-psqlrc --quiet --tuples-only --no-align --host /work/test --username handbook "$@"; }

build_test_database() {
    initdb --pgdata /work/test/data --username handbook --auth trust > /dev/null
    # It is reachable only inside this container. Nothing in it must last, so it need not wait for
    # the disk.
    pg_ctl --pgdata /work/test/data --log /work/test/log --wait start --options \
        "-c listen_addresses='' -c unix_socket_directories=/work/test -c fsync=off" > /dev/null
    trap stop_test_database EXIT
    for account in $accounts; do psql_test --dbname postgres --command "CREATE ROLE $account"; done
    createdb --host /work/test --username handbook handbook
    pg_restore --host /work/test --username handbook --dbname handbook --exit-on-error \
        --no-privileges /work/test/work/copy/database.dump
}

stop_test_database() {
    trap - EXIT
    pg_ctl --pgdata /work/test/data --mode immediate stop > /dev/null 2>&1 || true
}

every_day() {
    if [ "$KEEP_BACKUPS_DAYS" = 0 ]; then
        say "Backups are turned off: KEEP_BACKUPS_DAYS is 0"
        exec sleep infinity
    fi
    while true; do
        # After a start: is the last good one older than a day, or is there none?
        if [ -z "$(find /work/last -mmin -1440 2> /dev/null)" ]; then
            # In a process of its own, so that a problem does not end this loop.
            if "$0" now; then
                touch /work/last
                rm -f /work/failed
            else
                # The container becomes "unhealthy", and the server tells the monitoring.
                touch /work/failed
                say "Next attempt in an hour"
                sleep 3600 & wait $!
                continue
            fi
        fi
        next=$(date --utc --date "$BACKUP_TIME" +%s)
        now=$(date +%s)
        [ "$next" -gt "$now" ] || next=$((next + 86400))
        sleep $((next - now)) & wait $!
        rm -f /work/last
    done
}

restore() {
    read_password
    check_folder
    psql_all() { psql --no-psqlrc --quiet --tuples-only --no-align --set ON_ERROR_STOP=1 --dbname postgres "$@"; }
    busy=$(psql_all --command "SELECT count(*) FROM pg_stat_activity WHERE datname = 'handbook'")
    [ "$busy" = 0 ] || stop "Somebody still uses the database. First: docker compose stop server worker backup"
    rm -rf /work/restore
    restic restore "${1:-latest}" --host handbook --target /work/restore

    for account in $accounts; do
        psql_all --command "DO \$\$ BEGIN CREATE ROLE $account; EXCEPTION WHEN duplicate_object THEN NULL; END \$\$"
    done
    # Build it beside the old one. If something goes wrong here, nothing has changed.
    psql_all --command "DROP DATABASE IF EXISTS handbook_restored" --command "CREATE DATABASE handbook_restored"
    pg_restore --dbname handbook_restored --exit-on-error --no-privileges /work/restore/work/copy/database.dump
    # Who was signed in then must sign in again. Perhaps they have left the company since.
    psql --no-psqlrc --quiet --dbname handbook_restored --command "DELETE FROM sessions"
    old=handbook_before_$(date --utc +%Y%m%d_%H%M%S)
    psql_all --single-transaction --command "ALTER DATABASE handbook RENAME TO $old" \
        --command "ALTER DATABASE handbook_restored RENAME TO handbook"

    cp --recursive --no-target-directory /work/restore/handbook "/restored/$old"
    rm -rf /work/restore
    say "The database is back. The one before is still there, as $old."
    say "The handbook of that time is in the folder restored/$old. Go on with docs/INCIDENTS.md"
}

case "${1:-}" in
    create) restic init ;;
    now) make_backup ;;
    every-day) every_day ;;
    list) check_folder; restic snapshots --host handbook ;;
    restore) restore "${2:-}" ;;
    *) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0" ;;
esac
