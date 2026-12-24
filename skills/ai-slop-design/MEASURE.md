# Measure a page

What to measure on a page the audit opened, so that two runs on the same page write the same evidence. A measure is evidence, never a limit: the only limits are in the **Threshold** lines of `USABILITY.md`, and every other number is reported and judged.

## Take them

1. **Open** the page and wait until nothing on it is still loading. Check that it is the page you asked for. On a sign-in page, ask the user to sign in in the browser window, then open the page again; when it still shows a sign-in, an error or another page, its waiting rules are `not judged` with `page did not open`, and nothing on it is measured.
2. **Name the records.** When the surface has a list, write a CSS selector that matches its records and nothing else, from the line that renders them: `tbody tr`, `#orders > .card`.
3. **Measure** at 1440x900, then at 390x844, before any scroll, filter or click. Run the snippet once after each load, then `slopMeasure('<selector>')` at each size, or `slopMeasure()` on a page without a list; a resize keeps the function. When `view` is not the size you set, write the one it gives. When `records` is 0 while the screenshot shows some, that width draws the list with other elements: name those and measure again.
4. **Go back**, when the surface has a list that opens records: scroll one screen past the first result, open a record there through its link, go back with the browser, and note whether that record is in view and what became of the filters, the order and the page. It settles the page's part of `lost-state`.

Follow links, scroll, filter, order and turn pages; leave alone every control that saves, sends or deletes.

## Measures

| measure | fields | serves | evidence |
|---|---|---|---|
| First result | `firstResult`, `firstResultScreens`, `fieldsBefore` | `heavy-filters` | `390x844: first result at 524 px (0.6 screens), 3 fields before it` |
| List length | `records`, `lengthScreens` | `missing-pagination`, `table-as-cards` | `1440x900: 40 records, 5.9 screens` |
| Sizes and weights | `type`, `firstRecord` | `type-scale`, `flat-hierarchy` | `1440x900: 24/700 h1, 14/700 td, 14/400 td, 13/400 label; the record's three facts are all 14/400 in one colour` |
| Gaps between siblings | `inside`, `between` | `spacing` | `1440x900: 15 px from label to field, 14 px from field to field (form)` |
| Time | `page`, `slowestCall` | `missing-state` | `local build: page 40 ms, slowest call 1800 ms` |

- Distances run from the top of the page to the top of the first record. A screen is the height of the view.
- `type` lists each size and weight on the page with its characters, its colours and one element that has it; `firstRecord` gives those values for each text of the first record, which is where neighbours that look alike show.
- `gaps` holds, for each parent and direction, the widest gap inside one of its groups next to the narrowest gap between its children, the closest call first; it is the first 12 of the `gapsMeasured`. They are candidates: name both elements from the screenshot before calling one a defect. Boxed groups and the inside of tables are left out.
- Times are milliseconds and depend on where they were taken, so write that too.
- The snippet does not enter an iframe or a shadow root. A page whose list or text lives in one leaves the rules it hides `not judged` with `page did not show it`.

The result holds no text of the page, only sizes and element paths, so no customer's data reaches the ledger. Keep it so in the evidence you write.

## Too little data

A list in a development environment is often empty, and a page without records cannot show how it works with them. No source gives the number of records a judgment needs, so the cut is this project's choice and only withholds answers:

- **Empty** (`records` is 0 and the screenshot shows none): every rule whose **Render** line is `yes` or `part` is `not judged` with `too little data`.
- **Nearly empty** (`endsInFirstScreen` is true at 1440x900 and there is no further page): `lost-state`, `missing-state` and `unclear-page` are `not judged` with `too little data`, since the place to return to, the time and what needs attention only show with more. The other rules are answered from the records there are.

A defect that the page or the source already shows stands in both cases. The short list is no ground for `n/a` or for a `content` keep reason: those rest on a limit the source shows.

When the sample has been opened, ask once with options about every such list together: the address of an environment with realistic data; the user fills this one and says when; or go on without. With one of the first two, open those pages again and measure them. The data is the user's to make: create, edit or delete no record, and run no seeder.

## Snippet

In Playwright's `browser_evaluate`, wrap it in `() => { … }` and end with the first call, returned.

```js
window.slopMeasure = record => {
  const FIELD = 'input:not([type=hidden]), select, textarea, [role=combobox], [role=checkbox], [role=switch]';
  const SOLID = FIELD + ', button, img, svg, video, canvas, iframe, table';
  const { round, min, max } = Math, css = e => getComputedStyle(e), rect = e => e.getBoundingClientRect();
  const all = (q, e = document) => [...e.querySelectorAll(q)], isText = n => n.nodeType === 3 && n.data.trim() !== '';
  const ink = n => { const r = document.createRange(); r.selectNodeContents(n); return rect(r); };
  const shown = e => rect(e).width > 1 && rect(e).height > 1 && e.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const name = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : ':nth-child(' + ([...e.parentNode.children].indexOf(e) + 1) + ')');
  const path = e => (e.id || !e.parentElement || e.parentElement === document.body ? '' : name(e.parentElement) + '>') + name(e);

  // every text in use, and what is typed or hinted in a field
  const texts = all('body, body *').filter(e => !e.closest('svg, script, style, noscript, option') && shown(e)).flatMap(e => {
    const length = e.matches('input, select, textarea') ? (e.value || e.placeholder || '').length
      : [...e.childNodes].filter(n => isText(n) && ink(n).width > 1).reduce((sum, n) => sum + n.data.trim().length, 0);
    const s = css(e);
    return length ? [{ e, length, size: parseFloat(s.fontSize), weight: +s.fontWeight, colour: s.color }] : [];
  });
  const type = {};
  for (const t of texts) {
    const row = type[t.size + ' ' + t.weight] ||= { size: t.size, weight: t.weight, characters: 0, colours: [], example: path(t.e) };
    row.characters += t.length;
    if (!row.colours.includes(t.colour)) row.colours.push(t.colour);
  }

  // distances from the top of the page, whatever has been scrolled
  const top = e => { let y = rect(e).top + scrollY; while ((e = e.parentElement) && e !== document.documentElement) if (e !== document.body) y += e.scrollTop; return y; };
  const bottom = e => top(e) + rect(e).height, screens = y => +(y / innerHeight).toFixed(1);
  const records = record ? all(record).filter(shown) : [], first = records[0];
  const list = record ? { records: records.length } : null;
  if (first) {
    const start = top(first), end = max(...records.map(bottom));
    Object.assign(list, {
      firstResult: round(start), firstResultScreens: screens(start), length: round(end - start), lengthScreens: screens(end - start),
      fieldsBefore: all(FIELD, first.closest('main, [role=main]') || document.body).filter(e => shown(e) && bottom(e) <= start).length,
      endsInFirstScreen: end <= innerHeight,
      firstRecord: texts.filter(t => first.contains(t.e)).map(t => [path(t.e), t.size, t.weight, t.colour].join(' ')),
    });
  }

  // gaps between what is drawn: padding counts, a wrapper does not, a boxed group is one whole
  const boxed = e => { const s = css(e); return (parseFloat(s.borderTopWidth) && parseFloat(s.borderLeftWidth)) || s.boxShadow !== 'none'
    || s.backgroundImage !== 'none' || !/^rgba\(.*, 0\)$/.test(s.backgroundColor); };
  const parts = e => [...e.childNodes].flatMap(n => n.nodeType !== 1 ? (isText(n) ? [n] : []) : css(n).display === 'contents' ? parts(n)
    : shown(n) && !/absolute|fixed/.test(css(n).position) ? [n] : []);
  const isRun = e => parts(e).some(isText) && parts(e).every(n => isText(n) || css(n).display === 'inline');
  const isWhole = n => isText(n) || n.matches(SOLID) || boxed(n) || isRun(n);
  const drawn = n => {
    if (isText(n) || (isRun(n) && !boxed(n) && !n.matches(SOLID))) return ink(n);
    const inner = isWhole(n) ? [] : parts(n).map(drawn), edge = (f, side) => f(...inner.map(r => r[side]));
    return inner.length ? { top: edge(min, 'top'), bottom: edge(max, 'bottom'), left: edge(min, 'left'), right: edge(max, 'right') } : rect(n);
  };
  const between = (e, axis) => parts(e).map(drawn).flatMap((b, i, boxes) => {
    const a = boxes[i - 1];
    if (!a) return [];
    const below = b.top >= a.bottom - 1, beside = !below && b.left >= a.right - 1;
    return axis === 'down' && below ? [max(0, round(b.top - a.bottom))] : axis === 'across' && beside ? [max(0, round(b.left - a.right))] : [];
  });
  const gaps = all('body, body *').filter(e => !e.closest('svg') && shown(e) && !e.matches(SOLID) && !isRun(e)).flatMap(e => ['down', 'across'].flatMap(axis => {
    const apart = between(e, axis), inside = [];
    for (let g of apart.length ? parts(e) : []) {
      while (!isWhole(g) && parts(g).length === 1) g = parts(g)[0];
      if (!isWhole(g)) inside.push(...between(g, axis).map(gap => [gap, path(g)]));
    }
    const [widest] = inside.sort((a, b) => b[0] - a[0]);
    return widest ? [{ axis, inside: widest[0], group: widest[1], between: min(...apart), parent: path(e) }] : [];
  })).sort((a, b) => (a.between - a.inside) - (b.between - b.inside));

  const calls = performance.getEntriesByType('resource').filter(r => /^(fetch|xmlhttprequest)$/.test(r.initiatorType));
  return JSON.stringify({ view: innerWidth + 'x' + innerHeight, list, type: Object.values(type).sort((a, b) => b.size - a.size || b.weight - a.weight),
    gaps: gaps.slice(0, 12), gapsMeasured: gaps.length, page: round(performance.getEntriesByType('navigation')[0].responseEnd),
    slowestCall: round(max(0, ...calls.map(r => r.duration))) });
};
```
