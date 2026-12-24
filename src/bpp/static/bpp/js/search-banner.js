/*
 * Baner ze skrótem „/” do wyszukiwania (search_banner.html, strona główna).
 * closeSearchBanner() woła też event-handlers.js (data-action="close-search-banner").
 */
// Check if banner was already dismissed
document.addEventListener('DOMContentLoaded', function() {
    const banner = document.getElementById('search-shortcut-banner');
    const bannerDismissed = localStorage.getItem('searchBannerDismissed');
    const dismissedDate = localStorage.getItem('searchBannerDismissedDate');

    // Show banner if not dismissed or if dismissed more than 30 days ago
    // WCAG 2.1.4: nie reklamuj skrótu, który użytkownik wyłączył.
    var skrotyWl = typeof window.bppSkrotyWlaczone !== 'function'
        || window.bppSkrotyWlaczone();
    if (skrotyWl
        && (!bannerDismissed || (dismissedDate && daysSince(dismissedDate) > 30))) {
        setTimeout(function() {
            banner.style.display = 'block';
        }, 500); // Small delay for better UX
    }
});

function daysSince(dateString) {
    const date = new Date(dateString);
    const now = new Date();
    const diffTime = Math.abs(now - date);
    const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
    return diffDays;
}

function closeSearchBanner() {
    const banner = document.getElementById('search-shortcut-banner');
    banner.classList.add('closing');

    // Save dismissal state
    localStorage.setItem('searchBannerDismissed', 'true');
    localStorage.setItem('searchBannerDismissedDate', new Date().toISOString());

    // Remove from DOM after animation
    setTimeout(function() {
        banner.style.display = 'none';
        banner.remove();
    }, 300);
}

// Also close banner when user uses the shortcut
document.addEventListener('keydown', function(e) {
    var skrotyWl = typeof window.bppSkrotyWlaczone !== 'function'
        || window.bppSkrotyWlaczone();
    if (e.key === '/' && skrotyWl && !$(e.target).is('input, textarea, select')) {
        const banner = document.getElementById('search-shortcut-banner');
        if (banner && banner.style.display !== 'none') {
            closeSearchBanner();
        }
    }
});
