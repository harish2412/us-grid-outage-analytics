// Builds the PBIR pages of us_grid_outages.Report from the approved design brief.
const path = require('path');
const crypto = require('crypto');

const ROOT = path.join(__dirname, '..');
const REPORT = path.join(ROOT, 'us_grid_outages.Report');
const DEF = path.join(REPORT, 'definition');
const PAGES = path.join(DEF, 'pages');
const RES = path.join(REPORT, 'StaticResources', 'RegisteredResources');

const SCHEMA_VISUAL = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json';
const SCHEMA_PAGE = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json';
const SCHEMA_PAGES = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json';
const SCHEMA_BOOKMARKS = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/bookmarksMetadata/1.0.0/schema.json';
const SCHEMA_BOOKMARK = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/bookmark/2.1.0/schema.json';

const hex = (key, n = 20) => crypto.createHash('md5').update(key).digest('hex').slice(0, n);
const fid = key => 'Filter' + hex('filter:' + key, 24);

const WALL = '#0B0F14', CARD = '#151B23', TEXT = '#E8EDF2', MUTED = '#9AA5B1', GREY = '#6E7A88';
const AMBER = '#FFB000', GRID = '#2A333E', TILE = '#1C2430', LINE = '#3A4552';
const STORM = {
  'Thunderstorm Wind': '#338CED', 'Hurricane (Typhoon)': '#E76624', 'Winter Storm': '#00A888',
  'High Wind': '#9887EF', 'Tropical Storm': '#E24D8B', 'Ice Storm': '#0AAC23', 'unmatched': MUTED,
};

const L = v => ({ expr: { Literal: { Value: v } } });
const S = s => L(`'${String(s).replace(/'/g, "''")}'`);
const B = b => L(b ? 'true' : 'false');
const D = n => L(`${n}D`);
const I = n => L(`${n}L`);
const C = h => ({ solid: { color: S(h) } });
const Mx = (e, p) => ({ Measure: { Expression: { SourceRef: { Entity: e } }, Property: p } });
const Cx = (e, p) => ({ Column: { Expression: { SourceRef: { Entity: e } }, Property: p } });
const Ax = (e, p, f = 0) => ({ Aggregation: { Expression: Cx(e, p), Function: f } });
const measureVal = (e, p) => ({ expr: Mx(e, p) });

const AGG_NAMES = { 0: ['Sum', 'Sum of'], 3: ['Min', 'Min of'], 4: ['Max', 'Max of'] };
function proj(field, displayName, extra = {}) {
  let queryRef, nativeQueryRef;
  if (field.Measure || field.Column) {
    const f = field.Measure || field.Column;
    queryRef = `${f.Expression.SourceRef.Entity}.${f.Property}`;
    nativeQueryRef = f.Property;
  } else if (field.Aggregation) {
    const c = field.Aggregation.Expression.Column;
    const [fn, word] = AGG_NAMES[field.Aggregation.Function];
    queryRef = `${fn}(${c.Expression.SourceRef.Entity}.${c.Property})`;
    nativeQueryRef = `${word} ${c.Property}`;
  }
  const p = { field, queryRef, nativeQueryRef };
  if (displayName) p.displayName = displayName;
  return Object.assign(p, extra);
}
const M = (e, p, dn) => proj(Mx(e, p), dn);
const Col = (e, p, dn) => proj(Cx(e, p), dn);
const Sum = (e, p, dn) => proj(Ax(e, p, 0), dn);
const MET = (p, dn) => M('Metrics', p, dn);

function inFilter(key, e, p, values, howCreated = 'User') {
  return {
    name: fid(key),
    field: Cx(e, p),
    type: 'Categorical',
    filter: {
      Version: 2,
      From: [{ Name: 't', Entity: e, Type: 0 }],
      Where: [{ Condition: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 't' } }, Property: p } }], Values: values.map(v => [{ Literal: { Value: v } }]) } } }],
    },
    howCreated,
  };
}
function notBlankFilter(key, e, p) {
  return {
    name: fid(key),
    field: Cx(e, p),
    type: 'Categorical',
    filter: {
      Version: 2,
      From: [{ Name: 't', Entity: e, Type: 0 }],
      Where: [{ Condition: { Not: { Expression: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 't' } }, Property: p } }], Values: [[{ Literal: { Value: 'null' } }]] } } } } }],
    },
    howCreated: 'User',
  };
}
function measureFilter(key, measure, kind, value) {
  return {
    name: fid(key),
    field: Mx('Metrics', measure),
    type: 'Advanced',
    filter: {
      Version: 2,
      From: [{ Name: 'm', Entity: 'Metrics', Type: 0 }],
      Where: [{ Condition: { Comparison: { ComparisonKind: kind, Left: { Measure: { Expression: { SourceRef: { Source: 'm' } }, Property: measure } }, Right: { Literal: { Value: value } } } } }],
    },
    howCreated: 'User',
  };
}
function columnCompareFilter(key, e, p, kind, value) {
  return {
    name: fid(key),
    field: Cx(e, p),
    type: 'Advanced',
    filter: {
      Version: 2,
      From: [{ Name: 't', Entity: e, Type: 0 }],
      Where: [{ Condition: { Comparison: { ComparisonKind: kind, Left: { Column: { Expression: { SourceRef: { Source: 't' } }, Property: p } }, Right: { Literal: { Value: value } } } } }],
    },
    howCreated: 'User',
  };
}
function topNFilter(key, e, p, n, orderE, orderP) {
  return {
    name: fid(key),
    field: Cx(e, p),
    type: 'TopN',
    filter: {
      Version: 2,
      From: [
        {
          Name: 'subquery',
          Expression: {
            Subquery: {
              Query: {
                Version: 2,
                From: [{ Name: 'a', Entity: e, Type: 0 }, ...(orderE !== e ? [{ Name: 'b', Entity: orderE, Type: 0 }] : [])],
                Select: [{ Column: { Expression: { SourceRef: { Source: 'a' } }, Property: p }, Name: 'field' }],
                OrderBy: [{ Direction: 2, Expression: { Aggregation: { Expression: { Column: { Expression: { SourceRef: { Source: orderE !== e ? 'b' : 'a' } }, Property: orderP } }, Function: 0 } } }],
                Top: n,
              },
            },
          },
          Type: 2,
        },
        { Name: 't', Entity: e, Type: 0 },
      ],
      Where: [{ Condition: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 't' } }, Property: p } }], Table: { SourceRef: { Source: 'subquery' } } } } }],
    },
    howCreated: 'User',
  };
}

function vco(o) {
  const v = {};
  v.padding = [{ properties: { top: D(o.pad ?? 12), bottom: D(o.pad ?? 12), left: D(o.padX ?? o.pad ?? 16), right: D(o.padX ?? o.pad ?? 16) } }];
  v.background = [{ properties: { show: B(false) } }];
  v.border = [{ properties: { show: B(false) } }];
  v.dropShadow = [{ properties: { show: B(false) } }];
  if (o.title || o.titleMeasure) {
    v.title = [{ properties: {
      show: B(true),
      text: o.titleMeasure ? measureVal('Metrics', o.titleMeasure) : S(o.title),
      fontSize: D(14), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), alignment: S('left'), titleWrap: B(true),
    } }];
  } else {
    v.title = [{ properties: { show: B(false) } }];
  }
  if (o.subtitle || o.subtitleMeasure) {
    v.subTitle = [{ properties: {
      show: B(true),
      text: o.subtitleMeasure ? measureVal('Metrics', o.subtitleMeasure) : S(o.subtitle),
      fontSize: D(10), fontFamily: S('Segoe UI'), fontColor: C(MUTED), alignment: S('left'), titleWrap: B(true),
    } }];
  } else {
    v.subTitle = [{ properties: { show: B(false) } }];
  }
  if (o.alt) v.general = [{ properties: { altText: S(o.alt) } }];
  v.visualHeader = [{ properties: o.header === false ? { show: B(false) } : { show: B(true), showFilterRestatementButton: B(false) } }];
  if (o.tooltipPage) v.visualTooltip = [{ properties: { show: B(true), type: S('Canvas'), section: S(o.tooltipPage) } }];
  if (o.stylePreset) v.stylePreset = [{ properties: { name: S(o.stylePreset) } }];
  return v;
}

let tabCounter = 0;
function container(name, [x, y, w, h], visual, filters) {
  tabCounter += 1;
  const c = { $schema: SCHEMA_VISUAL, name, position: { x, y, z: tabCounter * 1000, height: h, width: w, tabOrder: tabCounter * 1000 }, visual };
  if (filters && filters.length) c.filterConfig = { filters };
  return c;
}

const axisLabels = (show = true) => ({ show: B(show), labelColor: C(MUTED), fontSize: D(10), fontFamily: S('Segoe UI') });

function textbox(name, pos, runs, o = {}) {
  const paragraphs = runs.map(r => ({
    textRuns: [{ value: r.text, textStyle: { fontFamily: r.font || 'Segoe UI', fontSize: `${r.size || 10}pt`, color: r.color || MUTED, ...(r.bold ? { fontWeight: 'bold' } : {}) } }],
    horizontalTextAlignment: r.align || 'left',
  }));
  return container(name, pos, {
    visualType: 'textbox',
    objects: { general: [{ properties: { paragraphs } }] },
    visualContainerObjects: vco({ pad: 0, alt: o.alt, header: false }),
  });
}

function textCard(name, pos, measure, o = {}) {
  return container(name, pos, {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [MET(measure)] }, ...(o.tooltips ? { Tooltips: { projections: o.tooltips.map(t => MET(t)) } } : {}) } },
    objects: {
      value: [{ properties: { fontSize: D(o.size || 10), fontFamily: S(o.font || 'Segoe UI'), fontColor: C(o.color || MUTED), horizontalAlignment: S('left'), textWrap: B(true), bold: B(false), labelDisplayUnits: S('1') }, selector: { id: 'default' } }],
      label: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      outline: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      fillCustom: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      padding: [{ properties: { paddingUniform: D(0) }, selector: { id: 'default' } }],
      layout: [{ properties: { paddingUniform: D(0), alignment: S('left'), topOuterMargin: I(0), bottomOuterMargin: I(0), leftOuterMargin: I(0), rightOuterMargin: I(0) }, selector: { id: 'default' } }],
    },
    visualContainerObjects: vco({ pad: 0, alt: o.alt, header: false, tooltipPage: o.tooltipPage }),
  }, o.filters);
}

function kpiCard(name, pos, measures, o) {
  const multi = measures.length > 1;
  return container(name, pos, {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: measures.map(([m, dn]) => MET(m, dn)) } } },
    objects: {
      value: [{ properties: { fontSize: D(o.size || 32), fontFamily: S('Segoe UI Semibold'), fontColor: C(o.color || TEXT), horizontalAlignment: S('left'), bold: B(false), labelDisplayUnits: S('1'), textWrap: B(true) }, selector: { id: 'default' } }],
      label: [{ properties: { show: B(multi), fontSize: D(10), fontColor: C(MUTED), horizontalAlignment: S('left'), position: S('belowValue') }, selector: { id: 'default' } }],
      outline: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      fillCustom: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      padding: [{ properties: { paddingUniform: D(0) }, selector: { id: 'default' } }],
      layout: [{ properties: { paddingUniform: D(0), alignment: S('left'), topOuterMargin: I(0), bottomOuterMargin: I(0), leftOuterMargin: I(0), rightOuterMargin: I(0) }, selector: { id: 'default' } }],
    },
    visualContainerObjects: vco({ pad: 12, padX: 16, title: o.title, subtitle: o.subtitle, subtitleMeasure: o.subtitleMeasure, alt: o.alt, header: false, tooltipPage: o.tooltipPage }),
  }, o.filters);
}

function slicer(name, pos, e, p, o = {}) {
  const objects = {
    data: [{ properties: { mode: S(o.mode || 'Dropdown') } }],
    header: [{ properties: { show: B(false) } }],
    items: [{ properties: { fontColor: C(TEXT), background: C(TILE), textSize: D(10), fontFamily: S('Segoe UI') } }],
  };
  if (o.single) objects.selection = [{ properties: { strictSingleSelect: B(true), selectAllCheckboxEnabled: B(false) } }];
  if (o.selected !== undefined) {
    objects.general = [{ properties: { filter: { filter: {
      Version: 2,
      From: [{ Name: 's', Entity: e, Type: 0 }],
      Where: [{ Condition: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 's' } }, Property: o.selectedColumn || p } }], Values: [[{ Literal: { Value: o.selected } }]] } } }],
    } } } }];
  }
  const visual = {
    visualType: 'slicer',
    query: { queryState: { Values: { projections: [Col(e, p)] } } },
    objects,
    visualContainerObjects: vco({ pad: 4, padX: 0, alt: o.alt, header: false }),
  };
  if (o.sync) visual.syncGroup = { groupName: o.sync, fieldChanges: true, filterChanges: true };
  return container(name, pos, visual, o.filters);
}

function button(name, pos, label, link, alt) {
  return container(name, pos, {
    visualType: 'actionButton',
    objects: {
      text: [
        { properties: { show: B(true) } },
        { properties: { text: S(label), fontSize: D(10), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), horizontalAlignment: S('center') }, selector: { id: 'default' } },
      ],
      icon: [
        { properties: { show: B(false) } },
        { properties: { placement: S('left') }, selector: { id: 'default' } },
      ],
      fill: [
        { properties: { show: B(true) } },
        { properties: { fillColor: C(TILE) }, selector: { id: 'default' } },
      ],
      outline: [
        { properties: { show: B(true) } },
        { properties: { lineColor: C(LINE) }, selector: { id: 'default' } },
      ],
      shape: [
        { properties: { tileShape: S('rectangleRounded'), roundEdge: I(6) } },
        { properties: { tileShape: S('rectangleRounded') }, selector: { id: 'default' } },
      ],
    },
    visualContainerObjects: Object.assign(vco({ pad: 0, alt, header: false }), {
      visualLink: [{ properties: Object.assign({ show: B(true) }, link) }],
    }),
    drillFilterOtherVisuals: true,
  });
}

function navigator(name) {
  return container(name, [1088, 28, 800, 40], {
    visualType: 'pageNavigator',
    objects: {
      pages: [{ properties: { showHiddenPages: B(false), showTooltipPages: B(false) } }],
      layout: [{ properties: { cellPadding: I(4) } }],
      shape: [{ properties: { tileShape: S('rectangleRounded'), roundEdge: I(6) } }],
      text: [
        { properties: { show: B(true) } },
        { properties: { fontSize: D(10), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), leftMargin: I(2), rightMargin: I(2) }, selector: { id: 'default' } },
        { properties: { fontSize: D(10), fontFamily: S('Segoe UI Semibold'), fontColor: C(WALL), leftMargin: I(2), rightMargin: I(2) }, selector: { id: 'selected' } },
        { properties: { fontSize: D(10), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), leftMargin: I(2), rightMargin: I(2) }, selector: { id: 'hover' } },
      ],
      fill: [
        { properties: { show: B(true) } },
        { properties: { fillColor: C(TILE), transparency: D(0) }, selector: { id: 'default' } },
        { properties: { fillColor: C(AMBER), transparency: D(0) }, selector: { id: 'selected' } },
        { properties: { fillColor: C('#26303C'), transparency: D(0) }, selector: { id: 'hover' } },
      ],
      outline: [
        { properties: { show: B(true) } },
        { properties: { lineColor: C(LINE) }, selector: { id: 'default' } },
        { properties: { lineColor: C(AMBER) }, selector: { id: 'selected' } },
      ],
    },
    visualContainerObjects: vco({ pad: 0, alt: 'Page navigation. The current page is in amber.', header: false }),
  });
}

function axisObjects(o = {}) {
  return {
    categoryAxis: [{ properties: Object.assign(axisLabels(o.catShow !== false), { showAxisTitle: B(!!o.catTitle), ...(o.catTitle ? { titleText: S(o.catTitle), titleColor: C(MUTED), titleFontSize: D(10) } : {}), gridlineShow: B(false), ...(o.catLog ? { logAxisScale: B(true) } : {}) }) }],
    valueAxis: [{ properties: Object.assign(axisLabels(o.valShow !== false), { showAxisTitle: B(!!o.valTitle), ...(o.valTitle ? { titleText: S(o.valTitle), titleColor: C(MUTED), titleFontSize: D(10) } : {}), gridlineShow: B(o.grid !== false), gridlineColor: C(GRID), ...(o.valStart !== undefined ? { start: D(o.valStart) } : {}), ...(o.valEnd !== undefined ? { end: D(o.valEnd) } : {}), ...(o.valLog ? { logAxisScale: B(true) } : {}) }) }],
  };
}
const labelsOn = (o = {}) => [{ properties: { show: B(true), color: C(o.color || TEXT), fontSize: D(10), fontFamily: S('Segoe UI'), ...(o.units !== undefined ? { labelDisplayUnits: D(o.units) } : {}), ...(o.precision !== undefined ? { labelPrecision: I(o.precision) } : {}) } }];
const legend = (show, pos = 'Top') => [{ properties: { show: B(show), position: S(pos), labelColor: C(MUTED), fontSize: D(10), showTitle: B(false) } }];
const refLine = (value, color, label, style = 'dashed') => [{ properties: {
  show: B(true), value: D(value), lineColor: C(color), width: D(2), style: S(style), position: S('front'),
  displayName: S(label), dataLabelShow: B(true), dataLabelText: S('Name'), dataLabelColor: C(color),
}, selector: { id: '1' } }];
const seriesFill = list => list.map(([qr, color]) => ({ properties: { fill: C(color) }, selector: { metadata: qr } }));
const sortBy = (field, dir = 'Descending') => ({ sort: [{ field, direction: dir }], isDefaultSort: true });
const fillByMeasure = measure => [{ properties: { fill: { solid: { color: { expr: Mx('Metrics', measure) } } } }, selector: { data: [{ dataViewWildcard: { matchingOption: 1 } }] } }];
const stormColors = () => Object.entries(STORM).map(([type, color]) => ({
  properties: { fill: C(color) },
  selector: { data: [{ scopeId: { Comparison: { ComparisonKind: 0, Left: Cx('Storm Types', 'Storm type'), Right: { Literal: { Value: `'${type.replace(/'/g, "''")}'` } } } } }] },
}));

function chart(name, pos, type, query, objects, vcoOpts, filters, extra = {}) {
  const visual = Object.assign({ visualType: type, query, objects, visualContainerObjects: vco(Object.assign({ header: true }, vcoOpts)), drillFilterOtherVisuals: true }, extra);
  return container(name, pos, visual, filters);
}

function tableObjects(o = {}) {
  return {
    columnHeaders: [{ properties: { autoSizeColumnWidth: B(true), columnAdjustment: S('growToFit'), fontColor: C(MUTED), backColor: C(CARD), fontFamily: S('Segoe UI Semibold'), fontSize: D(10), wordWrap: B(true) } }],
    values: [{ properties: { fontColorPrimary: C(TEXT), backColorPrimary: C(CARD), fontColorSecondary: C(TEXT), backColorSecondary: C('#1A212B'), fontSize: D(10), fontFamily: S('Segoe UI'), wordWrap: B(!!o.wrap) } }],
    grid: [{ properties: { gridVertical: B(false), gridHorizontal: B(true), gridHorizontalColor: C(GRID), rowPadding: D(o.rowPadding ?? 3), outlineColor: C(GRID) } }],
    total: [{ properties: { totals: B(false) } }],
  };
}
function table(name, pos, values, vcoOpts, o = {}) {
  const query = { queryState: { Values: { projections: values } } };
  if (o.sort) query.sortDefinition = o.sort;
  const objects = Object.assign(tableObjects(o), o.objects || {});
  return container(name, pos, {
    visualType: 'tableEx',
    query,
    objects,
    visualContainerObjects: vco(Object.assign({ header: false, stylePreset: 'None' }, vcoOpts)),
    drillFilterOtherVisuals: true,
  }, o.filters);
}

const PAGE = {
  overview: { name: hex('page:overview'), displayName: 'Overview', bg: '01_overview.svg' },
  hardest: { name: hex('page:hardest'), displayName: 'Hardest hit', bg: '02_where_it_hits_hardest.svg' },
  storms: { name: hex('page:storms'), displayName: 'Storms', bg: '03_storms_and_restoration.svg' },
  event: { name: hex('page:event'), displayName: 'Event detail', bg: '04_event_detail.svg' },
  utilities: { name: hex('page:utilities'), displayName: 'Utilities', bg: '05_utility_benchmark.svg' },
  forecast: { name: hex('page:forecast'), displayName: 'Forecast', bg: '06_restoration_forecast.svg' },
  equity: { name: hex('page:equity'), displayName: 'Equity', bg: '07_equity.svg' },
  quality: { name: hex('page:quality'), displayName: 'Data quality', bg: '08_data_quality_and_coverage.svg' },
  ttCounty: { name: hex('page:ttCounty'), displayName: 'County tooltip', bg: '09_county_tooltip.svg', width: 480, height: 270, tooltip: true },
  ttNotes: { name: hex('page:ttNotes'), displayName: 'Footnotes tooltip', width: 720, height: 300, tooltip: true },
};

function header(key, titleMeasure, subtitle) {
  const v = [];
  v.push(textCard(hex(key + ':title'), [32, 12, 1040, 40], titleMeasure, { size: 18, font: 'Segoe UI Semibold', color: TEXT, alt: 'Page headline. It states the finding for the current selection.' }));
  if (subtitle.measure) {
    v.push(textCard(hex(key + ':subtitle'), [32, 58, 1040, 28], subtitle.measure, { size: 10, alt: 'The years, region and scope the page covers.' }));
  } else {
    v.push(textbox(hex(key + ':subtitle'), [32, 60, 1040, 24], [{ text: subtitle.text, size: 10, color: MUTED }], { alt: 'The scope the page covers.' }));
  }
  v.push(navigator(hex(key + ':nav')));
  return v;
}
function footer(key, fixedText) {
  return [
    textbox(hex(key + ':foot1'), [32, 1032, 1856, 20], [{ text: fixedText, size: 9, color: MUTED }], { alt: 'Source and caveats for this page.' }),
    textCard(hex(key + ':foot2'), [32, 1052, 1856, 22], 'Footnote Line', { size: 9, color: MUTED, tooltipPage: PAGE.ttNotes.name, alt: 'Footnotes for the markers in this selection. Hover for the full notes.' }),
  ];
}
function label(key, pos, text) {
  return textbox(hex(key), pos, [{ text, size: 10, color: MUTED, font: 'Segoe UI Semibold' }]);
}
function resetButton(key) {
  return button(hex(key + ':reset'), [1752, 108, 120, 40], 'Reset', { type: S('Bookmark'), bookmark: S(BOOKMARK_RESET) }, 'Reset every slicer to its default selection.');
}
const BOOKMARK_RESET = hex('bookmark:reset');
const MAP_FILES = { lower48: 'us-counties-lower48.json', alaska: 'us-counties-alaska.json', hawaii: 'us-counties-hawaii.json' };

// The reset bookmark restores the default of every slicer added here
const SLICERS = [];
function addSlicer(pageKey, key, pos, e, p, o) {
  const name = hex(key);
  SLICERS.push({ page: PAGE[pageKey].name, name, e, p: o.selectedColumn || p, selected: o.selected });
  return slicer(name, pos, e, p, o);
}

const pageVisuals = {};
const pageInteractions = {};
const pageFilters = {};
const noFilter = (pageKey, source, target) => (pageInteractions[pageKey] = pageInteractions[pageKey] || []).push({ source, target, type: 'NoFilter' });

{
  const k = 'ov';
  const v = header(k, 'Title Overview', { measure: 'Title Page' });
  v.push(label(k + ':lyear', [48, 116, 40, 24], 'Year'));
  const sYear = addSlicer('overview', k + ':year', [88, 104, 200, 48], 'Years', 'Year', { sync: 'years', alt: 'Pick one or more years.' });
  v.push(sYear);
  v.push(label(k + ':lregion', [312, 116, 56, 24], 'Region'));
  const sRegion = addSlicer('overview', k + ':region', [368, 104, 200, 48], 'States', 'Census region', { sync: 'region', alt: 'Pick a census region.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] });
  v.push(sRegion);
  v.push(label(k + ':lmetric', [592, 116, 56, 24], 'Metric'));
  v.push(addSlicer('overview', k + ':metric', [648, 104, 280, 48], 'Metric', 'Metric', { single: true, selectedColumn: 'Metric Fields', selected: "'''Metrics''[Customer Hours Lost]'", alt: 'Pick the metric the bar chart shows.' }));
  v.push(label(k + ':lgroup', [952, 116, 72, 24], 'Grouping'));
  v.push(addSlicer('overview', k + ':grouping', [1024, 104, 200, 48], 'Grouping', 'Grouping', { single: true, selectedColumn: 'Grouping Fields', selected: "'''States''[State]'", alt: 'Pick the grouping the bar chart shows.' }));
  v.push(resetButton(k));

  v.push(kpiCard(hex(k + ':kpi1'), [32, 168, 452, 128], [['Customer Hours Lost']], { title: 'Customer-hours lost', subtitle: 'Every county event in the selection, capped at county customers', alt: 'Customer-hours lost in the selected years and region.' }));
  v.push(kpiCard(hex(k + ':kpi2'), [500, 168, 452, 128], [['Events']], { title: 'Outage events', subtitle: 'County outages at or above the county threshold', alt: 'Number of county outage events in the selection.' }));
  v.push(kpiCard(hex(k + ':kpi3'), [968, 168, 452, 128], [['Matched to Storm %']], { title: 'Customer-hours explained by a NOAA storm', subtitleMeasure: 'Title Page', alt: 'Share of customer-hours lost in events that a NOAA storm record explains.' }));
  v.push(kpiCard(hex(k + ':kpi4'), [1436, 168, 452, 128], [['Median Restoration Hours', 'Median hours'], ['T90 Hours', 'Hours to 90% back']], { size: 28, title: 'Large outages, 10,000+ out', alt: 'Median hours of large outages and median hours until 90 percent of the peak was back.', filters: [columnCompareFilter(k + ':kpi4large', 'Outage Events', 'Peak customers out', 2, '10000L')] }));

  const cohortName = hex(k + ':cohort');
  v.push(chart(cohortName, [32, 312, 920, 336], 'columnChart',
    { queryState: { Category: { projections: [Col('Years', 'Year')] }, Y: { projections: [MET('Fixed Cohort Hours per 1k', 'Hours per 1,000 customers')] }, Tooltips: { projections: [MET('Fixed-Cohort Ratio to First Year', 'Times 2022')] } } },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: fillByMeasure('Cohort Bar Color'), labels: labelsOn({ precision: 1, units: 1 }), legend: legend(false) }),
    { title: 'Fixed cohort outage hours per 1,000 customers', subtitle: 'The same 3,001 counties every year, nationwide, all years', alt: 'Fixed cohort outage hours per 1,000 customers by year. 4,896.3 in 2022, 5,210.7 in 2023, 9,770.1 in 2024 and 3,880.6 in 2025. 2024 is 2.00 times 2022.' }));

  const topName = hex(k + ':top');
  v.push(table(topName, [968, 312, 920, 336], [
    Col('Outage Events', 'Event ID'), Col('Counties', 'County'), Col('Counties', 'State abbr', 'State'), Col('Outage Events', 'Event start', 'Start (UTC)'),
    MET('Customer Hours Lost', 'Customer-hours'), Col('Outage Events', 'Storm event type', 'Storm type'), MET('Footnote Markers', 'Notes'),
  ], { title: 'Ten largest events by customer-hours. Right-click one to drill through', alt: 'The ten largest events by customer-hours in the selection with their storm type and footnote markers.', tooltipPage: PAGE.ttCounty.name },
  { rowPadding: 1, sort: sortBy(Mx('Metrics', 'Customer Hours Lost')), filters: [topNFilter(k + ':top10', 'Outage Events', 'Event ID', 10, 'Outage Events', 'Customer hours lost')] }));

  const mbg = hex(k + ':mbg');
  v.push(chart(mbg, [32, 664, 1076, 360], 'barChart',
    { queryState: {
      Category: { projections: [Col('States', 'State'), Col('States', 'Census region'), Col('Storm Types', 'Storm type')].map(p => Object.assign(p, { active: true })), fieldParameters: [{ parameterExpr: Cx('Grouping', 'Grouping'), index: 0, length: 3 }] },
      Y: { projections: [MET('Customer Hours Lost'), MET('Outage Hours per 1k Customers'), MET('Events'), MET('Median Restoration Hours')], fieldParameters: [{ parameterExpr: Cx('Metric', 'Metric'), index: 0, length: 4 }] },
    } },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: [{ properties: { defaultColor: C(GREY) } }], labels: labelsOn(), legend: legend(false) }),
    { titleMeasure: 'Title Metric by Grouping', subtitle: 'Pick the metric and grouping in the strip above. Sorted from the largest', alt: 'The picked metric for each state, census region or storm type, largest first.' }));

  const stormBar = hex(k + ':storm');
  v.push(chart(stormBar, [1124, 664, 764, 360], 'barChart',
    { queryState: { Category: { projections: [Col('Storm Types', 'Storm type')] }, Y: { projections: [MET('Customer Hours Lost', 'Customer-hours')] } }, sortDefinition: sortBy(Mx('Metrics', 'Customer Hours Lost')) },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: [{ properties: { defaultColor: C(GREY) } }, ...stormColors()], labels: labelsOn({ units: 1000000, precision: 0 }), legend: legend(false) }),
    { title: 'Customer-hours by storm type, top 8', subtitle: 'Unmatched events have no NOAA storm record. Values in millions', alt: 'Customer-hours lost by storm type for the eight largest types, unmatched included.' },
    [topNFilter(k + ':storm8', 'Storm Types', 'Storm type', 8, 'Outage Events', 'Customer hours lost')]));

  v.push(...footer(k, 'Source DOE EAGLE-I county outages 2022 to 2025 and NOAA Storm Events. Years compare only on the fixed cohort of 3,001 counties, since coverage changes by year (D-108). Large outages leave out possible frozen feeds and events with empty 2025 slots (D-044, D-104).'));
  noFilter('overview', sYear.name, cohortName);
  noFilter('overview', sRegion.name, cohortName);
  pageVisuals.overview = v;
}

{
  const k = 'hh';
  const v = header(k, 'Title Hardest Hit', { measure: 'Title Page' });
  v.push(label(k + ':lyear', [48, 116, 40, 24], 'Year'));
  v.push(addSlicer('hardest', k + ':year', [88, 104, 200, 48], 'Years', 'Year', { single: true, selected: '2024L', alt: 'Pick one year. Ranks are per year.' }));
  v.push(label(k + ':lregion', [312, 116, 56, 24], 'Region'));
  v.push(addSlicer('hardest', k + ':region', [368, 104, 200, 48], 'States', 'Census region', { sync: 'region', alt: 'Pick a census region.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] }));
  v.push(resetButton(k));

  const noPuertoRico = key => ({ ...inFilter(key, 'Counties', 'Geography type', ["'pr_region'"]), filter: { Version: 2, From: [{ Name: 't', Entity: 'Counties', Type: 0 }], Where: [{ Condition: { Not: { Expression: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 't' } }, Property: 'Geography type' } }], Values: [[{ Literal: { Value: "'pr_region'" } }]] } } } } }] } });
  const countyMap = (key, pos, file, vcoOpts) => chart(hex(key), pos, 'shapeMap',
    { queryState: {
      Category: { projections: [Col('Counties', 'FIPS code', 'County FIPS')] },
      Value: { projections: [MET('Outage Hours per 1k Customers', 'Hours per 1,000 customers')] },
      Tooltips: { projections: [MET('Events')] },
    } },
    {
      shape: [{ properties: {
        datasourceType: S('file_upload'),
        map: { geoJson: {
          type: S('packaged'),
          name: S(file),
          content: { expr: { ResourcePackageItem: { PackageName: 'RegisteredResources', PackageType: 1, ItemName: file } } },
        } },
        projectionEnum: S('mercator'),
      } }],
      dataPoint: [{ properties: { fill: { solid: { color: { expr: { FillRule: {
        Input: Mx('Metrics', 'Outage Hours per 1k Customers'),
        FillRule: { linearGradient3: {
          min: { color: { Literal: { Value: "'#243040'" } }, value: { Literal: { Value: '0D' } } },
          mid: { color: { Literal: { Value: "'#7A5A12'" } }, value: { Literal: { Value: '20000D' } } },
          max: { color: { Literal: { Value: `'${AMBER}'` } }, value: { Literal: { Value: '100000D' } } },
          nullColoringStrategy: { strategy: { Literal: { Value: "'noColor'" } } },
        } },
      } } } } } }, selector: { data: [{ dataViewWildcard: { matchingOption: 1 } }] } }],
      defaultColors: [{ properties: { defaultShow: B(true), defaultColor: C('#1C2430'), borderColor: C(WALL), borderThickness: D(0.5) } }],
      legend: legend(false),
    },
    Object.assign({ tooltipPage: PAGE.ttCounty.name }, vcoOpts),
    [noPuertoRico(key + ':nopr')]);
  v.push(countyMap(k + ':map', [32, 168, 1076, 616], MAP_FILES.lower48, { title: 'Outage hours per 1,000 customers by county', subtitle: 'Darker to amber means more hours, full amber at 100,000 or more. Grey counties have no events in the selection', alt: 'Shape map of outage hours per 1,000 customers by county in the lower 48 states and DC for the selected year, keyed on county FIPS codes. Darker means fewer hours, amber means more.' }));
  v.push(countyMap(k + ':alaska', [32, 792, 624, 232], MAP_FILES.alaska, { pad: 8, title: 'Alaska', alt: 'Inset shape map of outage hours per 1,000 customers by Alaska borough. Chugach is not on the map.' }));
  v.push(countyMap(k + ':hawaii', [672, 792, 436, 232], MAP_FILES.hawaii, { pad: 8, title: 'Hawaii', alt: 'Inset shape map of outage hours per 1,000 customers by Hawaii county.' }));

  v.push(chart(hex(k + ':states'), [1124, 168, 764, 420], 'barChart',
    { queryState: { Category: { projections: [Col('States', 'State')] }, Y: { projections: [MET('Outage Hours per 1k Customers', 'Hours per 1,000 customers')] } }, sortDefinition: sortBy(Mx('Metrics', 'Outage Hours per 1k Customers')) },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: [{ properties: { defaultColor: C(GREY) } }], labels: labelsOn({ precision: 1, units: 1 }), legend: legend(false) }),
    { title: 'States ranked by outage hours per 1,000 customers, top 15', subtitle: 'Territories lead most years. Puerto Rico is capped at the island total [3]', alt: 'The fifteen states and territories with the most outage hours per 1,000 customers in the selected year.' },
    [topNFilter(k + ':state15', 'States', 'State', 15, 'State Years', 'Customer hours per 1k')]));

  v.push(table(hex(k + ':counties'), [1124, 604, 764, 420], [
    Col('Counties', 'County'), Col('Counties', 'State abbr', 'State'), Sum('County Years', 'Customers', 'Customers'),
    MET('Outage Hours per 1k Customers', 'Hours per 1,000'), Sum('County Years', 'Rank in year', 'Rank'), MET('County Count Source', 'Customers from'),
  ], { title: 'Rankable counties with the most outage hours per 1,000 customers, top 15', subtitle: 'Counties under 1,000 customers and Puerto Rico regions are not ranked (D-023, D-042)', alt: 'The fifteen rankable counties with the most outage hours per 1,000 customers in the selected year.', tooltipPage: PAGE.ttCounty.name },
  { sort: sortBy(Mx('Metrics', 'Outage Hours per 1k Customers')), filters: [inFilter(k + ':elig', 'County Years', 'Ranking eligible', ['true']), topNFilter(k + ':county15', 'Counties', 'FIPS code', 15, 'County Years', 'Customer hours per 1k')] }));

  v.push(...footer(k, 'Source DOE EAGLE-I. Hours per 1,000 customers divide customer-hours by one locked customer count per county (D-021, D-058). Counties marked MCC take that count from the EAGLE-I MCC file, so their rank depends on it. The map uses Census 2017 county lines (us-atlas 3.0.1), so Puerto Rico regions, the Connecticut planning regions and Chugach, AK are not drawn.'));
  pageVisuals.hardest = v;
}

{
  const k = 'st';
  const v = header(k, 'Title Storms', { measure: 'Title Page' });
  v.push(label(k + ':lyear', [48, 116, 40, 24], 'Year'));
  v.push(addSlicer('storms', k + ':year', [88, 104, 200, 48], 'Years', 'Year', { sync: 'years', alt: 'Pick one or more years.' }));
  v.push(label(k + ':lregion', [312, 116, 56, 24], 'Region'));
  v.push(addSlicer('storms', k + ':region', [368, 104, 200, 48], 'States', 'Census region', { sync: 'region', alt: 'Pick a census region.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] }));
  v.push(resetButton(k));
  const large = key => columnCompareFilter(key, 'Outage Events', 'Peak customers out', 2, '10000L');

  v.push(chart(hex(k + ':pairs'), [32, 168, 1232, 500], 'clusteredBarChart',
    { queryState: { Category: { projections: [Col('Storm Types', 'Storm type')] }, Y: { projections: [MET('Median Restoration Hours', 'Median hours to fall under the threshold'), MET('T90 Hours', 'Median hours until 90% of the peak is back')] }, Tooltips: { projections: [MET('Usable Events', 'Usable events'), MET('P90 Restoration Hours', 'p90 hours')] } }, sortDefinition: sortBy(Mx('Metrics', 'Median Restoration Hours')) },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: seriesFill([['Metrics.Median Restoration Hours', GREY], ['Metrics.T90 Hours', AMBER]]), labels: labelsOn({ precision: 2, units: 1 }), legend: legend(true) }),
    { title: 'How long large outages last, by storm type', subtitle: 'Large means a peak of 10,000 or more out. The gap between the bars is the slow tail. Types with 10+ usable outages', alt: 'For each storm type, median hours of large outages next to median hours until 90 percent of the peak was back. Hurricanes lead at 178.00 and 111.75 hours.' },
    [large(k + ':large1'), measureFilter(k + ':usable1', 'Usable Events', 2, '10L')]));

  v.push(chart(hex(k + ':counts'), [1280, 168, 608, 500], 'barChart',
    { queryState: { Category: { projections: [Col('Storm Types', 'Storm type')] }, Y: { projections: [MET('Events', 'Large outages')] } }, sortDefinition: sortBy(Mx('Metrics', 'Events')) },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: [{ properties: { defaultColor: C(GREY) } }, ...stormColors()], labels: labelsOn({ precision: 0, units: 1 }), legend: legend(false) }),
    { title: 'How often each storm type causes a large outage', subtitle: 'Hurricanes are rare but long. Thunderstorm wind is common and shorter', alt: 'Number of large outages by storm type. Unmatched and thunderstorm wind lead.' },
    [large(k + ':large2'), measureFilter(k + ':usable2', 'Usable Events', 2, '10L')]));

  v.push(table(hex(k + ':regions'), [32, 684, 764, 340], [
    Col('States', 'Census region', 'Region'), MET('Events', 'Large outages'), MET('Customer Hours Lost', 'Customer-hours'), MET('Median Restoration Hours', 'Median hours'), MET('T90 Hours', 'Median T90'), MET('Matched to Storm %', 'Storm matched'),
  ], { title: 'Large outages by census region', subtitle: 'Territory holds Puerto Rico regions and the Virgin Islands [3]', alt: 'Large outages, customer-hours, median hours, median T90 and storm matched share by census region.' },
  { sort: sortBy(Mx('Metrics', 'Customer Hours Lost')), filters: [large(k + ':large3'), notBlankFilter(k + ':regionnb2', 'States', 'Census region')] }));

  v.push(table(hex(k + ':q4'), [812, 684, 1076, 340], [
    Col('Storm Types', 'Storm type'), MET('Events', 'Large outages'), MET('Usable Events', 'Usable'), MET('Median Restoration Hours', 'Median hours'), MET('P90 Restoration Hours', 'p90 hours'), MET('T90 Hours', 'Median T90'), MET('P90 T90 Hours', 'p90 T90'),
  ], { title: 'Restoration hours of large outages by storm type', subtitle: 'The Q4 table of the findings. T90 runs from the peak until 90% of the peak is back (D-131)', alt: 'How long large outages last by storm type, median and 90th percentile, with and without the tail.' },
  { sort: sortBy(Mx('Metrics', 'Median Restoration Hours')), filters: [large(k + ':large4'), measureFilter(k + ':usable4', 'Usable Events', 2, '10L')] }));

  v.push(...footer(k, 'Source DOE EAGLE-I and NOAA Storm Events. Hours leave out possible frozen feeds and events with empty 2025 slots, which add time but no customer-hours (D-044, D-103, D-104). Beryl counts as unmatched because NOAA filed no storm for it [1].'));
  pageVisuals.storms = v;
}

{
  const k = 'ev';
  const v = header(k, 'Title Event', { text: 'One event at a time. It opens on Beryl in Harris County. Drill through from any event table to see another. Times are UTC' });
  v.push(button(hex(k + ':back'), [32, 108, 120, 40], 'Back', { type: S('Back') }, 'Go back to the page you came from.'));
  // Status cards aggregate the event's own columns, one row after the drillthrough filter
  const colCard = (key, pos, title, e, p, fn, alt, size = 24) => container(hex(key), pos, {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [proj(Ax(e, p, fn), title)] } } },
    objects: {
      value: [{ properties: { fontSize: D(size), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), horizontalAlignment: S('left'), textWrap: B(true), labelDisplayUnits: S('1') }, selector: { id: 'default' } }],
      label: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      outline: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      fillCustom: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      padding: [{ properties: { paddingUniform: D(0) }, selector: { id: 'default' } }],
      layout: [{ properties: { paddingUniform: D(0), alignment: S('left'), topOuterMargin: I(0), bottomOuterMargin: I(0), leftOuterMargin: I(0), rightOuterMargin: I(0) }, selector: { id: 'default' } }],
    },
    visualContainerObjects: vco({ pad: 12, padX: 16, title, alt, header: false }),
  });
  v.push(kpiCard(hex(k + ':c1'), [32, 168, 296, 128], [['Worst Event']], { size: 12, title: 'County and event', alt: 'County, state and event ID of the event.' }));
  v.push(colCard(k + ':c2', [344, 168, 296, 128], 'Start (UTC)', 'Outage Events', 'Event start', 3, 'When the event started, in UTC.', 20));
  v.push(colCard(k + ':c3', [656, 168, 296, 128], 'Hours', 'Outage Events', 'Duration hours', 0, 'How long the event lasted in hours.'));
  v.push(colCard(k + ':c4', [968, 168, 296, 128], 'Peak customers out', 'Outage Events', 'Peak customers out', 0, 'Most customers out at once. Marked [2] when the peak is not trusted.'));
  v.push(kpiCard(hex(k + ':c5'), [1280, 168, 296, 128], [['Customer Hours Lost']], { size: 24, title: 'Customer-hours', alt: 'Customer-hours lost in the event.' }));
  v.push(colCard(k + ':c6', [1592, 168, 296, 128], 'Storm', 'Outage Events', 'Storm event type', 3, 'The NOAA storm that explains the event, or unmatched.', 20));

  v.push(container(hex(k + ':flags'), [32, 312, 608, 512], {
    visualType: 'pivotTable',
    query: { queryState: { Values: { projections: [
      proj(Ax('Outage Events', 'T90 hours', 0), 'Hours to 90% back'),
      proj(Ax('Outage Events', 'Overlap hours', 0), 'Storm overlap hours'),
      proj(Ax('Outage Events', 'Flat reading hours', 0), 'Flat reading hours'),
      proj(Ax('Outage Events', 'Empty hours', 0), 'Empty hours (2025)'),
      MET('Events Spans Dropout', 'Spans a feed dropout'),
      MET('Events Spans Feed Gap', 'Spans a collection gap'),
      MET('Events Frozen Feed', 'Possible frozen feed'),
      MET('Events Implausible', 'Implausible readings'),
      MET('Events Unverified', 'Unverified [2]'),
    ] } } },
    objects: Object.assign((({ total, values, ...o }) => o)(tableObjects({ rowPadding: 8 })), {
      values: [{ properties: { fontColorPrimary: C(TEXT), backColorPrimary: C(CARD), fontColorSecondary: C(TEXT), backColorSecondary: C('#1A212B'), fontSize: D(11), fontFamily: S('Segoe UI'), valuesOnRow: B(true) } }],
      rowHeaders: [{ properties: { fontColor: C(TEXT), backColor: C(CARD), fontSize: D(11) } }],
    }),
    visualContainerObjects: vco({ header: false, stylePreset: 'None', title: 'Can these numbers be trusted', subtitle: 'Flags count 1 when set and stay blank when not. Hours come from the event itself', alt: 'Every data quality flag on the event, listed one per row.' }),
  }));
  v.push(container(hex(k + ':reason'), [32, 832, 608, 192], {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [proj(Ax('Outage Events', 'Unverified reason', 3), 'Unverified reason')] } } },
    objects: {
      value: [{ properties: { fontSize: D(10), fontFamily: S('Segoe UI'), fontColor: C(TEXT), horizontalAlignment: S('left'), textWrap: B(true), showBlankAs: S('Not unverified. No shared feed jump sets this peak.') }, selector: { id: 'default' } }],
      label: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      outline: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      fillCustom: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      padding: [{ properties: { paddingUniform: D(0) }, selector: { id: 'default' } }],
      layout: [{ properties: { paddingUniform: D(0), alignment: S('left'), topOuterMargin: I(0), bottomOuterMargin: I(0), leftOuterMargin: I(0), rightOuterMargin: I(0) }, selector: { id: 'default' } }],
    },
    visualContainerObjects: vco({ pad: 12, padX: 16, title: 'Unverified reason [2]', alt: 'Why the event is marked unverified, with the customer-hours the shared jump adds.', header: false }),
  }));

  const hist = hex(k + ':hist');
  v.push(chart(hist, [656, 312, 1232, 348], 'columnChart',
    { queryState: { Category: { projections: [Object.assign(Col('Dates', 'Year'), { active: true }), Object.assign(Col('Dates', 'Month'), { active: true })] }, Y: { projections: [MET('County Customer Hours All Events', 'Customer-hours')] } } },
    Object.assign(axisObjects({ grid: true, valShow: true }), { dataPoint: fillByMeasure('Event Month Color'), legend: legend(false), labels: [{ properties: { show: B(false) } }] }),
    { title: 'Customer-hours in the same county by month, 2022 to 2025', subtitle: 'The months of this event are in amber. Every event in the county counts', alt: 'Monthly customer-hours lost in the county of the drilled event across four years, with the event months highlighted.' }));

  v.push(table(hex(k + ':fc'), [656, 676, 1232, 348], [
    Col('Forecasts', 'Model'), Col('Forecasts', 'Prediction at', 'Predicted at (UTC)'), Sum('Forecasts', 'Remaining P10', 'p10 hours'), Sum('Forecasts', 'Remaining P50', 'p50 hours'), Sum('Forecasts', 'Remaining P90', 'p90 hours'), Sum('Forecasts', 'Actual remaining hours', 'Actual hours'),
  ], { titleMeasure: 'Title Forecast Range', subtitle: 'Remaining hours forecast 2 hours into the event, against what happened', alt: 'The 2025 forecast of remaining hours made two hours into the event, by model, next to the actual hours.' }));

  v.push(...footer(k, 'Source DOE EAGLE-I. Customer-hours cap each reading at the county customers (D-024). An unverified event stays in every total, but its peak is not trusted (D-141).'));
  pageFilters.event = [inFilter('ev:drill', 'Outage Events', 'Event ID', ["'48201-202407081415'"], 'Drillthrough')];
  pageVisuals.event = v;
}

{
  const k = 'ut';
  const v = header(k, 'Title Utilities', { measure: 'Title Page' });
  v.push(label(k + ':lyear', [48, 116, 40, 24], 'Year'));
  const sYear = addSlicer('utilities', k + ':year', [88, 104, 200, 48], 'Years', 'Year', { single: true, selected: '2025L', alt: 'Pick one year.' });
  v.push(sYear);
  v.push(label(k + ':lregion', [312, 116, 56, 24], 'Region'));
  v.push(addSlicer('utilities', k + ':region', [368, 104, 200, 48], 'States', 'Census region', { sync: 'region', alt: 'Pick a census region.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] }));
  v.push(label(k + ':lband', [592, 116, 80, 24], 'Size band'));
  v.push(addSlicer('utilities', k + ':band', [672, 104, 200, 48], 'Utility Reliability', 'Size band', { alt: 'Pick a utility size band.', filters: [notBlankFilter(k + ':bandnb', 'Utility Reliability', 'Size band')] }));
  v.push(resetButton(k));

  v.push(chart(hex(k + ':pairs'), [32, 168, 1232, 520], 'clusteredBarChart',
    { queryState: {
      Category: { projections: [Object.assign(Col('Utilities', 'Utility name', 'Utility'), { active: true }), Object.assign(Col('Utility Reliability', 'State abbr', 'State'), { active: true })] },
      Y: { projections: [MET('Utility SAIDI vs Peer Median', 'With major event days'), MET('Utility SAIDI vs Peer Median without MED', 'Without major event days')] },
    }, sortDefinition: sortBy(Mx('Metrics', 'Utility SAIDI vs Peer Median')) },
    (() => { const a = axisObjects({ grid: false, valShow: false }); a.categoryAxis[0].properties.concatenateLabels = B(true); a.categoryAxis[0].properties.maxMarginFactor = I(40); return Object.assign(a, { dataPoint: seriesFill([['Metrics.Utility SAIDI vs Peer Median', AMBER], ['Metrics.Utility SAIDI vs Peer Median without MED', MUTED]]), labels: labelsOn({ precision: 2, units: 1 }), legend: legend(true), y1AxisReferenceLine: [{ properties: Object.assign({}, refLine(2, TEXT, 'Twice the peer median')[0].properties, { dataLabelShow: B(false) }), selector: { id: '1' } }] }); })(),
    { title: 'Large utilities more than twice their peer median SAIDI, worst first', subtitle: 'Utilities with 100,000+ customers. The dashed line is twice the peer median. A bar that shrinks without major event days points to storms', alt: 'SAIDI against the peer median for utilities with 100,000 or more customers that run more than twice their peers, with and without major event days. Great Lakes Energy Coop leads in 2025 at 24.02, 3.22 without major event days.' },
    [columnCompareFilter(k + ':big', 'Utility Reliability', 'Customers', 2, '100000L'), measureFilter(k + ':above2', 'Utility SAIDI vs Peer Median', 1, '2D')]));

  const share = hex(k + ':share');
  v.push(chart(share, [1280, 168, 608, 520], 'clusteredColumnChart',
    { queryState: { Category: { projections: [Col('Years', 'Year')] }, Y: { projections: [MET('Share Above Twice Peer Median', 'With major event days'), MET('Share Above Twice Peer Median without MED', 'Without major event days')] } } },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: seriesFill([['Metrics.Share Above Twice Peer Median', AMBER], ['Metrics.Share Above Twice Peer Median without MED', MUTED]]), labels: labelsOn({ precision: 1 }), legend: legend(true) }),
    { title: 'Share of utilities more than twice their peer median', subtitle: 'All years, every size band. About one utility in five trails its peers even without storms', alt: 'Share of utilities more than twice their peer median SAIDI by year, with and without major event days. 25.9 to 27.8 percent with them, 19.2 to 21.3 percent without.' }));

  v.push(table(hex(k + ':table'), [32, 704, 1856, 320], [
    Col('Utilities', 'Utility name', 'Utility'), Col('Utility Reliability', 'State abbr', 'State'), Col('Utility Reliability', 'Reporting standard', 'Standard'), Col('Utility Reliability', 'Size band', 'Size band'),
    Sum('Utility Reliability', 'Customers', 'Customers'), Sum('Utility Reliability', 'SAIDI with MED', 'SAIDI with MED'), MET('Utility SAIDI vs Peer Median', 'Times peer median'),
    Sum('Utility Reliability', 'SAIDI without MED', 'SAIDI without MED'), MET('Utility SAIDI vs Peer Median without MED', 'Times peer median without MED'),
  ], { title: 'Every utility against its peers', subtitle: 'Amber marks a ratio above 2. Peers share the year, standard and size band, with at least five peers', alt: 'Utilities with their SAIDI against the median of their peers, with and without major event days, worst first.' },
  { sort: sortBy(Mx('Metrics', 'Utility SAIDI vs Peer Median')), filters: [measureFilter(k + ':ratio', 'Utility SAIDI vs Peer Median', 2, '0D')],
    objects: { values: [
      { properties: { fontColorPrimary: C(TEXT), backColorPrimary: C(CARD), fontColorSecondary: C(TEXT), backColorSecondary: C('#1A212B'), fontSize: D(10), fontFamily: S('Segoe UI') } },
      { properties: { fontColor: { solid: { color: { expr: { Conditional: { Cases: [{ Condition: { Comparison: { ComparisonKind: 1, Left: Mx('Metrics', 'Utility SAIDI vs Peer Median'), Right: { Literal: { Value: '2D' } } } }, Value: { Literal: { Value: `'${AMBER}'` } } }], DefaultValue: { Literal: { Value: `'${TEXT}'` } } } } } } } }, selector: { data: [{ dataViewWildcard: { matchingOption: 1 } }], metadata: 'Metrics.Utility SAIDI vs Peer Median' } },
      { properties: { fontColor: { solid: { color: { expr: { Conditional: { Cases: [{ Condition: { Comparison: { ComparisonKind: 1, Left: Mx('Metrics', 'Utility SAIDI vs Peer Median without MED'), Right: { Literal: { Value: '2D' } } } }, Value: { Literal: { Value: `'${AMBER}'` } } }], DefaultValue: { Literal: { Value: `'${TEXT}'` } } } } } } } }, selector: { data: [{ dataViewWildcard: { matchingOption: 1 } }], metadata: 'Metrics.Utility SAIDI vs Peer Median without MED' } },
    ] } }));

  v.push(...footer(k, 'Source EIA-861, which utilities report themselves. EAGLE-I is county-level, so it cannot rank utilities. SAIDI is minutes without power per customer. Major event days are the storm days a utility may leave out (D-063, D-074).'));
  noFilter('utilities', sYear.name, share);
  pageVisuals.utilities = v;
}

{
  const k = 'fc';
  const v = header(k, 'Title Forecast', { text: '2025 test set, clean events, predictions made 2 hours into each outage. Trained on 2022 and 2023, calibrated on 2024 (D-136)' });
  v.push(label(k + ':lmodel', [48, 116, 56, 24], 'Model'));
  const sModel = addSlicer('forecast', k + ':model', [104, 104, 200, 48], 'Forecasts', 'Model', { single: true, selected: "'lightgbm'", alt: 'Pick the forecast model.' });
  v.push(sModel);
  v.push(label(k + ':ltarget', [328, 116, 56, 24], 'Predicts'));
  v.push(addSlicer('forecast', k + ':target', [392, 104, 240, 48], 'Forecast Target', 'Target', { single: true, selected: "'Remaining hours'", alt: 'Pick what the forecast predicts.' }));
  v.push(resetButton(k));

  v.push(kpiCard(hex(k + ':kpi1'), [32, 168, 452, 128], [['Forecast p90 Coverage', 'Own calibration per storm type'], ['Forecast p90 Coverage One Shift', 'One calibration for all']], { size: 28, title: 'Actual hours at or under the p90', alt: 'Share of events whose real hours came at or under the p90 forecast. The target is 90 percent.' }));
  v.push(kpiCard(hex(k + ':kpi2'), [500, 168, 452, 128], [['Forecast Median Error']], { title: 'Median miss in hours', subtitle: 'Gap between the p50 forecast and what happened', alt: 'Median gap in hours between the middle forecast and the actual hours.' }));
  v.push(kpiCard(hex(k + ':kpi3'), [968, 168, 452, 128], [['Forecast Mean Log Error']], { title: 'Mean log error', subtitle: 'The error the models are tuned on. Lower is better', alt: 'Mean absolute gap between the logs of the p50 forecast and the actual hours.' }));
  v.push(kpiCard(hex(k + ':kpi4'), [1436, 168, 452, 128], [['Forecast Events']], { title: 'Events scored', subtitle: 'Still out 2 hours in, with a county customer count', alt: 'Number of 2025 events scored.' }));

  v.push(chart(hex(k + ':storm'), [32, 312, 1232, 400], 'lineChart',
    { queryState: { Category: { projections: [Col('Forecasts', 'Storm type so far', 'Storm type so far')] }, Y: { projections: [MET('Forecast p90 Coverage', 'Own calibration'), MET('Forecast p90 Coverage One Shift', 'One calibration for all')] }, Tooltips: { projections: [MET('Forecast Events', 'Events')] } }, sortDefinition: sortBy(Mx('Metrics', 'Forecast Events')) },
    Object.assign(axisObjects({ grid: true, valShow: true, valStart: 0.84, valEnd: 0.98 }), { dataPoint: seriesFill([['Metrics.Forecast p90 Coverage', TEXT], ['Metrics.Forecast p90 Coverage One Shift', GREY]]), lineStyles: [{ properties: { strokeShow: B(false), showMarker: B(true), markerSize: D(9), markerShape: S('circle') } }], labels: [
      ...labelsOn({ precision: 1 }),
      { properties: { labelPosition: S('Above') }, selector: { metadata: 'Metrics.Forecast p90 Coverage' } },
      { properties: { labelPosition: S('Under'), color: C(MUTED) }, selector: { metadata: 'Metrics.Forecast p90 Coverage One Shift' } },
    ], legend: legend(true), y1AxisReferenceLine: refLine(0.9, AMBER, '90% target') }),
    { title: 'Does the p90 hold in the storms that matter', subtitle: 'Storm types with 100+ test events, most events first. Heavy Snow is under 90% but its 95% interval includes 90% (D-147)', alt: 'p90 coverage by storm type with each storm type calibrated on its own and with one calibration for all, against the 90 percent target.' },
    [measureFilter(k + ':min100', 'Forecast Events', 2, '100L'), { ...inFilter(k + ':nonone', 'Forecasts', 'Storm type so far', ["'none'"]), filter: { Version: 2, From: [{ Name: 't', Entity: 'Forecasts', Type: 0 }], Where: [{ Condition: { Not: { Expression: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 't' } }, Property: 'Storm type so far' } }], Values: [[{ Literal: { Value: "'none'" } }]] } } } } }] } }]));

  v.push(chart(hex(k + ':scatter'), [1280, 312, 608, 400], 'scatterChart',
    { queryState: { Category: { projections: [Col('Forecasts', 'Event ID')] }, X: { projections: [MET('Forecast P50 Hours', 'Forecast p50 hours')] }, Y: { projections: [MET('Forecast Actual Hours', 'Actual hours')] } } },
    Object.assign((() => { const a = axisObjects({ grid: true, catTitle: 'Forecast p50 hours (log)', valTitle: 'Actual hours (log)', catLog: true, valLog: true, valStart: 0.1, valEnd: 1000 }); Object.assign(a.categoryAxis[0].properties, { start: D(0.1), end: D(1000) }); return a; })(), {
      dataPoint: [{ properties: { defaultColor: C(TEXT) } }],
      markers: [{ properties: { transparency: D(40) } }],
      legend: legend(false),
    }),
    { title: 'Forecast against what happened, 3,500 largest events', subtitle: 'Both axes run 0.1 to 1,000 hours on log scales, so the corner-to-corner diagonal is a perfect forecast. Points above it ran longer', alt: 'Scatter of p50 forecast hours against actual hours on log scales. Points above the diagonal ran longer than predicted.' },
    [topNFilter(k + ':top3500', 'Forecasts', 'Event ID', 3500, 'Forecasts', 'Peak so far')]));

  const modelTable = hex(k + ':models');
  v.push(table(modelTable, [32, 728, 1232, 296], [
    Col('Forecasts', 'Model'), MET('Forecast Events', 'Events'), MET('Forecast Median Error', 'Median miss hours'), MET('Forecast Mean Log Error', 'Mean log error'), MET('Forecast p90 Coverage', 'p90 coverage'), MET('Forecast p90 Coverage One Shift', 'p90 coverage, one shift'),
  ], { title: 'Every model on the same events', subtitle: 'For the picked target. The baseline repeats the county\'s past hours', alt: 'All five models on clean 2025 events with median miss, mean log error and p90 coverage.' },
  { sort: sortBy(Mx('Metrics', 'Forecast Mean Log Error'), 'Ascending') }));

  v.push(chart(hex(k + ':imp'), [1280, 728, 608, 296], 'barChart',
    { queryState: { Category: { projections: [Col('Forecast Importance', 'Feature')] }, Y: { projections: [MET('Forecast Importance Rise', 'Log error rise')] } }, sortDefinition: sortBy(Mx('Metrics', 'Forecast Importance Rise')) },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: [{ properties: { defaultColor: C(GREY) } }], labels: labelsOn({ precision: 4 }), legend: legend(false) }),
    { title: 'What LightGBM relies on most', subtitle: 'LightGBM only, for the picked target. Growth in log error when the input is shuffled', alt: 'Inputs ranked by how much the LightGBM error grows when each is shuffled.' }));

  v.push(...footer(k, 'Coverage counts clean events, without possible frozen feeds or empty slots (D-136). Storm types with fewer than 100 calibration events use the shift of all events (D-140). The model card is docs/model_card_restoration.md.'));
  noFilter('forecast', sModel.name, modelTable);
  pageFilters.forecast = [inFilter('fc:clean', 'Forecasts', 'Is suspect', ['false'])];
  pageVisuals.forecast = v;
}

{
  const k = 'eq';
  const v = header(k, 'Title Equity', { text: 'All years and all states. No slicers, these are the fixed results of Q6' });
  v.push(textbox(hex(k + ':strip'), [48, 116, 1824, 24], [{ text: 'CDC/ATSDR SVI 2022 by county. Each outage is compared with outages of the same storm type and size, and intervals come from resampling counties (D-121, D-127).', size: 10, color: MUTED }]));
  v.push(textbox(hex(k + ':thesis'), [48, 180, 1824, 104], [
    { text: 'I find no consistent link. Measured by customers out at peak, the most vulnerable quartile restores at 0.95 times the least vulnerable, with a 95% interval of 0.88 to 1.00.', size: 14, color: TEXT, font: 'Segoe UI Semibold' },
    { text: 'Measured by the share of the county out, it is 1.06 times (0.95 to 1.12). The two views point in opposite directions, and each interval includes no difference or sits at its edge.', size: 14, color: MUTED },
  ], { alt: 'The equity question has a null result. 0.95 times by size and 1.06 times by share, both intervals include or touch no difference.' }));
  const intervalChart = (key, pos, view, title, subtitle, alt) => chart(hex(key), pos, 'lineChart',
    { queryState: {
      Category: { projections: [Col('SVI Restoration', 'SVI quartile', 'SVI quartile, 1 least vulnerable')] },
      Y: { projections: [Sum('SVI Restoration', 'Longer high', '95% high'), Sum('SVI Restoration', 'Longer %', 'Longer than typical %'), Sum('SVI Restoration', 'Longer low', '95% low')] },
    } },
    Object.assign(axisObjects({ grid: true, valStart: 44, valEnd: 54, catTitle: 'SVI quartile, 1 least vulnerable' }), {
      dataPoint: seriesFill([['Sum(SVI Restoration.Longer high)', MUTED], ['Sum(SVI Restoration.Longer %)', AMBER], ['Sum(SVI Restoration.Longer low)', MUTED]]),
      lineStyles: [
        { properties: { lineChartType: S('linear') } },
        { properties: { strokeWidth: D(1), lineStyle: S('dashed'), showMarker: B(false) }, selector: { metadata: 'Sum(SVI Restoration.Longer high)' } },
        { properties: { strokeWidth: D(3), showMarker: B(true), markerSize: D(7) }, selector: { metadata: 'Sum(SVI Restoration.Longer %)' } },
        { properties: { strokeWidth: D(1), lineStyle: S('dashed'), showMarker: B(false) }, selector: { metadata: 'Sum(SVI Restoration.Longer low)' } },
      ],
      labels: [{ properties: { show: B(false) } }],
      legend: legend(true),
      y1AxisReferenceLine: refLine(50, TEXT, 'No link at 50%', 'dotted'),
    }),
    { title, subtitle, alt },
    [inFilter(key + ':part', 'SVI Restoration', 'Part', ["'quartile'"]), inFilter(key + ':view', 'SVI Restoration', 'View', [`'${view}'`])]);
  v.push(intervalChart(k + ':size', [32, 312, 464, 400], 'size', 'Longer than typical, by customers out', 'Size as customers out at peak. Dashed lines are the 95% interval', 'By customers out at peak, the share of outages longer than typical sits near 50 percent in every SVI quartile, with 95 percent intervals.'));
  v.push(intervalChart(k + ':share', [496, 312, 456, 400], 'share', 'Longer than typical, by share of county out', 'Size as share of county out. Dashed lines are the 95% interval', 'By share of the county out, the share of outages longer than typical sits near 50 percent in every SVI quartile, with 95 percent intervals.'));

  v.push(table(hex(k + ':contrast'), [968, 312, 920, 400], [
    Col('SVI Restoration', 'View'), Sum('SVI Restoration', 'Events', 'Events'), Sum('SVI Restoration', 'Strata', 'Groups'),
    Sum('SVI Restoration', 'Q4 vs Q1', 'Q4 vs Q1'), Sum('SVI Restoration', 'Q4 vs Q1 low', '95% low'), Sum('SVI Restoration', 'Q4 vs Q1 high', '95% high'),
    Sum('SVI Restoration', 'Longer gap', 'Longer gap, points'), Sum('SVI Restoration', 'Longer gap low', 'Gap low'), Sum('SVI Restoration', 'Longer gap high', 'Gap high'),
  ], { title: 'Most vulnerable quartile against the least', subtitle: 'A ratio of 1 means no difference. Both intervals include 1 or sit at it. Size is customers out at peak, share is the share of the county out', alt: 'The most vulnerable SVI quartile against the least for both views, with 95 percent intervals that include no difference.' },
  { filters: [inFilter(k + ':pc', 'SVI Restoration', 'Part', ["'contrast'"])], rowPadding: 14, objects: {
    values: [{ properties: { fontColorPrimary: C(TEXT), backColorPrimary: C(CARD), fontColorSecondary: C(TEXT), backColorSecondary: C('#1A212B'), fontSize: D(14), fontFamily: S('Segoe UI') } }],
    columnHeaders: [{ properties: { autoSizeColumnWidth: B(true), columnAdjustment: S('growToFit'), fontColor: C(MUTED), backColor: C(CARD), fontFamily: S('Segoe UI Semibold'), fontSize: D(11), wordWrap: B(true) } }],
  } }));

  v.push(table(hex(k + ':strata'), [32, 728, 1856, 296], [
    Col('SVI Restoration', 'Storm type'), Col('SVI Restoration', 'Size', 'Customers out'), Sum('SVI Restoration', 'Events', 'Events'),
    Sum('SVI Restoration', 'Q1 median hours', 'Q1 median hours'), Sum('SVI Restoration', 'Q2 median hours', 'Q2'), Sum('SVI Restoration', 'Q3 median hours', 'Q3'), Sum('SVI Restoration', 'Q4 median hours', 'Q4 median hours'),
  ], { title: 'Median hours by quartile in the largest groups', subtitle: 'Single groups can mislead. High Wind of 1,000 to 9,999 out differs by place more than by vulnerability', alt: 'Median outage hours by SVI quartile in the eight largest groups of storm type and size.' },
  { sort: sortBy(Ax('SVI Restoration', 'Events', 0)), filters: [inFilter(k + ':ps', 'SVI Restoration', 'Part', ["'strata'"])] }));

  v.push(...footer(k, 'SVI 2022 has no rank for 12 rankable counties, the old Connecticut counties, the Virgin Islands and Valdez-Cordova. These results describe an association across counties, not a cause, and a county average can hide neighborhoods that wait longer.'));
  pageVisuals.equity = v;
}

{
  const k = 'dq';
  const v = header(k, 'Title Quality', { measure: 'Subtitle Quality' });
  v.push(textbox(hex(k + ':strip'), [48, 116, 1824, 24], [{ text: 'No slicers. Every number on this page covers all years and all states. Checks run after each layer of the pipeline and stop it when one fails (D-085).', size: 10, color: MUTED }]));
  v.push(kpiCard(hex(k + ':kpi1'), [32, 168, 452, 128], [['Checks Passed Text']], { color: '#0AAC23', title: 'Checks with limits passed', subtitle: 'Latest gate run of each layer', alt: 'Quality checks with limits that passed in the latest run.' }));
  v.push(container(hex(k + ':kpi2'), [500, 168, 452, 128], {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [proj(Ax('Year Totals', 'Counties with denominator', 4), 'Counties')] } } },
    objects: {
      value: [{ properties: { fontSize: D(32), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), horizontalAlignment: S('left'), labelDisplayUnits: S('1') }, selector: { id: 'default' } }],
      label: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      outline: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      fillCustom: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      padding: [{ properties: { paddingUniform: D(0) }, selector: { id: 'default' } }],
      layout: [{ properties: { paddingUniform: D(0), alignment: S('left'), topOuterMargin: I(0), bottomOuterMargin: I(0), leftOuterMargin: I(0), rightOuterMargin: I(0) }, selector: { id: 'default' } }],
    },
    visualContainerObjects: vco({ pad: 12, padX: 16, title: 'Counties in the fixed cohort', subtitle: 'The same counties report every year, so only they compare years', alt: 'Counties that report in every study year.', header: false }),
  }, [inFilter(k + ':cohortset', 'Year Totals', 'County set', ["'fixed_cohort'"])]));
  v.push(kpiCard(hex(k + ':kpi3'), [968, 168, 452, 128], [['Events Frozen Feed']], { title: 'Possible frozen feeds', subtitle: 'A reading repeated for 24+ hours. Left out of hours (D-044)', alt: 'Events whose feed repeated one reading for more than 24 hours.' }));
  v.push(kpiCard(hex(k + ':kpi4'), [1436, 168, 452, 128], [['Events Unverified']], { color: AMBER, title: 'Unverified events [2]', subtitle: 'Peak set by a shared feed jump. Kept in every total (D-141)', alt: 'Events kept in the data but marked unverified.' }));

  v.push(chart(hex(k + ':cov'), [32, 312, 920, 340], 'clusteredColumnChart',
    { queryState: { Category: { projections: [Col('Years', 'Year')] }, Y: { projections: [Sum('Year Totals', 'Counties with denominator', 'Counties with a customer count')] }, Series: { projections: [Col('Year Totals', 'County set', 'County set')] } } },
    Object.assign(axisObjects({ grid: false, valShow: false }), {
      dataPoint: [
        { properties: { fill: C(GREY) }, selector: { data: [{ scopeId: { Comparison: { ComparisonKind: 0, Left: Cx('Year Totals', 'County set'), Right: { Literal: { Value: "'all_counties'" } } } } }] } },
        { properties: { fill: C(AMBER) }, selector: { data: [{ scopeId: { Comparison: { ComparisonKind: 0, Left: Cx('Year Totals', 'County set'), Right: { Literal: { Value: "'fixed_cohort'" } } } } }] } },
      ],
      labels: labelsOn({ precision: 0, units: 1 }), legend: legend(true),
    }),
    { title: 'Counties with a customer count each year', subtitle: 'all_counties is every county with a count, fixed_cohort the 3,001 that report every year. Only the cohort compares years', alt: 'Counties reporting each year, all counties against the fixed cohort. 3,049, 3,051, 3,053 and 3,028 against 3,001.' }));

  v.push(container(hex(k + ':flags'), [968, 312, 920, 340], {
    visualType: 'pivotTable',
    query: { queryState: {
      Columns: { projections: [Col('Years', 'Year')] },
      Values: { projections: [MET('Events Spans Dropout', 'Spans a feed dropout'), MET('Events Spans Feed Gap', 'Spans a collection gap'), MET('Events Frozen Feed', 'Possible frozen feed'), MET('Events Implausible', 'Implausible readings'), MET('Events Empty Slots', 'Empty 2025 readings'), MET('Events Unverified', 'Unverified')] },
    } },
    objects: Object.assign((({ total, ...o }) => o)(tableObjects({ rowPadding: 6 })), {
      values: [{ properties: { fontColorPrimary: C(TEXT), backColorPrimary: C(CARD), fontColorSecondary: C(TEXT), backColorSecondary: C('#1A212B'), fontSize: D(10), fontFamily: S('Segoe UI'), valuesOnRow: B(true) } }],
      rowHeaders: [{ properties: { fontColor: C(TEXT), backColor: C(CARD), fontSize: D(10) } }],
      subTotals: [{ properties: { columnSubtotals: B(true), rowSubtotals: B(false) } }],
    }),
    visualContainerObjects: vco({ header: false, stylePreset: 'None', title: 'Events carrying each data quality flag, by start year', subtitle: 'Flagged events stay in every total. Hours leave out frozen feeds and empty slots', alt: 'Events per year that carry each data quality flag, with a total column.' }),
  }));

  v.push(table(hex(k + ':checks'), [32, 668, 1856, 300], [
    Col('Quality Checks', 'Layer'), Col('Quality Checks', 'Check type', 'Type'), Col('Quality Checks', 'Check name', 'Check'), Col('Quality Checks', 'Table name', 'Table'), Col('Quality Checks', 'Year'),
    Sum('Quality Checks', 'Value', 'Value'), Sum('Quality Checks', 'Min value', 'Min'), Sum('Quality Checks', 'Max value', 'Max'), Col('Quality Checks', 'Passed'), Col('Quality Checks', 'Description'),
  ], { title: 'Every check with limits in the latest run', subtitle: 'Sorted by layer. 56 gold rows are footnote counts with no limits and are not listed', alt: 'Every quality check with limits from the latest run, with its value, limits and result.' },
  { filters: [notBlankFilter(k + ':passed', 'Quality Checks', 'Passed')], wrap: false }));

  v.push(textbox(hex(k + ':caveat'), [48, 976, 1824, 40], [
    { text: 'A plateau rule skips feed jumps that 3 or more counties of one state share in the same slots (D-148). It misses a shorter Southern California jump on 2025-01-09 and two northern Indiana clusters in September 2024, which stay in the data. Six events whose peak such a jump sets are unverified (D-141).', size: 9, color: MUTED },
  ], { alt: 'Known misses of the plateau rule.' }));

  v.push(...footer(k, 'Source the latest gate run of each layer in gold_quality_results. Coverage grew over the years, so only the fixed cohort compares years (D-108). 2025 empty readings add time but no customer-hours (D-103, D-104).'));
  pageVisuals.quality = v;
}

{
  const k = 'tc';
  const plain = (key, pos, field, dn, size, color, o = {}) => container(hex(key), pos, {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [proj(field, dn)] } } },
    objects: {
      value: [{ properties: { fontSize: D(size), fontFamily: S('Segoe UI Semibold'), fontColor: C(color), horizontalAlignment: S('left'), textWrap: B(true) }, selector: { id: 'default' } }],
      label: [{ properties: { show: B(!!o.label), fontSize: D(9), fontColor: C(MUTED), horizontalAlignment: S('left'), position: S('belowValue') }, selector: { id: 'default' } }],
      outline: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      fillCustom: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
      padding: [{ properties: { paddingUniform: D(0) }, selector: { id: 'default' } }],
      layout: [{ properties: { paddingUniform: D(0), alignment: S('left'), topOuterMargin: I(0), bottomOuterMargin: I(0), leftOuterMargin: I(0), rightOuterMargin: I(0) }, selector: { id: 'default' } }],
    },
    visualContainerObjects: vco({ pad: 0, header: false }),
  });
  const v = [];
  v.push(plain(k + ':county', [16, 12, 300, 28], Ax('Counties', 'Map location', 3), 'County', 12, TEXT));
  v.push(plain(k + ':state', [324, 12, 140, 28], Ax('Counties', 'State', 3), 'State', 12, MUTED));
  v.push(plain(k + ':hours', [16, 48, 220, 56], Mx('Metrics', 'Outage Hours per 1k Customers'), 'Hours per 1,000 customers', 18, AMBER, { label: true }));
  v.push(plain(k + ':events', [244, 48, 220, 56], Mx('Metrics', 'Events'), 'Events', 18, TEXT, { label: true }));
  v.push(chart(hex(k + ':years'), [16, 112, 448, 142], 'columnChart',
    { queryState: { Category: { projections: [Col('Years', 'Year')] }, Y: { projections: [MET('Customer Hours Lost', 'Customer-hours')] } } },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: [{ properties: { defaultColor: C(AMBER) } }], labels: labelsOn({ units: 1000, precision: 0 }), legend: legend(false) }),
    { pad: 4, title: 'Customer-hours by year, thousands', alt: 'Customer-hours lost in the county by year.', header: false }));
  pageVisuals.ttCounty = v;
}
{
  const k = 'tn';
  pageVisuals.ttNotes = [
    textbox(hex(k + ':head'), [16, 12, 688, 24], [{ text: 'Footnotes for this selection', size: 12, color: TEXT, font: 'Segoe UI Semibold' }]),
    textCard(hex(k + ':text'), [16, 44, 688, 244], 'Footnote Text', { size: 10, color: TEXT }),
  ];
}

module.exports = { PAGE, pageVisuals, pageInteractions, pageFilters, SLICERS, BOOKMARK_RESET, S, B, D, C, Cx, WALL, CARD, SCHEMA_PAGE, SCHEMA_PAGES, SCHEMA_BOOKMARKS, SCHEMA_BOOKMARK, ROOT, DEF, PAGES, RES };
