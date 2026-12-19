document.addEventListener('DOMContentLoaded', function() {
    const createUserForm = document.getElementById('createUserForm');
    if (createUserForm) {
        createUserForm.addEventListener('submit', function(e) {
            e.preventDefault();

            const submitBtn = this.querySelector('button[type="submit"]');
            submitBtn.disabled = true;

            fetch(this.action, {
                method: 'POST',
                body: new FormData(this)
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    const createModal = bootstrap.Modal.getInstance(document.getElementById('createUserModal'));
                    if (createModal) createModal.hide();
                    showToast(data.message || 'User created successfully', 'success');
                    // Reload so the new user appears in the table
                    setTimeout(() => window.location.reload(), 1000);
                } else {
                    submitBtn.disabled = false;
                    showToast(data.error || 'Failed to create user', 'danger');
                }
            })
            .catch(error => {
                console.error('Error creating user:', error);
                submitBtn.disabled = false;
                showToast('An error occurred while creating the user', 'danger');
            });
        });
    }

    const bulkUploadForm = document.getElementById('bulkUploadForm');
    if (bulkUploadForm) {
        bulkUploadForm.addEventListener('submit', function(e) {
            e.preventDefault();
            
            const formData = new FormData(this);
            
            fetch('/users/bulk-upload', {
                method: 'POST',
                body: formData
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    // Close upload modal
                    const uploadModal = bootstrap.Modal.getInstance(document.getElementById('bulkUploadModal'));
                    uploadModal.hide();
                    
                    // Show results
                    const results = data.results;
                    let resultsHtml = '';
                    
                    if (results.success.length > 0) {
                        resultsHtml += `<div class="alert alert-success">
                            Successfully created ${results.success.length} users
                        </div>`;
                    }
                    
                    if (results.failed.length > 0) {
                        resultsHtml += `<div class="alert alert-danger">
                            Failed to create ${results.failed.length} users
                        </div>
                        <table class="table">
                            <thead>
                                <tr>
                                    <th>Row</th>
                                    <th>Email</th>
                                    <th>Reason</th>
                                </tr>
                            </thead>
                            <tbody>`;
                        
                        results.failed.forEach(failure => {
                            resultsHtml += `<tr>
                                <td>${failure.row}</td>
                                <td>${failure.email || 'N/A'}</td>
                                <td>${failure.reason}</td>
                            </tr>`;
                        });
                        
                        resultsHtml += `</tbody></table>`;
                    }
                    
                    document.getElementById('uploadResults').innerHTML = resultsHtml;
                    
                    // Show results modal
                    const resultsModal = new bootstrap.Modal(document.getElementById('uploadResultsModal'));
                    resultsModal.show();
                    
                    // Refresh the page after closing results modal
                    document.getElementById('uploadResultsModal').addEventListener('hidden.bs.modal', function () {
                        window.location.reload();
                    });
                    
                } else {
                    alert(data.error || 'Failed to process file');
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('An error occurred while processing the file');
            });
        });
    }
});
function updateUserRole(selectEl) {
    const formData = new FormData();
    formData.append('user_id', selectEl.dataset.userId);
    formData.append('role', selectEl.value);

    fetch('/users/update-role', {
        method: 'POST',
        body: formData
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            showToast(data.message || 'Role updated successfully', 'success');
        } else {
            // Revert to the previous value captured on focus
            if (selectEl.dataset.prev) selectEl.value = selectEl.dataset.prev;
            showToast(data.error || 'Failed to update role', 'danger');
        }
    })
    .catch(error => {
        console.error('Error updating role:', error);
        if (selectEl.dataset.prev) selectEl.value = selectEl.dataset.prev;
        showToast('An error occurred while updating the role', 'danger');
    });
}

function toggleUserStatus(btn) {
    const formData = new FormData();
    formData.append('user_id', btn.dataset.userId);
    btn.disabled = true;

    fetch('/users/toggle-status', {
        method: 'POST',
        body: formData
    })
    .then(response => response.json())
    .then(data => {
        btn.disabled = false;
        if (data.success) {
            btn.classList.toggle('btn-success', data.is_active);
            btn.classList.toggle('btn-outline-secondary', !data.is_active);
            btn.textContent = data.is_active ? 'Active' : 'Inactive';
            showToast(data.message || 'Status updated', 'success');
        } else {
            showToast(data.error || 'Failed to toggle status', 'danger');
        }
    })
    .catch(error => {
        console.error('Error toggling status:', error);
        btn.disabled = false;
        showToast('An error occurred while toggling status', 'danger');
    });
}

function deleteUser(userId, email, btn) {
    if (!confirm(`Delete ${email}?`)) return;

    const formData = new FormData();
    formData.append('user_id', userId);
    btn.disabled = true;

    fetch('/users/delete', {
        method: 'POST',
        body: formData
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            const row = btn.closest('tr');
            if (row) row.remove();
            const countEl = document.getElementById('userCount');
            if (countEl) {
                const remaining = document.querySelectorAll('tbody tr').length;
                countEl.textContent = remaining + ' user' + (remaining !== 1 ? 's' : '');
            }
            showToast(data.message || 'User deleted successfully', 'success');
        } else {
            btn.disabled = false;
            showToast(data.error || 'Failed to delete user', 'danger');
        }
    })
    .catch(error => {
        console.error('Error deleting user:', error);
        btn.disabled = false;
        showToast('An error occurred while deleting the user', 'danger');
    });
}

function openResetPasswordModal(userId, email) {
    document.getElementById('reset_user_id').value = userId;
    document.getElementById('resetPasswordUser').textContent = email;
    var resetModal = new bootstrap.Modal(document.getElementById('resetPasswordModal'));
    resetModal.show();
}

function submitResetPassword() {
    const userId = document.getElementById('reset_user_id').value;
    const newPassword = document.getElementById('newPassword').value;
    const confirmPassword = document.getElementById('confirmPassword').value;

    if (newPassword !== confirmPassword) {
        alert("Passwords do not match");
        return;
    }

    if (newPassword.length < 6) {
        alert("Password must be at least 6 characters");
        return;
    }

    const formData = new FormData();
   formData.append('reset_user_id', userId);
   formData.append('new_password', newPassword);
   formData.append('confirm_password', confirmPassword);

   fetch('/users/reset-password', {
       method: 'POST',
       body: formData
   })
   .then(response => response.json())
   .then(data => {
       if (data.success) {
           alert(data.message);
           var resetModal = bootstrap.Modal.getInstance(document.getElementById('resetPasswordModal'));
           resetModal.hide();
       } else {
           alert(data.error);
       }
   })
   .catch(error => {
       console.error('Error resetting password:', error);
       alert('An error occurred while resetting password');
   });
}

function addManager() {
    const managerSelect = document.getElementById('managerSelect');
    const managersList = document.getElementById('managersList');
    const managerIds = document.getElementById('managerIds');

    const selectedManagerId = managerSelect.value;
    const selectedManagerText = managerSelect.options[managerSelect.selectedIndex].text;

    if (!selectedManagerId) return;

    // Check if manager is already added
    const existingManagers = managersList.querySelectorAll('.list-group-item');
    for (let manager of existingManagers) {
        if (manager.getAttribute('data-manager-id') === selectedManagerId) {
            alert('This manager is already added');
            return;
        }
    }

    // Create manager list item
    const managerItem = document.createElement('div');
    managerItem.className = 'list-group-item list-group-item-action d-flex justify-content-between align-items-center';
    managerItem.setAttribute('data-manager-id', selectedManagerId);
    managerItem.innerHTML = `
        ${selectedManagerText}
        <button type="button" class="btn btn-sm btn-danger" onclick="removeManager(this)">
            <i class="fas fa-times"></i>
        </button>
    `;

    // Add to list
    managersList.appendChild(managerItem);

    // Update hidden input with manager IDs
    const currentManagerIds = managerIds.value ? managerIds.value.split(',') : [];
    currentManagerIds.push(selectedManagerId);
    managerIds.value = currentManagerIds.join(',');
}

function removeManager(button) {
    const managerItem = button.closest('.list-group-item');
    const managerId = managerItem.getAttribute('data-manager-id');
    const managerIds = document.getElementById('managerIds');

    // Remove from list
    managerItem.remove();

    // Update hidden input with manager IDs
    const currentManagerIds = managerIds.value.split(',');
    const updatedManagerIds = currentManagerIds.filter(id => id !== managerId);
    managerIds.value = updatedManagerIds.join(',');
}

function addManagerToUser(userId) {
    const select = document.getElementById(`managerSelect_${userId}`);
    const managerId = select.value;
    const selectedOption = select.options[select.selectedIndex];
    const managerEmail = selectedOption.text;

    if (!managerId) return;

    // Check if manager is already in the list
    const managersList = document.getElementById(`managersList_${userId}`);
    if (managersList.querySelector(`[data-manager-id="${managerId}"]`)) {
        alert('This manager is already assigned to the user');
        select.value = '';
        return;
    }

    fetch('/users/update-manager', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: `user_id=${userId}&manager_id=${managerId}&action=add`
    })
    .then(response => {
        // Check if the response is ok (status in the range 200-299)
        if (!response.ok) {
            // If not ok, throw an error with status
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        return response.json();
    })
    .then(data => {
        if (data.success) {
            const managerDiv = document.createElement('div');
            managerDiv.className = 'd-flex align-items-center mb-1';
            managerDiv.setAttribute('data-manager-id', managerId);
            managerDiv.innerHTML = `
                <span class="me-2">${managerEmail}</span>
                <button type="button" class="btn btn-sm btn-danger" onclick="removeManagerFromUser('${userId}', '${managerId}')">
                    <i class="fas fa-times"></i>
                </button>
            `;
            managersList.appendChild(managerDiv);
            
            // Hide the selected option instead of removing it
            selectedOption.style.display = 'none';
            select.value = '';
        } else {
            // More detailed error message
            throw new Error(data.error || 'Failed to add manager');
        }
    })
    .catch(error => {
        console.error('Error:', error);
        alert(`An error occurred while adding manager: ${error.message}`);
    });
}

function removeManagerFromUser(userId, managerId) {
    fetch('/users/update-manager', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: `user_id=${userId}&manager_id=${managerId}&action=remove`
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            // Remove manager from list
            const managersList = document.getElementById(`managersList_${userId}`);
            const managerDiv = managersList.querySelector(`[data-manager-id="${managerId}"]`);
            if (managerDiv) {
                managerDiv.remove();
            }
            
            // Show the option in select again
            const select = document.getElementById(`managerSelect_${userId}`);
            const options = select.querySelectorAll('option');
            for (let option of options) {
                if (option.value === managerId) {
                    option.style.display = '';
                    break;
                }
            }
        } else {
            alert('Failed to remove manager');
        }
    })
    .catch(error => {
        console.error('Error:', error);
        alert('An error occurred while removing manager');
    });
}