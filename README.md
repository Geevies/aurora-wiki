# Aurora Information Uplink

A community mirror of the [Aurora Station wiki](https://wiki.aurorastation.org/index.php/Main_Page) with a custom theme, an article directory, and client-side search. The mirror is a read-only snapshot. Each article links to its original page and contributor history.

## Build a snapshot

Install Python 3.10 or newer and make sure curl is available on your PATH. Run these commands from the repository root.

```sh
python -m pip install -r requirements.txt
python crawl.py
python build.py
python -m http.server 8000 --directory docs
```

Open [the local preview](http://localhost:8000/). GitHub Pages serves the committed `docs/` folder on `main`. The output uses relative links and includes `.nojekyll`.

The crawler uses the public MediaWiki article list when it responds, then follows links in rendered articles. It limits requests to two per second and keeps response data in the ignored `.cache/` folder. Pages that return errors are recorded and can be retried with `python crawl.py --retry`. To refresh already captured pages, start a fresh crawl with a separate cache, such as `python crawl.py --cache .cache/refresh` followed by `python build.py --cache .cache/refresh`. Review the generated snapshot before pushing it.

## Coverage and attribution

The initial snapshot was built while the source wiki's API and many articles returned HTTP 500. The directory and search include the captured articles. Uncaptured links still point to the source wiki. The mirror does not host edit history, accounts, or interactive MediaWiki features.

Aurora wiki contributors provide the source articles under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) where indicated. This mirror adapts the presentation and navigation under the same terms for the adapted article text. Original credits and notices are retained in articles where present. Media loads from the original URLs and may have its own terms.
