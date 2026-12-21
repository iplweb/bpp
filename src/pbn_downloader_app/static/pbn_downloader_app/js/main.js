/*
 * Panel pobierania danych z PBN (pbn_downloader_app:main).
 * Przeniesione ze skryptu inline (CSP bez 'unsafe-inline').
 * Adresy URL przychodzą z atrybutów data-url-* elementu #pbn-downloader-urls.
 */
$(document).ready(function() {
    var URLS = document.getElementById('pbn-downloader-urls').dataset;

    // Check task status on page load and then periodically
    checkTaskStatus();
    checkPeopleTaskStatus();
    checkJournalsTaskStatus();
    var statusInterval = setInterval(function() {
        checkTaskStatus();
        checkPeopleTaskStatus();
        checkJournalsTaskStatus();
    }, 5000); // Check every 5 seconds

    // Publication download button click handler
    $('#download-btn').click(function() {
        var btn = $(this);
        if (btn.hasClass('disabled')) return false;

        btn.addClass('disabled').html('<i class="fi-refresh"></i> Rozpoczynam pobieranie...');

        $.ajax({
            url: URLS.urlStartDownload,
            type: 'POST',
            headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]').val() },
            success: function(data) {
                if (data.success) {
                    checkTaskStatus();
                } else {
                    alert('Błąd: ' + data.error);
                    btn.removeClass('disabled').html('<i class="fi-cloud-download"></i> Pobierz publikacje z PBN');
                }
            },
            error: function() {
                alert('Wystąpił błąd podczas komunikacji z serwerem');
                btn.removeClass('disabled').html('<i class="fi-cloud-download"></i> Pobierz publikacje z PBN');
            }
        });
    });

    // People download button click handler
    $('#people-download-btn').click(function() {
        var btn = $(this);
        if (btn.hasClass('disabled')) return false;

        btn.addClass('disabled').html('<i class="fi-refresh"></i> Rozpoczynam pobieranie...');

        $.ajax({
            url: URLS.urlStartPeopleDownload,
            type: 'POST',
            headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]').val() },
            success: function(data) {
                if (data.success) {
                    checkPeopleTaskStatus();
                } else {
                    alert('Błąd: ' + data.error);
                    btn.removeClass('disabled').html('<i class="fi-torsos-all"></i> Pobierz osoby z PBN');
                }
            },
            error: function() {
                alert('Wystąpił błąd podczas komunikacji z serwerem');
                btn.removeClass('disabled').html('<i class="fi-torsos-all"></i> Pobierz osoby z PBN');
            }
        });
    });

    // Retry button handlers
    $(document).on('click', '#retry-btn', function() {
        var btn = $(this);
        if (btn.hasClass('disabled')) return false;
        btn.addClass('disabled').html('<i class="fi-refresh"></i> Ponawiam...');

        $.ajax({
            url: URLS.urlRetryTask,
            type: 'POST',
            headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]').val() },
            success: function(data) {
                if (data.success) {
                    checkTaskStatus();
                } else {
                    alert('Błąd: ' + data.error);
                    btn.removeClass('disabled').html('<i class="fi-refresh"></i> Spróbuj ponownie');
                }
            },
            error: function() {
                alert('Wystąpił błąd podczas komunikacji z serwerem');
                btn.removeClass('disabled').html('<i class="fi-refresh"></i> Spróbuj ponownie');
            }
        });
    });

    $(document).on('click', '#people-retry-btn', function() {
        var btn = $(this);
        if (btn.hasClass('disabled')) return false;
        btn.addClass('disabled').html('<i class="fi-refresh"></i> Ponawiam...');

        $.ajax({
            url: URLS.urlRetryPeopleTask,
            type: 'POST',
            headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]').val() },
            success: function(data) {
                if (data.success) {
                    checkPeopleTaskStatus();
                } else {
                    alert('Blad: ' + data.error);
                    btn.removeClass('disabled').html('<i class="fi-refresh"></i> Ponow');
                }
            },
            error: function() {
                alert('Wystapil blad podczas komunikacji z serwerem');
                btn.removeClass('disabled').html('<i class="fi-refresh"></i> Ponow');
            }
        });
    });

    // Journals download button click handler
    $('#journals-download-btn').click(function() {
        var btn = $(this);
        if (btn.hasClass('disabled')) return false;

        btn.addClass('disabled').html('<i class="fi-refresh"></i> Rozpoczynam pobieranie...');

        $.ajax({
            url: URLS.urlStartJournalsDownload,
            type: 'POST',
            headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]').val() },
            success: function(data) {
                if (data.success) {
                    checkJournalsTaskStatus();
                } else {
                    alert('Blad: ' + data.error);
                    btn.removeClass('disabled').html('<i class="fi-book"></i> Pobierz zrodla z PBN');
                }
            },
            error: function() {
                alert('Wystapil blad podczas komunikacji z serwerem');
                btn.removeClass('disabled').html('<i class="fi-book"></i> Pobierz zrodla z PBN');
            }
        });
    });

    $(document).on('click', '#journals-retry-btn', function() {
        var btn = $(this);
        if (btn.hasClass('disabled')) return false;
        btn.addClass('disabled').html('<i class="fi-refresh"></i> Ponawiam...');

        $.ajax({
            url: URLS.urlRetryJournalsTask,
            type: 'POST',
            headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]').val() },
            success: function(data) {
                if (data.success) {
                    checkJournalsTaskStatus();
                } else {
                    alert('Blad: ' + data.error);
                    btn.removeClass('disabled').html('<i class="fi-refresh"></i> Ponow');
                }
            },
            error: function() {
                alert('Wystapil blad podczas komunikacji z serwerem');
                btn.removeClass('disabled').html('<i class="fi-refresh"></i> Ponow');
            }
        });
    });

    // Publications task status functions
    function checkTaskStatus() {
        $.ajax({
            url: URLS.urlTaskStatus,
            type: 'GET',
            success: function(data) { updateTaskStatus(data); },
            error: function() { console.log('Error checking task status'); }
        });
    }

    function updateTaskStatus(data) {
        var downloadBtn = $('#download-btn');
        var taskStatus = $('#task-status');
        var taskRunning = $('#task-running');
        var taskCompleted = $('#task-completed');
        var taskFailed = $('#task-failed');
        var taskNoData = $('#task-no-data');
        var taskOutdated = $('#task-outdated');

        taskRunning.hide();
        taskCompleted.hide();
        taskFailed.hide();
        taskNoData.hide();
        taskOutdated.hide();

        if (data.is_running) {
            downloadBtn.addClass('disabled').html('<i class="fi-refresh"></i> Pobieranie w toku...');
            taskStatus.show();
            taskRunning.show();

            if (data.latest_task) {
                var task = data.latest_task;
                if (task.current_step) $('#current-step').text(task.current_step);
                if (task.progress_percentage !== undefined && task.progress_percentage !== null) {
                    var percentage = Math.max(0, Math.min(100, parseInt(task.progress_percentage)));
                    $('#progress-percentage').text(percentage + '%');
                    $('#progress-meter').css('width', percentage + '%');
                }

                var details = [];
                if (task.publications_processed > 0 || task.total_publications) {
                    details.push('Publikacje: ' + (task.publications_processed || 0) +
                                (task.total_publications ? '/' + task.total_publications : ''));
                }
                if (task.statements_processed > 0 || task.total_statements) {
                    details.push('Oświadczenia: ' + (task.statements_processed || 0) +
                                (task.total_statements ? '/' + task.total_statements : ''));
                }
                $('#progress-details').text(details.join(', '));
            }
        } else if (data.latest_task) {
            var task = data.latest_task;
            if (task.status === 'completed') {
                downloadBtn.removeClass('disabled').html('<i class="fi-cloud-download"></i> Pobierz publikacje z PBN');
                taskStatus.show();
                taskCompleted.show();
                $('#last-update').text(formatDate(task.completed_at));
                $('#task-user').text(task.user);
                if (task.is_outdated) {
                    taskOutdated.show();
                }
            } else if (task.status === 'failed') {
                downloadBtn.removeClass('disabled').html('<i class="fi-cloud-download"></i> Pobierz publikacje z PBN');
                taskStatus.show();
                taskFailed.show();
                $('#error-message').text(task.error_message || 'Nieznany błąd');
                $('#error-time').text(formatDate(task.completed_at));
            }
        } else {
            downloadBtn.removeClass('disabled').html('<i class="fi-cloud-download"></i> Pobierz publikacje z PBN');
            taskStatus.show();
            taskNoData.show();
        }
    }

    // People task status functions
    function checkPeopleTaskStatus() {
        $.ajax({
            url: URLS.urlPeopleTaskStatus,
            type: 'GET',
            success: function(data) { updatePeopleTaskStatus(data); },
            error: function() { console.log('Error checking people task status'); }
        });
    }

    function updatePeopleTaskStatus(data) {
        var peopleDownloadBtn = $('#people-download-btn');
        var peopleTaskStatus = $('#people-task-status');
        var peopleTaskRunning = $('#people-task-running');
        var peopleTaskCompleted = $('#people-task-completed');
        var peopleTaskFailed = $('#people-task-failed');
        var peopleTaskNoData = $('#people-task-no-data');
        var peopleTaskOutdated = $('#people-task-outdated');

        peopleTaskRunning.hide();
        peopleTaskCompleted.hide();
        peopleTaskFailed.hide();
        peopleTaskNoData.hide();
        peopleTaskOutdated.hide();

        if (data.is_running) {
            peopleDownloadBtn.addClass('disabled').html('<i class="fi-refresh"></i> Pobieranie w toku...');
            peopleTaskStatus.show();
            peopleTaskRunning.show();

            if (data.latest_task) {
                var task = data.latest_task;
                if (task.current_step) $('#people-current-step').text(task.current_step);
                if (task.progress_percentage !== undefined && task.progress_percentage !== null) {
                    var percentage = Math.max(0, Math.min(100, parseInt(task.progress_percentage)));
                    $('#people-progress-percentage').text(percentage + '%');
                    $('#people-progress-meter').css('width', percentage + '%');
                }

                var details = [];
                if (task.people_processed > 0 || task.total_people) {
                    details.push('Osoby: ' + (task.people_processed || 0) +
                                (task.total_people ? '/' + task.total_people : ''));
                }
                $('#people-progress-details').text(details.join(', '));
            }
        } else if (data.latest_task) {
            var task = data.latest_task;
            if (task.status === 'completed') {
                peopleDownloadBtn.removeClass('disabled').html('<i class="fi-torsos-all"></i> Pobierz osoby z PBN');
                peopleTaskStatus.show();
                peopleTaskCompleted.show();
                $('#people-last-update').text(formatDate(task.completed_at));
                $('#people-task-user').text(task.user);
                if (task.is_outdated) {
                    peopleTaskOutdated.show();
                }
            } else if (task.status === 'failed') {
                peopleDownloadBtn.removeClass('disabled').html('<i class="fi-torsos-all"></i> Pobierz osoby z PBN');
                peopleTaskStatus.show();
                peopleTaskFailed.show();
                $('#people-error-message').text(task.error_message || 'Nieznany błąd');
                $('#people-error-time').text(formatDate(task.completed_at));
            }
        } else {
            peopleDownloadBtn.removeClass('disabled').html('<i class="fi-torsos-all"></i> Pobierz osoby z PBN');
            peopleTaskStatus.show();
            peopleTaskNoData.show();
        }
    }

    // Journals task status functions
    function checkJournalsTaskStatus() {
        $.ajax({
            url: URLS.urlJournalsTaskStatus,
            type: 'GET',
            success: function(data) { updateJournalsTaskStatus(data); },
            error: function() { console.log('Error checking journals task status'); }
        });
    }

    function updateJournalsTaskStatus(data) {
        var journalsDownloadBtn = $('#journals-download-btn');
        var journalsTaskStatus = $('#journals-task-status');
        var journalsTaskRunning = $('#journals-task-running');
        var journalsTaskCompleted = $('#journals-task-completed');
        var journalsTaskFailed = $('#journals-task-failed');
        var journalsTaskNoData = $('#journals-task-no-data');
        var journalsTaskOutdated = $('#journals-task-outdated');

        journalsTaskRunning.hide();
        journalsTaskCompleted.hide();
        journalsTaskFailed.hide();
        journalsTaskNoData.hide();
        journalsTaskOutdated.hide();

        if (data.is_running) {
            journalsDownloadBtn.addClass('disabled').html('<i class="fi-refresh"></i> Pobieranie w toku...');
            journalsTaskStatus.show();
            journalsTaskRunning.show();

            if (data.latest_task) {
                var task = data.latest_task;
                if (task.current_step) $('#journals-current-step').text(task.current_step);
                if (task.progress_percentage !== undefined && task.progress_percentage !== null) {
                    var percentage = Math.max(0, Math.min(100, parseInt(task.progress_percentage)));
                    $('#journals-progress-percentage').text(percentage + '%');
                    $('#journals-progress-meter').css('width', percentage + '%');
                }

                var details = [];
                if (task.journals_processed > 0 || task.total_journals) {
                    details.push('Zrodla: ' + (task.journals_processed || 0) +
                                (task.total_journals ? '/' + task.total_journals : ''));
                }
                if (task.zrodla_integrated > 0) {
                    details.push('Zintegrowano: ' + task.zrodla_integrated);
                }
                $('#journals-progress-details').text(details.join(', '));
            }
        } else if (data.latest_task) {
            var task = data.latest_task;
            if (task.status === 'completed') {
                journalsDownloadBtn.removeClass('disabled').html('<i class="fi-book"></i> Pobierz zrodla z PBN');
                journalsTaskStatus.show();
                journalsTaskCompleted.show();
                $('#journals-last-update').text(formatDate(task.completed_at));
                $('#journals-task-user').text(task.user);
                if (task.is_outdated) {
                    journalsTaskOutdated.show();
                }
            } else if (task.status === 'failed') {
                journalsDownloadBtn.removeClass('disabled').html('<i class="fi-book"></i> Pobierz zrodla z PBN');
                journalsTaskStatus.show();
                journalsTaskFailed.show();
                $('#journals-error-message').text(task.error_message || 'Nieznany blad');
                $('#journals-error-time').text(formatDate(task.completed_at));
            }
        } else {
            journalsDownloadBtn.removeClass('disabled').html('<i class="fi-book"></i> Pobierz zrodla z PBN');
            journalsTaskStatus.show();
            journalsTaskNoData.show();
        }
    }

    function formatDate(isoString) {
        if (!isoString) return '';
        var date = new Date(isoString);
        return date.toLocaleString('pl-PL');
    }

    // Cancel section visibility management
    var publicationsRunning = false;
    var peopleRunning = false;
    var journalsRunning = false;
    var publicationsStalled = false;
    var peopleStalled = false;
    var journalsStalled = false;

    function updateCancelSection() {
        var anyRunning = publicationsRunning || peopleRunning || journalsRunning;
        if (anyRunning) {
            $('#cancel-buttons-section').show();
        } else {
            $('#cancel-buttons-section').hide();
        }

        // Update publications cancel
        if (publicationsRunning) {
            $('#cancel-publications-wrapper').show();
            if (publicationsStalled) {
                $('#publications-stalled-badge').show();
            } else {
                $('#publications-stalled-badge').hide();
            }
        } else {
            $('#cancel-publications-wrapper').hide();
        }

        // Update people cancel
        if (peopleRunning) {
            $('#cancel-people-wrapper').show();
            if (peopleStalled) {
                $('#people-stalled-badge').show();
            } else {
                $('#people-stalled-badge').hide();
            }
        } else {
            $('#cancel-people-wrapper').hide();
        }

        // Update journals cancel
        if (journalsRunning) {
            $('#cancel-journals-wrapper').show();
            if (journalsStalled) {
                $('#journals-stalled-badge').show();
            } else {
                $('#journals-stalled-badge').hide();
            }
        } else {
            $('#cancel-journals-wrapper').hide();
        }
    }

    // Override status update functions to track running/stalled state
    var originalUpdateTaskStatus = updateTaskStatus;
    updateTaskStatus = function(data) {
        publicationsRunning = data.is_running;
        publicationsStalled = data.latest_task && data.latest_task.is_stalled;
        originalUpdateTaskStatus(data);
        updateCancelSection();
    };

    var originalUpdatePeopleTaskStatus = updatePeopleTaskStatus;
    updatePeopleTaskStatus = function(data) {
        peopleRunning = data.is_running;
        peopleStalled = data.latest_task && data.latest_task.is_stalled;
        originalUpdatePeopleTaskStatus(data);
        updateCancelSection();
    };

    var originalUpdateJournalsTaskStatus = updateJournalsTaskStatus;
    updateJournalsTaskStatus = function(data) {
        journalsRunning = data.is_running;
        journalsStalled = data.latest_task && data.latest_task.is_stalled;
        originalUpdateJournalsTaskStatus(data);
        updateCancelSection();
    };

    // Cancel button click handlers
    $('#cancel-publications-btn').click(function() {
        if (!confirm('Czy na pewno chcesz anulowac zadanie pobierania publikacji?')) {
            return;
        }
        var btn = $(this);
        if (btn.hasClass('disabled')) return false;
        btn.addClass('disabled').html('<span class="fi-refresh"></span> Anulowanie...');

        $.ajax({
            url: URLS.urlCancelTask,
            type: 'POST',
            headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]').val() },
            success: function(data) {
                if (data.success) {
                    checkTaskStatus();
                } else {
                    alert('Blad: ' + data.error);
                }
                btn.removeClass('disabled').html('<span class="fi-x"></span> Anuluj');
            },
            error: function() {
                alert('Wystapil blad podczas komunikacji z serwerem');
                btn.removeClass('disabled').html('<span class="fi-x"></span> Anuluj');
            }
        });
    });

    $('#cancel-people-btn').click(function() {
        if (!confirm('Czy na pewno chcesz anulowac zadanie pobierania osob?')) {
            return;
        }
        var btn = $(this);
        if (btn.hasClass('disabled')) return false;
        btn.addClass('disabled').html('<span class="fi-refresh"></span> Anulowanie...');

        $.ajax({
            url: URLS.urlCancelPeopleTask,
            type: 'POST',
            headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]').val() },
            success: function(data) {
                if (data.success) {
                    checkPeopleTaskStatus();
                } else {
                    alert('Blad: ' + data.error);
                }
                btn.removeClass('disabled').html('<span class="fi-x"></span> Anuluj');
            },
            error: function() {
                alert('Wystapil blad podczas komunikacji z serwerem');
                btn.removeClass('disabled').html('<span class="fi-x"></span> Anuluj');
            }
        });
    });

    $('#cancel-journals-btn').click(function() {
        if (!confirm('Czy na pewno chcesz anulowac zadanie pobierania zrodel?')) {
            return;
        }
        var btn = $(this);
        if (btn.hasClass('disabled')) return false;
        btn.addClass('disabled').html('<span class="fi-refresh"></span> Anulowanie...');

        $.ajax({
            url: URLS.urlCancelJournalsTask,
            type: 'POST',
            headers: { 'X-CSRFToken': $('[name=csrfmiddlewaretoken]').val() },
            success: function(data) {
                if (data.success) {
                    checkJournalsTaskStatus();
                } else {
                    alert('Blad: ' + data.error);
                }
                btn.removeClass('disabled').html('<span class="fi-x"></span> Anuluj');
            },
            error: function() {
                alert('Wystapil blad podczas komunikacji z serwerem');
                btn.removeClass('disabled').html('<span class="fi-x"></span> Anuluj');
            }
        });
    });
});
