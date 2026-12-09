/*
 * Widget dostępności UserWay (WCAG) — base.html, gdy USERWAY_WLACZONY.
 * Kolor widgetu: kolor główny motywu (zmienna CSS z konfiguratora wyglądu
 * albo tło przycisku Foundation).
 */
(function (d) {
    var s = d.createElement("script");

    var primaryColor = window.getComputedStyle(d.documentElement)
        .getPropertyValue("--bpp-userway-kolor").trim();
    if (!primaryColor) {
        var tempBtn = d.createElement("a");
        tempBtn.className = "button";
        tempBtn.style.display = "none";
        d.body.appendChild(tempBtn);
        primaryColor = window.getComputedStyle(tempBtn).backgroundColor;
        d.body.removeChild(tempBtn);
    }

    // rgb() → hex
    if (primaryColor && primaryColor.startsWith("rgb")) {
        var rgb = primaryColor.match(/\d+/g);
        if (rgb) {
            primaryColor = "#" +
                ("0" + parseInt(rgb[0]).toString(16)).slice(-2) +
                ("0" + parseInt(rgb[1]).toString(16)).slice(-2) +
                ("0" + parseInt(rgb[2]).toString(16)).slice(-2);
        }
    }

    if (primaryColor) {
        s.setAttribute("data-color", primaryColor);
    }
    // Pozostałe opcje widgetu (data-position, data-size, data-language,
    // data-type, data-mobile, data-trigger, data-z-index…) — dokumentacja
    // UserWay; domyślne wartości nam odpowiadają.
    s.setAttribute("data-widget_layout", "full");
    s.setAttribute("data-account", "u5BrWIqGkK");
    s.setAttribute("src", "https://cdn.userway.org/widget.js");
    (d.body || d.head).appendChild(s);
})(document);
