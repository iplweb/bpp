/*
 * Wyszukiwarka (multiseek/index.html, tylko z dostępem do zapytań):
 * podgląd zapytania DjangoQL z podświetleniem składni. Adres introspekcji:
 * data-introspections na tym <script>.
 */
(function () {
    var introspekcje = document.currentScript.getAttribute("data-introspections");
    var _dql = null;
    function getLexer() {
        if (_dql) { return _dql.lexer; }
        var ta = document.getElementById('djangoqlLexerProbe');
        if (!ta) {
            ta = document.createElement('textarea');
            ta.id = 'djangoqlLexerProbe';
            ta.style.display = 'none';
            document.body.appendChild(ta);
        }
        try {
            _dql = DjangoQL.init({
                introspections: introspekcje,
                selector: ta,
                autoResize: false
            });
        } catch (e) { return null; }
        return _dql.lexer;
    }
    window.djangoqlRenderPretty = function (query) {
        var raw = document.getElementById('djangoqlQueryRaw');
        var pre = document.getElementById('djangoqlPretty');
        if (raw) { raw.value = query || ''; }
        if (!pre) { return; }
        var lexer = getLexer();
        if (lexer && window.djangoqlPretty) {
            // xss-ok: formatAndHighlight escapuje tekst tokenów (djangoql-pretty.js)
            pre.innerHTML = window.djangoqlPretty.formatAndHighlight(query || '', lexer);
        } else {
            pre.textContent = query || '';
        }
    };
})();
