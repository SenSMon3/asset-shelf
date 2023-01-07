import hashlib
import json
import os
import sqlite3
from pathlib import Path

from PIL import Image, ImageOps

import imagehash


def connect(home):
    home.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(home / "shelf.db")
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS files (
      path TEXT PRIMARY KEY, stamp TEXT, digest TEXT, ph TEXT, w INTEGER,h INTEGER, size INTEGER,
      meta TEXT, fav INTEGER DEFAULT 0,tags TEXT DEFAULT '')""")
    return db
