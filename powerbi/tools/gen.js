// Builds the PBIR pages of us_grid_outages.Report from powerbi/redesign_plan.md.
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
const SCHEMA_BOOKMARK = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/bookmark/2.3.0/schema.json';

const hex = (key, n = 20) => crypto.createHash('md5').update(key).digest('hex').slice(0, n);
const fid = key => 'Filter' + hex('filter:' + key, 24);

const PAGE_BG = '#F6F4EF', CARD = '#FFFFFF', BORDER = '#E4E0D8', TEXT = '#1F2933', MUTED = '#52606D', FOOT = '#616E7C', GRID = '#E9ECEF';
const ACCENT = '#0F766E', ACCENT_SOFT = '#E3F2EF', CHIP_HOVER = '#F1EFE9', BAR = '#BCCCDC', SLATE = '#627D98', PAIR1 = '#334E68', PAIR2 = '#7A93AB', WARN = '#B54708', ROW_ALT = '#FAF9F6';
const HEAT = ['#F2F3F5', '#CFE3F4', '#F7D58A', '#EFA332', '#E3722C', '#9E2F0A', '#5E1A06'];
// The forecast grid shades how often a forecast landed in a cell, which is not good or bad, so it keeps off the outage colors
const TEAL = ['#F2F3F5', '#D3EEEA', '#8ED3CA', '#3BA99C', '#0F766E'];
const HEAT_EDGE = '#D9DEE4';

// The page frame every visible page shares. backgrounds.js draws its hairlines from the same numbers.
const FRAME = { width: 1920, height: 1080, margin: 32, headerBottom: 84, stripTop: 92, stripHeight: 48, contentTop: 152, contentBottom: 1016, footerTop: 1024 };
const STRIP_Y = FRAME.stripTop;
const LEGEND_BOX = [1232, FRAME.stripTop, 656, FRAME.stripHeight];

// The model's Storm Types[Family icon] column was written from these, so change both together.
// Icons sit on a 16 px grid and {c} takes the family color.
const FAMILIES = [
  { name: 'Tropical', color: '#EE3377', icon: "<circle cx='8' cy='8' r='2.3' fill='none' stroke='{c}' stroke-width='1.8'/><path d='M8 5.7C8 3.1 9.9 1.8 12.6 1.8M8 10.3C8 12.9 6.1 14.2 3.4 14.2' fill='none' stroke='{c}' stroke-width='1.8' stroke-linecap='round'/>" },
  { name: 'Thunderstorm', color: '#332288', icon: "<path d='M4.2 9.4h7.4a2.6 2.6 0 0 0 .1-5.2A3.6 3.6 0 0 0 5 3.9a2.8 2.8 0 0 0-.8 5.5z' fill='{c}'/><path d='M8.7 9.9 6.6 12.7h2.1l-1.3 2.8 3.5-3.9H8.8l1.3-1.7z' fill='{c}'/>" },
  { name: 'Wind', color: '#C68800', icon: "<path d='M1.8 5.4h8.5a2.1 2.1 0 1 0-2.1-2.1M1.8 8.4h11.1a2.1 2.1 0 1 1-2.1 2.1M1.8 11.4h5.4' fill='none' stroke='{c}' stroke-width='1.7' stroke-linecap='round'/>" },
  { name: 'Snow and cold', color: '#2AA0CC', icon: "<path d='M8 1.5v13M2.4 4.8l11.2 6.4M2.4 11.2l11.2-6.4M6.3 2.4 8 4l1.7-1.6M6.3 13.6 8 12l1.7 1.6' fill='none' stroke='{c}' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/>" },
  { name: 'Ice', color: '#AA4499', icon: "<path d='M1.8 2.6h12.4' stroke='{c}' stroke-width='1.8' stroke-linecap='round'/><path d='M3 3.6h3.2l-1.6 7.8zM6.5 3.6h3L8 14.4zM10 3.6h3.1l-1.5 5.8z' fill='{c}'/>" },
  { name: 'Flood and rain', color: '#228833', icon: "<path d='M1.5 6.2c1.6-1.5 3.2-1.5 4.4 0s2.8 1.5 4.2 0 2.8-1.5 4.4 0M1.5 10.8c1.6-1.5 3.2-1.5 4.4 0s2.8 1.5 4.2 0 2.8-1.5 4.4 0' fill='none' stroke='{c}' stroke-width='1.7' stroke-linecap='round'/>" },
  { name: 'Tornado', color: '#882255', icon: "<path d='M1.8 2.6h12.4M3.2 5.4h9.6M4.8 8.2h6.6M6.4 11h3.8M7.4 13.8h1.6' fill='none' stroke='{c}' stroke-width='1.7' stroke-linecap='round'/>" },
  { name: 'Other', color: '#6B4E16', icon: "<circle cx='8' cy='8' r='3.6' fill='{c}'/>" },
  { name: 'Unmatched', color: '#878F9C', icon: "<path d='M5.4 5.6a2.6 2.6 0 1 1 3.7 2.3c-.8.4-1.1.9-1.1 1.7v.9' fill='none' stroke='{c}' stroke-width='1.8' stroke-linecap='round'/><circle cx='8' cy='13.1' r='1.1' fill='{c}'/>" },
];
const iconSvg = (f, size = 16) =>
  `<svg xmlns='http://www.w3.org/2000/svg' width='${size}' height='${size}' viewBox='0 0 16 16'>${f.icon.replace(/\{c\}/g, f.color)}</svg>`;

const L = v => ({ expr: { Literal: { Value: v } } });
const S = s => L(`'${String(s).replace(/'/g, "''")}'`);
const B = b => L(b ? 'true' : 'false');
const D = n => L(`${n}D`);
const I = n => L(`${n}L`);
const C = h => ({ solid: { color: S(h) } });
const Mx = (e, p) => ({ Measure: { Expression: { SourceRef: { Entity: e } }, Property: p } });
const Cx = (e, p) => ({ Column: { Expression: { SourceRef: { Entity: e } }, Property: p } });
const Ax = (e, p, f = 0) => ({ Aggregation: { Expression: Cx(e, p), Function: f } });
const FX = measure => ({ solid: { color: { expr: Mx('Metrics', measure) } } });
const measureVal = measure => ({ expr: Mx('Metrics', measure) });
const ALL_POINTS = { data: [{ dataViewWildcard: { matchingOption: 1 } }] };

const AGG_NAMES = { 0: ['Sum', 'Sum of'], 3: ['Min', 'Min of'], 4: ['Max', 'Max of'], 5: ['CountNonNull', 'Count of'] };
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
const Col = (e, p, dn) => proj(Cx(e, p), dn);
const Sum = (e, p, dn) => proj(Ax(e, p, 0), dn);
const MET = (p, dn) => proj(Mx('Metrics', p), dn);
const qref = m => `Metrics.${m}`;

const whereIn = (e, p, values) => ({
  Version: 2,
  From: [{ Name: 't', Entity: e, Type: 0 }],
  Where: [{ Condition: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 't' } }, Property: p } }], Values: values.map(v => [{ Literal: { Value: v } }]) } } }],
});
function inFilter(key, e, p, values, howCreated = 'User') {
  return { name: fid(key), field: Cx(e, p), type: 'Categorical', filter: whereIn(e, p, values), howCreated };
}
function notInFilter(key, e, p, values) {
  const f = whereIn(e, p, values);
  f.Where = [{ Condition: { Not: { Expression: f.Where[0].Condition } } }];
  return { name: fid(key), field: Cx(e, p), type: 'Categorical', filter: f, howCreated: 'User' };
}
const notBlankFilter = (key, e, p) => notInFilter(key, e, p, ['null']);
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
// order is either a column of another table summed, or a measure of Metrics
function topNFilter(key, e, p, n, order) {
  const byMeasure = !!order.measure;
  const orderEntity = byMeasure ? 'Metrics' : order.e;
  const from = [{ Name: 'a', Entity: e, Type: 0 }];
  if (orderEntity !== e) from.push({ Name: 'b', Entity: orderEntity, Type: 0 });
  const src = orderEntity !== e ? 'b' : 'a';
  const orderExpr = byMeasure
    ? { Measure: { Expression: { SourceRef: { Source: src } }, Property: order.measure } }
    : { Aggregation: { Expression: { Column: { Expression: { SourceRef: { Source: src } }, Property: order.p } }, Function: 0 } };
  return {
    name: fid(key),
    field: Cx(e, p),
    type: 'TopN',
    filter: {
      Version: 2,
      From: [
        { Name: 'subquery', Expression: { Subquery: { Query: { Version: 2, From: from, Select: [{ Column: { Expression: { SourceRef: { Source: 'a' } }, Property: p }, Name: 'field' }], OrderBy: [{ Direction: 2, Expression: orderExpr }], Top: n } } }, Type: 2 },
        { Name: 't', Entity: e, Type: 0 },
      ],
      Where: [{ Condition: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 't' } }, Property: p } }], Table: { SourceRef: { Source: 'subquery' } } } } }],
    },
    howCreated: 'User',
  };
}
const largeOutage = key => columnCompareFilter(key, 'Outage Events', 'Peak customers out', 2, '10000L');
// Keeps a page's heat legend on one scale. Hidden in reading view since it only shapes the key.
const legendMetricFilter = (key, metric) => Object.assign(inFilter(key + ':lmetric', 'Heat Legend', 'Metric', [`'${metric}'`]), { isHiddenInViewMode: true });

function vco(o) {
  const v = {};
  v.padding = [{ properties: { top: D(o.pad ?? 12), bottom: D(o.pad ?? 12), left: D(o.padX ?? o.pad ?? 16), right: D(o.padX ?? o.pad ?? 16) } }];
  if (o.card) {
    v.background = [{ properties: { show: B(true), color: C(CARD), transparency: D(0) } }];
    v.border = [{ properties: { show: B(true), color: C(BORDER), radius: D(10), width: D(1) } }];
    v.dropShadow = [{ properties: { show: B(true), color: C(TEXT), transparency: D(92), position: S('Outer'), preset: S('Custom'), shadowSpread: D(0), shadowBlur: D(8), angle: D(90), shadowDistance: D(2) } }];
  } else {
    v.background = [{ properties: { show: B(false) } }];
    v.border = [{ properties: { show: B(false) } }];
    v.dropShadow = [{ properties: { show: B(false) } }];
  }
  if (o.title || o.titleMeasure) {
    v.title = [{ properties: {
      show: B(true),
      text: o.titleMeasure ? measureVal(o.titleMeasure) : S(o.title),
      fontSize: D(o.titleSize || 12), fontFamily: S(o.titleFont || 'Segoe UI Semibold'), fontColor: C(o.titleColor || TEXT), alignment: S('left'), titleWrap: B(true),
    } }];
  } else {
    v.title = [{ properties: { show: B(false) } }];
  }
  if (o.subtitle || o.subtitleMeasure) {
    v.subTitle = [{ properties: {
      show: B(true),
      text: o.subtitleMeasure ? measureVal(o.subtitleMeasure) : S(o.subtitle),
      fontSize: D(10), fontFamily: S('Segoe UI'), fontColor: C(MUTED), alignment: S('left'), titleWrap: B(true),
    } }];
  } else {
    v.subTitle = [{ properties: { show: B(false) } }];
  }
  if (o.alt) v.general = [{ properties: { altText: S(o.alt) } }];
  v.visualHeader = [{ properties: { show: B(!!o.header), showFilterRestatementButton: B(false) } }];
  if (o.tooltipPage) v.visualTooltip = [{ properties: { show: B(true), type: S('Canvas'), section: S(o.tooltipPage) } }];
  if (o.stylePreset) v.stylePreset = [{ properties: { name: S(o.stylePreset) } }];
  return v;
}

let tabCounter = 0;
function container(name, [x, y, w, h], visual, filters, o = {}) {
  tabCounter += 1;
  const c = { $schema: SCHEMA_VISUAL, name, position: { x, y, z: (o.z ?? tabCounter) * 1000, height: h, width: w, tabOrder: tabCounter * 1000 }, visual };
  if (filters && filters.length) c.filterConfig = { filters };
  if (o.hidden) c.isHidden = true;
  return c;
}

const axisLabels = (show = true) => ({ show: B(show), labelColor: C(MUTED), fontSize: D(10), fontFamily: S('Segoe UI') });

function textbox(name, pos, runs, o = {}) {
  const paragraphs = runs.map(r => ({
    textRuns: (Array.isArray(r.text) ? r.text : [r]).map(t => ({
      value: t.text,
      textStyle: { fontFamily: t.font || r.font || 'Segoe UI', fontSize: `${t.size || r.size || 10}pt`, color: t.color || r.color || MUTED, ...((t.bold ?? r.bold) ? { fontWeight: 'bold' } : {}) },
    })),
    horizontalTextAlignment: r.align || 'left',
  }));
  return container(name, pos, {
    visualType: 'textbox',
    objects: { general: [{ properties: { paragraphs } }] },
    visualContainerObjects: vco({ pad: o.pad ?? 0, padX: o.padX, alt: o.alt, card: o.card }),
  }, null, o);
}

const cardDefaults = () => ({
  label: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
  outline: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
  fillCustom: [{ properties: { show: B(false) }, selector: { id: 'default' } }],
  padding: [{ properties: { paddingUniform: D(0) }, selector: { id: 'default' } }],
  layout: [{ properties: { paddingUniform: D(0), alignment: S('left'), topOuterMargin: I(0), bottomOuterMargin: I(0), leftOuterMargin: I(0), rightOuterMargin: I(0) }, selector: { id: 'default' } }],
});

// A card that shows one measure or field as plain text. color may be a hex or { fx: measure }.
// A card value stays on one line, so long measure text goes in the title or subtitle, which wrap
function wrapCard(name, pos, measure, o) {
  return container(name, pos, {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [MET(measure, o.dn)] } } },
    objects: Object.assign(cardDefaults(), { value: [{ properties: { show: B(false), fontSize: D(8), transparency: D(100) }, selector: { id: 'default' } }] }),
    visualContainerObjects: vco(Object.assign({ pad: 12, padX: 16, card: true, alt: o.alt }, o.title ? { title: o.title, subtitleMeasure: measure } : { titleMeasure: measure, titleFont: 'Segoe UI' })),
  });
}

function textCard(name, pos, field, o = {}) {
  const f = typeof field === 'string' ? Mx('Metrics', field) : field;
  const color = o.color && o.color.fx ? FX(o.color.fx) : C(o.color || MUTED);
  return container(name, pos, {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [proj(f, o.dn)] } } },
    objects: Object.assign(cardDefaults(), {
      value: [{ properties: { fontSize: D(o.size || 10), fontFamily: S(o.font || 'Segoe UI'), fontColor: color, horizontalAlignment: S(o.align || 'left'), textWrap: B(o.wrap !== false), bold: B(false), labelDisplayUnits: S('1'), ...(o.blank ? { showBlankAs: S(o.blank) } : {}) }, selector: { id: 'default' } }],
    }),
    visualContainerObjects: vco({ pad: o.pad ?? 0, padX: o.padX, card: o.card, title: o.title, subtitle: o.subtitle, alt: o.alt, tooltipPage: o.tooltipPage }),
  }, o.filters, o);
}

// A white card with a title, a big number and optional second line
function numberCard(name, pos, field, o) {
  const f = typeof field === 'string' ? Mx('Metrics', field) : field;
  return container(name, pos, {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [proj(f, o.dn)] } } },
    objects: Object.assign(cardDefaults(), {
      value: [{ properties: { fontSize: D(o.size || 28), fontFamily: S('Segoe UI Semibold'), fontColor: o.color && o.color.fx ? FX(o.color.fx) : C(o.color || TEXT), horizontalAlignment: S('left'), bold: B(false), labelDisplayUnits: S('1'), textWrap: B(true), ...(o.blank ? { showBlankAs: S(o.blank) } : {}) }, selector: { id: 'default' } }],
    }),
    visualContainerObjects: vco({ pad: 12, padX: 16, card: true, title: o.title, subtitle: o.subtitle, subtitleMeasure: o.subtitleMeasure, alt: o.alt, tooltipPage: o.tooltipPage }),
  }, o.filters, o);
}

// Button chips. Desktop draws a selected tile in the theme's first data color made 40% darker, with white text,
// and ignores selected entries, so theme.json picks that color to land on the accent teal.
// Each stateful object needs its show toggle in an entry of its own, or Desktop drops the state styling.
const SLICERS = [];
const stateEntries = (toggle, byState) => [{ properties: toggle }, ...Object.entries(byState).map(([id, properties]) => ({ properties, selector: { id } }))];
function chips(pageKey, key, pos, e, p, o = {}) {
  const name = hex(key);
  SLICERS.push({ page: PAGE[pageKey].name, name, e, p: o.selectedColumn || p, selected: o.selected, type: 'advancedSlicerVisual' });
  const font = color => ({ fontSize: D(o.fontSize || 10), fontFamily: S('Segoe UI Semibold'), fontColor: C(color), horizontalAlignment: S('center'), textWrap: B(true) });
  const objects = {
    shapeCustomRectangle: [{ properties: { tileShape: S('rectangleRoundedByPixel'), rectangleRoundedCurve: I(6) } }],
    layout: [{ properties: { rowCount: I(o.rows || 1), columnCount: I(o.columns), cellPadding: I(6), autoGrid: B(false) } }],
    value: stateEntries({ show: B(true) }, { default: font(TEXT), hover: font(TEXT), press: font(TEXT) }),
    background: stateEntries({ show: B(true) }, {
      default: { color: C(CARD), transparency: D(0) },
      hover: { color: C(CHIP_HOVER), transparency: D(0) },
      press: { color: C(ACCENT_SOFT), transparency: D(0) },
    }),
    actionState: [{ properties: { isCalloutValuesAdvanced: B(true), IsButtonsAdvanced: B(true) } }],
    outline: stateEntries({ show: B(true) }, {
      default: { lineColor: C(BORDER), weight: D(1) },
      hover: { lineColor: C(BORDER), weight: D(1) },
      press: { lineColor: C(ACCENT), weight: D(2) },
    }),
    accentBar: stateEntries({ show: B(true) }, {
      default: { position: S('Bottom'), color: C(CARD), width: D(3) },
      hover: { position: S('Bottom'), color: C(CHIP_HOVER), width: D(3) },
      press: { position: S('Bottom'), color: C(ACCENT), width: D(3) },
    }),
    selection: [{ properties: o.single
      ? { strictSingleSelect: B(true), singleSelect: B(true), selectAllCheckboxEnabled: B(false) }
      : o.oneOrNone ? { strictSingleSelect: B(false), singleSelect: B(true), selectAllCheckboxEnabled: B(false) } : { singleSelect: B(false), selectAllCheckboxEnabled: B(false) } }],
  };
  if (o.selected !== undefined) {
    objects.general = [{ properties: { filter: { filter: whereIn(e, o.selectedColumn || p, [o.selected]) } } }];
  }
  const visual = {
    visualType: 'advancedSlicerVisual',
    query: { queryState: { Values: { projections: [Col(e, p)] } } },
    objects,
    visualContainerObjects: vco({ pad: 0, alt: o.alt }),
  };
  if (o.sync) visual.syncGroup = { groupName: o.sync, fieldChanges: true, filterChanges: true };
  return container(name, pos, visual, o.filters);
}

function button(name, pos, label, link, alt, o = {}) {
  return container(name, pos, {
    visualType: 'actionButton',
    objects: {
      text: [
        { properties: { show: B(true) } },
        { properties: { text: S(label), fontSize: D(10), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), horizontalAlignment: S('center') }, selector: { id: 'default' } },
      ],
      icon: [{ properties: { show: B(false) } }],
      fill: [
        { properties: { show: B(true) } },
        { properties: { fillColor: C(CARD), transparency: D(0) }, selector: { id: 'default' } },
        { properties: { fillColor: C('#F1EFE9'), transparency: D(0) }, selector: { id: 'hover' } },
      ],
      outline: [
        { properties: { show: B(true) } },
        { properties: { lineColor: C(BORDER) }, selector: { id: 'default' } },
        { properties: { lineColor: C(ACCENT) }, selector: { id: 'hover' } },
      ],
      shape: [
        { properties: { tileShape: S('rectangleRounded'), roundEdge: I(6) } },
        { properties: { tileShape: S('rectangleRounded') }, selector: { id: 'default' } },
      ],
    },
    visualContainerObjects: Object.assign(vco({ pad: 0, alt }), {
      visualLink: [{ properties: Object.assign({ show: B(true) }, link) }],
    }),
    drillFilterOtherVisuals: true,
  }, null, o);
}

function navigator(name) {
  return container(name, [952, 48, 876, 32], {
    visualType: 'pageNavigator',
    objects: {
      pages: [{ properties: { showHiddenPages: B(false), showTooltipPages: B(false) } }],
      layout: [{ properties: { cellPadding: I(4) } }],
      shape: [{ properties: { tileShape: S('rectangleRounded'), roundEdge: I(6) } }],
      text: [
        { properties: { show: B(true) } },
        { properties: { fontSize: D(9), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), leftMargin: I(2), rightMargin: I(2) }, selector: { id: 'default' } },
        { properties: { fontSize: D(9), fontFamily: S('Segoe UI Semibold'), fontColor: C(CARD), leftMargin: I(2), rightMargin: I(2) }, selector: { id: 'selected' } },
        { properties: { fontSize: D(9), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), leftMargin: I(2), rightMargin: I(2) }, selector: { id: 'hover' } },
      ],
      fill: [
        { properties: { show: B(true) } },
        { properties: { fillColor: C(CARD), transparency: D(0) }, selector: { id: 'default' } },
        { properties: { fillColor: C(ACCENT), transparency: D(0) }, selector: { id: 'selected' } },
        { properties: { fillColor: C(ACCENT_SOFT), transparency: D(0) }, selector: { id: 'hover' } },
      ],
      outline: [
        { properties: { show: B(true) } },
        { properties: { lineColor: C(BORDER) }, selector: { id: 'default' } },
        { properties: { lineColor: C(ACCENT) }, selector: { id: 'selected' } },
      ],
    },
    visualContainerObjects: vco({ pad: 0, alt: 'Page navigation. The current page is filled teal. In Power BI Desktop hold Ctrl and click a page.' }),
  });
}

function axisObjects(o = {}) {
  return {
    categoryAxis: [{ properties: Object.assign(axisLabels(o.catShow !== false), { showAxisTitle: B(!!o.catTitle), ...(o.catTitle ? { titleText: S(o.catTitle), titleColor: C(MUTED), titleFontSize: D(10) } : {}), gridlineShow: B(false), ...(o.catLog ? { logAxisScale: B(true) } : {}), ...(o.catType ? { axisType: S(o.catType) } : {}), ...(o.catSize ? { fontSize: D(o.catSize) } : {}), ...(o.catWidth ? { preferredCategoryWidth: D(o.catWidth) } : {}), ...(o.catStart ? { start: measureVal(o.catStart), end: measureVal(o.catEnd) } : {}) }) }],
    valueAxis: [{ properties: Object.assign(axisLabels(o.valShow !== false), { showAxisTitle: B(!!o.valTitle), ...(o.valTitle ? { titleText: S(o.valTitle), titleColor: C(MUTED), titleFontSize: D(10) } : {}), gridlineShow: B(o.grid !== false), gridlineColor: C(GRID), ...(o.valStart !== undefined ? { start: D(o.valStart) } : {}), ...(o.valEnd !== undefined ? { end: D(o.valEnd) } : {}), ...(o.valLog ? { logAxisScale: B(true) } : {}), ...(o.valUnits !== undefined ? { labelDisplayUnits: D(o.valUnits) } : {}), ...(o.secShow === false ? { secShow: B(false) } : {}) }) }],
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
const fillByMeasure = measure => [{ properties: { fill: FX(measure) }, selector: ALL_POINTS }];
const familyFills = () => FAMILIES.map(f => ({
  properties: { fill: C(f.color) },
  selector: { data: [{ scopeId: { Comparison: { ComparisonKind: 0, Left: Cx('Storm Types', 'Storm family'), Right: { Literal: { Value: `'${f.name}'` } } } } }] },
}));

function chart(name, pos, type, query, objects, vcoOpts, filters, extra = {}) {
  const visual = Object.assign({ visualType: type, query, objects, visualContainerObjects: vco(Object.assign({ header: true, card: true }, vcoOpts)), drillFilterOtherVisuals: true }, extra);
  return container(name, pos, visual, filters);
}

function tableObjects(o = {}) {
  return {
    columnHeaders: [{ properties: { autoSizeColumnWidth: B(true), columnAdjustment: S('growToFit'), fontColor: C(MUTED), backColor: C(CARD), fontFamily: S('Segoe UI Semibold'), fontSize: D(o.headerSize || 10), wordWrap: B(true) } }],
    values: [{ properties: { fontColorPrimary: C(TEXT), backColorPrimary: C(CARD), fontColorSecondary: C(TEXT), backColorSecondary: C(o.banded === false ? CARD : ROW_ALT), fontSize: D(o.size || 10), fontFamily: S('Segoe UI'), wordWrap: B(!!o.wrap) } }],
    grid: [{ properties: { gridVertical: B(false), gridHorizontal: B(true), gridHorizontalColor: C(GRID), rowPadding: D(o.rowPadding ?? 3), outlineColor: C(GRID), imageHeight: D(16) } }],
    total: [{ properties: { totals: B(false) } }],
  };
}
const dataBar = (qr, color = BAR) => ({ properties: { dataBars: {
  positiveColor: C(color), negativeColor: C(WARN), axisColor: C(GRID), reverseDirection: B(false), hideText: B(false),
} }, selector: { metadata: qr } });
const cellBack = (qr, measure) => ({ properties: { backColor: FX(measure) }, selector: Object.assign({ metadata: qr }, ALL_POINTS) });
const cellFont = (qr, colorOrMeasure) => ({ properties: { fontColor: colorOrMeasure.fx ? FX(colorOrMeasure.fx) : C(colorOrMeasure) }, selector: Object.assign({ metadata: qr }, ALL_POINTS) });
const cellFontRule = (qr, measure, kind, value, color, fallback) => ({ properties: { fontColor: { solid: { color: { expr: { Conditional: {
  Cases: [{ Condition: { Comparison: { ComparisonKind: kind, Left: Mx('Metrics', measure), Right: { Literal: { Value: value } } } }, Value: { Literal: { Value: `'${color}'` } } }],
  DefaultValue: { Literal: { Value: `'${fallback}'` } },
} } } } } }, selector: Object.assign({ metadata: qr }, ALL_POINTS) });

// cells adds conditional formatting rows to values, bars to columnFormatting
function table(name, pos, values, vcoOpts, o = {}) {
  const query = { queryState: { Values: { projections: values } } };
  if (o.sort) query.sortDefinition = o.sort;
  const objects = tableObjects(o);
  if (o.cells) objects.values.push(...o.cells);
  if (o.bars) objects.columnFormatting = o.bars;
  Object.assign(objects, o.objects || {});
  return container(name, pos, {
    visualType: 'tableEx',
    query,
    objects,
    visualContainerObjects: vco(Object.assign({ header: true, card: true, stylePreset: 'None' }, vcoOpts)),
    drillFilterOtherVisuals: true,
  }, o.filters);
}

const PAGE = {
  overview: { name: hex('page:overview'), displayName: 'Overview' },
  season: { name: hex('page:season'), displayName: '2024 season' },
  hardest: { name: hex('page:hardest'), displayName: 'Hardest hit' },
  storms: { name: hex('page:storms'), displayName: 'Storms' },
  // Eleven navigation buttons leave about 72 px of 9 pt text each, so the calculator page goes by How long
  howlong: { name: hex('page:howlong'), displayName: 'How long' },
  seasons: { name: hex('page:seasons'), displayName: 'Seasons' },
  event: { name: hex('page:event'), displayName: 'Event detail' },
  utilities: { name: hex('page:utilities'), displayName: 'Utilities' },
  forecast: { name: hex('page:forecast'), displayName: 'Forecast' },
  equity: { name: hex('page:equity'), displayName: 'Equity' },
  quality: { name: hex('page:quality'), displayName: 'Data quality' },
  ttCounty: { name: hex('page:ttCounty'), displayName: 'County tooltip', width: 480, height: 270, tooltip: true },
  ttState: { name: hex('page:ttState'), displayName: 'State tooltip', width: 480, height: 270, tooltip: true },
  ttStorm: { name: hex('page:ttStorm'), displayName: 'Storm tooltip', width: 480, height: 300, tooltip: true },
  ttNotes: { name: hex('page:ttNotes'), displayName: 'Footnotes tooltip', width: 720, height: 300, tooltip: true },
};
const VISIBLE = ['overview', 'season', 'hardest', 'storms', 'howlong', 'seasons', 'event', 'utilities', 'forecast', 'equity', 'quality'];
for (const key of VISIBLE) {
  PAGE['help_' + key] = { name: hex('page:help:' + key), displayName: `Help ${PAGE[key].displayName}`, width: 640, height: 440, tooltip: true };
}

const BOOKMARK_RESET = hex('bookmark:reset');
const MAP_FILES = { lower48: 'us-counties-lower48.json', alaska: 'us-counties-alaska.json', hawaii: 'us-counties-hawaii.json', hex: 'us-states-hex.json', hexLabels: 'us-states-hex-labels.json' };
const LEGEND_IMAGE = 'storm-legend.svg';
const BACKGROUND_IMAGE = 'daylight.svg';
const FLAG_KEY = ['⚠ Flagged event     [1] Beryl has no NOAA record     [2] Peak not trusted', '[3] Puerto Rico capped at the island total     [4] Connecticut planning regions'];

function header(key, title, subtitle) {
  const v = [];
  v.push(title.measure
    ? textCard(hex(key + ':title'), [32, 8, 1856, 40], title.measure, { size: 20, font: 'Segoe UI Semibold', color: TEXT, wrap: false, alt: 'Page headline. It states the finding for the current selection.' })
    : textbox(hex(key + ':title'), [32, 10, 1856, 38], [{ text: title.text, size: 20, color: TEXT, font: 'Segoe UI Semibold' }], { alt: 'Page headline.' }));
  v.push(subtitle.measure
    ? textCard(hex(key + ':subtitle'), [32, 52, 904, 28], subtitle.measure, { size: 11, color: MUTED, alt: 'What the page covers for the current selection.' })
    : textbox(hex(key + ':subtitle'), [32, 54, 904, 26], [{ text: subtitle.text, size: 11, color: MUTED }], { alt: 'What the page covers.' }));
  v.push(navigator(hex(key + ':nav')));
  v.push(textCard(hex(key + ':help'), [1840, 48, 48, 32], 'Help Icon', { size: 14, font: 'Segoe UI Semibold', color: ACCENT, align: 'center', card: true, pad: 2, padX: 0, tooltipPage: PAGE['help_' + key.page].name, alt: 'Help. Hover to see how to read this page and what each color means.' }));
  return v;
}
function footer(key, source) {
  return [
    textbox(hex(key + ':source'), [32, 1028, 1188, 40], [{ text: source, size: 9, color: FOOT }], { alt: 'Source and caveats for this page.' }),
    textbox(hex(key + ':flags'), [1232, 1028, 596, 40], FLAG_KEY.map(text => ({ text, size: 9, color: FOOT })), { alt: 'Key to the warning sign and the footnote markers 1 to 4.' }),
    textCard(hex(key + ':info'), [1840, 1026, 48, 40], 'Info Icon', { size: 14, font: 'Segoe UI Symbol', color: ACCENT, align: 'center', card: true, pad: 4, padX: 0, tooltipPage: PAGE.ttNotes.name, alt: 'Notes. Hover to read the full footnotes for this selection.' }),
  ];
}
function stripLabel(key, x, text, w = 48, y = STRIP_Y) {
  return textbox(hex(key), [x, y + 14, w, 22], [{ text, size: 10, color: MUTED, font: 'Segoe UI Semibold' }]);
}
function resetButton(key, x = 1112, y = STRIP_Y) {
  return button(hex(key + ':reset'), [x, y + 4, 104, 40], 'Reset', { type: S('Bookmark'), bookmark: S(BOOKMARK_RESET) }, 'Reset every chip to its default. In Power BI Desktop hold Ctrl and click.');
}
function stormLegend(key) {
  return container(hex(key + ':legend'), LEGEND_BOX, {
    visualType: 'image',
    objects: {
      general: [{ properties: { imageUrl: { expr: { ResourcePackageItem: { PackageName: 'RegisteredResources', PackageType: 1, ItemName: LEGEND_IMAGE } } } } }],
      imageScaling: [{ properties: { imageScalingType: S('Fit') } }],
    },
    visualContainerObjects: vco({ pad: 0, alt: 'Storm family colors and icons. Tropical pink spiral, Thunderstorm indigo cloud with bolt, Wind gold lines, Snow and cold blue snowflake, Ice purple icicles, Flood and rain green waves, Tornado wine funnel, Other brown dot, Unmatched grey question mark for events with no NOAA storm record.' }),
  });
}
// A heat scale key that reads the same Heat Legend rows as the map colors. Equal bars carry the colors,
// since Desktop puts Sort and Filter chips on every table. Label sorts by Legend order in the model,
// a page filter picks a fixed metric's rows, and on Overview the relationship from Metric picks the chip's rows.
function heatLegend(key, pos, o) {
  const v = [];
  if (o.frame) v.push(textbox(hex(key + ':lframe'), [pos[0] - 16, pos[1] - 12, pos[2] + 32, pos[3] + 24], [{ text: '' }], { card: true }));
  const titleHeight = o.metric ? 22 : 36;
  v.push(o.metric
    ? textbox(hex(key + ':ltitle'), [pos[0], pos[1], pos[2], titleHeight], [{ text: o.title, size: 10, color: TEXT, font: 'Segoe UI Semibold' }])
    : textCard(hex(key + ':ltitle'), [pos[0], pos[1], pos[2], titleHeight], 'Map Metric Label', { size: 9, font: 'Segoe UI Semibold', color: TEXT, alt: 'The metric the colors show.' }));
  const swatches = chart(hex(key + ':legend'), [pos[0], pos[1] + titleHeight + 2, pos[2], o.chartHeight || pos[3] - titleHeight - 2], 'barChart',
    { queryState: {
      Category: { projections: [Col('Heat Legend', 'Label', 'Range')] },
      Y: { projections: [proj(Ax('Heat Legend', 'Label', 5), 'Swatch')] },
    }, sortDefinition: sortBy(Cx('Heat Legend', 'Label'), 'Ascending') },
    Object.assign(axisObjects({ grid: false, valShow: false, catSize: 9, valStart: 0, valEnd: 1 }), { dataPoint: fillByMeasure('Legend Color'), labels: [{ properties: { show: B(false) } }], legend: legend(false) }),
    { card: false, header: false, pad: 0, alt: o.alt });
  Object.assign(swatches.visual.objects.categoryAxis[0].properties, { labelColor: C(TEXT), maxMarginFactor: I(70), innerPadding: I(18) });
  swatches.visual.visualContainerObjects.visualTooltip = [{ properties: { show: B(false) } }];
  v.push(swatches);
  return v;
}

const pageVisuals = {};
const pageInteractions = {};
const pageFilters = {};
const noFilter = (pageKey, source, target) => (pageInteractions[pageKey] = pageInteractions[pageKey] || []).push({ source, target, type: 'NoFilter' });
// A visual that should not filter anything else on its page when clicked
const quietSource = (pageKey, source) => {
  for (const t of pageVisuals[pageKey]) if (t.name !== source) noFilter(pageKey, source, t.name);
};
const pageKeyOf = k => ({ page: k });

function shapeMap(name, pos, file, category, colorMeasure, o) {
  return chart(name, pos, 'shapeMap',
    { queryState: Object.assign({ Category: { projections: [category] } }, o.value ? { Value: { projections: [o.value] } } : {}, o.tooltips ? { Tooltips: { projections: o.tooltips } } : {}) },
    {
      shape: [{ properties: {
        datasourceType: S('file_upload'),
        map: { geoJson: { type: S('packaged'), name: S(file), content: { expr: { ResourcePackageItem: { PackageName: 'RegisteredResources', PackageType: 1, ItemName: file } } } } },
        projectionEnum: S('mercator'),
      } }],
      dataPoint: [{ properties: { fill: FX(colorMeasure) }, selector: ALL_POINTS }],
      defaultColors: [{ properties: { defaultShow: B(true), defaultColor: C(o.defaultColor || HEAT[0]), borderColor: C(o.borderColor || CARD), borderThickness: D(o.border ?? 0.5) } }],
      legend: legend(false),
      ...(o.autoZoom ? { zoom: [{ properties: { autoZoom: B(true), selectionZoom: B(false), manualZoom: B(false) } }] } : {}),
    },
    Object.assign({ card: false, pad: 0, header: false }, o.vco),
    o.filters);
}
const noPuertoRicoRegions = key => notInFilter(key, 'Counties', 'Geography type', ["'pr_region'"]);

// Big number, change label and a four-year column trend, drawn over one white card
function kpi(key, x, y, w, o) {
  const v = [];
  v.push(textbox(hex(key + ':frame'), [x, y, w, 124], [{ text: o.title, size: 12, color: TEXT, font: 'Segoe UI Semibold' }], { card: true, pad: 12, padX: 16, alt: o.alt }));
  v.push(textCard(hex(key + ':value'), [x + 16, y + 36, w - 180, 44], o.value, { size: 26, font: 'Segoe UI Semibold', color: TEXT, wrap: false, alt: o.alt }));
  v.push(textCard(hex(key + ':change'), [x + 16, y + 94, w - 32, 24], o.change, { size: 10, font: 'Segoe UI Semibold', color: o.changeColor ? { fx: o.changeColor } : MUTED, alt: 'Change from the year before, with worse or better in words.' }));
  const spark = hex(key + ':trend');
  v.push(chart(spark, [x + w - 160, y + 20, 148, 74], 'columnChart',
    { queryState: { Category: { projections: [Col('Trend Years', 'Year')] }, Y: { projections: [MET(o.trend, o.trendName)] } } },
    Object.assign(axisObjects({ grid: false, valShow: false, catSize: 9, catType: 'Categorical' }), { dataPoint: fillByMeasure('Accent Year Color'), labels: [{ properties: { show: B(false) } }], legend: legend(false), general: [{ properties: { responsive: B(false) } }] }),
    { card: false, pad: 0, header: false, alt: o.trendAlt }));
  return { visuals: v, spark };
}

{
  const k = 'ov';
  const v = header(Object.assign(k, pageKeyOf('overview')), { measure: 'Title Overview' }, { text: 'County outages from DOE EAGLE-I, 2022 to 2025. Pick one year and any regions. Card bars and change lines keep the same 3,001 counties' });
  v.push(stripLabel(k + ':lyear', 32, 'Year', 40));
  const sYear = chips('overview', k + ':year', [72, STRIP_Y, 312, 48], 'Years', 'Year', { columns: 4, single: true, selected: '2024L', sync: 'year1', alt: 'Pick one year. Cards compare it with the year before.' });
  v.push(sYear);
  v.push(stripLabel(k + ':lregion', 408, 'Region', 56));
  const sRegion = chips('overview', k + ':region', [464, STRIP_Y, 620, 48], 'States', 'Census region', { columns: 5, sync: 'region', alt: 'Pick any census regions. None picked means all.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] });
  v.push(sRegion);
  v.push(resetButton(k, 1104));
  v.push(stormLegend(k));

  const sparks = [];
  const cards = [
    { title: 'Hours per 1,000 customers, fixed cohort', value: 'Cohort Hours per 1k', change: 'Change Label Hours per 1k', changeColor: 'Change Color Hours per 1k', trend: 'Trend Cohort Hours per 1k', trendName: 'Hours per 1,000', alt: 'Outage hours per 1,000 customers in the fixed cohort of 3,001 counties for the picked year and regions.', trendAlt: 'Fixed cohort hours per 1,000 customers in each study year. The picked year is teal.' },
    { title: 'Customer-hours lost, every county', value: 'Customer Hours Lost', change: 'Change Label Customer Hours', changeColor: 'Change Color Customer Hours', trend: 'Trend Cohort Customer Hours', trendName: 'Cohort customer-hours', alt: 'Customer-hours lost in every county event of the picked year and regions.', trendAlt: 'Fixed cohort customer-hours in each study year. The picked year is teal.' },
    { title: 'Outage events, every county', value: 'Events', change: 'Change Label Events', changeColor: 'Change Color Events', trend: 'Trend Cohort Events', trendName: 'Cohort events', alt: 'County outage events in the picked year and regions.', trendAlt: 'Fixed cohort events in each study year. The picked year is teal.' },
    { title: 'Share explained by a NOAA storm, every county', value: 'Matched to Storm %', change: 'Change Label Matched', trend: 'Trend Matched to Storm %', trendName: 'Explained by a storm', alt: 'Share of customer-hours lost in events that a NOAA storm record explains.', trendAlt: 'Share explained by a NOAA storm in each study year. The picked year is teal.' },
  ];
  cards.forEach((c, i) => {
    const card = kpi(k + ':kpi' + i, 32 + i * 468, 152, 452, c);
    v.push(...card.visuals);
    sparks.push(card.spark);
  });

  v.push(textbox(hex(k + ':hexframe'), [32, 288, 1076, 372], [{ text: '' }], { card: true }));
  v.push(textbox(hex(k + ':hextitle'), [48, 300, 480, 58], [
    { text: 'Each state on one tile', size: 12, color: TEXT, font: 'Segoe UI Semibold' },
    { text: 'Pick a metric for the tiles and the bars. Click a state to highlight it, hover for its four years', size: 10, color: MUTED },
  ], { alt: 'Hex tile map of the states, colored by the picked metric.' }));
  v.push(chips('overview', k + ':metric', [540, 300, 552, 56], 'Metric', 'Metric', { columns: 4, single: true, fontSize: 9, selectedColumn: 'Metric Fields', selected: "'''Metrics''[Outage Hours per 1k Customers]'", alt: 'Pick the metric for the hex map and the bar chart.', filters: [notBlankFilter(k + ':metricnb', 'Metric', 'Metric Order')] }));
  const legendVisuals = heatLegend(k + ':heat', [48, 372, 280, 276], { alt: 'Color key of the hex map. Each row is one color with its range. The last row is states with no events or outside the picked regions.' });
  v.push(...legendVisuals);
  const stateCat = Col('States', 'State FIPS', 'State');
  const hexLetters = hex(k + ':hexletters');
  v.push(shapeMap(hexLetters, [336, 364, 756, 288], MAP_FILES.hexLabels, stateCat, 'Hex Label Color', { defaultColor: MUTED, border: 0, vco: { tooltipPage: PAGE.ttState.name, alt: 'Letter layer of the hex map.' } }));
  const hexTiles = hex(k + ':hextiles');
  v.push(shapeMap(hexTiles, [336, 364, 756, 288], MAP_FILES.hex, stateCat, 'Hex Color', { value: MET('Map Metric Value', 'Value'), border: 1.5, vco: { tooltipPage: PAGE.ttState.name, alt: 'Hex tile map with one tile per state, DC, Puerto Rico and the Virgin Islands, colored by the picked metric. Darker means more.' } }));

  const bars = hex(k + ':bars');
  v.push(textbox(hex(k + ':barframe'), [1124, 288, 764, 372], [{ text: '' }], { card: true }));
  v.push(textCard(hex(k + ':bartitle'), [1140, 300, 732, 24], 'Title Metric by Grouping', { size: 12, font: 'Segoe UI Semibold', color: TEXT, wrap: false, alt: 'What the bars show for the current selection.' }));
  v.push(textbox(hex(k + ':barsub'), [1140, 324, 732, 20], [{ text: 'The top item is teal and the rest slate. Pick what the bars group by, click a bar to highlight it', size: 10, color: MUTED }]));
  v.push(chips('overview', k + ':grouping', [1140, 350, 420, 40], 'Grouping', 'Grouping', { columns: 3, single: true, selectedColumn: 'Grouping Fields', selected: "'''States''[State]'", alt: 'Pick what the bars group by.' }));
  v.push(chart(bars, [1132, 398, 748, 254], 'barChart',
    { queryState: {
      Category: { projections: [Col('States', 'State'), Col('States', 'Census region'), Col('Storm Types', 'Storm type name')].map(p => Object.assign(p, { active: true })), fieldParameters: [{ parameterExpr: Cx('Grouping', 'Grouping'), index: 0, length: 3 }] },
      Y: { projections: [MET('Customer Hours Lost'), MET('Outage Hours per 1k Customers'), MET('Events'), MET('Median Restoration Hours')], fieldParameters: [{ parameterExpr: Cx('Metric', 'Metric'), index: 0, length: 4 }] },
    } },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: fillByMeasure('Accent Top Color'), labels: labelsOn(), legend: legend(false) }),
    { card: false, pad: 4, alt: 'The picked metric for each state, census region or storm type, largest first. The largest is teal.' }));

  const timeline = hex(k + ':timeline');
  v.push(chart(timeline, [32, 672, 1100, 344], 'lineStackedColumnComboChart',
    { queryState: {
      Category: { projections: [Col('Dates', 'Month start', 'Month')] },
      Series: { projections: [Col('Storm Types', 'Storm family', 'Storm family')] },
      Y: { projections: [MET('Customer Hours Lost', 'Customer-hours')] },
      Y2: { projections: [MET('Month Label Anchor', 'Named month')] },
    } },
    Object.assign(axisObjects({ grid: true, valShow: true, valUnits: 1000000, secShow: false }), {
      dataPoint: familyFills(),
      lineStyles: [{ properties: { strokeShow: B(false), strokeWidth: D(0), showMarker: B(false) }, selector: { metadata: qref('Month Label Anchor') } }],
      labels: [
        // The backing is set at the visual level so it takes the theme's white, a series level backing stays grey
        { properties: { show: B(true), fontSize: D(8), color: C(TEXT), enableBackground: B(true) } },
        { properties: { show: B(false) }, selector: { metadata: qref('Customer Hours Lost') } },
        { properties: { show: B(true), labelPosition: S('Above'), labelDensity: I(100), enableValueDataLabel: B(false), enableTitleDataLabel: B(true), titleContentType: S('Custom'), titleFontSize: D(8), titleBold: B(true) }, selector: { metadata: qref('Month Label Anchor') } },
        { properties: { dynamicLabelTitle: measureVal('Month Label') }, selector: Object.assign({ metadata: qref('Month Label Anchor') }, ALL_POINTS) },
      ],
      legend: legend(false),
    }),
    { title: 'Customer-hours by month, stacked by storm family', subtitle: 'Millions, by the month each event started. Unmatched means NOAA filed no storm record, not that there was no storm. Beryl is unmatched', alt: 'Monthly customer-hours lost from 2022 to 2025, stacked by storm family. Peaks are named, Fiona and Ian in September 2022, Beryl in July 2024, Helene in September 2024 and Milton in October 2024.' }));

  const top = hex(k + ':top');
  v.push(table(top, [1148, 672, 740, 344], [
    MET('Storm Icon', ' '), Col('Counties', 'County'), Col('Counties', 'State abbr', 'State'), Col('Outage Events', 'Event start', 'Start (UTC)'),
    MET('Customer Hours Lost', 'Customer-hours'), MET('Flag Icon', '⚠'), MET('Footnote Markers', 'Notes'), Col('Outage Events', 'Event ID'),
  ], { titleMeasure: 'Title Largest Events', subtitle: 'Right-click an event and pick Drill through to open it in Event detail', alt: 'The ten largest events by customer-hours in the selection with storm icon, county, start, customer-hours as bars, warning sign and footnote markers.' },
  { rowPadding: 1, sort: sortBy(Mx('Metrics', 'Customer Hours Lost')), filters: [topNFilter(k + ':top10', 'Outage Events', 'Event ID', 10, { e: 'Outage Events', p: 'Customer hours lost' })],
    bars: [dataBar(qref('Customer Hours Lost'))], cells: [cellFont(qref('Flag Icon'), WARN)] }));

  v.push(...footer(k, 'Source DOE EAGLE-I county outages 2022 to 2025 and NOAA Storm Events. Cards compare years on the fixed cohort of 3,001 counties, since coverage changes by year (D-108). Hover ⓘ for the full notes.'));
  pageVisuals.overview = v;
  noFilter('overview', sYear.name, timeline);
  quietSource('overview', hexLetters);
  for (const s of sparks) quietSource('overview', s);
  for (const l of legendVisuals) quietSource('overview', l.name);
  for (const t of [hexTiles, bars, timeline, top]) for (const l of legendVisuals) noFilter('overview', t, l.name);
}

const STOP_BOOKMARKS = [1, 2, 3, 4, 5, 6].map(n => hex('bookmark:stop' + n));
const STOPS = ['Beryl', 'Debby', 'Francine', 'Helene', 'Milton', 'Whole year'];
const STOP_BUTTONS = [];
{
  const k = 'se';
  const v = header(Object.assign(k, pageKeyOf('season')), { measure: 'Story Title' }, { text: 'Five storms of the 2024 season and the whole year. Pick a stop, or step through them with Previous and Next' });
  const sStop = chips('season', k + ':stop', [32, STRIP_Y, 744, 48], 'Story Stops', 'Stop', { columns: 6, single: true, selected: "'Beryl'", alt: 'Pick a stop of the 2024 season.' });
  v.push(sStop);
  STOPS.forEach((stop, i) => {
    if (i > 0) {
      const b = button(hex(k + ':prev' + i), [792, STRIP_Y + 4, 196, 40], `‹ Previous, ${STOPS[i - 1]}`, { type: S('Bookmark'), bookmark: S(STOP_BOOKMARKS[i - 1]) }, `Go back to the ${STOPS[i - 1]} stop. In Power BI Desktop hold Ctrl and click.`, { hidden: i !== 0 });
      STOP_BUTTONS.push({ stop: i, name: b.name });
      v.push(b);
    }
    if (i < STOPS.length - 1) {
      const b = button(hex(k + ':next' + i), [1000, STRIP_Y + 4, 196, 40], `Next, ${STOPS[i + 1]} ›`, { type: S('Bookmark'), bookmark: S(STOP_BOOKMARKS[i + 1]) }, `Go on to the ${STOPS[i + 1]} stop. In Power BI Desktop hold Ctrl and click.`, { hidden: i !== 0 });
      STOP_BUTTONS.push({ stop: i, name: b.name });
      v.push(b);
    }
  });
  v.push(stormLegend(k));
  v.push(wrapCard(hex(k + ':caption'), [32, 152, 1856, 80], 'Story Caption', { dn: 'Caption', alt: 'What happened in the picked stop, in two or three sentences.' }));

  const storyCards = [
    ['Story Customer Hours', 'Customer-hours lost', 'Every event that started in the stop\'s days and states'],
    ['Story Events', 'Outage events', 'County outages at or above the county threshold'],
    null,
    ['Story Matched %', 'Explained by a NOAA storm', 'Share of the stop\'s customer-hours'],
  ];
  const largestCard = () => container(hex(k + ':kpi2'), [968, 248, 452, 120], {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [MET('Story Largest Event', 'County'), MET('Story Largest Event Hours', 'Customer-hours')] } } },
    objects: Object.assign(cardDefaults(), {
      value: [{ properties: { fontSize: D(16), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), horizontalAlignment: S('left'), labelDisplayUnits: S('1'), textWrap: B(true) }, selector: { id: 'default' } }],
      label: [{ properties: { show: B(true), fontSize: D(10), fontColor: C(MUTED), horizontalAlignment: S('left'), position: S('belowValue') }, selector: { id: 'default' } }],
    }),
    visualContainerObjects: vco({ pad: 12, padX: 16, card: true, title: 'Largest event', alt: 'The county with the largest event in the picked stop and the customer-hours it lost.' }),
  });
  storyCards.forEach((c, i) => {
    v.push(c ? numberCard(hex(k + ':kpi' + i), [32 + i * 468, 248, 452, 120], c[0], { title: c[1], subtitle: c[2], alt: `${c[1]} in the picked stop.` }) : largestCard());
  });

  v.push(textbox(hex(k + ':mapframe'), [32, 384, 1076, 632], [
    { text: 'Outage hours per 1,000 customers in the stop', size: 12, color: TEXT, font: 'Segoe UI Semibold' },
    { text: 'The map zooms to the stop\'s states. Click a county to highlight it in the table', size: 10, color: MUTED },
  ], { card: true, pad: 12, padX: 16, alt: 'County map of outage hours per 1,000 customers in the picked stop.' }));
  const legendVisuals = heatLegend(k + ':heat', [48, 452, 280, 260], { metric: 'Outage hours per 1,000 customers', title: 'Hours per 1,000 customers', alt: 'Color key of the county map.' });
  const countyMap = hex(k + ':map');
  v.push(shapeMap(countyMap, [336, 436, 756, 572], MAP_FILES.lower48, Col('Counties', 'FIPS code', 'County FIPS'), 'Story Heat Color', {
    value: MET('Story Hours per 1k', 'Hours per 1,000 customers'), tooltips: [MET('Story Customer Hours', 'Customer-hours'), MET('Story Events', 'Events')],
    vco: { alt: 'County map of outage hours per 1,000 customers in the picked stop\'s days and states, zoomed to those states and colored on the heat scale in the key at its left.' },
    filters: [noPuertoRicoRegions(k + ':nopr')],
    autoZoom: true,
  }));
  v.push(...legendVisuals);

  const daily = hex(k + ':daily');
  v.push(chart(daily, [1124, 384, 764, 300], 'columnChart',
    { queryState: { Category: { projections: [Col('Dates', 'Date', 'Day')] }, Series: { projections: [Col('Storm Types', 'Storm family', 'Storm family')] }, Y: { projections: [MET('Story Customer Hours', 'Customer-hours')] } } },
    // A date axis labels hours when it spans two days, so the axis measures pad short stops to a week. A category axis cannot fit 366 days without a scroll bar
    Object.assign(axisObjects({ grid: true, valShow: true, valUnits: 1000000, catStart: 'Story Axis Start', catEnd: 'Story Axis End' }), { dataPoint: familyFills(), labels: [{ properties: { show: B(false) } }], legend: legend(false) }),
    { title: 'Customer-hours by start day and storm family', subtitle: 'Millions. Colors follow the storm key above. The empty days either side of a short stop fall outside it', alt: 'Customer-hours lost by the day each event started in the picked stop, stacked by storm family.' }));

  const topCounties = hex(k + ':counties');
  v.push(table(topCounties, [1124, 700, 764, 316], [
    Col('Counties', 'County'), Col('Counties', 'State abbr', 'State'), MET('Story Customer Hours', 'Customer-hours'), MET('Story Hours per 1k', 'Hours per 1,000'), MET('Story Events', 'Events'),
  ], { title: 'Counties that lost the most', subtitle: 'Top 10 by customer-hours in the stop. Hours per 1,000 use the map colors', alt: 'The ten counties with the most customer-hours lost in the picked stop.' },
  { sort: sortBy(Mx('Metrics', 'Story Customer Hours')), filters: [topNFilter(k + ':top10', 'Counties', 'FIPS code', 10, { measure: 'Story Customer Hours' })],
    bars: [dataBar(qref('Story Customer Hours'))],
    cells: [cellBack(qref('Story Hours per 1k'), 'Story Heat Color'), cellFontRule(qref('Story Hours per 1k'), 'Story Hours per 1k', 2, '25000D', CARD, TEXT)] }));

  v.push(...footer(k, 'Source DOE EAGLE-I and NOAA Storm Events. A stop counts every event that started in its states and days, UTC, matched to a storm or not. Each stop\'s states hold at least 5% of the customer-hours NOAA tied to a tropical storm (D-151).'));
  pageVisuals.season = v;
  pageFilters.season = [legendMetricFilter('se', 'Outage hours per 1,000 customers')];
  for (const l of legendVisuals) quietSource('season', l.name);
  for (const t of [countyMap, daily, topCounties]) for (const l of legendVisuals) noFilter('season', t, l.name);
}

{
  const k = 'hh';
  const v = header(Object.assign(k, pageKeyOf('hardest')), { measure: 'Title Hardest Hit' }, { text: 'Outage hours per 1,000 customers by county and state for one year. Ranks need 1,000 or more customers' });
  v.push(stripLabel(k + ':lyear', 32, 'Year', 40));
  v.push(chips('hardest', k + ':year', [72, STRIP_Y, 312, 48], 'Years', 'Year', { columns: 4, single: true, selected: '2024L', sync: 'year1', alt: 'Pick one year. Ranks are per year.' }));
  v.push(stripLabel(k + ':lregion', 408, 'Region', 56));
  v.push(chips('hardest', k + ':region', [464, STRIP_Y, 620, 48], 'States', 'Census region', { columns: 5, sync: 'region', alt: 'Pick any census regions.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] }));
  v.push(resetButton(k, 1104));

  const mapVco = (title, sub, alt, pad = 12) => ({ card: true, pad, title, subtitle: sub, alt, tooltipPage: PAGE.ttCounty.name });
  const countyCat = Col('Counties', 'FIPS code', 'County FIPS');
  const mapArgs = (key, vcoOpts) => ({ value: MET('Outage Hours per 1k Customers', 'Hours per 1,000 customers'), tooltips: [MET('Events')], vco: vcoOpts, filters: [noPuertoRicoRegions(key + ':nopr')] });
  v.push(textbox(hex(k + ':mapframe'), [32, 152, 1076, 600], [
    { text: 'Outage hours per 1,000 customers by county', size: 12, color: TEXT, font: 'Segoe UI Semibold' },
    { text: 'Hover a county for its four years. Click to highlight it in the table', size: 10, color: MUTED },
  ], { card: true, pad: 12, padX: 16, alt: 'County map of outage hours per 1,000 customers for the picked year.' }));
  const legendVisuals = heatLegend(k + ':heat', [48, 220, 280, 260], { metric: 'Outage hours per 1,000 customers', title: 'Hours per 1,000 customers', alt: 'Color key of the county maps.' });
  v.push(...legendVisuals);
  const lower48 = hex(k + ':map');
  v.push(shapeMap(lower48, [336, 204, 756, 540], MAP_FILES.lower48, countyCat, 'Hours per 1k Color', mapArgs(k + ':map', { pad: 0, tooltipPage: PAGE.ttCounty.name, alt: 'County map of outage hours per 1,000 customers in the lower 48 states and DC for the picked year, colored on the heat scale in the key at its left.' })));
  const alaska = hex(k + ':alaska');
  v.push(shapeMap(alaska, [32, 768, 620, 248], MAP_FILES.alaska, countyCat, 'Hours per 1k Color', mapArgs(k + ':alaska', mapVco('Alaska', null, 'Inset county map of Alaska boroughs on the same scale. Chugach is not on the map.', 8))));
  const hawaii = hex(k + ':hawaii');
  v.push(shapeMap(hawaii, [668, 768, 440, 248], MAP_FILES.hawaii, countyCat, 'Hours per 1k Color', mapArgs(k + ':hawaii', mapVco('Hawaii', null, 'Inset county map of Hawaii on the same scale.', 8))));

  const states = hex(k + ':states');
  v.push(chart(states, [1124, 152, 764, 420], 'barChart',
    { queryState: { Category: { projections: [Col('States', 'State')] }, Y: { projections: [MET('Outage Hours per 1k Customers', 'Hours per 1,000 customers')] } }, sortDefinition: sortBy(Mx('Metrics', 'Outage Hours per 1k Customers')) },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: fillByMeasure('Accent Top Color'), labels: labelsOn({ precision: 1, units: 1 }), legend: legend(false) }),
    { title: 'States by outage hours per 1,000 customers, top 15', subtitle: 'The top state is teal. Puerto Rico is capped at the island total [3]', alt: 'The fifteen states and territories with the most outage hours per 1,000 customers in the picked year. The top one is teal.', tooltipPage: PAGE.ttState.name },
    [topNFilter(k + ':state15', 'States', 'State', 15, { e: 'State Years', p: 'Customer hours per 1k' })]));

  const counties = hex(k + ':counties');
  v.push(table(counties, [1124, 588, 764, 428], [
    Col('Counties', 'County'), Col('Counties', 'State abbr', 'State'), Sum('County Years', 'Customers', 'Customers'),
    MET('Outage Hours per 1k Customers', 'Hours per 1,000'), Sum('County Years', 'Rank in year', 'Rank'), MET('County Count Source', 'Count'),
  ], { title: 'Counties with the most outage hours per 1,000 customers, top 15', subtitle: 'Hours per 1,000 use the map colors. MCC in Count marks a modeled customer count. Counties under 1,000 customers and Puerto Rico regions are not ranked', alt: 'The fifteen rankable counties with the most outage hours per 1,000 customers in the picked year.', tooltipPage: PAGE.ttCounty.name },
  { sort: sortBy(Mx('Metrics', 'Outage Hours per 1k Customers')), filters: [inFilter(k + ':elig', 'County Years', 'Ranking eligible', ['true']), topNFilter(k + ':county15', 'Counties', 'FIPS code', 15, { e: 'County Years', p: 'Customer hours per 1k' })],
    bars: [dataBar('Sum(County Years.Customers)')],
    cells: [cellBack(qref('Outage Hours per 1k Customers'), 'Hours per 1k Color'), cellFont(qref('Outage Hours per 1k Customers'), { fx: 'Hours per 1k Text Color' })] }));

  v.push(...footer(k, 'Source DOE EAGLE-I. Hours per 1,000 divide customer-hours by one locked customer count per county (D-021, D-058). Small counties and Puerto Rico regions are not ranked (D-023, D-042). Census 2017 county lines (us-atlas 3.0.1), so Puerto Rico regions, Connecticut planning regions and Chugach, AK are not drawn.'));
  pageVisuals.hardest = v;
  pageFilters.hardest = [legendMetricFilter('hh', 'Outage hours per 1,000 customers')];
  for (const l of legendVisuals) quietSource('hardest', l.name);
  for (const t of [lower48, alaska, hawaii, states, counties]) for (const l of legendVisuals) noFilter('hardest', t, l.name);
}

{
  const k = 'st';
  const v = header(Object.assign(k, pageKeyOf('storms')), { measure: 'Title Storms' }, { text: 'Large outages, a peak of 10,000 or more customers out, by storm type and region. All years unless you pick some' });
  v.push(stripLabel(k + ':lyear', 32, 'Year', 40));
  v.push(chips('storms', k + ':year', [72, STRIP_Y, 312, 48], 'Years', 'Year', { columns: 4, alt: 'Pick any years. None picked means all four.' }));
  v.push(stripLabel(k + ':lregion', 408, 'Region', 56));
  v.push(chips('storms', k + ':region', [464, STRIP_Y, 620, 48], 'States', 'Census region', { columns: 5, sync: 'region', alt: 'Pick any census regions.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] }));
  v.push(resetButton(k, 1104));
  v.push(stormLegend(k));

  const pairs = hex(k + ':pairs');
  v.push(chart(pairs, [32, 152, 1076, 448], 'clusteredBarChart',
    { queryState: { Category: { projections: [Col('Storm Types', 'Storm type name', 'Storm type')] }, Y: { projections: [MET('Median Restoration Hours', 'Median hours until the outage ends'), MET('T90 Hours', 'Median hours until 90% are back')] }, Tooltips: { projections: [MET('Usable Events', 'Usable events'), MET('P90 Restoration Hours', 'p90 hours')] } }, sortDefinition: sortBy(Mx('Metrics', 'Median Restoration Hours')) },
    Object.assign(axisObjects({ grid: true, valShow: true, valTitle: 'Hours' }), { dataPoint: seriesFill([[qref('Median Restoration Hours'), PAIR1], [qref('T90 Hours'), PAIR2]]), labels: [...labelsOn({ precision: 2, units: 1 }), { properties: { show: B(false) }, selector: { metadata: qref('T90 Hours') } }], legend: legend(true) }),
    { title: 'How long large outages last, by storm type', subtitle: 'Labels give the median. The gap to the lighter bar, hours until 90% are back, is the slow tail of the last 10%. Types with 10 or more usable outages', alt: 'For each storm type, median hours until large outages end next to median hours until 90 percent of the peak is back. Hurricanes lead at 178.00 and 111.75 hours.', tooltipPage: PAGE.ttStorm.name },
    [largeOutage(k + ':large1'), measureFilter(k + ':usable1', 'Usable Events', 2, '10L')]));

  const regions = hex(k + ':regions');
  v.push(chart(regions, [1124, 152, 764, 448], 'hundredPercentStackedBarChart',
    { queryState: { Category: { projections: [Col('States', 'Census region', 'Region')] }, Series: { projections: [Col('Storm Types', 'Storm family', 'Storm family')] }, Y: { projections: [MET('Customer Hours Lost', 'Customer-hours')] } } },
    Object.assign(axisObjects({ grid: false, valShow: true }), { dataPoint: familyFills(), labels: [{ properties: { show: B(false) } }], legend: legend(false) }),
    { title: 'What drives large outages in each region', subtitle: 'Share of customer-hours by storm family. Colors follow the storm key above. Most of the Territory\'s thunderstorm share is Hurricane Fiona. NOAA filed no hurricane record for Puerto Rico in 2022, so its outages match Thunderstorm Wind', alt: 'For each census region, the share of large outage customer-hours by storm family. Tropical storms lead in the South, thunderstorms in the Midwest and the Territory and wind in the West, while thunderstorms and snow almost tie in the Northeast. Most of the Territory thunderstorm share is Hurricane Fiona, which NOAA filed as Thunderstorm Wind.', tooltipPage: PAGE.ttStorm.name },
    [largeOutage(k + ':large2'), notBlankFilter(k + ':regionnb2', 'States', 'Census region')]));

  v.push(table(hex(k + ':q4'), [32, 616, 1856, 400], [
    MET('Storm Icon', ' '), Col('Storm Types', 'Storm type name', 'Storm type'), Col('Storm Types', 'Storm family', 'Family'), MET('Events', 'Large outages'), MET('Usable Events', 'Usable'),
    MET('Median Restoration Hours', 'Median hours'), MET('P90 Restoration Hours', 'p90 hours'), MET('T90 Hours', 'Median T90'), MET('P90 T90 Hours', 'p90 T90'),
  ], { title: 'Restoration hours of large outages by storm type', subtitle: 'Bars compare types within a column. T90 runs from the peak until 90% of the peak customers are back', alt: 'How long large outages last by storm type, median and 90th percentile, with and without the slow tail.' },
  { sort: sortBy(Mx('Metrics', 'Median Restoration Hours')), filters: [largeOutage(k + ':large4'), measureFilter(k + ':usable4', 'Usable Events', 2, '10L')],
    bars: [dataBar(qref('Median Restoration Hours')), dataBar(qref('T90 Hours')), dataBar(qref('Events'))] }));

  v.push(...footer(k, 'Source DOE EAGLE-I and NOAA Storm Events. Hours leave out possible frozen feeds and events with empty 2025 slots (D-044, D-103, D-104). T90 as in D-131. Beryl counts as unmatched because NOAA filed no storm for it [1].'));
  pageVisuals.storms = v;
}

{
  const k = 'hl';
  const v = header(Object.assign(k, pageKeyOf('howlong')), { measure: 'Title Expect' }, { text: 'How long did past outages like this one last? Pick a storm, a size and a region. This describes past outages, not a forecast for one outage' });
  v.push(stripLabel(k + ':lfamily', 32, 'Storm', 48));
  v.push(chips('howlong', k + ':family', [80, STRIP_Y, 1112, 48], 'Storm Types', 'Storm family', { columns: 9, oneOrNone: true, alt: 'Pick one storm family, or none for every storm.', filters: [notBlankFilter(k + ':familynb', 'Storm Types', 'Storm family')] }));
  v.push(stripLabel(k + ':lsize', 1216, 'Size', 40));
  v.push(chips('howlong', k + ':size', [1256, STRIP_Y, 632, 48], 'Outage Events', 'Outage size', { columns: 4, oneOrNone: true, alt: 'Pick one outage size, customers out at the peak, or none for every size.' }));
  const row2 = 152;
  v.push(stripLabel(k + ':lregion', 32, 'Region', 56, row2));
  v.push(chips('howlong', k + ':region', [96, row2, 620, 48], 'States', 'Census region', { columns: 5, sync: 'region', alt: 'Pick any census regions. None picked means all.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] }));
  v.push(resetButton(k, 732, row2));
  v.push(textbox(hex(k + ':how'), [856, row2 + 4, 1032, 44], [
    { text: 'Size is customers out at the peak. An outage ends when the county falls back under its event threshold, not when every customer is back. Possible frozen feeds and empty 2025 slots are left out.', size: 10, color: MUTED },
  ], { alt: 'What size and duration mean on this page.' }));

  const cards = [
    ['Expect P10 Text', '1 in 10 ended within', 'The 10th percentile of past durations'],
    ['Expect P50 Text', 'Half ended within', 'The median of past durations'],
    ['Expect P90 Text', '9 in 10 ended within', 'The 90th percentile of past durations'],
    ['Expect T90 Text', 'Half were 90% back within', 'Median hours from the peak until 90% of peak customers were back'],
  ];
  cards.forEach(([m, title, sub], i) => v.push(numberCard(hex(k + ':kpi' + i), [32 + i * 468, 216, 452, 124], m, { title, subtitle: sub, size: 22, alt: `${title}, for the picked past outages, or too few to estimate.` })));
  v.push(textCard(hex(k + ':basis'), [32, 348, 1856, 24], 'Expect Basis', { size: 11, color: MUTED, wrap: false, alt: 'How many usable past outages the cards rest on.' }));

  const spread = hex(k + ':spread');
  v.push(chart(spread, [32, 384, 1076, 632], 'columnChart',
    { queryState: { Category: { projections: [Col('Outage Events', 'Duration band', 'Duration')] }, Y: { projections: [MET('Expect Band Share', 'Share of past outages')] } }, sortDefinition: sortBy(Cx('Outage Events', 'Duration band'), 'Ascending') },
    Object.assign(axisObjects({ grid: false, valShow: false, catType: 'Categorical' }), { dataPoint: [{ properties: { defaultColor: C(SLATE) } }], labels: labelsOn({ precision: 1 }), legend: legend(false) }),
    { title: 'How long the picked outages lasted', subtitle: 'Share of usable past outages in each duration band. Empty when fewer than 30 match', alt: 'Share of the picked usable past outages in each duration band, from under 1 hour to 4 days or more.' }));

  const longest = hex(k + ':longest');
  v.push(table(longest, [1124, 384, 764, 632], [
    MET('Storm Icon', ' '), Col('Counties', 'County'), Col('Counties', 'State abbr', 'State'), Col('Outage Events', 'Event start', 'Start (UTC)'),
    Sum('Outage Events', 'Duration hours', 'Hours'), Sum('Outage Events', 'Peak customers out', 'Peak out'), MET('Flag Icon', '⚠'), Col('Outage Events', 'Event ID'),
  ], { title: 'The 15 longest of these outages', subtitle: 'Usable outages only. Right-click one and pick Drill through to open it in Event detail', alt: 'The fifteen longest usable past outages of the pick, with storm icon, county, start, hours as bars, peak customers out and warning sign.' },
  { sort: sortBy(Ax('Outage Events', 'Duration hours', 0)), size: 11, rowPadding: 6, filters: [inFilter(k + ':nofrozen', 'Outage Events', 'Possible frozen feed', ['false']), columnCompareFilter(k + ':noempty', 'Outage Events', 'Empty hours', 0, '0D'), topNFilter(k + ':top15', 'Outage Events', 'Event ID', 15, { e: 'Outage Events', p: 'Duration hours' })],
    bars: [dataBar('Sum(Outage Events.Duration hours)')], cells: [cellFont(qref('Flag Icon'), WARN)] }));

  v.push(...footer(k, 'Source DOE EAGLE-I and NOAA Storm Events, 2022 to 2025. Usable outages leave out possible frozen feeds and events with empty 2025 slots (D-044, D-103, D-104). A range needs 30 or more past outages (D-161).'));
  pageVisuals.howlong = v;
  // The cards and headline describe the chips only, so clicks in the chart and table change nothing else
  quietSource('howlong', spread);
  quietSource('howlong', longest);
}

{
  const k = 'sn';
  const v = header(Object.assign(k, pageKeyOf('seasons')), { measure: 'Title Seasons' }, { text: 'When in the year each region loses power, and which days did the damage. Four years is a short record, so one storm can own a month' });
  v.push(stripLabel(k + ':lregion', 32, 'Region', 56));
  v.push(chips('seasons', k + ':region', [88, STRIP_Y, 620, 48], 'States', 'Census region', { columns: 5, sync: 'region', alt: 'Pick any census regions. None picked means all.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] }));
  v.push(resetButton(k, 724));
  v.push(stormLegend(k));

  const panels = hex(k + ':panels');
  v.push(chart(panels, [32, 152, 1856, 352], 'columnChart',
    { queryState: {
      Category: { projections: [Col('Dates', 'Month short', 'Month')] },
      Series: { projections: [Col('Storm Types', 'Storm family', 'Storm family')] },
      Y: { projections: [MET('Region Month Share', 'Share of the region')] },
      Rows: { projections: [Col('States', 'Census region', 'Region')] },
    }, sortDefinition: sortBy(Cx('Dates', 'Month short'), 'Ascending') },
    Object.assign(axisObjects({ grid: true, valShow: true, catType: 'Categorical', catSize: 9 }), {
      dataPoint: familyFills(), labels: [{ properties: { show: B(false) } }], legend: legend(false),
      smallMultiplesLayout: [{ properties: { layoutType: S('custom'), rowCount: I(1), columnCount: I(5), gridLineShow: B(false), gridPadding: D(16) } }],
      subheader: [{ properties: { show: B(true), fontSize: D(11), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), alignment: S('left') } }],
    }),
    { title: 'Share of each region\'s customer-hours by month, 2022 to 2025', subtitle: 'Each panel adds to 100%, stacked by storm family. Events that started in Fiona\'s days, September 17 to 30, 2022, hold 85.1% of the Territory\'s September', alt: 'One panel per census region with the share of its customer-hours in each month of the year, stacked by storm family. The South peaks in September, the Northeast in December, the West in January, the Midwest in August and the Territory in September.' },
    [notBlankFilter(k + ':regionnb2', 'States', 'Census region')]));

  v.push(textbox(hex(k + ':calframe'), [32, 520, 1856, 496], [{ text: '' }], { card: true }));
  v.push(textCard(hex(k + ':caltitle'), [30, 532, 1178, 24], 'Title Calendar', { size: 12, font: 'Segoe UI Semibold', color: TEXT, wrap: false, alt: 'What the calendar shows for the picked year and regions, and the worst day.' }));
  v.push(textbox(hex(k + ':calsub'), [48, 558, 1160, 20], [{ text: 'Each cell is one day, colored by the customer-hours of outages that started that day, UTC. Numbers are millions, a dot is under 1 million and 0 is no outage', size: 10, color: MUTED }]));
  v.push(stripLabel(k + ':lyear', 1488, 'Year', 40, 532));
  const sYear = chips('seasons', k + ':year', [1528, 536, 344, 40], 'Years', 'Year', { columns: 4, single: true, selected: '2024L', sync: 'year1', alt: 'Pick the year of the calendar.' });
  v.push(sYear);
  const calendar = hex(k + ':calendar');
  v.push(container(calendar, [40, 588, 1648, 420], {
    visualType: 'pivotTable',
    query: { queryState: { Rows: { projections: [Col('Dates', 'Month short', 'Month')] }, Columns: { projections: [Col('Dates', 'Day of month', 'Day')] }, Values: { projections: [MET('Day Hours Text', 'Millions of customer-hours')] } } },
    objects: {
      columnHeaders: [{ properties: { fontColor: C(MUTED), backColor: C(CARD), fontFamily: S('Segoe UI Semibold'), fontSize: D(9), alignment: S('Center'), autoSizeColumnWidth: B(true), columnAdjustment: S('growToFit') } }],
      rowHeaders: [{ properties: { fontColor: C(TEXT), backColor: C(CARD), fontFamily: S('Segoe UI Semibold'), fontSize: D(9) } }],
      values: [
        { properties: { fontColorPrimary: C(TEXT), backColorPrimary: C(CARD), fontColorSecondary: C(TEXT), backColorSecondary: C(CARD), fontSize: D(9), fontFamily: S('Segoe UI') } },
        cellBack(qref('Day Hours Text'), 'Day Heat Color'),
        cellFont(qref('Day Hours Text'), { fx: 'Day Text Color' }),
      ],
      columnFormatting: [{ properties: { alignment: S('Center') }, selector: { metadata: qref('Day Hours Text') } }],
      subTotals: [{ properties: { rowSubtotals: B(false), columnSubtotals: B(false) } }],
      grid: [{ properties: { gridVertical: B(true), gridVerticalColor: C(CARD), gridHorizontal: B(true), gridHorizontalColor: C(CARD), rowPadding: D(5), outlineColor: C(CARD) } }],
    },
    visualContainerObjects: vco({ card: false, header: false, stylePreset: 'None', pad: 0, alt: 'Calendar of the picked year. Rows are months and columns days 1 to 31. Each cell gives millions of customer-hours of outages that started that day and is colored on the key at its right.' }),
  }));
  const legendVisuals = heatLegend(k + ':heat', [1712, 600, 160, 360], { metric: 'Customer-hours per day', title: 'Customer-hours per day', chartHeight: 280, alt: 'Color key of the calendar, customer-hours per day.' });
  v.push(...legendVisuals);

  v.push(...footer(k, 'Source DOE EAGLE-I and NOAA Storm Events. Customer-hours count on the day each event started, UTC. The panels cover all four years and the calendar the picked year (D-162).'));
  pageVisuals.seasons = v;
  pageFilters.seasons = [legendMetricFilter('sn', 'Customer-hours per day')];
  noFilter('seasons', sYear.name, panels);
  // The calendar title names only the year and regions, so a click in the panels or the calendar changes nothing else
  quietSource('seasons', panels);
  quietSource('seasons', calendar);
  for (const l of legendVisuals) quietSource('seasons', l.name);
}

const EVENT_DEFAULT = '42003-202504292015';
{
  const k = 'ev';
  const v = header(Object.assign(k, pageKeyOf('event')), { measure: 'Title Event' }, { text: 'One county event at a time. Times are UTC' });
  v.push(button(hex(k + ':back'), [32, STRIP_Y + 4, 104, 40], '‹ Back', { type: S('Back') }, 'Go back to the page you came from. In Power BI Desktop hold Ctrl and click.'));
  v.push(textbox(hex(k + ':how'), [152, STRIP_Y + 12, 1300, 28], [{ text: 'Opens on Allegheny, PA in April 2025. Right-click any event in a table, for example Los Angeles in January 2025 on Overview, and pick Drill through to see it here', size: 10, color: MUTED }]));

  const eventCard = (key, pos, field, title, alt, o = {}) => numberCard(hex(key), pos, field, Object.assign({ title, alt, size: 26 }, o));
  v.push(textbox(hex(k + ':whoframe'), [32, 152, 440, 120], [{ text: 'County and event', size: 12, color: TEXT, font: 'Segoe UI Semibold' }], { card: true, pad: 12, padX: 16, alt: 'County, state and event ID of the event.' }));
  v.push(textCard(hex(k + ':county'), [48, 186, 408, 36], 'Event County Line', { size: 20, font: 'Segoe UI Semibold', color: TEXT, wrap: false, alt: 'County and state of the event.' }));
  v.push(textCard(hex(k + ':eventid'), [48, 226, 408, 36], 'Event ID Line', { size: 10, color: MUTED, alt: 'Event ID with its footnote markers.' }));
  v.push(eventCard(k + ':start', [484, 152, 300, 120], Ax('Outage Events', 'Event start', 3), 'Start (UTC)', 'When the event started, in UTC.', { size: 18 }));
  v.push(eventCard(k + ':hours', [796, 152, 212, 120], Ax('Outage Events', 'Duration hours', 0), 'Hours', 'How long the event lasted in hours.'));
  v.push(eventCard(k + ':peak', [1020, 152, 260, 120], Ax('Outage Events', 'Peak customers out', 0), 'Peak customers out', 'Most customers out at once. The peak check says whether it is trusted.'));
  v.push(eventCard(k + ':ch', [1292, 152, 284, 120], 'Customer Hours Lost', 'Customer-hours', 'Customer-hours lost in the event.'));
  // Family colors are too light for text, so the name stays dark and the color goes to the icon
  v.push(container(hex(k + ':storm'), [1588, 152, 300, 120], {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [MET('Event Storm Name', 'NOAA storm')] } } },
    objects: Object.assign(cardDefaults(), {
      value: [{ properties: { fontSize: D(14), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), horizontalAlignment: S('left'), textWrap: B(true), bold: B(false) }, selector: { id: 'default' } }],
      image: [{ properties: { show: B(true), imageType: S('imageUrl'), imageUrl: measureVal('Storm Icon'), position: S('Left'), size: I(28), padding: I(10) }, selector: { id: 'default' } }],
    }),
    visualContainerObjects: vco({ pad: 12, padX: 16, card: true, title: 'NOAA storm', alt: 'The NOAA storm type that explains the event with its storm family icon, or unmatched when NOAA has no record.' }),
  }));

  v.push(textbox(hex(k + ':trustframe'), [32, 288, 520, 442], [
    { text: 'Can these numbers be trusted', size: 12, color: TEXT, font: 'Segoe UI Semibold' },
    { text: 'Hours that shape the event, then each data quality flag. A set flag shows Yes in orange. Flagged events stay in every total', size: 10, color: MUTED },
  ], { card: true, pad: 12, padX: 16, alt: 'Hours to 90 percent back, storm overlap, flat and empty hours, and every data quality flag on the event.' }));
  const trust = [
    [Ax('Outage Events', 'T90 hours', 0), 'Hours to 90% back'],
    [Ax('Outage Events', 'Overlap hours', 0), 'Storm overlap hours'],
    [Ax('Outage Events', 'Flat reading hours', 0), 'Flat reading hours'],
    [Ax('Outage Events', 'Empty hours', 0), 'Empty hours, 2025'],
    [Mx('Metrics', 'Flag Spans Dropout'), 'Feed dropout'],
    [Mx('Metrics', 'Flag Spans Feed Gap'), 'Collection gap'],
    [Mx('Metrics', 'Flag Frozen Feed'), 'Frozen feed'],
    [Mx('Metrics', 'Flag Implausible'), 'Implausible readings'],
    [Mx('Metrics', 'Flag Unverified'), 'Unverified peak [2]'],
  ];
  trust.forEach(([field, label], i) => {
    const flag = !!field.Measure;
    const color = flag
      ? { solid: { color: { expr: { Conditional: {
        Cases: [{ Condition: { Comparison: { ComparisonKind: 2, Left: field, Right: { Literal: { Value: '1L' } } } }, Value: { Literal: { Value: `'${WARN}'` } } }],
        DefaultValue: { Literal: { Value: `'${TEXT}'` } },
      } } } } }
      : C(TEXT);
    const objects = Object.assign(cardDefaults(), {
      value: [{ properties: Object.assign(
        { fontSize: D(18), fontFamily: S('Segoe UI Semibold'), fontColor: color, horizontalAlignment: S('left'), labelDisplayUnits: S('1'), textWrap: B(false) },
        // The Flag measures carry a Yes format, and a flag that is not set is blank
        flag ? { showBlankAs: S('No') } : { showBlankAs: S('None') },
      ), selector: { id: 'default' } }],
    });
    const box = vco({ pad: 8, padX: 12, title: label, titleSize: 9, titleColor: MUTED, titleFont: 'Segoe UI', alt: flag ? `${label}. Yes when the flag is set on the event.` : `${label} of the event.` });
    box.background = [{ properties: { show: B(true), color: C(ROW_ALT), transparency: D(0) } }];
    box.border = [{ properties: { show: B(true), color: C(GRID), radius: D(8), width: D(1) } }];
    v.push(container(hex(k + ':trust' + i), [48 + (i % 3) * 165, 380 + Math.floor(i / 3) * 112, 157, 102], {
      visualType: 'cardVisual',
      query: { queryState: { Data: { projections: [proj(field, label)] } } },
      objects,
      visualContainerObjects: box,
    }));
  });
  v.push(textbox(hex(k + ':reasonframe'), [32, 746, 520, 270], [
    { text: 'Peak check', size: 12, color: TEXT, font: 'Segoe UI Semibold' },
    { text: 'A shared feed jump is a rise that 3 or more counties of one state show at once', size: 10, color: MUTED },
  ], { card: true, pad: 12, padX: 16, alt: 'Whether a feed jump that several counties share sets the peak.' }));
  // The longest reason runs to seven lines. A card value or title stops at three or four, while a table row grows with its text
  v.push(table(hex(k + ':reason'), [36, 790, 512, 222], [MET('Event Peak Check', 'What the check found')],
    { card: false, pad: 6, alt: 'Whether a feed jump that several counties share sets the peak. Marker 2 and the reason when it does.' },
    { wrap: true, banded: false, size: 10, rowPadding: 4, objects: { columnHeaders: [{ properties: { autoSizeColumnWidth: B(false), columnAdjustment: S('growToFit'), fontColor: C(MUTED), backColor: C(CARD), fontFamily: S('Segoe UI Semibold'), fontSize: D(9), wordWrap: B(true) } }] } }));

  v.push(chart(hex(k + ':hist'), [568, 288, 1320, 400], 'columnChart',
    { queryState: { Category: { projections: [Col('Dates', 'Month start', 'Month')] }, Y: { projections: [MET('County Customer Hours All Events', 'Customer-hours')] } } },
    Object.assign(axisObjects({ grid: true, valShow: true }), { dataPoint: fillByMeasure('Event Month Color'), legend: legend(false), labels: [{ properties: { show: B(false) } }] }),
    { title: 'Customer-hours in this county by month, 2022 to 2025', subtitle: 'Teal months hold this event, slate months are the county\'s other outages', alt: 'Monthly customer-hours lost in the county of the event across four years, with the event months in teal.' }));

  v.push(table(hex(k + ':fc'), [568, 704, 900, 312], [
    Col('Forecasts', 'Model name', 'Model'), Col('Forecasts', 'Prediction at', 'Predicted at (UTC)'), Sum('Forecasts', 'Remaining P10', 'p10 hours'), Sum('Forecasts', 'Remaining P50', 'p50 hours'), Sum('Forecasts', 'Remaining P90', 'p90 hours'), Sum('Forecasts', 'Actual remaining hours', 'Actual hours'),
  ], { titleMeasure: 'Title Forecast Range', subtitle: 'Hours still to go, forecast 2 hours into the event. Ridge can overshoot badly on a single event, which is why LightGBM is the main model', alt: 'The 2025 forecast of remaining hours made two hours into the event, by model, next to the actual hours.' },
  { sort: sortBy(Cx('Forecasts', 'Model name'), 'Ascending'), rowPadding: 6 }));

  v.push(textbox(hex(k + ':similarframe'), [1484, 704, 404, 312], [
    { text: 'Against similar outages', size: 12, color: TEXT, font: 'Segoe UI Semibold' },
    { text: 'Usable past outages of the same storm family and size, all years and places', size: 10, color: MUTED },
  ], { card: true, pad: 12, padX: 16, alt: 'How this outage compares with similar past outages.' }));
  v.push(textCard(hex(k + ':similar'), [1500, 780, 372, 52], 'Similar Outages Ended Sooner', { size: 30, font: 'Segoe UI Semibold', color: TEXT, wrap: false, blank: ' ', alt: 'Share of similar usable past outages that ended sooner than this one.' }));
  // A card value stops at two lines here and a title at three, which holds the longest comparison
  v.push(container(hex(k + ':similartext'), [1500, 836, 372, 112], {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [MET('Similar Outages Text', 'Comparison')] } } },
    objects: Object.assign(cardDefaults(), { value: [{ properties: { show: B(false), fontSize: D(8), transparency: D(100) }, selector: { id: 'default' } }] }),
    visualContainerObjects: vco({ pad: 0, titleMeasure: 'Similar Outages Text', titleFont: 'Segoe UI', titleSize: 11, alt: 'The comparison in words, or why the outage is not compared.' }),
  }));
  v.push(textbox(hex(k + ':similarhow'), [1500, 952, 372, 52], [
    { text: 'An outage ends when the county falls back under its event threshold. Possible frozen feeds and empty 2025 slots are left out.', size: 9, color: FOOT },
  ], { alt: 'How the comparison counts outages.' }));

  v.push(...footer(k, 'Source DOE EAGLE-I. Customer-hours cap each reading at the county customers (D-024). An unverified event stays in every total, but its peak is not trusted (D-141, D-148). Similar outages need 30 or more peers (D-163).'));
  pageFilters.event = [inFilter('ev:drill', 'Outage Events', 'Event ID', [`'${EVENT_DEFAULT}'`], 'Drillthrough')];
  pageVisuals.event = v;
}

{
  const k = 'ut';
  const v = header(Object.assign(k, pageKeyOf('utilities')), { measure: 'Title Utilities' }, { text: 'EIA-861 reliability that utilities report themselves, against peers of the same year, standard and size band' });
  v.push(stripLabel(k + ':lyear', 32, 'Year', 40));
  const sYear = chips('utilities', k + ':year', [72, STRIP_Y, 312, 48], 'Years', 'Year', { columns: 4, single: true, selected: '2025L', alt: 'Pick one year.' });
  v.push(sYear);
  v.push(stripLabel(k + ':lregion', 408, 'Region', 56));
  v.push(chips('utilities', k + ':region', [464, STRIP_Y, 620, 48], 'States', 'Census region', { columns: 5, sync: 'region', alt: 'Pick any census regions.', filters: [notBlankFilter(k + ':regionnb', 'States', 'Census region')] }));
  v.push(stripLabel(k + ':lband', 1104, 'Size', 40));
  v.push(chips('utilities', k + ':band', [1144, STRIP_Y, 600, 48], 'Utility Reliability', 'Size band', { columns: 4, alt: 'Pick any utility size bands, smallest to largest.', filters: [notBlankFilter(k + ':bandnb', 'Utility Reliability', 'Size band')] }));
  v.push(resetButton(k, 1768));
  v.push(textbox(hex(k + ':words'), [32, 152, 1856, 32], [{ text: [
    { text: 'SAIDI ', bold: true, color: TEXT },
    { text: 'is the average minutes a customer went without power in the year. ' },
    { text: 'Major event days ', bold: true, color: TEXT },
    { text: 'are the worst storm days a utility may leave out. A ratio of 2 means twice the peer median.' },
  ], size: 11, color: MUTED }], { alt: 'Plain words for SAIDI and major event days.' }));

  v.push(chart(hex(k + ':pairs'), [32, 196, 1232, 500], 'clusteredBarChart',
    { queryState: {
      Category: { projections: [Col('Utility Reliability', 'Utility and state', 'Utility')] },
      Y: { projections: [MET('Utility SAIDI vs Peer Median', 'With major event days'), MET('Utility SAIDI vs Peer Median without MED', 'Without major event days')] },
    }, sortDefinition: sortBy(Mx('Metrics', 'Utility SAIDI vs Peer Median')) },
    (() => { const a = axisObjects({ grid: false, valShow: false }); a.categoryAxis[0].properties.maxMarginFactor = I(40); return Object.assign(a, { dataPoint: seriesFill([[qref('Utility SAIDI vs Peer Median'), PAIR1], [qref('Utility SAIDI vs Peer Median without MED'), PAIR2]]), labels: [{ properties: Object.assign(labelsOn({ precision: 2, units: 1 })[0].properties, { enableBackground: B(true) }) }, { properties: { show: B(false) }, selector: { metadata: qref('Utility SAIDI vs Peer Median without MED') } }], legend: legend(true), y1AxisReferenceLine: [{ properties: Object.assign({}, refLine(2, MUTED, 'Twice the peer median')[0].properties, { dataLabelShow: B(false) }), selector: { id: '1' } }] }); })(),
    { title: 'The 12 large utilities furthest above their peer median SAIDI', subtitle: '100,000 or more customers and more than twice the peer median, worst first. A utility that reports in several states gets one bar per state. Labels give the dark bar, hover for the light one. The dashed line is twice the peer median', alt: 'SAIDI against the peer median for utilities with 100,000 or more customers that run more than twice their peers, with and without major event days, one bar per utility and state. Great Lakes Energy Coop in Michigan leads in 2025 at 24.02, 3.22 without major event days.' },
    [columnCompareFilter(k + ':big', 'Utility Reliability', 'Customers', 2, '100000L'), measureFilter(k + ':above2', 'Utility SAIDI vs Peer Median', 1, '2D'), topNFilter(k + ':worst12', 'Utility Reliability', 'Utility and state', 12, { measure: 'Utility SAIDI vs Peer Median' })]));

  const share = hex(k + ':share');
  v.push(chart(share, [1280, 196, 608, 500], 'clusteredColumnChart',
    { queryState: { Category: { projections: [Col('Years', 'Year')] }, Y: { projections: [MET('Share Above Twice Peer Median', 'With major event days'), MET('Share Above Twice Peer Median without MED', 'Without major event days')] } } },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: seriesFill([[qref('Share Above Twice Peer Median'), PAIR1], [qref('Share Above Twice Peer Median without MED'), PAIR2]]), labels: labelsOn({ precision: 1 }), legend: legend(true) }),
    { title: 'Share of utilities more than twice their peer median', subtitle: 'All years and size bands. About one utility in five trails its peers even without storm days', alt: 'Share of utilities more than twice their peer median SAIDI by year, with and without major event days. 25.9 to 27.8 percent with them, 19.2 to 21.3 percent without.' }));

  const tableName = hex(k + ':table');
  v.push(table(tableName, [32, 712, 1636, 304], [
    Col('Utility Reliability', 'Utility and state', 'Utility'), Col('Utility Reliability', 'Reporting standard', 'Standard'), Col('Utility Reliability', 'Size band', 'Size band'),
    Sum('Utility Reliability', 'Customers', 'Customers'), Sum('Utility Reliability', 'SAIDI with MED', 'SAIDI with MED'), MET('Utility SAIDI vs Peer Median', 'Times peer median'),
    Sum('Utility Reliability', 'SAIDI without MED', 'SAIDI without MED'), MET('Utility SAIDI vs Peer Median without MED', 'Times peer median without MED'),
  ], { title: 'Every utility against its peers', subtitle: 'Ratio cells use the key on the right. Peers share the year, standard and size band, with at least five peers. Bars compare customers', alt: 'Utilities, named with their state as on the chart above, with their SAIDI against the median of their peers, with and without major event days, worst first.' },
  { sort: sortBy(Mx('Metrics', 'Utility SAIDI vs Peer Median')), filters: [measureFilter(k + ':ratio', 'Utility SAIDI vs Peer Median', 2, '0D')],
    bars: [dataBar('Sum(Utility Reliability.Customers)')],
    cells: [cellBack(qref('Utility SAIDI vs Peer Median'), 'Utility Ratio Color'), cellBack(qref('Utility SAIDI vs Peer Median without MED'), 'Utility Ratio Color without MED')] }));
  const ratioLegend = heatLegend(k + ':heat', [1700, 724, 172, 280], { metric: 'Times peer SAIDI', title: 'Times peer median', frame: true, chartHeight: 160, alt: 'Color key of the ratio cells in the utility table.' });
  v.push(...ratioLegend);

  v.push(...footer(k, 'Source EIA-861, which utilities report themselves. EAGLE-I is county-level, so it cannot rank utilities (D-063, D-074).'));
  noFilter('utilities', sYear.name, share);
  pageVisuals.utilities = v;
  pageFilters.utilities = [legendMetricFilter('ut', 'Times peer SAIDI')];
  for (const l of ratioLegend) quietSource('utilities', l.name);
  for (const t of v) if (t.visual.query && !ratioLegend.includes(t)) noFilter('utilities', t.name, ratioLegend[2].name);
}

{
  const k = 'fc';
  const v = header(Object.assign(k, pageKeyOf('forecast')), { measure: 'Title Forecast' }, { text: 'How long will this outage last? Forecasts made 2 hours into each clean 2025 outage. Trained on 2022 and 2023, calibrated on 2024' });
  v.push(stripLabel(k + ':lmodel', 32, 'Model', 48));
  const sModel = chips('forecast', k + ':model', [80, STRIP_Y, 640, 48], 'Forecasts', 'Model name', { columns: 5, single: true, selected: "'LightGBM'", alt: 'Pick the forecast model.' });
  v.push(sModel);
  v.push(stripLabel(k + ':ltarget', 744, 'Predicts', 64));
  v.push(chips('forecast', k + ':target', [808, STRIP_Y, 320, 48], 'Forecast Target', 'Target', { columns: 2, single: true, selected: "'Remaining hours'", alt: 'Pick what the forecast predicts.' }));
  v.push(resetButton(k, 1152));

  v.push(container(hex(k + ':kpi1'), [32, 152, 452, 120], {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [MET('Forecast p90 Coverage', 'Calibrated per storm type'), MET('Forecast p90 Coverage One Shift', 'One calibration for all')] } } },
    objects: Object.assign(cardDefaults(), {
      value: [{ properties: { fontSize: D(20), fontFamily: S('Segoe UI Semibold'), fontColor: C(TEXT), horizontalAlignment: S('left'), labelDisplayUnits: S('1') }, selector: { id: 'default' } }],
      label: [{ properties: { show: B(true), fontSize: D(10), fontColor: C(MUTED), horizontalAlignment: S('left'), position: S('belowValue') }, selector: { id: 'default' } }],
    }),
    visualContainerObjects: vco({ pad: 8, padX: 16, card: true, title: 'Outages back by the p90, target 90%', alt: 'Share of outages whose real hours came at or under the p90 forecast, with each storm type calibrated on its own and with one calibration for all. The target is 90 percent.' }),
  }));
  v.push(numberCard(hex(k + ':kpi2'), [500, 152, 452, 120], 'Forecast Median Error', { title: 'Median miss in hours', subtitle: 'Gap between the p50 forecast and what happened', alt: 'Median gap in hours between the middle forecast and the actual hours.' }));
  v.push(numberCard(hex(k + ':kpi3'), [968, 152, 452, 120], 'Forecast Mean Log Error', { title: 'Mean log error', subtitle: 'The error the models are tuned on. Lower is better', alt: 'Mean gap between the logs of the p50 forecast and the actual hours.' }));
  v.push(numberCard(hex(k + ':kpi4'), [1436, 152, 452, 120], 'Forecast Events', { title: 'Outages scored', subtitle: 'Still out 2 hours in, with a county customer count', alt: 'Number of 2025 outages scored.' }));
  v.push(textCard(hex(k + ':words'), [32, 288, 1856, 40], 'Forecast Range Words', { size: 11, color: TEXT, card: true, pad: 8, padX: 16, alt: 'Plain words for the p10, p50 and p90 forecasts.' }));

  v.push(chart(hex(k + ':storm'), [32, 344, 1076, 400], 'lineChart',
    { queryState: { Category: { projections: [Col('Forecasts', 'Storm type so far', 'Storm type so far')] }, Y: { projections: [MET('Forecast p90 Coverage', 'Own calibration per storm type'), MET('Forecast p90 Coverage One Shift', 'One calibration for all')] }, Tooltips: { projections: [MET('Forecast Events', 'Outages')] } }, sortDefinition: sortBy(Mx('Metrics', 'Forecast Events')) },
    Object.assign(axisObjects({ grid: true, valShow: true, valStart: 0.84, valEnd: 0.98, catSize: 9 }), { dataPoint: seriesFill([[qref('Forecast p90 Coverage'), PAIR1], [qref('Forecast p90 Coverage One Shift'), PAIR2]]), lineStyles: [{ properties: { strokeShow: B(false), showMarker: B(true), markerSize: D(9), markerShape: S('circle') } }], labels: [
      ...labelsOn({ precision: 1 }),
      { properties: { labelPosition: S('Above'), color: C(PAIR1) }, selector: { metadata: qref('Forecast p90 Coverage') } },
      { properties: { show: B(false) }, selector: { metadata: qref('Forecast p90 Coverage One Shift') } },
    ], legend: legend(true), y1AxisReferenceLine: refLine(0.9, ACCENT, '90% target') }),
    { title: 'Does the p90 hold in the storms that matter', subtitle: 'Labels give the dark dots. Hover a light dot for its value. Storm types with 100 or more test outages, most first. Heavy Snow is under 90% but its 95% interval includes 90%', alt: 'p90 coverage by storm type with each storm type calibrated on its own and with one calibration for all, against the 90 percent target line.' },
    [measureFilter(k + ':min100', 'Forecast Events', 2, '100L'), notInFilter(k + ':nonone', 'Forecasts', 'Storm type so far', ["'none'"])]));

  const gridName = hex(k + ':grid');
  v.push(container(gridName, [1124, 344, 588, 400], {
    visualType: 'pivotTable',
    query: { queryState: { Rows: { projections: [Col('Forecast Band', 'Forecast band', 'p50 forecast')] }, Columns: { projections: [Col('Actual Band', 'Actual band', 'Actual')] }, Values: { projections: [MET('Forecast Grid Count', 'Outages')] } } },
    objects: {
      columnHeaders: [{ properties: { fontColor: C(MUTED), backColor: C(CARD), fontFamily: S('Segoe UI Semibold'), fontSize: D(9), wordWrap: B(true), autoSizeColumnWidth: B(true), columnAdjustment: S('growToFit') } }],
      rowHeaders: [{ properties: { fontColor: C(TEXT), backColor: C(CARD), fontSize: D(9) } }],
      values: [
        { properties: { fontColorPrimary: C(TEXT), backColorPrimary: C(CARD), fontColorSecondary: C(TEXT), backColorSecondary: C(CARD), fontSize: D(10), fontFamily: S('Segoe UI') } },
        cellBack(qref('Forecast Grid Count'), 'Forecast Grid Color'),
        cellFontRule(qref('Forecast Grid Count'), 'Forecast Grid Share', 2, '0.3D', CARD, TEXT),
      ],
      subTotals: [{ properties: { rowSubtotals: B(false), columnSubtotals: B(false) } }],
      grid: [{ properties: { gridVertical: B(true), gridVerticalColor: C(CARD), gridHorizontal: B(true), gridHorizontalColor: C(CARD), rowPadding: D(6), outlineColor: C(GRID) } }],
    },
    visualContainerObjects: vco({ card: true, header: true, stylePreset: 'None', title: 'Forecast band against what happened', subtitle: 'Each row is one p50 band and its cells are shaded by their share of the row. The diagonal is about right, cells right of it ran longer', alt: 'Calibration grid. Rows are bands of the p50 forecast and columns are bands of the actual hours, from under 1 hour to 48 hours or more. Each cell counts outages and is shaded by its share of the row.' }),
  }));
  const gridLegend = heatLegend(k + ':heat', [1744, 356, 128, 376], { metric: 'Share of forecast row', title: 'Share of the row', frame: true, chartHeight: 160, alt: 'Color key of the calibration grid, by share of the row.' });
  v.push(...gridLegend);

  const modelTable = hex(k + ':models');
  v.push(table(modelTable, [32, 760, 1076, 256], [
    Col('Forecasts', 'Model name', 'Model'), MET('Forecast Events', 'Outages'), MET('Forecast Median Error', 'Median miss hours'), MET('Forecast Mean Log Error', 'Mean log error'), MET('Forecast p90 Coverage', 'p90 coverage'), MET('Forecast p90 Coverage One Shift', 'p90 coverage, one shift'),
  ], { title: 'Every model on the same outages', subtitle: 'For the picked target. Shorter bars are better. The baseline repeats the county\'s past hours', alt: 'All five models on clean 2025 outages with median miss, mean log error and p90 coverage.' },
  { sort: sortBy(Mx('Metrics', 'Forecast Mean Log Error'), 'Ascending'), bars: [dataBar(qref('Forecast Median Error')), dataBar(qref('Forecast Mean Log Error'))] }));

  v.push(chart(hex(k + ':imp'), [1124, 760, 764, 256], 'barChart',
    { queryState: { Category: { projections: [Col('Forecast Importance', 'Feature')] }, Y: { projections: [MET('Forecast Importance Rise', 'Log error rise')] } }, sortDefinition: sortBy(Mx('Metrics', 'Forecast Importance Rise')) },
    Object.assign(axisObjects({ grid: false, valShow: false }), { dataPoint: [{ properties: { defaultColor: C(SLATE) } }], labels: labelsOn({ precision: 4 }), legend: legend(false) }),
    { title: 'What LightGBM relies on most', subtitle: 'LightGBM only, for the picked target. Growth in log error when the input is shuffled', alt: 'Inputs ranked by how much the LightGBM error grows when each is shuffled.' }));

  v.push(...footer(k, 'Coverage counts clean outages, without possible frozen feeds or empty slots (D-136). Storm types with fewer than 100 calibration outages use the shift of all outages (D-140). Heavy Snow interval in D-147. Model card docs/model_card_restoration.md.'));
  noFilter('forecast', sModel.name, modelTable);
  pageFilters.forecast = [inFilter('fc:clean', 'Forecasts', 'Is suspect', ['false']), legendMetricFilter('fc', 'Share of forecast row')];
  pageVisuals.forecast = v;
  for (const l of gridLegend) quietSource('forecast', l.name);
  noFilter('forecast', gridName, gridLegend[2].name);
}

{
  const k = 'eq';
  const v = header(Object.assign(k, pageKeyOf('equity')), { measure: 'Title Equity' }, { text: 'Do more vulnerable counties wait longer for power? Fixed results over all years and all states' });
  v.push(textbox(hex(k + ':words'), [32, STRIP_Y + 8, 1856, 40], [{ text: [
    { text: 'SVI ', bold: true, color: TEXT },
    { text: 'is the CDC Social Vulnerability Index. It ranks counties by how hard a disaster would hit the people there, from income, age, disability, language, housing and transport. Quartile 4 is the most vulnerable quarter.' },
  ], size: 11, color: MUTED }], { alt: 'Plain words for the Social Vulnerability Index.' }));
  v.push(textbox(hex(k + ':thesis'), [32, 152, 1856, 84], [
    { text: 'I find no consistent link. By customers out at peak, the most vulnerable quartile restores at 0.95 times the least vulnerable, with a 95% interval of 0.88 to 1.00.', size: 14, color: TEXT, font: 'Segoe UI Semibold' },
    { text: 'By the share of the county out, it is 1.06 times (0.95 to 1.12). The two views point in opposite directions, and each interval includes no difference or sits at its edge.', size: 12, color: MUTED },
  ], { card: true, pad: 14, padX: 20, alt: 'The equity question has a null result. 0.95 times by size and 1.06 times by share, both intervals include or touch no difference.' }));
  const intervalChart = (key, pos, view, title, subtitle, alt) => chart(hex(key), pos, 'lineChart',
    { queryState: {
      Category: { projections: [Col('SVI Restoration', 'SVI quartile', 'SVI quartile, 1 least vulnerable')] },
      Y: { projections: [Sum('SVI Restoration', 'Longer high', '95% high'), Sum('SVI Restoration', 'Longer %', 'Longer than typical %'), Sum('SVI Restoration', 'Longer low', '95% low')] },
    } },
    Object.assign(axisObjects({ grid: true, valStart: 44, valEnd: 54, catTitle: 'SVI quartile, 1 least vulnerable' }), {
      dataPoint: seriesFill([['Sum(SVI Restoration.Longer high)', PAIR2], ['Sum(SVI Restoration.Longer %)', PAIR1], ['Sum(SVI Restoration.Longer low)', PAIR2]]),
      lineStyles: [
        { properties: { lineChartType: S('linear') } },
        { properties: { strokeWidth: D(1), lineStyle: S('dashed'), showMarker: B(false) }, selector: { metadata: 'Sum(SVI Restoration.Longer high)' } },
        { properties: { strokeWidth: D(3), showMarker: B(true), markerSize: D(7) }, selector: { metadata: 'Sum(SVI Restoration.Longer %)' } },
        { properties: { strokeWidth: D(1), lineStyle: S('dashed'), showMarker: B(false) }, selector: { metadata: 'Sum(SVI Restoration.Longer low)' } },
      ],
      labels: [{ properties: { show: B(false) } }],
      legend: legend(true),
      y1AxisReferenceLine: refLine(50, MUTED, 'No link at 50%', 'dotted'),
    }),
    { title, subtitle, alt },
    [inFilter(key + ':part', 'SVI Restoration', 'Part', ["'quartile'"]), inFilter(key + ':view', 'SVI Restoration', 'View', [`'${view}'`])]);
  v.push(intervalChart(k + ':size', [32, 252, 532, 420], 'size', 'Longer than typical, by customers out', 'Size as customers out at peak. Dashed lines are the 95% interval', 'By customers out at peak, the share of outages longer than typical sits near 50 percent in every SVI quartile, with 95 percent intervals.'));
  v.push(intervalChart(k + ':share', [580, 252, 528, 420], 'share', 'Longer than typical, by share of county out', 'Size as share of county out. Dashed lines are the 95% interval', 'By share of the county out, the share of outages longer than typical sits near 50 percent in every SVI quartile, with 95 percent intervals.'));

  v.push(table(hex(k + ':contrast'), [1124, 252, 764, 236], [
    Col('SVI Restoration', 'View'), Sum('SVI Restoration', 'Events', 'Outages'), Sum('SVI Restoration', 'Strata', 'Groups'),
    Sum('SVI Restoration', 'Q4 vs Q1', 'Most vs least vulnerable'), Sum('SVI Restoration', 'Q4 vs Q1 low', '95% low'), Sum('SVI Restoration', 'Q4 vs Q1 high', '95% high'),
    Sum('SVI Restoration', 'Longer gap', 'Longer gap, points'), Sum('SVI Restoration', 'Longer gap low', 'Gap low'), Sum('SVI Restoration', 'Longer gap high', 'Gap high'),
  ], { title: 'Most vulnerable quartile against the least', subtitle: 'A ratio of 1 means no difference. Both intervals include 1 or sit at it', alt: 'The most vulnerable SVI quartile against the least for both views, with 95 percent intervals that include no difference.' },
  { filters: [inFilter(k + ':pc', 'SVI Restoration', 'Part', ["'contrast'"])], rowPadding: 8, size: 13, headerSize: 10, wrap: true }));
  v.push(textbox(hex(k + ':reading'), [1124, 504, 764, 168], [
    { text: 'How to read this', size: 12, color: TEXT, font: 'Segoe UI Semibold' },
    { text: 'Each outage\'s hours are divided by the median of outages with the same storm type and size, so every group sits on one scale. If vulnerability made no difference, about half of the outages in each quartile would run longer than that median, the dotted 50% line. The table above compares the median of that ratio in the most vulnerable quartile with the least, so 1 means no difference. The intervals resample whole counties, since outages in one county share a utility and a feed.', size: 10, color: MUTED },
  ], { card: true, pad: 12, padX: 16, alt: 'How to read the equity charts and the contrast table.' }));

  v.push(table(hex(k + ':strata'), [32, 688, 1856, 328], [
    Col('SVI Restoration', 'Storm type'), Col('SVI Restoration', 'Size', 'Customers out'), Sum('SVI Restoration', 'Events', 'Outages'),
    Sum('SVI Restoration', 'Q1 median hours', 'Quartile 1 median hours'), Sum('SVI Restoration', 'Q2 median hours', 'Quartile 2'), Sum('SVI Restoration', 'Q3 median hours', 'Quartile 3'), Sum('SVI Restoration', 'Q4 median hours', 'Quartile 4 median hours'),
  ], { title: 'Median hours by quartile in the largest groups', subtitle: 'Bars compare quartiles on one scale per column. Single groups can mislead. High Wind of 1,000 to 9,999 out differs by place more than by vulnerability', alt: 'Median outage hours by SVI quartile in the eight largest groups of storm type and size.' },
  { sort: sortBy(Ax('SVI Restoration', 'Events', 0)), filters: [inFilter(k + ':ps', 'SVI Restoration', 'Part', ["'strata'"])],
    bars: ['Q1', 'Q2', 'Q3', 'Q4'].map(q => dataBar(`Sum(SVI Restoration.${q} median hours)`)) }));

  v.push(...footer(k, 'CDC/ATSDR SVI 2022 by county (D-121, D-127). SVI has no rank for 12 rankable counties, the old Connecticut counties, the Virgin Islands and Valdez-Cordova. An association across counties, not a cause.'));
  pageVisuals.equity = v;
}

{
  const k = 'dq';
  const v = header(Object.assign(k, pageKeyOf('quality')), { measure: 'Title Quality' }, { text: 'Every number covers all years and all states. Checks run after each layer and stop the pipeline when one fails' });
  v.push(textCard(hex(k + ':words'), [32, STRIP_Y + 12, 1856, 28], 'Subtitle Quality', { size: 11, color: MUTED, wrap: false, alt: 'When the latest gate run ran and how many checks each layer has.' }));
  v.push(numberCard(hex(k + ':kpi1'), [32, 152, 452, 120], 'Checks Passed Text', { title: '✓ Checks with limits passed', subtitle: 'Latest gate run of each layer', color: '#1A7F37', alt: 'Quality checks with limits that passed in the latest run.' }));
  v.push(numberCard(hex(k + ':kpi2'), [500, 152, 452, 120], Ax('Year Totals', 'Counties with denominator', 4), { dn: 'Counties', title: 'Counties in the fixed cohort', subtitle: 'They report every year, so only they compare years', alt: 'Counties that report in every study year.', filters: [inFilter(k + ':cohortset', 'Year Totals', 'County set', ["'fixed_cohort'"])] }));
  v.push(numberCard(hex(k + ':kpi3'), [968, 152, 452, 120], 'Events Frozen Feed', { title: '⚠ Possible frozen feeds', subtitle: 'One reading repeated for 24+ hours. Left out of hours', color: WARN, alt: 'Events whose feed repeated one reading for more than 24 hours.' }));
  v.push(numberCard(hex(k + ':kpi4'), [1436, 152, 452, 120], 'Events Unverified', { title: '⚠ Unverified events [2]', subtitle: 'Peak set by a shared feed jump. Kept in every total', color: WARN, alt: 'Events kept in the data but marked unverified.' }));

  v.push(chart(hex(k + ':cov'), [32, 288, 920, 360], 'clusteredColumnChart',
    { queryState: { Category: { projections: [Col('Years', 'Year')] }, Y: { projections: [MET('Counties Every County', 'Every county'), MET('Counties Fixed Cohort', 'Fixed cohort')] } } },
    Object.assign(axisObjects({ grid: false, valShow: false }), {
      dataPoint: seriesFill([[qref('Counties Every County'), SLATE], [qref('Counties Fixed Cohort'), ACCENT]]),
      labels: labelsOn({ precision: 0, units: 1 }), legend: legend(true),
    }),
    { title: 'Counties with a customer count each year', subtitle: 'Every county with a customer count against the 3,001 that report every year. Only the cohort compares years', alt: 'Counties reporting each year, all counties against the fixed cohort. 3,049, 3,051, 3,053 and 3,028 against 3,001.' }));

  const flagMeasures = [['Events Spans Dropout', 'Feed dropout'], ['Events Spans Feed Gap', 'Collection gap'], ['Events Frozen Feed', 'Frozen feed'], ['Events Implausible', 'Implausible'], ['Events Empty Slots', 'Empty slots (2025 data)'], ['Events Unverified', 'Unverified [2]']];
  v.push(container(hex(k + ':flagtable'), [968, 288, 920, 360], {
    visualType: 'pivotTable',
    query: { queryState: {
      Rows: { projections: [Col('Years', 'Year', 'Start year')] },
      Values: { projections: flagMeasures.map(([m, dn]) => MET(m, dn)) },
    } },
    objects: {
      columnHeaders: [{ properties: { fontColor: C(MUTED), backColor: C(CARD), fontFamily: S('Segoe UI Semibold'), fontSize: D(10), wordWrap: B(true), autoSizeColumnWidth: B(true), columnAdjustment: S('growToFit') } }],
      rowHeaders: [{ properties: { fontColor: C(TEXT), backColor: C(CARD), fontSize: D(10) } }],
      values: [{ properties: { fontColorPrimary: C(TEXT), backColorPrimary: C(CARD), fontColorSecondary: C(TEXT), backColorSecondary: C(ROW_ALT), fontSize: D(10), fontFamily: S('Segoe UI') } }],
      columnFormatting: flagMeasures.map(([m]) => dataBar(qref(m))),
      subTotals: [{ properties: { rowSubtotals: B(true), columnSubtotals: B(false) } }],
      grid: [{ properties: { gridVertical: B(false), gridHorizontal: B(true), gridHorizontalColor: C(GRID), rowPadding: D(12), outlineColor: C(GRID) } }],
    },
    visualContainerObjects: vco({ card: true, header: true, stylePreset: 'None', title: 'Events carrying each data quality flag, by start year', subtitle: 'Flagged events stay in every total. Hours leave out frozen feeds and empty slots. Bars compare years within a flag', alt: 'Events per start year that carry each data quality flag, with a total row.' }),
  }));

  v.push(table(hex(k + ':checks'), [32, 664, 1856, 304], [
    MET('Check Status Icon', 'Result'), Col('Quality Checks', 'Layer'), Col('Quality Checks', 'Check type', 'Type'), Col('Quality Checks', 'Check name', 'Check'), Col('Quality Checks', 'Table name', 'Table'), Col('Quality Checks', 'Year'),
    Sum('Quality Checks', 'Value', 'Value'), Sum('Quality Checks', 'Min value', 'Min'), Sum('Quality Checks', 'Max value', 'Max'), Col('Quality Checks', 'Description'),
  ], { title: 'Every check with limits in the latest run', subtitle: 'Footnote counts with no limits are not listed', alt: 'Every quality check with limits from the latest run, with its result, value and limits.' },
  { filters: [notBlankFilter(k + ':passed', 'Quality Checks', 'Passed')], cells: [cellFont(qref('Check Status Icon'), { fx: 'Check Status Color' })] }));

  v.push(textbox(hex(k + ':caveat'), [32, 976, 1856, 40], [
    { text: 'A plateau rule skips feed jumps that 3 or more counties of one state share in the same slots (D-148). It misses a shorter Southern California jump on 2025-01-09 and two northern Indiana clusters in September 2024, which stay in the data. Six events whose peak such a jump sets are unverified (D-141).', size: 9, color: FOOT },
  ], { alt: 'Known misses of the plateau rule.' }));

  v.push(...footer(k, 'Source the latest gate run of each layer in gold_quality_results (D-085). Frozen feeds D-044, unverified D-141. Coverage grew over the years, so only the fixed cohort compares years (D-108). 2025 empty readings add time but no customer-hours (D-103, D-104).'));
  pageVisuals.quality = v;
}

// Tooltip pages
const tipCard = (name, pos, field, dn, size, color, o = {}) => container(name, pos, {
  visualType: 'cardVisual',
  query: { queryState: { Data: { projections: [proj(field, dn)] } } },
  objects: Object.assign(cardDefaults(), {
    value: [{ properties: { fontSize: D(size), fontFamily: S('Segoe UI Semibold'), fontColor: color && color.fx ? FX(color.fx) : C(color), horizontalAlignment: S('left'), textWrap: B(true), labelDisplayUnits: S('1') }, selector: { id: 'default' } }],
    label: [{ properties: { show: B(!!o.label), fontSize: D(9), fontColor: C(MUTED), horizontalAlignment: S('left'), position: S('belowValue') }, selector: { id: 'default' } }],
  }),
  visualContainerObjects: vco({ pad: 0, alt: o.alt || dn }),
});
const tipTrend = (name, pos, measure, title, alt) => chart(name, pos, 'columnChart',
  { queryState: { Category: { projections: [Col('Trend Years', 'Year')] }, Y: { projections: [MET(measure, title)] } } },
  Object.assign(axisObjects({ grid: false, valShow: false, catType: 'Categorical' }), { dataPoint: fillByMeasure('Accent Year Color'), labels: labelsOn({ units: 1, precision: 0 }), legend: legend(false) }),
  { card: false, pad: 4, title, alt, header: false });
{
  const k = 'tc';
  pageVisuals.ttCounty = [
    tipCard(hex(k + ':county'), [16, 12, 300, 28], Ax('Counties', 'Map location', 3), 'County', 12, TEXT),
    tipCard(hex(k + ':state'), [324, 12, 140, 28], Ax('Counties', 'State', 3), 'State', 12, MUTED),
    tipCard(hex(k + ':hours'), [16, 48, 220, 56], Mx('Metrics', 'Outage Hours per 1k Customers'), 'Hours per 1,000 customers', 18, TEXT, { label: true }),
    tipCard(hex(k + ':events'), [244, 48, 220, 56], Mx('Metrics', 'Events'), 'Events', 18, TEXT, { label: true }),
    tipTrend(hex(k + ':years'), [16, 112, 448, 146], 'Trend Hours per 1k', 'Hours per 1,000 customers by year', 'The county\'s outage hours per 1,000 customers in each study year. The picked year is teal.'),
  ];
}
{
  const k = 'ts';
  pageVisuals.ttState = [
    tipCard(hex(k + ':state'), [16, 12, 448, 28], Ax('States', 'State', 3), 'State', 13, TEXT),
    tipCard(hex(k + ':metric'), [16, 48, 448, 34], Mx('Metrics', 'Map Metric Value'), 'Value', 18, TEXT),
    textCard(hex(k + ':metricname'), [16, 84, 448, 20], 'Map Metric Label', { size: 9, color: MUTED, alt: 'The metric the value shows, the one picked in the metric chips.' }),
    tipTrend(hex(k + ':years'), [16, 112, 448, 146], 'Trend Hours per 1k', 'Hours per 1,000 customers by year', 'The state\'s outage hours per 1,000 customers in each study year. The picked year is teal.'),
  ];
}
{
  const k = 'tm';
  pageVisuals.ttStorm = [
    tipCard(hex(k + ':type'), [16, 12, 448, 28], Ax('Storm Types', 'Storm type name', 3), 'Storm type', 13, TEXT),
    tipCard(hex(k + ':family'), [16, 40, 448, 22], Ax('Storm Types', 'Storm family', 3), 'Storm family', 10, MUTED),
    tipCard(hex(k + ':events'), [16, 68, 220, 52], Mx('Metrics', 'Events'), 'Outages', 16, TEXT, { label: true }),
    tipCard(hex(k + ':median'), [244, 68, 220, 52], Mx('Metrics', 'Median Restoration Hours'), 'Median hours', 16, TEXT, { label: true }),
    chart(hex(k + ':months'), [16, 128, 448, 160], 'columnChart',
      { queryState: { Category: { projections: [Col('Dates', 'Month start', 'Month')] }, Y: { projections: [MET('Customer Hours Lost', 'Customer-hours')] } } },
      Object.assign(axisObjects({ grid: false, valShow: false, catSize: 8 }), { dataPoint: fillByMeasure('Storm Color'), labels: [{ properties: { show: B(false) } }], legend: legend(false) }),
      { card: false, pad: 4, title: 'Customer-hours by month, 2022 to 2025', header: false, alt: 'Monthly customer-hours of this storm type across the four years.' }),
  ];
}
{
  const k = 'tn';
  // A card value stops at four lines and a subtitle at three, while a table row grows with its text
  pageVisuals.ttNotes = [
    table(hex(k + ':text'), [0, 0, 720, 300], [MET('Footnote Text', 'Notes for this selection')],
      { header: false, alt: 'The footnotes that apply to this selection, one line per marker.' },
      { wrap: true, banded: false, size: 10, rowPadding: 4, objects: { columnHeaders: [{ properties: { autoSizeColumnWidth: B(false), columnAdjustment: S('growToFit'), fontColor: C(TEXT), backColor: C(CARD), fontFamily: S('Segoe UI Semibold'), fontSize: D(12), wordWrap: B(true) } }] } }),
  ];
}

// Help tooltips. Each names every color on its page and the Desktop Ctrl+click rule.
const CTRL = 'In Power BI Desktop hold Ctrl and click buttons, chips do not need it. In the service a plain click works.';
const HELP = {
  overview: [
    'Read the headline, then the four cards, then the map, then the timeline.',
    'Cards show the picked year. Card 1 and the change lines and small bars of cards 1 to 3 use the fixed cohort of 3,001 counties, so the years compare fairly. The big numbers of cards 2 to 4 and all of card 4 count every county. The small bars show the four years with the picked year in teal. ▲ in red means worse than the year before, ▼ in green means better. Grey change has no good or bad direction.',
    'Hex map tiles use the heat key on the left, pale blue for low through gold and orange to deep brown for the most. Light grey tiles had no events or sit outside the picked regions.',
    'In the bars the largest item is teal and the rest slate. Timeline colors are storm families from the key at the top right. Named peaks are the largest months.',
    '⚠ in orange marks a flagged event. Right-click an event and pick Drill through to open it.',
  ],
  season: [
    'Pick a stop in the chips, or step with Previous and Next. Each stop is one storm\'s days and states, the last is all of 2024.',
    'The county map zooms to the stop\'s states and uses the heat key at its left. Grey counties had no events.',
    'Daily columns use the storm family colors from the key at the top right. A short stop shows two empty days either side, which fall outside it. Teal marks the picked chip.',
    'Table bars compare customer-hours, cell colors repeat the map key.',
  ],
  hardest: [
    'Pick one year. The county maps use the heat key at the left of the big map, pale blue for low through gold and orange to deep brown at 100,000 or more hours per 1,000 customers.',
    'The top state bar is teal and the rest slate. In the table the hours cells repeat the map colors and the bars compare customers.',
    'Hover a county or state for its four years.',
  ],
  storms: [
    'Dark blue bars are median hours until large outages end, lighter blue bars median hours until 90% are back.',
    'The region bars and the key at the top right use storm family colors. Unmatched grey means NOAA filed no storm record. Most of the Territory thunderstorm share is Hurricane Fiona, which NOAA filed as Thunderstorm Wind.',
    'Table bars compare storm types within a column. Hover a bar for the storm type\'s four years.',
  ],
  howlong: [
    'Pick a storm family, an outage size and a region. Each pick narrows the past outages the cards describe. Click a picked chip again to clear it.',
    'The four cards give how long past outages like that lasted. A number shows only when 30 or more usable past outages sit behind it.',
    'Slate columns show how the picked outages spread over duration bands. The table lists the 15 longest, and ⚠ in orange marks a flagged event. Right-click one and pick Drill through to open it.',
    'This is history, not a forecast for one outage. The Forecast page tests forecasts.',
  ],
  seasons: [
    'Each panel is one census region. Its columns add to 100% of that region\'s customer-hours over the four years, stacked by storm family from the key at the top right.',
    'The calendar shows one picked year. Each cell is a day, colored on the key at its right from pale blue under 1 million customer-hours to deep brown at 25 million or more. Numbers are millions and a dot is under 1 million.',
    'Region chips change both views, the year chips only the calendar.',
  ],
  event: [
    'This page shows one event. It opens on Allegheny, PA in April 2025. To see another, right-click it in any event table and pick Drill through. Los Angeles in January 2025 shows every flag.',
    'In the monthly chart teal months hold this event and slate months are the county\'s other outages.',
    'A set flag shows Yes in warning orange. The peak check shows [2] and the reason only when the peak is not trusted. The NOAA storm card shows the storm family icon beside the name.',
    'The similar outages card compares the event with usable past outages of the same storm family and size. When fewer than 30 share the family it compares by size alone.',
  ],
  utilities: [
    'Dark blue is with major event days, lighter blue without. Labels give the dark bars, hover for the light ones. A utility that reports in several states gets one bar per state. The dashed line is twice the peer median.',
    'In the table ratio cells run pale blue under 1, gold 1 to 2, amber 2 to 4 and orange at 4 or more. Bars compare customers.',
  ],
  forecast: [
    'Pick a model and what it predicts. Dark blue dots calibrate each storm type on its own, lighter blue dots use one calibration for all. The teal line is the 90% target.',
    'Grid cells are shaded by their share of the row, from the key beside the grid. Pale teal is under 10% and dark teal 30% or more. Teal here means how often, not good or bad.',
    'Table bars compare models, shorter is better.',
  ],
  equity: [
    'Dark blue lines with dots are the share of outages longer than typical in each SVI quartile, lighter dashed lines the 95% interval. The dotted line at 50% means no link.',
    'Table bars compare quartiles on one scale per column.',
  ],
  quality: [
    'Green ✓ means passed, red ✗ failed and grey a count with no limits. Orange ⚠ marks flags that stay in the data but leave hours or peaks out.',
    'In the coverage chart slate is every county with a count and teal the fixed cohort. In the flags table each row is a start year and the bars compare years within a flag.',
  ],
};
// Each help page is as tall as its text, at about 80 characters and 20 px per line of 11 pt text
for (const key of VISIBLE) {
  const k = 'hp:' + key;
  const lines = [...HELP[key], CTRL];
  const bodyHeight = lines.reduce((n, line) => n + Math.ceil(line.length / 80), 0) * 20 + 8;
  PAGE['help_' + key].height = 52 + bodyHeight + 16;
  pageVisuals['help_' + key] = [
    textbox(hex(k + ':head'), [20, 16, 600, 28], [{ text: 'How to read this page', size: 14, color: TEXT, font: 'Segoe UI Semibold' }]),
    textbox(hex(k + ':body'), [20, 52, 600, bodyHeight], lines.map(line => ({ text: line, size: 11, color: TEXT })), { alt: 'How to read this page and what each color means.' }),
  ];
}

module.exports = {
  FAMILIES, iconSvg, HEAT, TEAL, HEAT_EDGE, FRAME, PAGE, VISIBLE, pageVisuals, pageInteractions, pageFilters, SLICERS, BOOKMARK_RESET,
  STOP_BOOKMARKS, STOPS, STOP_BUTTONS, MAP_FILES, LEGEND_IMAGE, BACKGROUND_IMAGE, LEGEND_BOX,
  S, B, D, C, Cx, whereIn, hex,
  PAGE_BG, CARD, BORDER, TEXT, MUTED, FOOT, GRID, ACCENT, ACCENT_SOFT, SLATE, PAIR1, PAIR2, WARN, ROW_ALT,
  SCHEMA_PAGE, SCHEMA_PAGES, SCHEMA_BOOKMARKS, SCHEMA_BOOKMARK, ROOT, DEF, PAGES, RES,
};
