const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const G = require('./gen.js');
const { PAGE, VISIBLE, pageVisuals, pageInteractions, pageFilters, SLICERS, BOOKMARK_RESET, STOP_BOOKMARKS, STOPS, STOP_BUTTONS, S, B, D, C, Cx, whereIn, ROOT, DEF, PAGES, RES } = G;

const writeJson = (file, obj) => {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, JSON.stringify(obj, null, 2) + '\n', 'utf8');
};
const resource = name => ({ expr: { ResourcePackageItem: { PackageName: 'RegisteredResources', PackageType: 1, ItemName: name } } });

// Pages this build does not own are left alone
const owned = new Set(Object.values(PAGE).map(p => p.name));
for (const dir of fs.readdirSync(PAGES)) {
  if (owned.has(dir)) fs.rmSync(path.join(PAGES, dir), { recursive: true, force: true });
}

// Resource files this build no longer registers are removed, so the report folder holds only what it uses
fs.mkdirSync(RES, { recursive: true });
const themeText = fs.readFileSync(path.join(ROOT, 'theme.json'), 'utf8');
const themeFile = 'Daylight-' + crypto.createHash('md5').update(themeText).digest('hex').slice(0, 8) + '.json';
const images = [G.BACKGROUND_IMAGE, G.LEGEND_IMAGE];
const mapFiles = Object.values(G.MAP_FILES);
for (const f of fs.readdirSync(RES)) {
  const stale = (/^(NightGrid|Daylight)-.*\.json$/.test(f) && f !== themeFile)
    || (/\.svg$/.test(f) && !images.includes(f))
    || (/^us-(counties|states).*\.json$/.test(f) && !mapFiles.includes(f));
  if (stale) fs.rmSync(path.join(RES, f));
}
const theme = JSON.parse(themeText);
theme.name = themeFile;
fs.writeFileSync(path.join(RES, themeFile), JSON.stringify(theme, null, 2) + '\n', 'utf8');
for (const img of images) fs.copyFileSync(path.join(ROOT, 'backgrounds', img), path.join(RES, img));
for (const f of mapFiles) fs.copyFileSync(path.join(ROOT, 'maps', f), path.join(RES, f));

const tooltipKeys = Object.keys(PAGE).filter(k => PAGE[k].tooltip);
const order = [...VISIBLE, ...tooltipKeys];
const pane = { backgroundColor: C(G.CARD), foregroundColor: C(G.TEXT), border: B(true), borderColor: C(G.BORDER), inputBoxColor: C(G.CARD) };
for (const key of order) {
  const p = PAGE[key];
  const page = {
    $schema: G.SCHEMA_PAGE,
    name: p.name,
    displayName: p.displayName,
    displayOption: 'FitToPage',
    height: p.height || G.FRAME.height,
    width: p.width || G.FRAME.width,
  };
  const background = p.tooltip
    ? { color: C(G.CARD), transparency: D(0) }
    : { color: C(G.PAGE_BG), transparency: D(0), image: { image: { name: S(G.BACKGROUND_IMAGE), url: resource(G.BACKGROUND_IMAGE), scaling: S('Fit') } } };
  page.objects = {
    background: [{ properties: background }],
    outspace: [{ properties: { color: C(G.PAGE_BG), transparency: D(0) } }],
    outspacePane: [{ properties: Object.assign({ checkboxAndApplyColor: C(G.ACCENT), fontFamily: S('Segoe UI') }, pane) }],
    filterCard: [{ properties: pane, selector: { id: 'Available' } }, { properties: Object.assign({}, pane, { backgroundColor: C(G.ACCENT_SOFT) }), selector: { id: 'Applied' } }],
  };
  if (pageFilters[key]) page.filterConfig = { filters: pageFilters[key] };
  if (key === 'event') {
    const f = pageFilters.event[0];
    // Only the Event ID passes. Keeping all filters would bring the source row's start time and year along and cut the county history
    page.pageBinding = { name: 'Pod', type: 'Drillthrough', acceptsFilterContext: 'None', parameters: [{ name: 'Param_' + f.name, boundFilter: f.name, fieldExpr: Cx('Outage Events', 'Event ID') }] };
  }
  if (p.tooltip) {
    page.pageBinding = { name: 'Pod_' + p.name, type: 'Tooltip', parameters: [] };
    page.visibility = 'HiddenInViewMode';
  }
  if (pageInteractions[key] && pageInteractions[key].length) page.visualInteractions = pageInteractions[key];
  // Two visuals with one name would share a folder and the later one would silently replace the first
  const names = pageVisuals[key].map(v => v.name);
  const repeated = names.filter((n, i) => names.indexOf(n) !== i);
  if (repeated.length) throw new Error(`Page ${key} repeats visual names ${repeated.join(', ')}`);
  const dir = path.join(PAGES, p.name);
  writeJson(path.join(dir, 'page.json'), page);
  for (const v of pageVisuals[key]) writeJson(path.join(dir, 'visuals', v.name, 'visual.json'), v);
}
writeJson(path.join(PAGES, 'pages.json'), {
  $schema: G.SCHEMA_PAGES,
  pageOrder: order.map(k => PAGE[k].name),
  activePageName: PAGE.overview.name,
});

const reportFile = path.join(DEF, 'report.json');
const report = JSON.parse(fs.readFileSync(reportFile, 'utf8'));
report.themeCollection.customTheme = {
  name: themeFile,
  reportVersionAtImport: report.themeCollection.baseTheme.reportVersionAtImport,
  type: 'RegisteredResources',
};
report.resourcePackages = report.resourcePackages.filter(r => r.type !== 'RegisteredResources');
report.resourcePackages.push({
  name: 'RegisteredResources',
  type: 'RegisteredResources',
  items: [
    { name: themeFile, path: themeFile, type: 'CustomTheme' },
    ...images.map(img => ({ name: img, path: img, type: 'Image' })),
    ...mapFiles.map(f => ({ name: f, path: f, type: 'ShapeMap' })),
  ],
});
writeJson(reportFile, report);

const chipState = (s, value) => {
  const state = { singleVisual: { visualType: s.type, objects: {} } };
  if (value !== undefined) state.singleVisual.objects.merge = { general: [{ properties: { filter: { filter: whereIn(s.e, s.p, [value]) } } }] };
  return state;
};
const bmDir = path.join(DEF, 'bookmarks');
fs.rmSync(bmDir, { recursive: true, force: true });

// Reset restores data only and keeps the reader on the current page. The season page is left out
// because its stop bookmarks also set which Previous and Next buttons show.
const sections = {};
for (const s of SLICERS.filter(s => s.page !== PAGE.season.name)) {
  sections[s.page] = sections[s.page] || { visualContainers: {} };
  sections[s.page].visualContainers[s.name] = chipState(s, s.selected);
}
writeJson(path.join(bmDir, BOOKMARK_RESET + '.bookmark.json'), {
  $schema: G.SCHEMA_BOOKMARK,
  displayName: 'Reset',
  name: BOOKMARK_RESET,
  options: { targetVisualNames: [], suppressData: false, suppressDisplay: true, suppressActiveSection: true, applyOnlyToTargetVisuals: false },
  explorationState: { version: '1.3', activeSection: PAGE.overview.name, sections },
});

// Each stop picks its chip and shows only its own Previous and Next buttons
const stopChip = SLICERS.find(s => s.page === PAGE.season.name);
STOPS.forEach((stop, i) => {
  const containers = { [stopChip.name]: chipState(stopChip, `'${stop}'`) };
  for (const b of STOP_BUTTONS) {
    containers[b.name] = { singleVisual: b.stop === i ? { visualType: 'actionButton' } : { visualType: 'actionButton', display: { mode: 'hidden' } } };
  }
  writeJson(path.join(bmDir, STOP_BOOKMARKS[i] + '.bookmark.json'), {
    $schema: G.SCHEMA_BOOKMARK,
    displayName: `Season stop ${i + 1}, ${stop}`,
    name: STOP_BOOKMARKS[i],
    options: { targetVisualNames: Object.keys(containers), suppressData: false, suppressDisplay: false, suppressActiveSection: true, applyOnlyToTargetVisuals: false },
    explorationState: { version: '1.3', activeSection: PAGE.season.name, sections: { [PAGE.season.name]: { visualContainers: containers } } },
  });
});
writeJson(path.join(bmDir, 'bookmarks.json'), {
  $schema: G.SCHEMA_BOOKMARKS,
  items: [{ name: BOOKMARK_RESET }, { name: G.hex('bookmark:season'), displayName: '2024 season', children: STOP_BOOKMARKS }],
});

const count = order.reduce((n, k) => n + pageVisuals[k].length, 0);
console.log(`Wrote ${order.length} pages, ${count} visuals, theme ${themeFile}, ${images.length} images, ${mapFiles.length} maps, ${STOPS.length + 1} bookmarks.`);
