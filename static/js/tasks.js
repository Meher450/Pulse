// Track current pages - moved to global scope
let currentPendingPage = 1;
let currentCompletedPage = 1;

document.addEventListener('DOMContentLoaded', function() {

    // Initialize search functionality with debounce
    const searchInput = document.getElementById('taskSearch');
    if (searchInput) {
        let searchTimeout;
        searchInput.addEventListener('input', function() {
            clearTimeout(searchTimeout);
            searchTimeout = setTimeout(() => {
                // Detect active tab the same way
                let activeTab = 'pending';
                const activeNavLink = document.querySelector('.nav-link.active');
                if (activeNavLink && activeNavLink.id === 'completed-tab') {
                    activeTab = 'completed';
                }
                
                console.log('Search changed, active tab:', activeTab, 'search value:', this.value);
                
                // Reset to page 1 and reload
                if (activeTab === 'completed') {
                    currentCompletedPage = 1;
                } else {
                    currentPendingPage = 1;
                }
                
                loadTaskPage(activeTab, 1);
            }, 500);
        });
    }

    // Custom project filter dropdown
    const projectFilterMenu = document.querySelector('#projectFilterBtn + .dropdown-menu');
    if (projectFilterMenu) {
        // Search input filters visible items
        const projectSearchInput = document.getElementById('projectSearchInput');
        if (projectSearchInput) {
            projectSearchInput.addEventListener('input', function() {
                const term = this.value.toLowerCase();
                projectFilterMenu.querySelectorAll('a.dropdown-item').forEach(item => {
                    const matches = item.textContent.toLowerCase().includes(term);
                    item.style.display = matches ? '' : 'none';
                });
            });
            // Keep dropdown open while typing
            projectSearchInput.addEventListener('click', e => e.stopPropagation());
        }

        // Item click — update hidden input, label, trigger reload
        projectFilterMenu.querySelectorAll('a.dropdown-item').forEach(item => {
            item.addEventListener('click', function(e) {
                e.preventDefault();
                const value = this.dataset.value;
                document.getElementById('projectFilter').value = value;
                document.getElementById('projectFilterLabel').textContent = value || 'All Projects';

                // Close dropdown
                const btn = document.getElementById('projectFilterBtn');
                if (btn) bootstrap.Dropdown.getOrCreateInstance(btn).hide();

                // Reset search
                if (projectSearchInput) {
                    projectSearchInput.value = '';
                    projectFilterMenu.querySelectorAll('a.dropdown-item').forEach(i => i.style.display = '');
                }

                // Detect active tab and reload
                let activeTab = 'pending';
                const activeNavLink = document.querySelector('.nav-link.active');
                if (activeNavLink && activeNavLink.id === 'completed-tab') activeTab = 'completed';
                const activeTabPane = document.querySelector('.tab-pane.active');
                if (activeTabPane && activeTabPane.id === 'completed-tab-pane') activeTab = 'completed';

                if (activeTab === 'completed') currentCompletedPage = 1;
                else currentPendingPage = 1;

                loadTaskPage(activeTab, 1);
            });
        });

        // Focus search input when dropdown opens
        document.getElementById('projectFilterBtn').addEventListener('shown.bs.dropdown', function() {
            const input = document.getElementById('projectSearchInput');
            if (input) input.focus();
        });
    }

    // Tab change handler
    const tabs = document.querySelectorAll('.nav-link[data-bs-toggle="tab"]');
    tabs.forEach(tab => {
        tab.addEventListener('shown.bs.tab', function(event) {
            const tabId = event.target.id;
            const tabType = tabId === 'completed-tab' ? 'completed' : 'pending';
            const currentPage = tabType === 'completed' ? currentCompletedPage : currentPendingPage;
            
            // Always reload data when switching tabs to ensure filters are properly applied
            loadTaskPage(tabType, currentPage);
        });
    });

    // Initialize existing form handlers
    initializeFormHandlers();
    
    // Initialize new robust event handlers
    initializeTaskEventHandlers();
});

function loadTaskPage(tab, page) {
    const currentSearch = document.getElementById('taskSearch').value || '';
    const currentProjectFilter = document.getElementById('projectFilter').value || '';
    
    // Update current page tracking
    if (tab === 'completed') {
        currentCompletedPage = page;
    } else {
        currentPendingPage = page;
    }

    // Show loading state
    const tableBody = document.getElementById(tab + 'TasksBody');
    
    if (tableBody) {
        tableBody.innerHTML = '<tr><td colspan="5" class="text-center"><div class="spinner-border" role="status"><span class="visually-hidden">Loading...</span></div></td></tr>';
    }

    // Build query parameters
    const params = new URLSearchParams({
        tab: tab,
        [tab + '_page']: page,
        search: currentSearch,
        project_filter: currentProjectFilter
    });

    // Make AJAX request
    fetch(`/tasks?${params.toString()}`, {
        headers: {
            'X-Requested-With': 'XMLHttpRequest'
        }
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            // Update table content
            if (tableBody) {
                tableBody.innerHTML = data.tasks_html;
            }
            
            // Update pagination
            updatePagination(tab, data.pagination);
            
            // Update tab count
            const tabButton = document.getElementById(tab + '-tab');
            if (tabButton) {
                const tabText = tab === 'completed' ? 'Completed Tasks' : 'Pending Tasks';
                tabButton.innerHTML = `${tabText} (${data.pagination.total})`;
            }
        } else {
            if (tableBody) {
                tableBody.innerHTML = '<tr><td colspan="5" class="text-center text-danger">Error loading tasks</td></tr>';
            }
        }
    })
    .catch(error => {
        console.error('Error loading tasks:', error);
        if (tableBody) {
            tableBody.innerHTML = '<tr><td colspan="5" class="text-center text-danger">Error loading tasks</td></tr>';
        }
    });
}

function updatePagination(tab, pagination) {
    const paginationContainer = document.getElementById(tab + 'Pagination');
    const infoContainer = document.getElementById(tab + 'Info');
    
    if (!paginationContainer) return;

    if (pagination.total_pages > 1) {
        // Wrap pagination in nav with proper centering structure
        let paginationHTML = '';
        
        // First and Previous buttons
        paginationHTML += `
            <li class="page-item custom-page-item ${!pagination.has_prev ? 'disabled' : ''}">
                <a class="page-link custom-page-link" href="#" onclick="loadTaskPage('${tab}', 1)" aria-label="First">
                    <span aria-hidden="true">&laquo;&laquo;</span>
                </a>
            </li>
            <li class="page-item custom-page-item ${!pagination.has_prev ? 'disabled' : ''}">
                <a class="page-link custom-page-link" href="#" onclick="loadTaskPage('${tab}', ${pagination.prev_num || 1})" aria-label="Previous">
                    <span aria-hidden="true">&laquo;</span>
                </a>
            </li>
        `;

        // Page numbers
        const startPage = Math.max(1, pagination.page - 2);
        const endPage = Math.min(pagination.total_pages, pagination.page + 2);

        if (startPage > 1) {
            paginationHTML += '<li class="page-item custom-page-item disabled"><span class="page-link custom-page-link">...</span></li>';
        }

        for (let i = startPage; i <= endPage; i++) {
            paginationHTML += `
                <li class="page-item custom-page-item ${i === pagination.page ? 'active' : ''}">
                    <a class="page-link custom-page-link" href="#" onclick="loadTaskPage('${tab}', ${i})">${i}</a>
                </li>
            `;
        }

        if (endPage < pagination.total_pages) {
            paginationHTML += '<li class="page-item custom-page-item disabled"><span class="page-link custom-page-link">...</span></li>';
        }

        // Next and Last buttons
        paginationHTML += `
            <li class="page-item custom-page-item ${!pagination.has_next ? 'disabled' : ''}">
                <a class="page-link custom-page-link" href="#" onclick="loadTaskPage('${tab}', ${pagination.next_num || pagination.total_pages})" aria-label="Next">
                    <span aria-hidden="true">&raquo;</span>
                </a>
            </li>
            <li class="page-item custom-page-item ${!pagination.has_next ? 'disabled' : ''}">
                <a class="page-link custom-page-link" href="#" onclick="loadTaskPage('${tab}', ${pagination.total_pages})" aria-label="Last">
                    <span aria-hidden="true">&raquo;&raquo;</span>
                </a>
            </li>
        `;

        paginationContainer.innerHTML = paginationHTML;

        // Update showing info
        const showingStart = (pagination.page - 1) * pagination.per_page + 1;
        const showingEnd = Math.min(pagination.page * pagination.per_page, pagination.total);
        if (infoContainer) {
            infoContainer.textContent = `Showing ${showingStart} to ${showingEnd} of ${pagination.total} entries`;
        }
    } else {
        paginationContainer.innerHTML = '';
        if (infoContainer) {
            infoContainer.textContent = '';
        }
    }
}

function initializeTaskTypeHandler() {
    const taskTypeSelect = document.getElementById('task_type');
    if (!taskTypeSelect) return;
    
    // Handle task type changes
    taskTypeSelect.addEventListener('change', function() {
        handleTaskTypeChange(this.value);
    });
    
    // Initial setup based on default value
    handleTaskTypeChange(taskTypeSelect.value);
}

function handleTaskTypeChange(taskType) {
    const projectSelectDiv = document.getElementById('projectSelectDiv');
    const projectSelect = document.querySelector('select[name="project_id"]');
    const projectRequired = document.getElementById('projectRequired');
    const assigneeSelectDiv = document.querySelector('.row:has(.select2-assignees-create)');
    const assigneeSelect = document.querySelector('.select2-assignees-create');
        // reset
    if (assigneeSelect) {
        assigneeSelect.removeAttribute('required');
        assigneeSelect.disabled = false;
    }

    // detect edit mode
    const modalTitle = document.querySelector('#createTaskModal .modal-title');
    const isEditMode = modalTitle && modalTitle.textContent === 'Edit Task';
    
    switch(taskType) {
        case 'GENERAL':
            // GENERAL tasks: No project, no assignees
            if (projectSelectDiv) projectSelectDiv.style.display = 'none';
            if (projectSelect) projectSelect.removeAttribute('required');
            if (assigneeSelectDiv) assigneeSelectDiv.style.display = 'none';
            if (projectRequired) projectRequired.style.display = 'none';
            break;
            
        case 'REGULAR':
            // REGULAR tasks: Require project, no assignees (project-wide visibility)
            if (projectSelectDiv) projectSelectDiv.style.display = '';
            if (projectSelect) projectSelect.setAttribute('required', 'required');
            if (assigneeSelectDiv) assigneeSelectDiv.style.display = 'none';
            if (projectRequired) projectRequired.style.display = '';
            break;

        case 'SPECIFIC':
            // SPECIFIC tasks: Require project and assignees
            if (projectSelectDiv) projectSelectDiv.style.display = '';
            if (projectSelect) projectSelect.setAttribute('required', 'required');
            // In edit mode, always hide assignees section
            if (isEditMode) {
                if (assigneeSelectDiv) assigneeSelectDiv.style.display = 'none';
                if (assigneeSelect) assigneeSelect.disabled = true;
            } else {
                if (assigneeSelectDiv) assigneeSelectDiv.style.display = '';
                if (assigneeSelect) assigneeSelect.setAttribute('required', 'required');
            }
            if (projectRequired) projectRequired.style.display = '';
            break;
            
        default:
            // Default state - show all fields (only in create mode)
            if (projectSelectDiv) projectSelectDiv.style.display = '';
            if (!isEditMode && assigneeSelectDiv) assigneeSelectDiv.style.display = '';
            if (projectRequired) projectRequired.style.display = '';
            break;
    }
}

function validateTaskForm(form) {
    const taskType = form.querySelector('select[name="task_type"]').value;
    const projectSelect = form.querySelector('select[name="project_id"]');
    const assigneeSelect = form.querySelector('.select2-assignees-create');
    const taskName = form.querySelector('input[name="name"]').value.trim();
    const isEditMode = !!form.querySelector('input[name="task_id"]');
    
    // Clear previous error styling
    clearFormErrors(form);
    
    let isValid = true;
    
    // Validate task name
    if (!taskName) {
        showFieldError(form.querySelector('input[name="name"]'), 'Task name is required');
        isValid = false;
    }
    
    // Validate task type
    if (!taskType) {
        showFieldError(form.querySelector('select[name="task_type"]'), 'Task type is required');
        isValid = false;
    }
    
    // Validate based on task type
    switch(taskType) {
        case 'REGULAR':
        case 'SPECIFIC':
            // Both REGULAR and SPECIFIC tasks require a project
            if (!projectSelect.value) {
                showFieldError(projectSelect, 'Project is required for this task type');
                isValid = false;
            }

            // SPECIFIC tasks also require assignees
            if (taskType === 'SPECIFIC' && !isEditMode) {
                const selectedAssignees = $(assigneeSelect).val();
                if (!selectedAssignees || selectedAssignees.length === 0) {
                    showFieldError(assigneeSelect, 'At least one assignee is required for regular tasks');
                    isValid = false;
                }
            }
            break;
            
        case 'GENERAL':
            // GENERAL tasks don't require project or assignees - validation passed
            break;
            
        default:
            showFieldError(form.querySelector('select[name="task_type"]'), 'Please select a valid task type');
            isValid = false;
            break;
    }
    
    if (!isValid) {
        // Show error message at the top of the form
        showFormError(form, 'Please correct the errors below and try again.');
    }
    
    return isValid;
}

function showFieldError(field, message) {
    // Add error class to field
    field.classList.add('is-invalid');
    
    // Create or update error message
    let errorDiv = field.parentNode.querySelector('.invalid-feedback');
    if (!errorDiv) {
        errorDiv = document.createElement('div');
        errorDiv.className = 'invalid-feedback';
        field.parentNode.appendChild(errorDiv);
    }
    errorDiv.textContent = message;
}

function showFormError(form, message) {
    // Remove existing form error
    const existingError = form.querySelector('.form-error-message');
    if (existingError) {
        existingError.remove();
    }
    
    // Create new error message at the top of the form
    const errorDiv = document.createElement('div');
    errorDiv.className = 'alert alert-danger form-error-message';
    errorDiv.textContent = message;
    form.insertBefore(errorDiv, form.firstChild);
}

function clearFormErrors(form) {
    // Remove all error styling
    const errorFields = form.querySelectorAll('.is-invalid');
    errorFields.forEach(field => field.classList.remove('is-invalid'));
    
    // Remove all error messages
    const errorMessages = form.querySelectorAll('.invalid-feedback');
    errorMessages.forEach(msg => msg.remove());
    
    // Remove form-level error message
    const formError = form.querySelector('.form-error-message');
    if (formError) {
        formError.remove();
    }
}

function showTaskError(message) {
    showToast(message, 'danger');
}

function loadPoOptions(projectId, selectedPoId) {
    const poSelect = document.getElementById('poSelect');
    if (!poSelect) return;
    poSelect.innerHTML = '<option value="">— none —</option>';
    if (!projectId) return;
    fetch(`/api/projects/${projectId}/purchase-orders`)
        .then(r => r.json())
        .then(pos => {
            pos.forEach(po => {
                const opt = document.createElement('option');
                opt.value = po.id;
                opt.textContent = po.po_number + (po.description ? ` — ${po.description}` : '');
                if (selectedPoId && String(po.id) === String(selectedPoId)) opt.selected = true;
                poSelect.appendChild(opt);
            });
        })
        .catch(() => {});
}

function updatePoDropdownVisibility() {
    const isBillable = document.getElementById('isBillableSelect')?.value === 'true';
    const row = document.getElementById('poDropdownRow');
    if (!row) return;
    row.style.display = isBillable ? '' : 'none';
    if (!isBillable) {
        const poSelect = document.getElementById('poSelect');
        if (poSelect) poSelect.value = '';
    }
}

function initializeFormHandlers() {
    // Handle task type changes to show/hide form fields
    initializeTaskTypeHandler();

    // PO dropdown: show when billable, refresh when project changes
    const isBillableSelect = document.getElementById('isBillableSelect');
    if (isBillableSelect) {
        isBillableSelect.addEventListener('change', () => {
            updatePoDropdownVisibility();
            if (isBillableSelect.value === 'true') {
                const projectSelect = document.querySelector('select[name="project_id"]');
                loadPoOptions(projectSelect?.value);
            }
        });
    }
    const projectSelect = document.querySelector('select[name="project_id"]');
    if (projectSelect) {
        projectSelect.addEventListener('change', () => {
            const isBillable = document.getElementById('isBillableSelect')?.value === 'true';
            if (isBillable) loadPoOptions(projectSelect.value);
        });
    }
    
    // Handle form submission
    const taskForm = document.querySelector('#createTaskModal form');
    if (taskForm) {
        taskForm.addEventListener('submit', function(e) {
            e.preventDefault();
            
            // Validate form based on task type
            if (!validateTaskForm(this)) {
                return;
            }
            
            const submitBtn = this.querySelector('#submitTaskBtn');
            const spinner = submitBtn.querySelector('.spinner-border');
            const btnText = submitBtn.querySelector('.btn-text');
            
            spinner.classList.remove('d-none');
            btnText.classList.add('d-none');
            submitBtn.disabled = true;
            
            // Submit form via fetch
            const formData = new FormData(this);
            
            console.log('Submitting form with data:', Object.fromEntries(formData));
            
            fetch('/tasks/create', {
                method: 'POST',
                body: formData
            })
            .then(response => response.json().then(data => ({ ok: response.ok, data })))
            .then(({ ok, data }) => {
                spinner.classList.add('d-none');
                btnText.classList.remove('d-none');
                submitBtn.disabled = false;

                if (!ok || !data.success) {
                    const msg = (data && data.error) ? data.error : 'Failed to create task. Please try again.';
                    showTaskError(msg);
                    return;
                }

                // Success - reload current tab
                const activeTab = document.querySelector('.nav-link.active').id;
                const tab = activeTab === 'completed-tab' ? 'completed' : 'pending';
                const currentPage = tab === 'completed' ? currentCompletedPage : currentPendingPage;
                loadTaskPage(tab, currentPage);

                // Close modal
                const modal = bootstrap.Modal.getInstance(document.getElementById('createTaskModal'));
                modal.hide();
            })
            .catch(error => {
                console.error('Task creation failed:', error);
                spinner.classList.add('d-none');
                btnText.classList.remove('d-none');
                submitBtn.disabled = false;
                showTaskError('An unexpected error occurred. Please try again.');
            });
        });
    }

    // Handle modal events
    const createTaskModal = document.getElementById('createTaskModal');
    if (createTaskModal) {
        createTaskModal.addEventListener('show.bs.modal', function(event) {
            if (event.relatedTarget && event.relatedTarget.getAttribute('data-task-mode') === 'create') {
                clearTaskForm();
                
                // Initialize Select2
                const assigneeSelect = this.querySelector('.select2-assignees-create');
                if (assigneeSelect && !assigneeSelect.classList.contains('select2-hidden-accessible')) {
                    $(assigneeSelect).select2({
                        placeholder: 'Select assignees...',
                        allowClear: true,
                        width: '100%',
                        dropdownParent: $('#createTaskModal')
                    });
                }

                const projectSelect = this.querySelector('.select2-project');
                if (projectSelect && !projectSelect.classList.contains('select2-hidden-accessible')) {
                    $(projectSelect).select2({
                        placeholder: 'Search project...',
                        allowClear: true,
                        width: '100%',
                        dropdownParent: $('#createTaskModal')
                    });
                }
                
                // Initialize task type handler
                initializeTaskTypeHandler();
            }
        });

        createTaskModal.addEventListener('hidden.bs.modal', function() {
            // Cleanup Select2
            const assigneeSelect = this.querySelector('.select2-assignees-create');
            if (assigneeSelect && assigneeSelect.classList.contains('select2-hidden-accessible')) {
                $(assigneeSelect).select2('destroy');
            }

            const projectSelect = this.querySelector('.select2-project');
            if (projectSelect && projectSelect.classList.contains('select2-hidden-accessible')) {
                $(projectSelect).select2('destroy');
            }
            
            // Clear form when modal is closed
            clearTaskForm();
        });
    }

    // Handle assignee form submission
    document.querySelectorAll('.assignee-form').forEach(form => {
        form.addEventListener('submit', function(e) {
            e.preventDefault();
            
            const formData = new FormData(this);
            fetch('/tasks/update-assignees', {
                method: 'POST',
                body: formData
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    // Update assignee list
                    const assigneeList = document.getElementById('assigneesList');
                    if (assigneeList) {
                        assigneeList.innerHTML = data.assignee_list;
                    }
                    
                    // Reset the select
                    const select2Element = $('.select2-assignees');
                    if (select2Element.length) {
                        select2Element.val(null).trigger('change');
                    }
                    
                    // Refresh current tab
                    const activeTab = document.querySelector('.nav-link.active').id;
                    const tab = activeTab === 'completed-tab' ? 'completed' : 'pending';
                    const currentPage = tab === 'completed' ? currentCompletedPage : currentPendingPage;
                    loadTaskPage(tab, currentPage);
                } else {
                    alert('Failed to update assignees');
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('An error occurred while updating assignees');
            });
        });
    });
}

function initializeSelect2() {
    const select2Element = $('.select2-assignees');
    
    if (select2Element.length && !select2Element.hasClass("select2-hidden-accessible")) {
        select2Element.select2({
            placeholder: 'Search users...',
            allowClear: true,
            width: '100%',
            dropdownParent: $('#manageAssigneesModal')
        });
    }
}

function openAssigneesModal(taskId) {
    const userRole = document.body.getAttribute('data-user-role');
    if (userRole !== 'admin' && userRole !== 'manager') {
        return;
    }

    const modalElement = document.getElementById('manageAssigneesModal');
    const modal = new bootstrap.Modal(modalElement);

    fetch(`/tasks/${taskId}/assignees`)
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                document.getElementById('modalTaskName').textContent = data.task.name;
                document.getElementById('modalTaskId').value = data.task.id;

                const assigneesList = document.getElementById('assigneesList');
                assigneesList.innerHTML = ''; 

                data.task.assignees.forEach(assignee => {
                    const li = document.createElement('li');
                    li.className = 'list-group-item d-flex justify-content-between align-items-center';
                    li.innerHTML = `
                        ${assignee.email}
                        <button type="button" onclick="removeAssignee('${taskId}', '${assignee.id}')"
                                class="btn btn-sm btn-danger">
                            <i class="fas fa-times"></i>
                        </button>
                    `;
                    assigneesList.appendChild(li);
                });

                modal.show();
                
                setTimeout(() => {
                    initializeSelect2();
                }, 150);
                
            } else {
                console.error('Failed to fetch task data:', data.error);
                alert('Failed to load assignee data.');
            }
        })
        .catch(error => {
            console.error('Error fetching task data:', error);
            alert('An error occurred while loading assignee data.');
        });
        
    modalElement.addEventListener('hidden.bs.modal', function () {
        const select2Element = $('.select2-assignees');
        if (select2Element.length && select2Element.hasClass("select2-hidden-accessible")) {
            select2Element.select2('destroy');
        }
        // Refresh current tab
        const activeTab = document.querySelector('.nav-link.active').id;
        const tab = activeTab === 'completed-tab' ? 'completed' : 'pending';
        const currentPage = tab === 'completed' ? currentCompletedPage : currentPendingPage;
        loadTaskPage(tab, currentPage);
    }, { once: true });
}

function removeAssignee(taskId, assigneeId) {
    const formData = new FormData();
    formData.append('task_id', taskId);
    formData.append('remove_assignee', assigneeId);
    
    fetch('/tasks/update-assignees', {
        method: 'POST',
        body: formData
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            const assigneeList = document.getElementById('assigneesList');
            if (assigneeList) {
                assigneeList.innerHTML = data.assignee_list;
            }
            
            // Refresh current tab
            const activeTab = document.querySelector('.nav-link.active').id;
            const tab = activeTab === 'completed-tab' ? 'completed' : 'pending';
            const currentPage = tab === 'completed' ? currentCompletedPage : currentPendingPage;
            loadTaskPage(tab, currentPage);
        } else {
            alert('Failed to remove assignee');
        }
    })
    .catch(error => {
        console.error('Error:', error);
        alert('An error occurred while removing assignee');
    });
}

function initializeTaskEventHandlers() {
    // Handle edit task button clicks with event delegation
    document.addEventListener('click', function(e) {
        if (e.target.closest('.edit-task-btn')) {
            const button = e.target.closest('.edit-task-btn');
            
            const taskData = {
                id: button.dataset.taskId,
                name: button.dataset.taskName,
                description: button.dataset.taskDescription,
                startDate: button.dataset.taskStartDate,
                endDate: button.dataset.taskEndDate,
                status: button.dataset.taskStatus,
                priority: button.dataset.taskPriority,
                isBillable: button.dataset.taskBillable === 'True',
                taskType: button.dataset.taskType,
                projectId: button.dataset.taskProjectId,
                projectName: button.dataset.taskProjectName,
                poId: button.dataset.taskPoId || null,
            };
            
            openEditTaskModalRobust(taskData);
        }
        
        // Handle assignees button clicks
        if (e.target.closest('.assignees-btn')) {
            const button = e.target.closest('.assignees-btn');
            const taskId = button.dataset.taskId;
            openAssigneesModal(taskId);
        }
    });
}

function openEditTaskModalRobust(taskData) {
    const modal = document.getElementById('createTaskModal');
    const form = modal.querySelector('form');
    
    // Set modal title
    modal.querySelector('.modal-title').textContent = 'Edit Task';
    
    // Show display-only task type (rule) and hide selection in edit
    const taskTypeSelectionDiv = document.getElementById('taskTypeSelectionDiv');
    const taskTypeDisplayDiv = document.getElementById('taskTypeDisplayDiv');
    if (taskTypeSelectionDiv) taskTypeSelectionDiv.style.display = 'none';
    if (taskTypeDisplayDiv) taskTypeDisplayDiv.style.display = 'block';
    const taskTypeText = taskData.taskType === 'GENERAL' ? 'General' :
                         taskData.taskType === 'REGULAR' ? 'Regular' :
                         taskData.taskType === 'SPECIFIC' ? 'Specific' : taskData.taskType;
    const displayTaskType = document.getElementById('displayTaskType');
    if (displayTaskType) displayTaskType.textContent = taskTypeText;
    
    // Project is non-editable after creation — always show display-only
    const projectSelectDiv = document.getElementById('projectSelectDiv');
    const projectDisplayDiv = document.getElementById('projectDisplayDiv');
    const projectSelect = form.querySelector('select[name="project_id"]');
    const displayProjectText = document.getElementById('displayProjectText');

    if (projectSelectDiv) projectSelectDiv.style.display = 'none';
    if (projectSelect) {
        projectSelect.removeAttribute('required');
        projectSelect.value = taskData.projectId || '';
    }

    if (taskData.taskType === 'GENERAL') {
        if (projectDisplayDiv) projectDisplayDiv.style.display = 'none';
    } else {
        if (projectDisplayDiv) projectDisplayDiv.style.display = 'block';
        if (displayProjectText) displayProjectText.textContent = taskData.projectName || '';
    }
    
    // Hide assignees in edit mode
    const assigneeSelectDiv = form.querySelector('.row:has(.select2-assignees-create)');
    const assigneeSelect = form.querySelector('.select2-assignees-create');
    if (assigneeSelectDiv) assigneeSelectDiv.style.display = 'none';
    if (assigneeSelect) {
        assigneeSelect.removeAttribute('required');
        assigneeSelect.disabled = true;
    }
    
    // Populate form fields safely
    form.querySelector('input[name="name"]').value = taskData.name || '';
    form.querySelector('textarea[name="description"]').value = taskData.description || '';
    form.querySelector('input[name="start_date"]').value = taskData.startDate || '';
    form.querySelector('input[name="end_date"]').value = taskData.endDate || '';
    form.querySelector('select[name="status"]').value = taskData.status || '';
    form.querySelector('select[name="priority"]').value = taskData.priority || '';
    const isBillableSelect = form.querySelector('select[name="is_billable"]');
    if (isBillableSelect) isBillableSelect.value = taskData.isBillable ? 'true' : 'false';

    // PO dropdown — load options if billable
    updatePoDropdownVisibility();
    if (taskData.isBillable && taskData.projectId) {
        loadPoOptions(taskData.projectId, taskData.poId);
    }

    // Hidden task ID
    const existingTaskIdInput = form.querySelector('input[name="task_id"]');
    if (existingTaskIdInput) existingTaskIdInput.remove();
    const taskIdInput = document.createElement('input');
    taskIdInput.type = 'hidden';
    taskIdInput.name = 'task_id';
    taskIdInput.value = taskData.id;
    form.appendChild(taskIdInput);
    
    // Change submit button text
    const submitBtn = form.querySelector('#submitTaskBtn .btn-text');
    if (submitBtn) submitBtn.textContent = 'Update Task';
    
    // Show the modal
    const modalInstance = new bootstrap.Modal(modal);
    modalInstance.show();
}

function clearTaskForm() {
    const form = document.querySelector('#createTaskModal form');
    const modal = document.getElementById('createTaskModal');
    
    // Reset form
    form.reset();

    // Default start_date to today on create
    const startDateInput = form.querySelector('input[name="start_date"]');
    if (startDateInput) {
        startDateInput.value = new Date().toISOString().slice(0, 10);
    }

    // SHOW task type selection and HIDE task type display
    document.getElementById('taskTypeSelectionDiv').style.display = 'block';
    document.getElementById('taskTypeDisplayDiv').style.display = 'none';
    
    // Show project selection, hide display-only project field
    document.getElementById('projectSelectDiv').style.display = 'block';
    const projectDisplayDiv = document.getElementById('projectDisplayDiv');
    if (projectDisplayDiv) projectDisplayDiv.style.display = 'none';
    
    // Show assignees section for create mode
    const assigneeSelectDiv = form.querySelector('.row:has(.select2-assignees-create)');
    if (assigneeSelectDiv) {
        assigneeSelectDiv.style.display = 'block';
    }
    
    // Reset modal title and button
    modal.querySelector('.modal-title').textContent = 'Create New Task';
    const submitBtn = form.querySelector('#submitTaskBtn .btn-text');
    submitBtn.textContent = 'Create Task';
    
    // Remove task ID input if exists
    const existingTaskIdInput = form.querySelector('input[name="task_id"]');
    if (existingTaskIdInput) {
        existingTaskIdInput.remove();
    }
    
    // Reset Select2 if initialized
    const assigneeSelect = form.querySelector('.select2-assignees-create');
    if (assigneeSelect && $(assigneeSelect).hasClass('select2-hidden-accessible')) {
        $(assigneeSelect).val(null).trigger('change');
    }
    if (assigneeSelect) {
        assigneeSelect.disabled = false;
        assigneeSelect.removeAttribute('required'); // handleTaskTypeChange will set it if SPECIFIC
    }

    // Reset PO dropdown
    const poRow = document.getElementById('poDropdownRow');
    if (poRow) poRow.style.display = 'none';
    const poSelect = document.getElementById('poSelect');
    if (poSelect) { poSelect.innerHTML = '<option value="">— none —</option>'; }

    // Clear any submit error banner
    clearFormErrors(form);
}