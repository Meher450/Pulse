function changeMonth(offset) {
    const currentMonthSpan = document.getElementById('currentMonth');
    const [month, year] = currentMonthSpan.textContent.split(' ');
    
    // Calculate new date
    const date = new Date(`${month} 1, ${year}`);
    date.setMonth(date.getMonth() + offset);
    
    // Show loading spinner
    const spinner = document.getElementById('loadingSpinner');
    spinner.style.display = 'inline-block';
    
    // Fetch new data
    fetch(`/manager/time-reporting?year=${date.getFullYear()}&month=${date.getMonth() + 1}`, {
        headers: {
            'X-Requested-With': 'XMLHttpRequest'
        }
    })
    .then(response => response.json())
    .then(data => {
        // Update month display
        currentMonthSpan.textContent = data.current_month;
        
        // Update table content
        const tbody = document.querySelector('.table tbody');
        tbody.innerHTML = data.reportee_stats.map(stat => `
            <tr>
                <td>${stat.name}</td>
                <td>${stat.days_logged}</td>
                <td>${stat.total_hours.toFixed(1)}</td>
            </tr>
        `).join('');
        
        // Reattach search and sorting functionality
        initializeSearch();
        initializeSorting();
    })
    .catch(error => {
        console.error('Error fetching data:', error);
        alert('Failed to load data for the selected month');
    })
    .finally(() => {
        // Hide loading spinner
        spinner.style.display = 'none';
    });
}

function initializeSearch() {
    const searchInput = document.getElementById('userSearch');
    const tableRows = document.querySelectorAll('.table tbody tr');

    searchInput.addEventListener('input', function() {
        const searchTerm = this.value.toLowerCase();
        
        tableRows.forEach(row => {
            const userName = row.querySelector('td:first-child').textContent.toLowerCase();
            if (userName.includes(searchTerm)) {
                row.style.display = '';
            } else {
                row.style.display = 'none';
            }
        });
    });
}

let currentSort = { column: null, direction: 'asc' };

function sortTable(column) {
    const tbody = document.querySelector('.table tbody');
    const rows = Array.from(tbody.querySelectorAll('tr'));
    
    // Determine sort direction
    if (currentSort.column === column) {
        currentSort.direction = currentSort.direction === 'asc' ? 'desc' : 'asc';
    } else {
        currentSort.column = column;
        currentSort.direction = 'asc';
    }
    
    // Update sort icons
    updateSortIcons(column, currentSort.direction);
    
    // Sort rows
    rows.sort((a, b) => {
        let aValue, bValue;
        
        if (column === 'days') {
            aValue = parseInt(a.children[1].textContent) || 0;
            bValue = parseInt(b.children[1].textContent) || 0;
        } else if (column === 'hours') {
            aValue = parseFloat(a.children[2].textContent) || 0;
            bValue = parseFloat(b.children[2].textContent) || 0;
        }
        
        if (currentSort.direction === 'asc') {
            return aValue - bValue;
        } else {
            return bValue - aValue;
        }
    });
    
    // Reappend sorted rows
    rows.forEach(row => tbody.appendChild(row));
}

function updateSortIcons(activeColumn, direction) {
    // Reset all icons
    document.querySelectorAll('.sort-icon').forEach(icon => {
        icon.className = 'fas fa-sort sort-icon';
    });
    
    // Update active column icon
    const activeIcon = document.querySelector(`[data-column="${activeColumn}"]`);
    if (activeIcon) {
        activeIcon.className = `fas fa-sort-${direction === 'asc' ? 'up' : 'down'} sort-icon`;
    }
}

function initializeSorting() {
    document.querySelectorAll('.sortable').forEach(th => {
        th.addEventListener('click', function() {
            const column = this.getAttribute('data-sort');
            sortTable(column);
        });
    });
}

document.addEventListener('DOMContentLoaded', function() {
    initializeSearch();
    initializeSorting();
});