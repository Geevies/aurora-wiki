# Aurora Information Uplink

A community mirror of the [Aurora Station wiki](https://wiki.aurorastation.org/index.php/Main_Page) with a custom theme, an article directory, and client-side search. The mirror is a read-only snapshot. Each article links to its original page and contributor history.

The Auto-Wiki tab lets readers choose guns or food. Each catalog loads its categories, cards, and sprite files from [the Aurora.3 fork](https://geevies.github.io/Aurora.3/auto-wiki.html) at runtime. Publishing new game data does not require rebuilding this mirror.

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

The source wiki's API, page directory, and many articles returned HTTP 500. The snapshot combines live pages with the [September 2025 WikiTeam export](https://archive.org/details/wiki-wiki.aurorastation.org-20250921) and newer [Common Crawl](https://commoncrawl.org/) captures. Archived pages show their capture dates. Uncaptured links still point to the source wiki.

Aurora wiki contributors provide the source articles under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) where indicated. This mirror adapts the presentation and navigation under the same terms for the adapted article text. Original credits and notices are retained in articles where present. Media loads from the original URLs and may have its own terms.

## Rebuild with archived pages

Download the compressed XML history and media manifest from the WikiTeam export. Prepare the latest source revisions and load them into a local MediaWiki installation with Cite, ImageMap, ParserFunctions, Poem, and SyntaxHighlight enabled. Set the local wiki's article path to `/index.php/$1` and its canonical server to `https://wiki.aurorastation.org`. Use the offline installation for CLI rendering.

```sh
python prepare_archive.py history.xml.zst latest.xml
php "$MW_INSTALL_PATH/maintenance/run.php" importDump --no-updates latest.xml
php render_archive.php --date 2025-09-21 --images images.tsv latest.json .cache/wikiteam
python collect_commoncrawl.py .cache/commoncrawl
python build.py --archive .cache/wikiteam --archive .cache/commoncrawl
```

`MW_INSTALL_PATH` points to the local MediaWiki installation and must be exported for the renderer. The optional `--images` argument points to the decompressed, tab-separated WikiTeam media manifest. The renderer uses that manifest to reference original image URLs.
