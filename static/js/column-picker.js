/*
 * column-picker.js
 * Adds a "Columns" control to every data table so a user can hide the columns
 * they do not need. On a phone that is what makes a wide table readable
 * without shrinking the type.
 *
 * Attaches automatically to any <table> that has a <thead> and more than two
 * columns. Choices persist per table in localStorage.
 *
 * Hiding is done by column index, so it works both for normal tables and for
 * the stacked (.table-stack) layout, where the header is hidden and each cell
 * carries its own label.
 */
(function () {
  'use strict';

  var STORE_PREFIX = 'sync.cols.';
  var MIN_COLUMNS = 3;          // below this there is nothing worth hiding

  /* Phones only: a wide table is unreadable however it is laid out, so tables
     with more columns than this start with just the essentials. Everything
     else stays one tap away in the same control, and once the user changes
     anything their choice is remembered instead. */
  var MOBILE_DEFAULT_MAX = 6;
  var MOBILE_KEEP = ['name', 'status', 'created', 'manager', 'member', 'action'];

  function isPhone() {
    return window.matchMedia('(max-width: 767.98px)').matches;
  }

  function mobileDefaults(cols) {
    if (cols.length <= MOBILE_DEFAULT_MAX) return [];
    var hide = [];
    cols.forEach(function (name, i) {
      var n = (name || '').toLowerCase();
      var keep = MOBILE_KEEP.some(function (k) { return n.indexOf(k) !== -1; });
      if (!keep) hide.push(i);
    });
    return hide.length >= cols.length ? [] : hide;
  }

  /* On a phone a wide table is unreadable however it is laid out, so tables
     with more columns than this start with only the essentials shown. The
     user can reveal the rest from the same control, and their choice is
     remembered from then on. */
  var MOBILE_DEFAULT_MAX = 6;
  var MOBILE_KEEP = ['name', 'status', 'created', 'manager', 'member', 'action'];

  function isPhone() {
    return window.matchMedia('(max-width: 767.98px)').matches;
  }

  /* Columns to hide by default on a phone: anything not in MOBILE_KEEP. */
  function mobileDefaults(cols) {
    if (cols.length <= MOBILE_DEFAULT_MAX) return [];
    var hide = [];
    cols.forEach(function (name, i) {
      var n = (name || '').toLowerCase();
      var keep = MOBILE_KEEP.some(function (k) { return n.indexOf(k) !== -1; });
      if (!keep) hide.push(i);
    });
    // Never hide so much that nothing useful is left.
    return hide.length >= cols.length ? [] : hide;
  }

  function tableKey(table) {
    // Stable across reloads: page path plus the table's id or its position.
    var id = table.id;
    if (!id) {
      var all = Array.prototype.slice.call(document.querySelectorAll('table'));
      id = 't' + all.indexOf(table);
    }
    return STORE_PREFIX + window.location.pathname + '#' + id;
  }

  function hasStored(table) {
    try { return localStorage.getItem(tableKey(table)) !== null; }
    catch (e) { return false; }
  }

  function hasStored(table) {
    try { return localStorage.getItem(tableKey(table)) !== null; }
    catch (e) { return false; }
  }

  function readHidden(table) {
    try {
      var raw = localStorage.getItem(tableKey(table));
      return raw ? JSON.parse(raw) : [];
    } catch (e) {
      return [];
    }
  }

  function writeHidden(table, hidden) {
    try {
      localStorage.setItem(tableKey(table), JSON.stringify(hidden));
    } catch (e) {
      /* private mode, quota — the picker still works for this session */
    }
  }

  function headings(table) {
    var row = table.tHead && table.tHead.rows[0];
    if (!row) return [];
    return Array.prototype.map.call(row.cells, function (th) {
      return (th.innerText || th.textContent || '').trim();
    });
  }

  /* Show or hide one column across the header and every body row. */
  function applyColumn(table, index, hide) {
    var value = hide ? 'none' : '';
    var headRow = table.tHead && table.tHead.rows[0];
    if (headRow && headRow.cells[index]) headRow.cells[index].style.display = value;

    Array.prototype.forEach.call(table.tBodies, function (tbody) {
      Array.prototype.forEach.call(tbody.rows, function (row) {
        // Skip full-width rows such as "no results".
        if (row.cells.length === 1 && row.cells[0].hasAttribute('colspan')) return;
        if (row.cells[index]) row.cells[index].style.display = value;
      });
    });
  }

  function applyAll(table, hidden) {
    var count = headings(table).length;
    for (var i = 0; i < count; i++) {
      applyColumn(table, i, hidden.indexOf(i) !== -1);
    }
    var badge = table.__cpBadge;
    if (badge) {
      badge.textContent = hidden.length
        ? (count - hidden.length) + '/' + count
        : String(count);
    }
  }

  function buildPicker(table) {
    var cols = headings(table);
    if (cols.length < MIN_COLUMNS) return;

    // A stored choice always wins; otherwise phones start from the defaults.
    var stored = readHidden(table);
    var hidden = stored.length || hasStored(table)
      ? stored
      : (isPhone() ? mobileDefaults(cols) : []);

    var wrap = document.createElement('div');
    wrap.className = 'colpick';

    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'colpick__btn';
    button.setAttribute('aria-expanded', 'false');
    button.innerHTML = '<i class="fas fa-table-columns" aria-hidden="true"></i>' +
                       '<span>Columns</span><span class="colpick__count"></span>';

    var panel = document.createElement('div');
    panel.className = 'colpick__panel';
    panel.hidden = true;

    var list = document.createElement('div');
    list.className = 'colpick__list';

    cols.forEach(function (name, i) {
      var row = document.createElement('label');
      row.className = 'colpick__row';

      var box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = hidden.indexOf(i) === -1;
      box.addEventListener('change', function () {
        var at = hidden.indexOf(i);
        if (box.checked && at !== -1) hidden.splice(at, 1);
        else if (!box.checked && at === -1) hidden.push(i);

        // Never let every column disappear.
        if (hidden.length >= cols.length) {
          hidden.splice(hidden.indexOf(i), 1);
          box.checked = true;
          return;
        }
        applyAll(table, hidden);
        writeHidden(table, hidden);
      });

      var text = document.createElement('span');
      text.textContent = name || ('Column ' + (i + 1));

      row.appendChild(box);
      row.appendChild(text);
      list.appendChild(row);
    });

    var reset = document.createElement('button');
    reset.type = 'button';
    reset.className = 'colpick__reset';
    reset.textContent = 'Show all';
    reset.addEventListener('click', function () {
      hidden.length = 0;
      Array.prototype.forEach.call(list.querySelectorAll('input'), function (b) { b.checked = true; });
      applyAll(table, hidden);
      writeHidden(table, hidden);
    });

    panel.appendChild(list);
    panel.appendChild(reset);
    wrap.appendChild(button);
    wrap.appendChild(panel);

    function close() {
      panel.hidden = true;
      button.setAttribute('aria-expanded', 'false');
    }

    button.addEventListener('click', function (e) {
      e.stopPropagation();
      var open = panel.hidden;
      // Only one picker open at a time.
      document.querySelectorAll('.colpick__panel').forEach(function (p) { p.hidden = true; });
      panel.hidden = !open;
      button.setAttribute('aria-expanded', String(open));
    });

    panel.addEventListener('click', function (e) { e.stopPropagation(); });
    document.addEventListener('click', close);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });

    // Sit the control immediately above the table (or its scroll wrapper).
    var anchor = table.closest('.table-responsive') || table;
    anchor.parentNode.insertBefore(wrap, anchor);

    table.__cpBadge = button.querySelector('.colpick__count');
    applyAll(table, hidden);
  }

  /* ------------------------------------------------------------------
   * Collapsible long-text cells
   * A description can run several lines and breaks the rhythm of an
   * otherwise uniform label/value list, so on phones it folds behind a
   * toggle and opens on demand.
   * ------------------------------------------------------------------ */
  var COLLAPSE_LABELS = ['Description', 'Notes', 'Comment', 'Comments', 'Remarks'];
  var COLLAPSE_MIN_CHARS = 40;   // short text is left inline

  function collapseLongCells() {
    // Applied at every width. The window is resizable, so deciding here based
    // on a media query left the cell in whatever state it had at page load.
    // CSS decides how it presents; this only builds the structure.
    document.querySelectorAll('table tbody td').forEach(function (td) {
      if (td.__collapsed) return;
      var label = td.getAttribute('data-label') || '';
      if (COLLAPSE_LABELS.indexOf(label) === -1) return;

      var text = (td.innerText || '').trim();
      if (text.length < COLLAPSE_MIN_CHARS) return;   // not worth folding
      if (td.querySelector('input, select, textarea, button')) return;

      td.__collapsed = true;

      // A <details> hides every non-summary child while closed, so the preview
      // cannot live inside it — it sits alongside as a sibling instead.
      var wrap = document.createElement('div');
      wrap.className = 'cell-collapse';

      var peek = document.createElement('div');
      peek.className = 'cell-collapse__peek';
      peek.textContent = text;

      var details = document.createElement('details');
      details.className = 'cell-collapse__more';

      var summary = document.createElement('summary');
      summary.textContent = 'Show more';
      details.addEventListener('toggle', function () {
        summary.textContent = details.open ? 'Show less' : 'Show more';
        wrap.classList.toggle('is-open', details.open);
      });

      var body = document.createElement('div');
      body.className = 'cell-collapse__body';
      while (td.firstChild) body.appendChild(td.firstChild);

      details.appendChild(summary);
      details.appendChild(body);
      wrap.appendChild(peek);
      wrap.appendChild(details);
      td.appendChild(wrap);
    });
  }

  function init() {
    document.querySelectorAll('table').forEach(function (table) {
      if (table.__cpDone) return;
      table.__cpDone = true;
      try { buildPicker(table); } catch (e) { /* never break the page */ }
    });
    try { collapseLongCells(); } catch (e) { /* never break the page */ }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  // Tables that arrive via AJAX (tasks, time entries) get one too.
  window.syncInitColumnPickers = init;
})();
