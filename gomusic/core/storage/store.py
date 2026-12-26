"""SQLite persistence for tracks, devices, and the collaborative queue."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from .library import LibraryQueries
from .queue import QueueQueries
from .playlists import PlaylistsQueries
from .history import HistoryQueries
from .settings import SettingsQueries

SCHEMA = """
CREATE TABLE IF NOT EXISTS download_history (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL,
  status TEXT NOT NULL, error TEXT NOT NULL DEFAULT '', dismissed INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tracks (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, artist TEXT NOT NULL DEFAULT 'Unknown artist',
  filename TEXT NOT NULL UNIQUE, duration REAL NOT NULL DEFAULT 0, source_id TEXT, source_url TEXT,
  metadata_source TEXT NOT NULL DEFAULT 'filename', metadata_confidence REAL NOT NULL DEFAULT 0,
  added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS duplicate_reviews (
  first_id INTEGER REFERENCES tracks(id) ON DELETE CASCADE,
  second_id INTEGER REFERENCES tracks(id) ON DELETE CASCADE,
  signature TEXT NOT NULL, choice TEXT NOT NULL,
  PRIMARY KEY(first_id,second_id), CHECK(first_id < second_id)
);
CREATE TABLE IF NOT EXISTS metadata_reviews (
  track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
  dismissed TEXT, previous TEXT, manual_album INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS update_history (
  id INTEGER PRIMARY KEY, version TEXT NOT NULL, started INTEGER NOT NULL,
  backup TEXT, previous TEXT
);
CREATE TABLE IF NOT EXISTS lyric_jobs (
  track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
  state TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0, due REAL DEFAULT 0,
  reason TEXT DEFAULT '', score INTEGER, delta REAL, suggestion TEXT, updated REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS lyrics_due ON lyric_jobs(due);
CREATE TABLE IF NOT EXISTS lyric_edits (
  track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
  offset_ms INTEGER NOT NULL, status TEXT NOT NULL, replacement TEXT,
  signature TEXT NOT NULL, revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS track_files (
  track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
  file_key TEXT, missing INTEGER NOT NULL DEFAULT 0
);
CREATE VIEW IF NOT EXISTS available_tracks AS
  SELECT * FROM tracks WHERE id NOT IN (SELECT track_id FROM track_files WHERE missing=1);
CREATE INDEX IF NOT EXISTS tracks_by_name ON tracks(title COLLATE NOCASE,artist COLLATE NOCASE,id);
CREATE INDEX IF NOT EXISTS tracks_by_date ON tracks(added_at,id);
CREATE TABLE IF NOT EXISTS play_history (
  id INTEGER PRIMARY KEY, play_id TEXT NOT NULL UNIQUE,
  track_id INTEGER REFERENCES tracks(id) ON DELETE SET NULL,
  title TEXT NOT NULL, artist TEXT NOT NULL, added_by TEXT,
  from_dj INTEGER NOT NULL, played_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS history_dj ON play_history(track_id,from_dj,added_by,played_at);
CREATE INDEX IF NOT EXISTS requested_history ON play_history(track_id)
  WHERE from_dj=0 AND added_by IS NOT NULL;
CREATE INDEX IF NOT EXISTS history_time ON play_history(played_at);
CREATE TABLE IF NOT EXISTS last_played (
  sequence INTEGER PRIMARY KEY AUTOINCREMENT, track_id INTEGER UNIQUE NOT NULL REFERENCES tracks(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS artist_cache (
  id INTEGER PRIMARY KEY, canonical_name TEXT NOT NULL, musicbrainz_id TEXT UNIQUE,
  source TEXT NOT NULL, confidence REAL NOT NULL, last_verified TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS artist_aliases (
  normalized_alias TEXT PRIMARY KEY, display_alias TEXT NOT NULL, artist_id INTEGER NOT NULL,
  FOREIGN KEY(artist_id) REFERENCES artist_cache(id)
);
CREATE TABLE IF NOT EXISTS artist_songs (
  artist_id INTEGER NOT NULL, normalized_title TEXT NOT NULL, title TEXT NOT NULL,
  recording_id TEXT, PRIMARY KEY(artist_id,normalized_title),
  FOREIGN KEY(artist_id) REFERENCES artist_cache(id)
);
CREATE TABLE IF NOT EXISTS artist_catalog_state (
  artist_id INTEGER PRIMARY KEY, fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  complete INTEGER NOT NULL DEFAULT 0, song_count INTEGER NOT NULL DEFAULT 0,
  FOREIGN KEY(artist_id) REFERENCES artist_cache(id)
);
CREATE TABLE IF NOT EXISTS devices (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, ip TEXT NOT NULL, mac TEXT,
  user_agent TEXT, last_seen TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS queue (
  id INTEGER PRIMARY KEY, track_id INTEGER NOT NULL, device_id TEXT NOT NULL,
  added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, position INTEGER,
  FOREIGN KEY(track_id) REFERENCES tracks(id), FOREIGN KEY(device_id) REFERENCES devices(id)
);
CREATE TABLE IF NOT EXISTS playlists (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
  created_by TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(created_by) REFERENCES devices(id)
);
CREATE TABLE IF NOT EXISTS playlist_tracks (
  playlist_id INTEGER NOT NULL, track_id INTEGER NOT NULL, position INTEGER NOT NULL,
  PRIMARY KEY(playlist_id,track_id), UNIQUE(playlist_id,position),
  FOREIGN KEY(playlist_id) REFERENCES playlists(id) ON DELETE CASCADE,
  FOREIGN KEY(track_id) REFERENCES tracks(id)
);
CREATE TABLE IF NOT EXISTS prayer_times (
  prayer_date TEXT NOT NULL, prayer TEXT NOT NULL, time TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'mora', fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(prayer_date, prayer)
);
CREATE TABLE IF NOT EXISTS artwork_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
  at REAL NOT NULL, title TEXT NOT NULL, artist TEXT NOT NULL, album TEXT NOT NULL,
  result TEXT NOT NULL, steps TEXT NOT NULL, album_due REAL, cover_due REAL
);
CREATE INDEX IF NOT EXISTS artwork_log_track ON artwork_log(track_id);
CREATE TABLE IF NOT EXISTS cover_images (
  key TEXT PRIMARY KEY, large BLOB NOT NULL, small BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS covers (
  track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
  token TEXT NOT NULL DEFAULT (lower(hex(randomblob(16)))),
  source TEXT NOT NULL DEFAULT 'pending', key TEXT REFERENCES cover_images(key), due REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS covers_due ON covers(due,track_id DESC);
CREATE INDEX IF NOT EXISTS new_covers ON covers(track_id DESC) WHERE source='new';
CREATE INDEX IF NOT EXISTS covers_key ON covers(key);
CREATE TRIGGER IF NOT EXISTS new_cover AFTER INSERT ON tracks BEGIN
  INSERT INTO covers(track_id) VALUES(new.id);
END;
CREATE TRIGGER IF NOT EXISTS rematch_cover AFTER UPDATE OF title,artist ON tracks
WHEN new.title!=old.title OR new.artist!=old.artist BEGIN
  UPDATE covers SET token=lower(hex(randomblob(16))),source='pending',key=NULL,due=-1
    WHERE track_id=new.id AND source!='manual';
END;
CREATE TRIGGER IF NOT EXISTS clean_cover AFTER DELETE ON covers BEGIN
  DELETE FROM cover_images WHERE key=old.key AND NOT EXISTS(SELECT 1 FROM covers WHERE key=old.key);
END;
CREATE TRIGGER IF NOT EXISTS replace_cover AFTER UPDATE OF key ON covers BEGIN
  DELETE FROM cover_images WHERE key=old.key AND NOT EXISTS(SELECT 1 FROM covers WHERE key=old.key);
END;
CREATE INDEX IF NOT EXISTS missing_files ON track_files(track_id) WHERE missing=1;
CREATE VIEW IF NOT EXISTS available_queue AS
  SELECT * FROM queue WHERE track_id NOT IN (SELECT track_id FROM track_files WHERE missing=1);
CREATE VIEW IF NOT EXISTS available_covers AS
  SELECT * FROM covers WHERE track_id NOT IN (SELECT track_id FROM track_files WHERE missing=1);
INSERT OR IGNORE INTO covers(track_id) SELECT id FROM tracks;
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY, value TEXT NOT NULL
);
"""


class Store(LibraryQueries, QueueQueries, PlaylistsQueries, HistoryQueries, SettingsQueries):
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(SCHEMA)
            columns = {row[1] for row in db.execute("PRAGMA table_info(tracks)")}
            migrations = {
                "album": "ALTER TABLE tracks ADD COLUMN album TEXT NOT NULL DEFAULT ''",
                "album_artist": "ALTER TABLE tracks ADD COLUMN album_artist TEXT NOT NULL DEFAULT ''",
                "album_key": "ALTER TABLE tracks ADD COLUMN album_key TEXT NOT NULL DEFAULT ''",
                "catalog_duration": "ALTER TABLE tracks ADD COLUMN catalog_duration REAL",
                "album_due": "ALTER TABLE tracks ADD COLUMN album_due REAL DEFAULT 0",
                "source_id": "ALTER TABLE tracks ADD COLUMN source_id TEXT",
                "source_url": "ALTER TABLE tracks ADD COLUMN source_url TEXT",
                "metadata_source": "ALTER TABLE tracks ADD COLUMN metadata_source TEXT NOT NULL DEFAULT 'filename'",
                "metadata_confidence": "ALTER TABLE tracks ADD COLUMN metadata_confidence REAL NOT NULL DEFAULT 0",
                "artist_cache_id": "ALTER TABLE tracks ADD COLUMN artist_cache_id INTEGER REFERENCES artist_cache(id)",
            }
            for column, statement in migrations.items():
                if column not in columns:
                    db.execute(statement)
            if "album" not in columns:
                db.execute("INSERT OR REPLACE INTO settings VALUES ('library.album_scan','pending')")
            db.executescript("""
                INSERT OR IGNORE INTO lyric_jobs(track_id) SELECT id FROM tracks;
                CREATE TRIGGER IF NOT EXISTS enqueue_lyrics AFTER INSERT ON tracks BEGIN
                  INSERT OR IGNORE INTO lyric_jobs(track_id) VALUES(new.id);
                END;
                CREATE TRIGGER IF NOT EXISTS refresh_lyrics AFTER UPDATE OF title,artist,album,duration,filename ON tracks
                WHEN new.title!=old.title OR new.artist!=old.artist OR new.album!=old.album
                     OR new.duration!=old.duration OR new.filename!=old.filename BEGIN
                  UPDATE lyric_jobs SET due=0,state='pending',suggestion=NULL,reason='',score=NULL,delta=NULL
                    WHERE track_id=new.id;
                END;
                CREATE TRIGGER IF NOT EXISTS protect_lyrics AFTER INSERT ON lyric_edits BEGIN
                  UPDATE lyric_jobs SET due=NULL,state='edited',suggestion=NULL,reason='',score=NULL,delta=NULL
                    WHERE track_id=new.track_id;
                END;
                CREATE INDEX IF NOT EXISTS tracks_album ON tracks(album_key);
                CREATE INDEX IF NOT EXISTS tracks_album_due ON tracks(album_due,id) WHERE album='';
                CREATE TRIGGER IF NOT EXISTS clear_duration_warning AFTER UPDATE OF title,artist,duration ON tracks
                WHEN old.catalog_duration IS NOT NULL AND
                     (new.title!=old.title OR new.artist!=old.artist OR new.duration!=old.duration) BEGIN
                  UPDATE tracks SET catalog_duration=NULL WHERE id=new.id;
                END;
                CREATE TRIGGER IF NOT EXISTS rematch_album_metadata AFTER UPDATE OF title,artist ON tracks
                WHEN new.title!=old.title OR new.artist!=old.artist BEGIN
                  UPDATE tracks SET album_due=0 WHERE id=new.id AND album='';
                  UPDATE covers SET token=lower(hex(randomblob(16))) WHERE track_id=new.id AND source='manual';
                END;
                CREATE TRIGGER IF NOT EXISTS rematch_album AFTER UPDATE OF album,album_artist,album_key ON tracks
                WHEN new.album_key!=old.album_key BEGIN
                  UPDATE covers SET token=lower(hex(randomblob(16))),
                    source=CASE WHEN old.album='' AND key IS NOT NULL THEN source ELSE 'pending' END,
                    due=CASE WHEN old.album='' AND key IS NOT NULL THEN due ELSE -1 END,
                    key=CASE WHEN old.album='' THEN key ELSE NULL END
                    WHERE track_id=new.id AND source!='manual';
                END;
            """)
            queue_columns = {row[1] for row in db.execute("PRAGMA table_info(queue)")}
            if "position" not in queue_columns:
                db.execute("ALTER TABLE queue ADD COLUMN position INTEGER")
            db.execute("UPDATE queue SET position=id WHERE position IS NULL")
            db.execute(
                """UPDATE tracks SET source_url='https://www.youtube.com/watch?v=' || source_id
                WHERE source_url IS NULL AND source_id IS NOT NULL AND source_id!=''"""
            )
            db.executescript(
                """
                CREATE INDEX IF NOT EXISTS idx_tracks_source_id ON tracks(source_id);
                CREATE INDEX IF NOT EXISTS idx_tracks_review ON tracks(metadata_confidence,artist);
                CREATE INDEX IF NOT EXISTS idx_queue_order ON queue(id,track_id,device_id);
                CREATE INDEX IF NOT EXISTS idx_queue_position ON queue(position,id);
                CREATE INDEX IF NOT EXISTS idx_playlist_tracks_order
                  ON playlist_tracks(playlist_id,position);
                CREATE INDEX IF NOT EXISTS idx_artist_songs_length
                  ON artist_songs(artist_id,LENGTH(normalized_title) DESC);
                CREATE INDEX IF NOT EXISTS idx_prayer_times_date ON prayer_times(prayer_date);
                """
            )

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Commit or roll back before releasing the database file."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            yield db
