<?php

use MediaWiki\Html\Html;
use MediaWiki\MediaWikiServices;
use MediaWiki\Title\Title;

require_once getenv('MW_INSTALL_PATH') . '/maintenance/Maintenance.php';

class RenderAuroraArchive extends Maintenance {
	public function __construct() {
		parent::__construct();
		$this->addDescription('Render an imported Aurora wiki archive for the static mirror.');
		$this->addArg('listing', 'JSON file mapping original titles to revision IDs.');
		$this->addArg('output', 'Directory for rendered HTML and a manifest.');
		$this->addOption('images', 'Uncompressed WikiTeam file manifest.', false, true);
		$this->addOption('date', 'Archive date, YYYY-MM-DD.', true, true);
	}

	public function execute() {
		$output = $this->getArg(1);
		$date = $this->getOption('date');
		if (!preg_match('/^\d{4}-\d{2}-\d{2}$/D', $date)) {
			$this->fatalError('Invalid archive date.');
		}
		if (!is_dir($output) && !mkdir($output, 0777, true)) {
			$this->fatalError('Could not create the output directory.');
		}
		$services = MediaWikiServices::getInstance();
		$factory = $services->getWikiPageFactory();
		$this->registerImages($services);
		$listing = json_decode(file_get_contents($this->getArg(0)), true, 512, JSON_THROW_ON_ERROR);
		$manifest = [];
		$categories = [];
		foreach ($listing as $name => $originalRevision) {
			$title = Title::newFromText($name);
			if (!$title) {
				$this->error("Invalid title: $name");
				continue;
			}
			$page = $factory->newFromTitle($title);
			$parserOutput = $page->getParserOutput(null, null, true);
			if (!$parserOutput) {
				$this->error("Could not render: $name");
				continue;
			}
			foreach ($parserOutput->getCategoryNames() as $category) {
				if ($title->getNamespace() !== NS_CATEGORY) {
					$categories[$category][$name] = $title->getPrefixedText();
				}
			}
			$file = hash('sha256', $name) . '.html';
			$heading = htmlspecialchars($title->getPrefixedText());
			$source = $title->getFullURL();
			$permalink = htmlspecialchars($title->getLocalURL(['oldid' => $originalRevision]));
			$body = $parserOutput->getText(['enableSectionEditLinks' => false]);
			$html = "<!doctype html><meta charset=\"utf-8\"><h1 id=\"firstHeading\">$heading</h1>"
				. "<div id=\"mw-content-text\">$body</div>"
				. "<div id=\"t-permalink\"><a href=\"$permalink\">Permanent link</a></div>";
			file_put_contents($output . '/' . $file, $html);
			$manifest[$name] = [
				'file' => $file,
				'source' => $source,
				'archived_on' => $date,
				'archive' => 'WikiTeam export',
			];
			if (count($manifest) % 100 === 0) {
				$this->output(count($manifest) . " pages rendered\n");
			}
		}
		foreach ($categories as $category => $members) {
			$record = $manifest['Category:' . $category] ?? null;
			if (!$record) {
				continue;
			}
			asort($members, SORT_NATURAL | SORT_FLAG_CASE);
			$html = '<section id="mw-pages"><h2 id="Category_members">Pages in this category</h2><ul>';
			foreach ($members as $name => $label) {
				$url = Title::newFromText($name)->getLocalURL();
				$html .= '<li><a href="' . htmlspecialchars($url) . '">' . htmlspecialchars($label) . '</a></li>';
			}
			file_put_contents($output . '/' . $record['file'], $html . '</ul></section>', FILE_APPEND);
		}
		file_put_contents($output . '/manifest.json', json_encode($manifest, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE));
		$this->output(count($manifest) . " archive pages rendered\n");
	}

	private function registerImages(MediaWikiServices $services): void {
		$images = [];
		$path = $this->getOption('images');
		if ($path) {
			foreach (file($path, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) as $line) {
				[$name, $url] = explode("\t", $line, 3) + [1 => ''];
				if (str_starts_with($url, 'https://wiki.aurorastation.org/images/')) {
					$images[str_replace(' ', '_', $name)] = $url;
				}
			}
		}
		$services->getHookContainer()->register(
			'ImageBeforeProduceHTML',
			static function (
				$unused, &$title, &$file, &$frame, &$handler, &$time, &$result
			) use ($images) {
				$url = $images[$title->getDBkey()] ?? null;
				if (!$url) {
					return true;
				}
				$caption = $frame['caption'] ?? '';
				$attrs = ['src' => $url, 'alt' => $frame['alt'] ?? strip_tags($caption), 'loading' => 'lazy'];
				if (isset($handler['width']) && $handler['width'] > 0) {
					$attrs['width'] = $handler['width'];
				}
				$image = Html::element('img', $attrs);
				$link = $frame['link-url'] ?? $title->getLocalURL();
				$result = !empty($frame['no-link']) ? $image : Html::rawElement('a', ['href' => $link], $image);
				if (isset($frame['thumbnail']) || isset($frame['framed'])) {
					$align = ['left' => 'tleft', 'right' => 'tright'][$frame['align'] ?? ''] ?? '';
					$result = Html::rawElement('figure', ['class' => $align], $result
						. Html::rawElement('figcaption', [], $caption));
				}
				return false;
			}
		);
	}
}

$maintClass = RenderAuroraArchive::class;
require_once RUN_MAINTENANCE_IF_MAIN;
