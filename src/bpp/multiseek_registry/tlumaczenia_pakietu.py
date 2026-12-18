"""Teksty pakietu django-multiseek, które poprawiamy w tłumaczeniu angielskim.

Multiseek ma msgid po angielsku z dopiskami dla tłumacza polskiego, np.
``"equals (female geder)"`` (polskie „równa”). Po włączeniu angielskiej
wersji strony (FD 669) użytkownik zobaczyłby te dopiski jako operatory.
Nasz katalog ``locale/en`` (``LOCALE_PATHS``) ma pierwszeństwo przed
katalogiem pakietu, więc tłumaczymy je tam na zwykłe angielskie słowa.

Ten moduł nie jest nigdzie importowany — istnieje tylko po to, żeby
``makemessages`` wyciągnął te msgid do naszego ``django.po`` (bez źródła
``--no-obsolete`` by je skasował). W obrębie jednego pola operatory nadal
mają różne brzmienia (pole ma operatory jednego rodzaju gramatycznego).
"""

from django.utils.translation import gettext_noop

TEKSTY_MULTISEEK = [
    gettext_noop("equals (female geder)"),
    gettext_noop("equals (no gender)"),
    gettext_noop("equals (both genders)"),
    gettext_noop("greater, than"),
    gettext_noop("greater, than (female gender)"),
    gettext_noop("greater, than (no gender)"),
    gettext_noop("lesser, than"),
    gettext_noop("lesser, than (female gender)"),
    gettext_noop("lesser, than (no gender)"),
    gettext_noop("greater or equal to(female gender)"),
    gettext_noop("greater or equal to (no gender)"),
    gettext_noop("lesser or equal to"),
    gettext_noop("lesser or equal to (female gender)"),
    gettext_noop("lesser or equal to (no gender)"),
    gettext_noop("differs (female gender)"),
    gettext_noop("differs (no gender)"),
    gettext_noop("differs (both gender)"),
    gettext_noop("not contains"),
    gettext_noop("not starts with"),
]
