/*
 * Strona główna (browse/uczelnia.html): „funkcja dnia” — codziennie inna
 * pozycja z listy funkcji systemu. Dane strony z atrybutów data-* elementu
 * #daily-feature-content: data-zalogowany, data-url-oswiadczenia.
 */
document.addEventListener('DOMContentLoaded', function() {
    const contentDiv = document.getElementById('daily-feature-content');
    if (!contentDiv) return;

    // Functions for anonymous users
    const anonymousFeatures = [
        {
            name: "Wyszukiwarka zaawansowana",
            description: "Potężne narzędzie do przeszukiwania bazy publikacji według wielu kryteriów: autor, tytuł, rok wydania, jednostka, typ publikacji i wiele innych. Pozwala na tworzenie złożonych zapytań z operatorami logicznymi.",
            link: "/multiseek/",
            icon: "fi-magnifying-glass"
        },
        {
            name: "Formularz wyszukiwania (Multiseek)",
            description: "Zaawansowany kreator zapytań umożliwiający budowanie skomplikowanych wyszukiwań krok po kroku. Idealne narzędzie do precyzyjnego filtrowania wyników według dowolnych kombinacji parametrów.",
            link: "/multiseek/",
            icon: "fi-page-search"
        },
        {
            name: "Przeglądanie jednostek",
            description: "Hierarchiczny widok struktury organizacyjnej uczelni. Pozwala na nawigację po wydziałach, instytutach i katedrach wraz z przypisanymi do nich publikacjami.",
            link: "/bpp/jednostki/",
            icon: "fi-home"
        },
        {
            name: "Przeglądanie autorów",
            description: "Alfabetyczna lista wszystkich autorów w systemie. Umożliwia szybkie znalezienie profilu autora i przeglądanie jego dorobku naukowego.",
            link: "/bpp/autorzy/",
            icon: "fi-torsos-all"
        },
        {
            name: "Przeglądanie źródeł",
            description: "Kompletna lista czasopism naukowych i źródeł publikacji. Zawiera informacje o punktacji, współczynnikach wpływu oraz przynależności do list ministerialnych.",
            link: "/bpp/zrodla/",
            icon: "fi-book"
        },
        {
            name: "Ranking autorów",
            description: "Zestawienie najbardziej produktywnych naukowców według różnych kryteriów: liczby publikacji, punktacji, cytowań. Pozwala na analizę dorobku w wybranych okresach.",
            link: "/bpp/raporty/ranking-autorow/wybierz/",
            icon: "fi-trophy"
        }
    ];

    // Additional functions for logged-in users
    const loggedInFeatures = [
        {
            name: "Komparator PBN",
            description: "Narzędzie do porównywania danych lokalnych z Polską Bibliografią Naukową. Pomaga wykryć różnice i synchronizować informacje o publikacjach między systemami.",
            link: "/pbn_api/komparator/",
            icon: "fi-arrows-compress"
        },
        {
            name: "Eksport do PBN",
            description: "Funkcja eksportująca wybrane publikacje do formatu zgodnego z Polską Bibliografią Naukową. Automatyzuje proces raportowania publikacji do systemu ministerialnego.",
            link: "/pbn_api/eksport/",
            icon: "fi-upload"
        },
        {
            name: "Import z systemu POLON",
            description: "Moduł importujący dane o publikacjach bezpośrednio z systemu POL-on. Oszczędza czas przy wprowadzaniu danych już istniejących w systemie ministerialnym.",
            link: "/import_polon/",
            icon: "fi-download"
        },
        {
            name: "Raport slotów - Ewaluacja",
            description: "Kompleksowy raport slotów publikacyjnych dla potrzeb ewaluacji jednostek naukowych. Automatycznie wylicza punkty i sloty zgodnie z obowiązującymi przepisami.",
            link: "/raport-slotow/",
            icon: "fi-graph-bar"
        },
        {
            name: "Raport slotów autora",
            description: "Indywidualny raport pokazujący wkład punktowy i sloty konkretnego autora. Pomocny przy ocenach pracowniczych i awansach naukowych.",
            link: "/raport-slotow/autor/",
            icon: "fi-torso"
        },
        {
            name: "Raport slotów zerowy",
            description: "Specjalny raport identyfikujący publikacje bez przypisanych slotów lub z zerowymi punktami. Pomaga w wykrywaniu błędów i uzupełnianiu brakujących danych.",
            link: "/raport-slotow/zerowy/",
            icon: "fi-alert"
        },
        {
            name: "Komparator udziałów PBN",
            description: "Narzędzie porównujące udziały procentowe autorów w publikacjach między systemem lokalnym a PBN. Wykrywa i pomaga korygować niezgodności w deklaracjach autorskich.",
            link: "/komparator-pbn-udzialy/",
            icon: "fi-percent"
        },
        {
            name: "Zgłoś publikację",
            description: "Formularz do zgłaszania nowych publikacji do bazy. Umożliwia autorom samodzielne wprowadzanie swoich prac do systemu bibliograficznego.",
            link: "/zglos_publikacje/nowe_zgloszenie/",
            icon: "fi-page-add"
        },
        {
            name: "Oświadczenia autorów",
            description: "System zarządzania oświadczeniami dotyczącymi przypisania publikacji do dyscyplin naukowych. Kluczowe dla prawidłowej ewaluacji jednostek.",
            link: contentDiv.getAttribute("data-url-oswiadczenia"),
            icon: "fi-clipboard-notes"
        },
        {
            name: "Import list ministerialnych",
            description: "Narzędzie do aktualizacji punktów i dyscyplin czasopism według wykazu czasopism MNiSW. Wczytuje plik wykazu, pokazuje podgląd zmian i zapisuje je w źródłach.",
            link: "/import_list_ministerialnych/",
            icon: "fi-list-thumbnails"
        },
        {
            name: "Import list IF",
            description: "Moduł importujący współczynniki Impact Factor z baz Clarivate Analytics. Aktualizuje wartości IF dla czasopism w systemie.",
            link: "/import_list_if/",
            icon: "fi-graph-trend"
        },
        {
            name: "Import dyscyplin",
            description: "Funkcja importująca i aktualizująca słownik dyscyplin naukowych zgodnie z klasyfikacją ministerialną.",
            link: "/import_dyscyplin/",
            icon: "fi-folder"
        },
        {
            name: "Rozbieżności dyscyplin",
            description: "Raport wykrywający niezgodności w przypisaniu publikacji do dyscyplin naukowych. Pomaga w weryfikacji poprawności deklaracji.",
            link: "/admin/rozbieznosci_dyscyplin/rozbieznosciview/?q-l=on&q=rok%3E%3D2022&pracuje_na_uczelni=tak",
            icon: "fi-x-circle"
        },
        {
            name: "Rozbieżności punktacji/kwartyli",
            description: "Porównanie Impact Factor, punktów MNiSW i kwartyli (Scopus/WoS) między źródłami a pracami; umożliwia ustawienie wartości pracy wg źródła.",
            link: "/rozbieznosci/if/",
            icon: "fi-shuffle"
        },
        {
            name: "Nowe raporty",
            description: "Zaawansowany moduł raportowania z możliwością tworzenia własnych zestawień i eksportu danych do różnych formatów.",
            link: "/nowe_raporty/",
            icon: "fi-page-export"
        },
        {
            name: "Zmiana hasła",
            description: "Panel zmiany hasła do konta w systemie BPP. Regularna zmiana hasła zwiększa bezpieczeństwo Twoich danych.",
            link: "/password_change/",
            icon: "fi-key"
        },
        {
            name: "Import pracowników",
            description: "Masowy import danych o pracownikach z plików Excel lub CSV. Przyspiesza proces wprowadzania nowych autorów do systemu.",
            link: "/import_pracownikow/",
            icon: "fi-torsos"
        }
    ];

    // Check if user is authenticated
    const isAuthenticated = Boolean(contentDiv.getAttribute("data-zalogowany"));

    // Combine anonymous features with logged-in features if authenticated
    let features = anonymousFeatures;
    if (isAuthenticated) {
        // For logged-in users, show all features
        features = [...anonymousFeatures, ...loggedInFeatures];
    }

    // Get today's date and use it as seed for deterministic selection
    const today = new Date();
    const dayOfYear = Math.floor((today - new Date(today.getFullYear(), 0, 0)) / 1000 / 60 / 60 / 24);
    const featureIndex = dayOfYear % features.length;
    const todayFeature = features[featureIndex];

    // Wstawiamy węzły (textContent), nie HTML — opis nie jest interpretowany.
    if (todayFeature) {
        const wiersz = document.createElement('div');
        wiersz.className = 'grid-x align-middle';

        const kolumnaIkony = document.createElement('div');
        kolumnaIkony.className = 'small-12 medium-2 large-1 cell text-center';
        const ikona = document.createElement('i');
        ikona.className = todayFeature.icon + ' feature-icon';
        kolumnaIkony.appendChild(ikona);

        const kolumnaTresci = document.createElement('div');
        kolumnaTresci.className = 'small-12 medium-10 large-11 cell feature-content';
        const naglowek = document.createElement('h4');
        naglowek.textContent = todayFeature.name;
        const opis = document.createElement('p');
        opis.textContent = todayFeature.description;
        const odnosnik = document.createElement('a');
        odnosnik.href = todayFeature.link;
        odnosnik.className = 'feature-button';
        const strzalka = document.createElement('i');
        strzalka.className = 'fi-arrow-right';
        odnosnik.appendChild(strzalka);
        odnosnik.appendChild(document.createTextNode('Odkryj tę funkcję'));
        kolumnaTresci.append(naglowek, opis, odnosnik);

        wiersz.append(kolumnaIkony, kolumnaTresci);
        contentDiv.replaceChildren(wiersz);
    }
});
