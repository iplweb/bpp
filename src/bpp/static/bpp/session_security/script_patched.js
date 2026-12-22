/*

 Kopia session_security/static/session_security/script.js dla admina.

 Różnice względem oryginału:
 - używa grp.jQuery / django.jQuery,
 - śledzi zmiany formularza dopiero po załadowaniu widżetów,
 - expire() wylogowuje także ze strony, która pilnuje niezapisanych zmian
   (inne procedury beforeunload) albo jest wynikiem POST-u — oryginał robi
   location.reload(), a przeglądarka pyta wtedy „Opuścić stronę?” /
   „Wysłać formularz ponownie?” i dane zostają na ekranie.
 */
// Use 'yourlabs' as namespace.;
if (window.yourlabs == undefined) window.yourlabs = {};

// Session security constructor. These are the required options:
//
// - pingUrl: url to ping with last activity in this tab to get global last
//   activity time,
// - warnAfter: number of seconds of inactivity before warning,
// - expireAfter: number of seconds of inactivity before expiring the session.
//
// Optional options:
//
// - confirmFormDiscard: message that will be shown when the user tries to
//   leave a page with unsaved form data. Setting this will enable an
//   onbeforeunload handler that doesn't block expire().
// - events: a list of event types to watch for activity updates.
// - returnToUrl: a url to redirect users to expired sessions to. If this is not defined we just reload the page
yourlabs.SessionSecurity = function(options) {
    // Detect if we're in admin panel and use appropriate jQuery
    var $ = (typeof grp !== 'undefined' && grp.jQuery) ? grp.jQuery :
           (typeof django !== 'undefined' && django.jQuery) ? django.jQuery :
           window.jQuery || window.$;

    // **HTML element** that should show to warn the user that his session will
    // expire.
    this.$warning = $('#session_security_warning');
    this.$ = $; // Store jQuery reference for use in prototype methods

    // Last recorded activity datetime.
    this.lastActivity = new Date();

    // Flag to track if page is fully initialized (prevent false positives during widget initialization)
    this.trackingEnabled = false;

    // Events that would trigger an activity
    this.events = ['mousemove', 'scroll', 'keyup', 'click', 'touchstart', 'touchend', 'touchmove'];

    // Merge the options dict here.
    $.extend(this, options);

    // Bind activity events to update this.lastActivity.
    var $document = $(document);
    for(var i=0; i<this.events.length; i++) {
        if ($document[this.events[i]]) {
            $document[this.events[i]]($.proxy(this.activity, this));
        }
    }

    // Po wygaśnięciu sesji żadna procedura beforeunload nie może zatrzymać
    // wylogowania. Nasłuch w fazie przechwytywania, dodany w <head>, idzie
    // przed procedurami dodanymi później i przed window.onbeforeunload.
    var self = this;
    window.addEventListener('beforeunload', function(e) {
        if (self.expired) {
            e.stopImmediatePropagation();
        }
    }, true);

    // Initialize timers.
    this.apply()

    if (this.confirmFormDiscard) {
        window.onbeforeunload = $.proxy(this.onbeforeunload, this);
        $document.on('change', ':input', $.proxy(this.formChange, this));
        $document.on('submit', 'form', $.proxy(this.formClean, this));
        $document.on('reset', 'form', $.proxy(this.formClean, this));

        // Enable form change tracking after page is fully loaded and widgets initialized
        // This prevents false positives from Select2, autocomplete, and other widget initializations
        var self = this;
        $(window).on('load', function() {
            // Wait additional 1 second after window load to ensure all widgets are initialized
            setTimeout(function() {
                self.trackingEnabled = true;
            }, 1000);
        });
    }
}

yourlabs.SessionSecurity.prototype = {
    // Called when there has been no activity for more than expireAfter
    // seconds.
    expire: function() {
        this.expired = true;
        clearTimeout(this.timeout);
        this.$('form[data-dirty]').removeAttr('data-dirty');
        window.onbeforeunload = null;
        // Gdyby przeglądarka mimo wszystko zatrzymała przejście, dane nie
        // zostają na widoku.
        this.hidePage();

        // Zamiast reload(): ponowne wczytanie strony z POST-u wysyła formularz
        // jeszcze raz (i przeglądarka o to pyta). GET na ten sam adres trafia
        // do middleware, które wylogowuje. replace() — bez wpisu w historii,
        // do którego dałoby się wrócić „wstecz”.
        var cel = this.returnToUrl;
        if (cel === undefined) {
            cel = window.location.href.split('#')[0];
        }
        window.location.replace(cel);
    },

    // Zasłania stronę na czas wylogowania.
    hidePage: function() {
        if (document.getElementById('session_security_expired') || !document.body) {
            return;
        }
        var zaslona = document.createElement('div');
        zaslona.id = 'session_security_expired';
        zaslona.setAttribute('role', 'alert');
        zaslona.textContent = 'Sesja wygasła. Trwa wylogowanie…';
        var styl = zaslona.style;
        styl.position = 'fixed';
        styl.top = styl.right = styl.bottom = styl.left = '0';
        styl.zIndex = '2147483647';
        styl.display = 'flex';
        styl.alignItems = 'center';
        styl.justifyContent = 'center';
        styl.background = '#fff';
        styl.color = '#333';
        styl.fontSize = '20px';
        document.body.appendChild(zaslona);
    },

    // Called when there has been no activity for more than warnAfter
    // seconds.
    showWarning: function() {
        var $ = this.$;
        this.$warning.fadeIn('slow');
        this.$warning.attr('aria-hidden', 'false');
        $('.session_security_modal').focus();
    },

    // Called to hide the warning, for example if there has been activity on
    // the server side - in another browser tab.
    hideWarning: function() {
        this.$warning.hide();
        this.$warning.attr('aria-hidden', 'true');
    },

    // Called by click, scroll, mousemove, keyup, touchstart, touchend, touchmove
    activity: function() {
        var now = new Date();
        if (now - this.lastActivity < 1000)
            // Throttle these checks to once per second
            return;

        var idleFor = Math.floor((now - this.lastActivity) / 1000);
        this.lastActivity = now;

        if (idleFor >= this.expireAfter) {
            // Enforces checking whether a user's session is expired. This
            // ensures a user being redirected instead of waiting until nextPing.
            this.expire();
        }

        if (this.$warning.is(':visible')) {
            // Inform the server that the user came back manually, this should
            // block other browser tabs from expiring.
            this.ping();
            // The hideWarning should only be called when the warning is visible
            this.hideWarning();
        }
    },

    // Hit the PingView with the number of seconds since last activity.
    ping: function() {
        var $ = this.$;
        var idleFor = Math.floor((new Date() - this.lastActivity) / 1000);

        $.ajax(this.pingUrl, {
            data: {idleFor: idleFor},
            cache: false,
            success: $.proxy(this.pong, this),
            // In case of network error, we still want to hide potentially
            // confidential data !!
            error: $.proxy(this.apply, this),
            dataType: 'json',
            type: 'get'
        });
    },

    // Callback to process PingView response.
    pong: function(data) {
        if (data == 'logout') return this.expire();

        this.lastActivity = new Date();
        this.lastActivity.setSeconds(this.lastActivity.getSeconds() - data);
        this.apply();
    },

    // Apply warning or expiry, setup next ping
    apply: function() {
        var $ = this.$;
        // Cancel timeout if any, since we're going to make our own
        clearTimeout(this.timeout);

        var idleFor = Math.floor((new Date() - this.lastActivity) / 1000);

        if (idleFor >= this.expireAfter) {
            return this.expire();
        } else if (idleFor >= this.warnAfter) {
            this.showWarning();
            nextPing = this.expireAfter - idleFor;
        } else {
            this.hideWarning();
            nextPing = this.warnAfter - idleFor;
        }

        // setTimeout expects the timeout value not to exceed
        // a 32-bit unsigned int, so cap the value
        var milliseconds = Math.min(nextPing * 1000, 2147483647)
        this.timeout = setTimeout($.proxy(this.ping, this), milliseconds);
    },

    // onbeforeunload handler.
    onbeforeunload: function(e) {
        var $ = this.$;
        if ($('form[data-dirty]').length && !this.expired) {
            return this.confirmFormDiscard;
        }
    },

    // When an input change, set data-dirty attribute on its form.
    formChange: function(e) {
        var $ = this.$;

        // Don't track changes until page is fully initialized (prevents false positives from widget initialization)
        if (!this.trackingEnabled) {
            return;
        }

        // Only track user-initiated changes (isTrusted === true means real user interaction)
        if (e.isTrusted === false) {
            return;
        }

        // Ignore changes in the changelist search field
        if ($(e.target).attr('id') === 'grp-changelist-search') {
            return;
        }

        // Ignore changes in the changelist search form
        if ($(e.target).closest('form').attr('id') === 'grp-changelist-search-form') {
            return;
        }

        $(e.target).closest('form').attr('data-dirty', true);
    },

    // When a form is submitted or resetted, unset data-dirty attribute.
    formClean: function(e) {
        var $ = this.$;
        $(e.target).removeAttr('data-dirty');
    }
}
