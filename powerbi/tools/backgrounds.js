// Writes the page background and the storm key from the gen.js constants, and prints the contrast of every text color on every surface.
const fs = require('fs');
const path = require('path');
const G = require('./gen.js');

const OUT = path.join(G.ROOT, 'backgrounds');

const { width, height, margin, headerBottom, footerTop } = G.FRAME;
const hairline = y => `<line x1='${margin}' y1='${y + 0.5}' x2='${width - margin}' y2='${y + 0.5}' stroke='${G.BORDER}' stroke-width='1'/>`;
const page = `<svg xmlns='http://www.w3.org/2000/svg' width='${width}' height='${height}' viewBox='0 0 ${width} ${height}'>
<rect width='${width}' height='${height}' fill='${G.PAGE_BG}'/>
${hairline(headerBottom)}
${hairline(footerTop - 4)}
</svg>
`;

// Two rows on shared columns so the names line up. Text widths are estimates, so columns leave room.
const [, , legendWidth, legendHeight] = G.LEGEND_BOX;
const columns = [0, 136, 280, 384, 536];
const rows = [G.FAMILIES.slice(0, 5), G.FAMILIES.slice(5)];
const names = { Unmatched: 'Unmatched (no NOAA record)' };
const entries = rows.flatMap((row, r) => row.map((f, c) => {
  const x = columns[c];
  const y = r === 0 ? 6 : 28;
  return `<rect x='${x}' y='${y + 2}' width='12' height='12' rx='3' fill='${f.color}'/>`
    + `<g transform='translate(${x + 16} ${y})'>${f.icon.replace(/\{c\}/g, f.color)}</g>`
    + `<text x='${x + 38}' y='${y + 12.5}' font-family='Segoe UI, sans-serif' font-size='12' fill='${G.TEXT}'>${names[f.name] || f.name}</text>`;
}));
const legend = `<svg xmlns='http://www.w3.org/2000/svg' width='${legendWidth}' height='${legendHeight}' viewBox='0 0 ${legendWidth} ${legendHeight}'>
${entries.join('\n')}
</svg>
`;

fs.mkdirSync(OUT, { recursive: true });
fs.writeFileSync(path.join(OUT, G.BACKGROUND_IMAGE), page, 'utf8');
fs.writeFileSync(path.join(OUT, G.LEGEND_IMAGE), legend, 'utf8');

const luminance = color => {
  const channel = i => {
    const v = parseInt(color.slice(1 + 2 * i, 3 + 2 * i), 16) / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(0) + 0.7152 * channel(1) + 0.0722 * channel(2);
};
const contrast = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

// Normal text needs 4.5, large text and marks need 3
const checks = [
  ...['TEXT', 'MUTED', 'FOOT', 'ACCENT', 'WARN'].flatMap(t => ['CARD', 'PAGE_BG'].map(s => [t, s, 4.5])),
  ['TEXT', 'ROW_ALT', 4.5], ['WARN', 'ROW_ALT', 4.5], ['TEXT', 'ACCENT_SOFT', 4.5], ['CARD', 'ACCENT', 4.5],
  ['SLATE', 'CARD', 3], ['PAIR1', 'CARD', 3], ['PAIR2', 'CARD', 3],
  ...G.FAMILIES.map(f => [f.name, 'CARD', 3, f.color]),
];

const heatLabels = [
  ...G.HEAT.map((h, i) => [`heat bin ${i}`, h, i >= 5 ? '#FFFFFF' : G.TEXT]),
  ...G.TEAL.map((h, i) => [`teal bin ${i}`, h, i >= 4 ? '#FFFFFF' : G.TEXT]),
];
let failed = 0;
for (const [fg, bg, need, fgColor] of checks) {
  const ratio = contrast(fgColor || G[fg], G[bg]);
  if (ratio < need) failed += 1;
  console.log(`${fg.padEnd(16)} on ${bg.padEnd(12)} ${ratio.toFixed(2).padStart(6)}  needs ${need}${ratio < need ? '  LOW' : ''}`);
}
for (const [name, bg, fg] of heatLabels) {
  const ratio = contrast(fg, bg);
  if (ratio < 4.5) failed += 1;
  console.log(`${(fg === '#FFFFFF' ? 'white' : 'TEXT').padEnd(16)} on ${name.padEnd(12)} ${ratio.toFixed(2).padStart(6)}  needs 4.5${ratio < 4.5 ? '  LOW' : ''}`);
}
console.log(`Wrote ${G.BACKGROUND_IMAGE} and ${G.LEGEND_IMAGE}. ${failed} pairs under their target.`);
