# Asset Shelf

A PySide6 image browser for finding copies, resized exports and near duplicates.

[Compare files from the command line](#compare-two-snapshots) · [Sample contact sheet](docs/review.html)

![The original sailboat PNG next to a half-size JPEG](docs/compare.png)

## Browse a folder

Use Python 3.12 or 3.13.

~~~sh
python -m pip install -r requirements.txt
python shelf.py
~~~

The app opens [14 sample images](examples). Click **重复与相似** to narrow them down to four. The two copies of `afterglow.png` match byte for byte. The sailboats have different dimensions. Select one and click **并排看** to compare them side by side.

![Folder filters, thumbnail grid and the selected image's closest match](docs/shelf.png)

To open your own folder, use **打开文件夹** or run `python shelf.py "D:/Pictures"`. Search by filename, tag or dimensions. Ctrl-click to select several images and export copies. Existing filenames are skipped.

## Compare two snapshots

SHA-256 catches exact copies. For the rest, the default cutoff is six differing bits in a 64-bit pHash. A flat background can make different images look alike to the hash. Review the pairs before removing anything. The browser leaves originals in place.

The command-line review uses a BK-tree. A group can contain A, B and C even when only A–B and B–C are close. The [pair list](docs/pairs.json) shows the direct matches and their distances. The two sailboats above have a distance of zero even though one is a half-size JPEG.

~~~sh
python inventory.py save examples before.json
python inventory.py review before.json --distance 6
~~~

After reorganizing the folder, take a second snapshot and compare it with the first.

~~~sh
python inventory.py save examples after.json
python inventory.py diff before.json after.json
~~~

If several files share a digest and the rename is ambiguous, check `ambiguous`. Check `skipped` before treating a missing entry as a deleted file.

## Share a contact sheet

~~~sh
python gallery.py examples review.html --names
~~~

Download the [sample report](docs/review.html) and open it offline. The HTML embeds thumbnails. Omit `--names` to use numbers in place of relative paths.

## Local files

The app caches thumbnails, paths, tags and favorites in `.cache`. Use `--cache` to put it elsewhere. Favorites follow paths, so renaming an image breaks the association. GIFs use the first frame, and images over 80 megapixels are skipped.

Run the tests with `python -m pip install pytest` and `python -m pytest -q`.
