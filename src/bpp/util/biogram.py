"""Renderowanie biogramu autora do bezpiecznego HTML.

Biogram jest HTML-em z edytora wizualnego (``html``). Markdown (``md``) mają
już tylko biogramy przywrócone z dawnych wersji albo z kosza. Niezależnie od formatu wynik przechodzi przez ``safe_html`` (nh3),
więc istnieje dokładnie jeden punkt sanityzacji — niemożliwe jest wyrenderowanie
niezaufanego HTML-a z pominięciem czyszczenia.
"""

import markdown as _markdown
from django.utils.translation import gettext, gettext_noop

from bpp.util.text import safe_biogram_html

FORMAT_MARKDOWN = "md"
FORMAT_HTML = "html"

FORMATY_BIOGRAMU = (
    (FORMAT_MARKDOWN, "Markdown"),
    (FORMAT_HTML, "HTML"),
)

#: Nagłówek sekcji biogramu, gdy autor nie wybrał innego (FD#664).
DOMYSLNY_TYTUL_BIOGRAMU = gettext_noop("Biogram")

#: Gotowe nagłówki podpowiadane w formularzach; można też wpisać własny.
#: Zapisujemy je po polsku; na stronie w innym języku pokazujemy tłumaczenie
#: (``tytul_biogramu_wyswietlany``, FD 669).
PODPOWIEDZI_TYTULU_BIOGRAMU = (
    DOMYSLNY_TYTUL_BIOGRAMU,
    gettext_noop("O mnie"),
    gettext_noop("Nota biograficzna"),
    gettext_noop("Zainteresowania naukowe"),
)


def tytul_biogramu_wyswietlany(tytul):
    """Nagłówek biogramu do pokazania na stronie, w języku strony.

    Puste → domyślny „Biogram”. Gotowe podpowiedzi tłumaczymy; tytuł
    wpisany własnoręcznie przez autora pokazujemy tak, jak go wpisano.
    """
    tytul = (tytul or "").strip() or DOMYSLNY_TYTUL_BIOGRAMU
    if tytul in PODPOWIEDZI_TYTULU_BIOGRAMU:
        return gettext(tytul)
    return tytul


def renderuj_biogram(tekst, format):
    """Zwróć bezpieczny HTML biogramu.

    Dla ``md`` najpierw renderuje Markdown do HTML, następnie sanityzuje. Dla
    każdego innego formatu (w tym ``html``) sanityzuje wejście wprost — to
    bezpieczny domyślny wybór, bo nigdy nie przepuszcza surowego HTML-a bez
    czyszczenia.
    """
    if not tekst:
        return ""

    if format == FORMAT_MARKDOWN:
        tekst = _markdown.markdown(tekst)

    return safe_biogram_html(tekst)
