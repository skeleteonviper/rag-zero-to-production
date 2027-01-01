# Lesson 25 walkthrough in words

Everything the video [lesson 25 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/25_backups_and_incidents/video/) says and shows, as text. It lasts 2 minutes 51 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The data is gone

**0:00 An old program has no data.**

Voice: Since the last lesson, we can always go back to an older program. But that does not bring back data that is gone.

"We can go back to an older program: but that does not bring back lost data"

**0:08 Then the disk breaks.**

Voice: A disk breaks. Somebody deletes the wrong folder. Or somebody breaks in.

"The disk breaks, or somebody breaks in: the database is gone"

**0:15 Backups can fail too.**

Voice: Many teams find out on exactly that day that their backup is empty, or too old, or that nobody has the password.

""We have backups": empty, too old, or nobody has the password"

## Written is not the same as readable

**0:23 The program says: all is well.**

Voice: We tried something. We damaged the files of a backup on the disk, and then made the next one. The program said that all is well.

A table with We damaged the stored files, What we learned.
- make the next backup | it says that all is well

**0:33 Only a restore tells the truth.**

Voice: Only when we built a database from it, the damage came out. Better today than on the worst day.

- build a database from it | it fails, and we know it today

## It counts only after the test

**0:40 Once a day, encrypted.**

Voice: So this happens once a day. The database and the handbook are stored in a folder, encrypted, for thirty days.

Database and handbook are stored encrypted. The backup is read back, a whole database is built from it, and the number of rows is compared. Another computer should fetch a copy.

**0:49 Then the test.**

Voice: Then we read the backup back, build a whole new database from it, and compare how many rows each table has. Only then it counts. Otherwise, there is an alert.

**1:01 And a copy somewhere else.**

Voice: And let another computer fetch a copy. Otherwise, the backup burns together with the server.

## It reads everything, so it may do very little

**1:09 It cannot change a table.**

Voice: This program may read everything, so it is a good target. It cannot change a single table.

A table with The program for backups.
- reads every table | cannot change one

**1:16 The folder is encrypted.**

Voice: What it stores is encrypted.

- stores everything | only encrypted

**1:19 And it cannot send it away.**

Voice: And it has no way to the internet. So nobody can use it to send our data away. But it can delete the backups in its own folder, so keep a copy somewhere else.

- no way to the internet | cannot send it away

## Everything is lost, and comes back

**1:31 One command.**

Voice: Now we delete the whole database, and bring it back with one command.

On the screen:

```
> docker compose run --rm restore
```

**1:37 The old one stays.**

Voice: It builds the restored database next to the old one, and changes the names only at the end. So a mistake here destroys nothing.

On the screen:

```
The database is back.
The one before is still there,
as handbook_before_20270101_093000.
```

## What a backup does not know

**1:46 Who was blocked is back.**

Voice: But be careful. The backup does not know what happened after it. Somebody who was blocked yesterday can get in again.

"Somebody was blocked yesterday: block them again"

**1:55 Who was deleted is back too.**

Voice: And people whose data was deleted are back too. So both must be done again, before we open the door.

"Somebody asked us to delete everything: delete it again"

**2:02 And we say it openly.**

Voice: And the page with your data says how long the backups keep it.

"Your data: the page says how long backups keep it"

## What now, at three in the night?

**2:07 An alert is only half the help.**

Voice: At three in the night, an alert alone is only half the help. So each one leads to its own steps in our incident guide.

Each alert leads to its own steps: alert (the disk is nearly full) → guide (look here, then do this) → done when (a question gets an answer)

**2:16 Write it down before.**

Voice: It also says what to do about a stolen password, or a document in the wrong hands. And afterwards we ask what made the mistake possible, and not who made it.

## What to remember

**2:27 Test every backup.**

Voice: Remember: a backup counts only when you have brought it back.

"Test the backup, every day: a hope is not a backup"

**2:32 Keep a copy elsewhere.**

Voice: Keep a copy somewhere else, and the password too.

"Keep a copy somewhere else: and the password too"

**2:37 Write down what to do.**

Voice: And write down what to do, before you need it.

"Write down what to do: before you need it"

**2:41 Next, lesson 26: the last one.**

Voice: Next, in lesson twenty-six, the last one, we find out how many people the assistant can help at once, and if it is ready.

"Lesson 26: how much can it take?: and is it ready?"
