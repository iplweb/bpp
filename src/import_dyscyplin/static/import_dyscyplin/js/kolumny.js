// Określanie kolumn importu dyscyplin: identyfikator strony (web_page_uid)
// do powiadomień o postępie. Przeniesione ze skryptu inline
// import_dyscyplin_kolumny.html (CSP bez 'unsafe-inline').
$(document).ready(function () {
    document.getElementsByName("web_page_uid")[0].value = channelsBroadcast.messageCookieId;
});
