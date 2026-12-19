document.addEventListener('DOMContentLoaded', function() {
    // Initialize searchable dropdown functionality
    initializeSearchableDropdown();
    
    const reporteeSelect = document.getElementById('reporteeSelect');
    if (reporteeSelect) {
        // Listen for changes to the hidden input
        reporteeSelect.addEventListener('change', function() {
            console.log('Reportee selected:', this.value);
            refreshCalendar();
        });
    }

    // Add event listener for status change confirmation
    const confirmButton = document.getElementById('confirmStatusChange');
    if (confirmButton) {
        confirmButton.addEventListener('click', confirmStatusChange);
    }
    
    // Add cleanup for status change modal
    const statusChangeModal = document.getElementById('statusChangeModal');
    if (statusChangeModal) {
        statusChangeModal.addEventListener('hidden.bs.modal', function() {
            cleanupModal();
        });
    }
    
    // Add cleanup for day details modal
    const dayDetailsModal = document.getElementById('dayDetailsModal');
    if (dayDetailsModal) {
        dayDetailsModal.addEventListener('hidden.bs.modal', function() {
            cleanupModal();
        });
    }
});

function initializeSearchableDropdown() {
    const searchInput = document.getElementById('reporteeSearch');
    const dropdownButton = document.getElementById('reporteeDropdown');
    const dropdownItems = document.querySelectorAll('.reportee-option');
    const hiddenSelect = document.getElementById('reporteeSelect');
    const buttonText = dropdownButton.querySelector('span');

    // Handle search functionality
    if (searchInput) {
        searchInput.addEventListener('input', function() {
            const searchTerm = this.value.toLowerCase();
            
            dropdownItems.forEach(item => {
                const text = item.textContent.toLowerCase();
                if (text.includes(searchTerm)) {
                    item.style.display = 'block';
                } else {
                    item.style.display = 'none';
                }
            });
        });

        // Clear search when dropdown is opened and focus on input
        dropdownButton.addEventListener('shown.bs.dropdown', function() {
            searchInput.value = '';
            dropdownItems.forEach(item => {
                item.style.display = 'block';
            });
            setTimeout(() => {
                searchInput.focus();
            }, 100);
        });
    }

    // Handle item selection
    dropdownItems.forEach(item => {
        item.addEventListener('click', function(e) {
            e.preventDefault();
            const value = this.dataset.value;
            const name = this.dataset.name;
            
            // Update button text and remove muted class
            if (buttonText) {
                buttonText.textContent = name;
                buttonText.classList.remove('text-muted');
                buttonText.classList.add('text-dark');
            }
            
            // Update hidden input value
            hiddenSelect.value = value;
            
            // Trigger change event
            hiddenSelect.dispatchEvent(new Event('change'));
            
            // Close dropdown
            const dropdown = bootstrap.Dropdown.getInstance(dropdownButton);
            if (dropdown) {
                dropdown.hide();
            }
        });
    });

    // Prevent dropdown from closing when clicking on search input
    if (searchInput) {
        searchInput.addEventListener('click', function(e) {
            e.stopPropagation();
        });
    }
}

function changeMonth(offset) {
    const currentMonthSpan = document.getElementById('currentMonth');
    const [month, year] = currentMonthSpan.textContent.split(' ');
    
    // Calculate new date
    const date = new Date(`${month} 1, ${year}`);
    date.setMonth(date.getMonth() + offset);
    
    refreshCalendar(date.getFullYear(), date.getMonth() + 1);
}

function refreshCalendar(year, month) {
    const reporteeId = document.getElementById('reporteeSelect').value;
    console.log('Refreshing calendar for reportee:', reporteeId);
    
    // Show calendar even if no reportee selected
    const spinner = document.getElementById('loadingSpinner');
    spinner.style.display = 'inline-block';
    
    const params = new URLSearchParams();
    if (reporteeId) {
        params.append('reportee_id', reporteeId);
    }
    
    if (year && month) {
        params.append('year', year);
        params.append('month', month);
    }
    
    console.log('Fetching data with params:', params.toString());
    fetch(`/manager/sync-review?${params.toString()}`, {
        headers: {
            'X-Requested-With': 'XMLHttpRequest'
        }
    })
        .then(response => response.json())
        .then(data => {
            document.getElementById('currentMonth').textContent = data.current_month;
            
            const calendarGrid = document.querySelector('.calendar-grid');
            let newHtml = `
                <div class="weekday-header">Mon</div>
                <div class="weekday-header">Tue</div>
                <div class="weekday-header">Wed</div>
                <div class="weekday-header">Thu</div>
                <div class="weekday-header">Fri</div>
                <div class="weekday-header">Sat</div>
                <div class="weekday-header">Sun</div>
            `;
            
            data.calendar_data.forEach(week => {
                week.forEach(day => {
                    const classes = [
                        'calendar-day',
                        day.is_weekend ? 'weekend' : '',
                        !day.is_current_month ? 'other-month' : ''
                    ].filter(Boolean).join(' ');
                    
                    let hoursClass = '';
                    if (day.hours >= 9) hoursClass = 'text-warning';
                    else if (day.hours >= 7) hoursClass = 'text-success';
                    else if (day.hours >= 5) hoursClass = 'text-info';
                    else if (day.hours > 0) hoursClass = 'text-danger';
                    
                    newHtml += `
                        <div class="${classes}" data-date="${day.full_date}" onclick="showDayDetails('${day.full_date}')">
                            <div class="date">${day.date}</div>
                            ${day.hours > 0 ? `<div class="hours ${hoursClass}">${day.hours}</div>` : ''}
                        </div>
                    `;
                });
            });
            
            calendarGrid.innerHTML = newHtml;
        })
        .catch(error => {
            console.error('Error fetching calendar data:', error);
        })
        .finally(() => {
            spinner.style.display = 'none';
        });
}

function showDayDetails(date) {
    const reporteeId = document.getElementById('reporteeSelect').value;
    if (!reporteeId || !date) {
        return;
    }
    
    fetch(`/manager/sync-review/day-details?reportee_id=${reporteeId}&date=${date}`)
        .then(response => response.json())
        .then(data => {
            document.getElementById('selectedDate').textContent = date;
            
            let entriesHtml = '';
            if (data.entries && data.entries.length > 0) {
                entriesHtml = `
                    <div class="list-group">
                        ${data.entries.map(entry => `
                            <div class="list-group-item">
                                <div class="entry-header d-flex justify-content-between align-items-start">
                                    <div class="entry-title fw-bold">${entry.task_name} (${entry.project_name})</div>
                                    <div class="entry-meta d-flex align-items-center gap-2">
                                        <span class="badge ${entry.status.toLowerCase() === 'draft' ? 'bg-warning' : 
                                                            entry.status.toLowerCase() === 'submitted' ? 'bg-success':
                                                            'bg-secondary'} py-2 px-2">${entry.status}</span>
                                        <span class="badge bg-secondary py-2 px-2">${entry.hours}h</span>
                                        ${entry.status.toLowerCase() === 'submitted' ? `
                                            <button class="btn btn-warning btn-sm edit-entry-btn" 
                                                    onclick="openStatusChangeModal('${entry.id}', '${entry.task_name}', '${entry.project_name}', '${entry.hours}', '${entry.comments || ''}', '${entry.status}')"
                                                    title="Change Status to Draft">
                                                <i class="fas fa-undo"></i>
                                            </button>
                                        ` : ''}
                                    </div>
                                </div>
                                ${entry.comments ? `<p class="mb-1 text-muted mt-2">${entry.comments}</p>` : ''}
                            </div>
                        `).join('')}
                    </div>
                `;
            } else {
                entriesHtml = '<p class="text-center text-muted">No time entries for this date</p>';
            }
            
            document.getElementById('dayEntriesList').innerHTML = entriesHtml;
            
            const modal = new bootstrap.Modal(document.getElementById('dayDetailsModal'));
            modal.show();
            
            // Add event listener for modal cleanup when closed
            document.getElementById('dayDetailsModal').addEventListener('hidden.bs.modal', function() {
                cleanupModal();
            });
        })
        .catch(error => {
            console.error('Error fetching day details:', error);
        });
}

// Function to open status change confirmation modal
function openStatusChangeModal(entryId, taskName, projectName, hours, comments, status) {
    // Populate the confirmation modal with entry details
    document.getElementById('confirmTaskName').textContent = taskName;
    document.getElementById('confirmProjectName').textContent = projectName;
    document.getElementById('confirmHours').textContent = hours + 'h';
    
    // Store entry details for the confirmation action
    document.getElementById('confirmStatusChange').setAttribute('data-entry-id', entryId);
    document.getElementById('confirmStatusChange').setAttribute('data-task-name', taskName);
    document.getElementById('confirmStatusChange').setAttribute('data-project-name', projectName);
    document.getElementById('confirmStatusChange').setAttribute('data-hours', hours);
    document.getElementById('confirmStatusChange').setAttribute('data-comments', comments);
    
    // Show the confirmation modal
    const statusModal = new bootstrap.Modal(document.getElementById('statusChangeModal'));
    statusModal.show();
}

// Function to handle status change confirmation
function confirmStatusChange() {
    const entryId = document.getElementById('confirmStatusChange').getAttribute('data-entry-id');
    const taskName = document.getElementById('confirmStatusChange').getAttribute('data-task-name');
    const projectName = document.getElementById('confirmStatusChange').getAttribute('data-project-name');
    const hours = document.getElementById('confirmStatusChange').getAttribute('data-hours');
    const comments = document.getElementById('confirmStatusChange').getAttribute('data-comments');
    
    // Close the confirmation modal properly
    const statusModal = bootstrap.Modal.getInstance(document.getElementById('statusChangeModal'));
    if (statusModal) {
        statusModal.hide();
        // Force cleanup after modal is hidden
        setTimeout(() => {
            document.body.classList.remove('modal-open');
            const backdrop = document.querySelector('.modal-backdrop');
            if (backdrop) {
                backdrop.remove();
            }
        }, 150);
    }
    
    // Call the backend to update the status
    updateTimeEntryStatus(entryId, 'draft');
}

// Function to update time entry status via API
function updateTimeEntryStatus(entryId, newStatus) {
    fetch('/manager/sync-review/update-status', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({
            entry_id: entryId,
            new_status: newStatus
        })
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            // Show success message
            // showAlert('Time entry status updated successfully!', 'success');
            
            // Refresh the day details to show updated status
            const currentDate = document.getElementById('selectedDate').textContent;
            showDayDetails(currentDate);
        } else {
            showAlert(data.error || 'Failed to update time entry status', 'error');
        }
    })
    .catch(error => {
        console.error('Error updating time entry status:', error);
        showAlert('An error occurred while updating the status', 'error');
    });
}

// Function to show alerts
function showAlert(message, type = 'info') {
    // Create alert element
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type} alert-dismissible fade show`;
    alertDiv.innerHTML = `
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    `;
    
    // Insert alert at the top of the modal body
    const modalBody = document.getElementById('dayDetailsModal').querySelector('.modal-body');
    modalBody.insertBefore(alertDiv, modalBody.firstChild);
    
    // Auto-remove alert after 5 seconds
    setTimeout(() => {
        if (alertDiv.parentNode) {
            alertDiv.remove();
        }
    }, 5000);
}

// Function to cleanup modal remnants
function cleanupModal() {
    // Remove modal-open class from body
    document.body.classList.remove('modal-open');
    
    // Remove any remaining modal backdrops
    const backdrops = document.querySelectorAll('.modal-backdrop');
    backdrops.forEach(backdrop => backdrop.remove());
    
    // Reset body padding if it was modified
    document.body.style.paddingRight = '';
    
    // Remove any remaining modal classes
    document.body.classList.remove('modal-open');
    
    // Force focus back to a valid element
    if (document.activeElement && document.activeElement.tagName === 'BODY') {
        document.activeElement.blur();
    }
}