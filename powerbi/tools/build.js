const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const G = require('./gen.js');
const { PAGE, pageVisuals, pageInteractions, pageFilters, SLICERS, BOOKMARK_RESET, S, B, D, C, Cx, WALL, CARD, ROOT, DEF, PAGES, RES } = G;

const writeJson = (file, obj) => {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, JSON.stringify(obj, null, 2) + '\n', 'utf8');
};

// Pages this build does not own are left alone
const owned = new Set(Object.values(PAGE).map(p => p.name));
for (const dir of fs.readdirSync(PAGES)) {
  if (owned.has(dir)) fs.rmSync(path.join(PAGES, dir), { recursive: true, force: true });
}

fs.mkdirSync(RES, { recursive: true });
const themeText = fs.readFileSync(path.join(ROOT, 'theme.json'), 'utf8');
const themeFile = 'NightGrid-' + crypto.createHash('md5').update(themeText).digest('hex').slice(0, 8) + '.json';
for (const f of fs.readdirSync(RES)) {
  if (/^NightGrid-.*\.json$/.test(f) && f !== themeFile) fs.rmSync(path.join(RES, f));
}
const theme = JSON.parse(themeText);
theme.name = themeFile;
fs.writeFileSync(path.join(RES, themeFile), JSON.stringify(theme, null, 2) + '\n', 'utf8');
const images = [...new Set(Object.values(PAGE).map(p => p.bg).filter(Boolean))];
for (const img of images) fs.copyFileSync(path.join(ROOT, 'backgrounds', img), path.join(RES, img));
const mapFiles = ['us-counties-lower48.json', 'us-counties-alaska.json', 'us-counties-hawaii.json'];
for (const f of fs.readdirSync(RES)) {
  if (/^us-counties.*\.json$/.test(f) && !mapFiles.includes(f)) fs.rmSync(path.join(RES, f));
}
for (const f of mapFiles) fs.copyFileSync(path.join(ROOT, 'maps', f), path.join(RES, f));

const order = ['overview', 'hardest', 'storms', 'event', 'utilities', 'forecast', 'equity', 'quality', 'ttCounty', 'ttNotes'];
for (const key of order) {
  const p = PAGE[key];
  const page = {
    $schema: G.SCHEMA_PAGE,
    name: p.name,
    displayName: p.displayName,
    displayOption: 'FitToPage',
    height: p.height || 1080,
    width: p.width || 1920,
  };
  const background = { color: C(p.bg ? WALL : CARD), transparency: D(0) };
  if (p.bg) {
    background.image = { image: {
      name: S(p.bg),
      url: { expr: { ResourcePackageItem: { PackageName: 'RegisteredResources', PackageType: 1, ItemName: p.bg } } },
      scaling: S('Fit'),
    } };
  }
  page.objects = {
    background: [{ properties: background }],
    outspace: [{ properties: { color: C(WALL), transparency: D(0) } }],
    outspacePane: [{ properties: { backgroundColor: C('#10161D'), foregroundColor: C('#E8EDF2'), border: B(true), borderColor: C('#2A333E'), inputBoxColor: C('#1C2430'), checkboxAndApplyColor: C('#FFB000'), fontFamily: S('Segoe UI') } }],
    filterCard: [{ properties: { backgroundColor: C('#151B23'), foregroundColor: C('#E8EDF2'), border: B(true), borderColor: C('#2A333E'), inputBoxColor: C('#1C2430') }, selector: { id: 'Available' } }, { properties: { backgroundColor: C('#151B23'), foregroundColor: C('#E8EDF2'), border: B(true), borderColor: C('#2A333E'), inputBoxColor: C('#1C2430') }, selector: { id: 'Applied' } }],
  };
  if (pageFilters[key]) page.filterConfig = { filters: pageFilters[key] };
  if (key === 'event') {
    const f = pageFilters.event[0];
    page.pageBinding = { name: 'Pod', type: 'Drillthrough', parameters: [{ name: 'Param_' + f.name, boundFilter: f.name, fieldExpr: Cx('Outage Events', 'Event ID') }] };
  }
  if (p.hidden) page.visibility = 'HiddenInViewMode';
  if (p.tooltip) {
    page.pageBinding = { name: 'Pod_' + p.name, type: 'Tooltip', parameters: [] };
    page.visibility = 'HiddenInViewMode';
  }
  if (pageInteractions[key] && pageInteractions[key].length) page.visualInteractions = pageInteractions[key];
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
  items: [{ name: themeFile, path: themeFile, type: 'CustomTheme' }, ...images.map(img => ({ name: img, path: img, type: 'Image' })), ...mapFiles.map(f => ({ name: f, path: f, type: 'ShapeMap' }))],
});
writeJson(reportFile, report);

// Reset restores data only, on every page, and keeps the reader on the current page
const sections = {};
for (const s of SLICERS) {
  sections[s.page] = sections[s.page] || { visualContainers: {} };
  const state = { singleVisual: { visualType: 'slicer', objects: {} } };
  if (s.selected !== undefined) {
    state.singleVisual.objects.merge = { general: [{ properties: { filter: { filter: {
      Version: 2,
      From: [{ Name: 's', Entity: s.e, Type: 0 }],
      Where: [{ Condition: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 's' } }, Property: s.p } }], Values: [[{ Literal: { Value: s.selected } }]] } } }],
    } } } }] };
  }
  sections[s.page].visualContainers[s.name] = state;
}
const bmDir = path.join(DEF, 'bookmarks');
fs.rmSync(bmDir, { recursive: true, force: true });
writeJson(path.join(bmDir, BOOKMARK_RESET + '.bookmark.json'), {
  $schema: G.SCHEMA_BOOKMARK,
  displayName: 'Reset',
  name: BOOKMARK_RESET,
  options: { targetVisualNames: [], suppressData: false, suppressDisplay: true, suppressActiveSection: true, applyOnlyToTargetVisuals: false },
  explorationState: { version: '1.3', activeSection: PAGE.overview.name, sections },
});
writeJson(path.join(bmDir, 'bookmarks.json'), { $schema: G.SCHEMA_BOOKMARKS, items: [{ name: BOOKMARK_RESET }] });

const count = order.reduce((n, k) => n + pageVisuals[k].length, 0);
console.log(`Wrote ${order.length} pages, ${count} visuals, theme ${themeFile}, ${images.length} backgrounds, 1 bookmark.`);
