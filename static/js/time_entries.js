// Time entries page -- simplified UI.
// One searchable Select2 lists every task the user can log time on, grouped by
// project for readability. Task-type taxonomy (GENERAL / REGULAR / SPECIFIC) is
// invisible here; it stays a management concept on the /tasks page.

let _allTasks = [];

// ---------------------------------------------------------------------------
// Public helpers called from HTML attributes -- keep these names stable.
// ---------------------------------------------------------------------------

function incrementHours() {
    const input = document.getElementById('hoursInput');
    let v = parseFloat(input.value);
    if (isNaN(v)) v = 0;
    input.value = Math.min(v + 0.5, 24).toFixed(1);
}

function decrementHours() {
    const input = document.getElementById('hoursInput');
    let v = parseFloat(input.value);
    if (isNaN(v)) v = 0;
    input.value = Math.max(v - 0.5, 0.5).toFixed(1);
}

function showAlert(message) {
    const modal = new bootstrap.Modal(document.getElementById('alertModal'));
    document.getElementById('alertMessage').textContent = message;
    modal.show();
}

function changeDate(offset) {
    const current = document.getElementById('currentDate').dataset.selectedDate;
    // 'T00:00:00' parses as local midnight; a bare 'YYYY-MM-DD' parses as UTC
    // and can land on the wrong day in some timezones.
    const d = new Date(current + 'T00:00:00');
    showDate(new Date(d.getFullYear(), d.getMonth(), d.getDate() + offset));
}

// Switch the page to the given day: update the heading and reload the list.
// The heading has a long label (desktop) and a short one (phones); CSS picks.
function showDate(d) {
    const el = document.getElementById('currentDate');
    const iso = d.getFullYear() + '-' +
        String(d.getMonth() + 1).padStart(2, '0') + '-' +
        String(d.getDate()).padStart(2, '0');
    el.dataset.selectedDate = iso;
    el.querySelector('.date-long').textContent =
        d.toLocaleDateString('en-US', { weekday: 'long' }) + ', ' + iso;
    // e.g. "Wed, 21 Oct 2026" -- matches the server-rendered short label
    el.querySelector('.date-short').textContent =
        d.toLocaleDateString('en-US', { weekday: 'short' }) + ', ' + d.getDate() + ' ' +
        d.toLocaleDateString('en-US', { month: 'short' }) + ' ' + d.getFullYear();
    refreshEntriesList();
}

// 2 -> "2", 7.5 -> "7.5"; rounds away float noise like 7.499999
function formatHours(n) {
    return String(Math.round(Number(n) * 10) / 10);
}

function clearTimeEntryForm() {
    // Reset the modal into "new entry" mode and reload available tasks for the
    // current date. Called by the floating + button via onclick.
    document.getElementById('timeEntryForm').reset();
    document.getElementById('editEntryId').value = '';
    document.getElementById('hiddenTaskId').value = '';

    document.getElementById('taskDisplayDiv').style.display = 'none';
    document.getElementById('taskSelectionDiv').style.display = 'block';
    document.getElementById('projectFilterDiv').style.display = 'block';
    document.getElementById('modalProjectFilter').value = '';

    document.getElementById('timeEntryModalTitle').textContent = 'Add Time Entry';
    document.getElementById('submitButton').textContent = 'Add Time Entry';

    const taskSelect = document.getElementById('selectedTaskId');
    taskSelect.setAttribute('required', 'required');

    loadAvailableTasks();
}

function editEntry(entryId, taskId, taskName, projectName, hours, comments, _taskType) {
    // _taskType is accepted for backward compatibility with existing HTML
    // data attributes but no longer used -- the simplified UI shows only
    // task name + project context.
    document.getElementById('editEntryId').value = entryId;
    document.getElementById('hoursInput').value = hours;
    document.getElementById('commentsInput').value = comments || '';
    document.getElementById('hiddenTaskId').value = taskId;

    // Hide the picker and project filter, show the read-only combined display.
    document.getElementById('taskSelectionDiv').style.display = 'none';
    document.getElementById('projectFilterDiv').style.display = 'none';
    document.getElementById('taskDisplayDiv').style.display = 'block';
    document.getElementById('selectedTaskId').removeAttribute('required');

    const label = projectName ? `${taskName} — ${projectName}` : taskName;
    document.getElementById('displayTaskText').textContent = label;

    document.getElementById('timeEntryModalTitle').textContent = 'Edit Time Entry';
    document.getElementById('submitButton').textContent = 'Update Time Entry';

    const modal = new bootstrap.Modal(document.getElementById('addEntryModal'));
    modal.show();
}

function submitEntry(entryId) {
    fetch('/time-entries/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: `entry_id=${entryId}`
    })
    .then(r => r.json())
    .then(data => {
        if (data.success) {
            refreshEntriesList();
        } else {
            showAlert(data.error || 'Failed to submit time entry');
        }
    })
    .catch(() => showAlert('An error occurred while submitting the time entry'));
}

function deleteEntry(entryId) {
    const confirmationModal = new bootstrap.Modal(document.getElementById('confirmationModal'));
    document.getElementById('confirmationMessage').textContent = 'Are you sure you want to delete this time entry?';

    const confirmButton = document.getElementById('confirmButton');
    confirmButton.onclick = function () {
        fetch('/time-entries/delete', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: `entry_id=${entryId}`
        })
        .then(r => r.json())
        .then(data => {
            confirmationModal.hide();
            if (data.success) {
                refreshEntriesList();
            } else {
                showAlert(data.error || 'Failed to delete time entry');
            }
        })
        .catch(() => {
            confirmationModal.hide();
            showAlert('An error occurred while deleting the time entry');
        });
    };
    confirmationModal.show();
}

// ---------------------------------------------------------------------------
// Internal helpers
// ---------------------------------------------------------------------------

// The in-flight list request, so a newer click can cancel it.
let _listRequest = null;

function refreshEntriesList() {
    const currentDate = document.getElementById('currentDate').dataset.selectedDate;
    // Fast clicks start several requests; answers can arrive out of order and
    // paint an old day under the new heading. Cancel the previous one first.
    if (_listRequest) _listRequest.abort();
    const controller = new AbortController();
    _listRequest = controller;

    return fetch(`/time-entries/list/${currentDate}`, { signal: controller.signal })
        .then(r => {
            if (!r.ok) throw new Error(`HTTP ${r.status}`);
            return r.json();
        })
        .then(data => {
            // Belt and braces: ignore an answer for a day that is no longer selected.
            if (document.getElementById('currentDate').dataset.selectedDate !== currentDate) return;
            document.querySelector('.time-entries-list').innerHTML = data.entries_html;
            document.getElementById('totalHours').textContent = formatHours(data.total_hours);
            renderWeekStrip(data.week_hours);
        })
        .catch(err => {
            if (err.name === 'AbortError') return;   // cancelled on purpose
            console.error('Error refreshing entries:', err);
        })
        .finally(() => {
            if (_listRequest === controller) _listRequest = null;
        });
}

function loadAvailableTasks() {
    // Backend already returns only tasks the user can see and that don't
    // already have an entry for this date. We just feed them into Select2
    // grouped by project for at-a-glance scanning.
    const currentDate = document.getElementById('currentDate').dataset.selectedDate;
    return fetch(`/tasks/without-entries?date=${currentDate}`)
        .then(r => r.json())
        .then(data => {
            _allTasks = data.tasks || [];
            populateProjectFilter(_allTasks);
            populateTaskSelect(_allTasks);
        })
        .catch(err => console.error('Error loading available tasks:', err));
}

function populateProjectFilter(tasks) {
    const select = document.getElementById('modalProjectFilter');
    if (!select) return;
    const current = select.value;
    // collect unique project names (exclude General/null)
    const projects = [...new Set(
        tasks
            .map(t => t.project_name)
            .filter(n => n && n !== 'General')
    )].sort();
    select.innerHTML = '<option value="">All Projects</option>';
    projects.forEach(name => {
        const opt = document.createElement('option');
        opt.value = name;
        opt.textContent = name;
        if (name === current) opt.selected = true;
        select.appendChild(opt);
    });
}

function applyProjectFilter() {
    const project = document.getElementById('modalProjectFilter').value;
    const filtered = project
        ? _allTasks.filter(t => t.project_name === project)
        : _allTasks;
    populateTaskSelect(filtered);
}

function populateTaskSelect(tasks) {
    const $select = $('#selectedTaskId');

    if ($select.hasClass('select2-hidden-accessible')) {
        $select.select2('destroy');
    }
    $select.empty();
    $select.append(new Option('Search for a task...', '', true, true));

    // Group by project name so the dropdown reads as a tidy outline.
    const groups = {};
    tasks.forEach(t => {
        const groupName = (t.project_name && t.project_name !== 'General') ? t.project_name : 'General';
        (groups[groupName] = groups[groupName] || []).push(t);
    });

    // Surface "General" group last so project work appears first.
    const groupNames = Object.keys(groups).sort((a, b) => {
        if (a === 'General') return 1;
        if (b === 'General') return -1;
        return a.localeCompare(b);
    });

    groupNames.forEach(name => {
        const $optgroup = $('<optgroup>').attr('label', name);
        groups[name].forEach(t => {
            $optgroup.append(new Option(t.name, t.id));
        });
        $select.append($optgroup);
    });

    $select.select2({
        placeholder: 'Search for a task...',
        allowClear: true,
        width: '100%',
        dropdownParent: $('#addEntryModal .modal-body')
    });
}

// ---------------------------------------------------------------------------
// Week strip
// ---------------------------------------------------------------------------

/**
 * Draw the Sun-Sat strip from the server's week_hours list.
 * Built with DOM calls (not innerHTML) so no server text is parsed as HTML.
 * @param {?Array<{date: string, hours: number}>} week  null = server error
 */
function renderWeekStrip(week) {
    const strip = document.getElementById('weekStrip');
    const totalWrap = document.getElementById('weekTotalWrap');
    // On a DB error the server sends null: hide the strip rather than show 0h.
    if (!Array.isArray(week) || week.length !== 7) {
        strip.hidden = true;
        totalWrap.hidden = true;
        return;
    }

    const selected = document.getElementById('currentDate').dataset.selectedDate;
    const days = week.map(function (day) {
        const d = new Date(day.date + 'T00:00:00');
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'week-day' +
            (day.date === selected ? ' is-selected' : '') +
            (day.hours === 0 ? ' is-empty' : '');
        btn.setAttribute('aria-pressed', day.date === selected ? 'true' : 'false');
        btn.addEventListener('click', function () { showDate(d); });

        const name = document.createElement('span');
        name.className = 'week-day__name';
        name.textContent = d.toLocaleDateString('en-US', { weekday: 'short' });
        const num = document.createElement('span');
        num.className = 'week-day__num';
        num.textContent = d.getDate();
        const hrs = document.createElement('span');
        hrs.className = 'week-day__hours';
        hrs.textContent = formatHours(day.hours) + 'h';

        btn.append(name, num, hrs);
        return btn;
    });

    strip.replaceChildren(...days);
    strip.hidden = false;
    const total = week.reduce(function (sum, day) { return sum + day.hours; }, 0);
    document.getElementById('weekTotal').textContent = formatHours(total);
    totalWrap.hidden = false;
}

// ---------------------------------------------------------------------------
// Bootstrap
// ---------------------------------------------------------------------------

document.addEventListener('DOMContentLoaded', function () {
    loadAvailableTasks();

    // First paint of the week strip uses the data the page was rendered with.
    const strip = document.getElementById('weekStrip');
    let initialWeek = null;
    try {
        initialWeek = JSON.parse(strip.dataset.week);
    } catch (err) {
        console.error('Week strip data unreadable:', err);
    }
    renderWeekStrip(initialWeek);

    // Edit-entry buttons are rendered inside the entries list (which gets
    // re-injected on refresh), so use event delegation.
    document.addEventListener('click', function (e) {
        const button = e.target.closest('.edit-entry-btn');
        if (!button) return;
        editEntry(
            button.dataset.entryId,
            button.dataset.taskId,
            button.dataset.taskName,
            button.dataset.projectName,
            parseFloat(button.dataset.hours),
            button.dataset.comments,
            button.dataset.taskType  // unused but kept for backward compat
        );
    });

    // Validate hours input on blur.
    document.getElementById('hoursInput').addEventListener('blur', function () {
        const v = parseFloat(this.value);
        if (isNaN(v) || v < 0.5 || v > 24) {
            showAlert('Please enter a valid number between 0.5 and 24');
            this.value = '';
            return;
        }
        this.value = (Math.round(v * 2) / 2).toFixed(1);
    });

    document.getElementById('timeEntryForm').addEventListener('submit', function (e) {
        e.preventDefault();

        const formData = new FormData(this);
        const currentDate = document.getElementById('currentDate').dataset.selectedDate;
        formData.append('date', currentDate);

        // Edit mode uses the hidden field set by editEntry(); new entries use
        // the Select2 value directly.
        const editEntryId = document.getElementById('editEntryId').value;
        if (editEntryId) {
            formData.set('task_id', document.getElementById('hiddenTaskId').value);
        } else {
            formData.set('task_id', document.getElementById('selectedTaskId').value);
        }

        if (!formData.get('task_id')) {
            showAlert('Please select a task');
            return;
        }

        fetch('/time-entries/create', { method: 'POST', body: formData })
            .then(r => r.json())
            .then(data => {
                if (data.success) {
                    bootstrap.Modal.getInstance(document.getElementById('addEntryModal')).hide();
                    refreshEntriesList();
                } else {
                    showAlert(data.error || 'Failed to save time entry');
                }
            })
            .catch(() => showAlert('An error occurred while saving the time entry'));
    });
});
