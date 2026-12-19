function changeMonth(offset) {
      const currentMonthSpan = document.getElementById('currentMonth');
      const [month, year] = currentMonthSpan.textContent.split(' ');
      
      // Calculate new date
      const currentDate = new Date(`${month} 1, ${year}`);
      currentDate.setMonth(currentDate.getMonth() + offset);
      
      // Show loading spinner
     const spinner = document.getElementById('loadingSpinner');
     spinner.style.display = 'inline-block';
     spinner.style.position = 'absolute';
     spinner.style.right = '10px';
     spinner.style.top = '10px';
     
     // Fetch new calendar data
     fetch(`/dashboard/calendar?year=${currentDate.getFullYear()}&month=${currentDate.getMonth() + 1}`)
         .then(response => response.json())
         .then(data => {
             // Update month display
             currentMonthSpan.textContent = data.current_month;
             
             // Update calendar grid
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
             
             const today = new Date();
             data.calendar_data.forEach(week => {
                 week.forEach((day, index) => {
                     const classes = [
                         'calendar-day',
                         day.is_weekend ? 'weekend' : '',
                         !day.is_current_month ? 'other-month' : '',
                         (parseInt(day.date) === today.getDate() && 
                          data.current_year === today.getFullYear() && 
                          data.current_month_num === today.getMonth() + 1) ? 'today' : ''
                     ].filter(Boolean).join(' ');
                     
                     let hoursClass = '';
                     if (day.hours >= 9) hoursClass = 'text-warning';
                     else if (day.hours >= 7) hoursClass = 'text-success';
                     else if (day.hours >= 5) hoursClass = 'text-info';
                     else if (day.hours > 0) hoursClass = 'text-danger';
                     
                     newHtml += `
                         <div class="${classes}">
                             <div class="date">${day.date}</div>
                             ${day.hours > 0 ? `<div class="hours ${hoursClass}">${day.hours}</div>` : ''}
                         </div>
                     `;
                 });
             });
             
             calendarGrid.innerHTML = newHtml;
             
             // Add click event listeners to calendar days
             const calendarDays = document.querySelectorAll('.calendar-day');
             calendarDays.forEach(day => {
                 day.addEventListener('click', function() {
                     const dateElement = this.querySelector('.date');
                     if (dateElement && dateElement.textContent.trim() !== '') {
                         const selectedDate = `${currentDate.getFullYear()}-${String(currentDate.getMonth() + 1).padStart(2, '0')}-${String(dateElement.textContent).padStart(2, '0')}`;
                         window.location.href = `/time-entries?date=${selectedDate}`;
                     }
                 });
             });
         })
         .catch(error => {
             console.error('Error fetching calendar data:', error);
         })
         .finally(() => {
             // Hide loading spinner
             spinner.style.display = 'none';
         });
}

document.addEventListener('DOMContentLoaded', function() {
    // Add click event listeners to initial calendar days
    const calendarDays = document.querySelectorAll('.calendar-day');
    calendarDays.forEach(day => {
        day.addEventListener('click', function() {
            const dateElement = this.querySelector('.date');
            const monthSpan = document.getElementById('currentMonth');
            const [month, year] = monthSpan.textContent.split(' ');
            
            if (dateElement && dateElement.textContent.trim() !== '') {
                const selectedDate = `${year}-${String(new Date(month + ' 1, ' + year).getMonth() + 1).padStart(2, '0')}-${String(dateElement.textContent).padStart(2, '0')}`;
                window.location.href = `/time-entries?date=${selectedDate}`;
            }
        });
    });

    // Add today's date highlighting for initial load
    const today = new Date();
    const monthSpan = document.getElementById('currentMonth');
    const [month, year] = monthSpan.textContent.split(' ');
    const currentMonthDate = new Date(month + ' 1, ' + year);

    calendarDays.forEach(day => {
        const dateElement = day.querySelector('.date');
        if (dateElement && dateElement.textContent.trim() !== '') {
            const dayDate = parseInt(dateElement.textContent);
            const isToday = (dayDate === today.getDate() && 
                              currentMonthDate.getMonth() === today.getMonth() && 
                              currentMonthDate.getFullYear() === today.getFullYear());

            if (isToday) {
                day.classList.add('today');
            }
        }
    });
});
      // Remove duplicate code

document.addEventListener('DOMContentLoaded', function() {
    // Add click event listeners to initial calendar days
    const calendarDays = document.querySelectorAll('.calendar-day');
    calendarDays.forEach(day => {
        day.addEventListener('click', function() {
            const dateElement = this.querySelector('.date');
            const monthSpan = document.getElementById('currentMonth');
            const [month, year] = monthSpan.textContent.split(' ');
            
            if (dateElement && dateElement.textContent.trim() !== '') {
                const selectedDate = `${year}-${String(new Date(month + ' 1, ' + year).getMonth() + 1).padStart(2, '0')}-${String(dateElement.textContent).padStart(2, '0')}`;
                window.location.href = `/time-entries?date=${selectedDate}`;
            }
        });
    });

    // Add today's date highlighting for initial load
    const today = new Date();
    const monthSpan = document.getElementById('currentMonth');
    const [month, year] = monthSpan.textContent.split(' ');
    const currentMonthDate = new Date(month + ' 1, ' + year);

    calendarDays.forEach(day => {
        const dateElement = day.querySelector('.date');
        if (dateElement && dateElement.textContent.trim() !== '') {
            const dayDate = parseInt(dateElement.textContent);
            const isToday = (dayDate === today.getDate() && 
                              currentMonthDate.getMonth() === today.getMonth() && 
                              currentMonthDate.getFullYear() === today.getFullYear());

            if (isToday) {
                day.classList.add('today');
            }
        }
    });
});