# Aurora Information Uplink

A community mirror of the [Aurora Station wiki](https://wiki.aurorastation.org/index.php/Main_Page) with a custom theme, an article directory, and client-side search. Each article links to its original page and contributor history.

The Auto-Wiki tab lets readers choose guns or food. Each catalog loads its categories, cards, and sprite files from [the Aurora.3 fork](https://geevies.github.io/Aurora.3/auto-wiki.html) at runtime. Publishing new game data does not require rebuilding this mirror.

## Build a snapshot

Install Python 3.10 or newer and make sure curl is available on your PATH. Run these commands from the repository root.

```sh
python -m pip install -r requirements.txt
python crawl.py
python build.py
python -m http.server 8000 --directory docs
```

Open [the local preview](http://localhost:8000/). The Publish Aurora Wiki workflow deploys the committed `docs/` folder from `main` to GitHub Pages. The output uses relative links and includes `.nojekyll`.

The crawler uses the public MediaWiki article list when it responds, then follows links in rendered articles. It limits requests to two per second and keeps response data in the ignored `.cache/` folder. Pages that return errors are recorded and can be retried with `python crawl.py --retry`. To refresh already captured pages, start a fresh crawl with a separate cache, such as `python crawl.py --cache .cache/refresh` followed by `python build.py --cache .cache/refresh`. Review the generated snapshot before pushing it.

## Edit or restore a guide

1. Open the guide and choose **Edit** in its header. Edit text, headings, and tables in the article. Click an existing image to select it or use **Image** to insert one by URL. The formatting toolbar stays at the bottom of the screen.
2. Choose **Preview** to see all your edits in the wiki layout. Choose **Copy request**, then **Open GitHub to publish**.
3. Sign in to GitHub with an account that has write access to this repository. Choose **Run workflow** on `main`, paste the copied text into **Publish request**, and run it. The workflow commits the edit and deploys Pages. Open the run to see its progress.
4. To roll back, choose **Version history** in the editor, select an older revision or the original import, and choose **Prepare rollback**. Copy and publish that request the same way. Restoring adds a commit to the history.

Each guide stores its edits and history separately under `edits/`. The build reapplies those edits to that guide. Publication checks that its live revision still matches the copy the editor opened. A new crawl that changes an edited source section stops the build so the local edit can be reconciled with the upstream copy.

Shared navigation boxes are configured in `navboxes/`. In guide edit mode, click a navigation box and choose **Edit template on GitHub**. Publishing a template change updates every page that uses it. Run `python guides_editor.py navboxes` to apply the templates to a local copy of the generated site.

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
