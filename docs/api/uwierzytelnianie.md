# Logowanie do REST API i 2FA

Klient REST API może uzyskać dostęp przez OAuth — ten sam mechanizm, którego
używają klienci MCP. Użytkownik loguje się w przeglądarce do BPP, przechodzi
drugi składnik i zatwierdza dostęp aplikacji. Program otrzymuje token
dostępu, którym uwierzytelnia kolejne żądania. Hasło i kod 2FA wpisuje się
wyłącznie na stronie logowania.

OAuth działa także wtedy, gdy serwer MCP jest wyłączony. Nadal obowiązują
[przełączniki REST API](../administrator/rest-api.md), uprawnienia konta
i zakres zgody udzielonej aplikacji.

## Przeglądanie API w przeglądarce

Na stronie `/api/v1/` wybierz **Log in**. Formularz pod
`/api/v1/api-auth/login/` wymaga drugiego składnika, jeśli konto ma włączone
2FA. Po jego potwierdzeniu wrócisz do wybranej strony API.
Możesz również zalogować się przez zwykłą stronę BPP, w tym
logowaniem uczelnianym, i następnie otworzyć API w tej samej przeglądarce.

Konto z administracyjnym wymogiem 2FA musi najpierw skonfigurować drugi
składnik. Dotyczy to również logowania z przeglądarki API.

## Podłączenie programu przez OAuth

W kliencie obsługującym OAuth 2.0 wybierz **Authorization Code z PKCE**
i logowanie w przeglądarce. Dla przykładowego serwisu
`https://bpp.uczelnia.example` ustaw:

| Ustawienie klienta | Wartość |
|---|---|
| Authorization URL | `https://bpp.uczelnia.example/o/authorize/` |
| Token URL i odświeżanie | `https://bpp.uczelnia.example/o/token/` |
| Revocation URL | `https://bpp.uczelnia.example/o/revoke_token/` |
| Typ grantu | `authorization_code` |
| PKCE | `S256` |
| Client ID | Identyfikator z rejestracji aplikacji opisanej poniżej |
| Client secret | Puste dla klienta publicznego |
| Uwierzytelnianie klienta | `none`, z `client_id` w formularzu POST |
| Redirect URI / Callback URL | Dokładny adres zarejestrowany dla tego klienta |
| Scope | `read` |
| Resource | `https://bpp.uczelnia.example/api/v1/` |

Adresy i obsługiwane zakresy można też odczytać z dokumentu
`https://bpp.uczelnia.example/.well-known/oauth-authorization-server`.

Klient powinien sam wygenerować losowe `state` i parę PKCE dla każdego
logowania. Otwiera adres autoryzacji z tymi parametrami oraz `response_type=code`.
Po powrocie sprawdza `state`, a kod wymienia na token, przekazując
`grant_type=authorization_code`, `client_id`, ten sam `redirect_uri`, `code`
i `code_verifier`. Parametr `resource` powinien wskazywać tę samą instancję
API przy autoryzacji i wymianie kodu. Obsługę tych kroków warto powierzyć
bibliotece OAuth używanego klienta, np.
[Requests-OAuthlib][requests-oauthlib]
z `OAuth2Session(..., pkce="S256")` w Pythonie.

### Rejestracja klienta

**Aplikacja z własnym adresem HTTPS:** administrator BPP dodaje aplikację
pod `/admin/oauth2_provider/application/add/`. Ustawia nazwę rozpoznawalną
dla użytkownika, **Client type: Public**, **Authorization grant type:
Authorization code** i dokładny adres powrotu w **Redirect uris**.
Pole **Skip authorization** pozostaje wyłączone — użytkownik zatwierdza
zgodę w przeglądarce. Identyfikator **Client id** należy przekazać osobie
konfigurującej integrację. Dla klienta publicznego sekret nie jest używany.

**Program działający lokalnie:** może sam zarejestrować adres powrotu na
`localhost` albo `127.0.0.1`. Przykład dla programu, który odbiera wynik
logowania pod `http://127.0.0.1:8765/callback`:

```shell
curl --fail-with-body \
  -H 'Content-Type: application/json' \
  --data @- https://bpp.uczelnia.example/o/register/ <<'JSON'
{
  "client_name": "Mój klient REST",
  "redirect_uris": ["http://127.0.0.1:8765/callback"]
}
JSON
```

Odpowiedź `201` zawiera `client_id` i `token_endpoint_auth_method: "none"`.
Zachowaj identyfikator klienta. Rejestracja ma limit 20 prób na godzinę
z jednego adresu IP; nie wykonuj jej przed każdym żądaniem do API.
Publiczna rejestracja przyjmuje określone adresy lokalne i callbacki klientów
MCP. Własny zewnętrzny callback wymaga rejestracji przez administratora.

### Logowanie i zakres dostępu

Wybierz w kliencie pobranie nowego tokenu. Przeglądarka otworzy BPP:

1. Zaloguj się swoim kontem i potwierdź drugi składnik, jeśli jest wymagany.
2. Na ekranie zgody sprawdź nazwę aplikacji, adres powrotu i zakres.
3. Wybierz **Zezwól tylko na odczyt**. Klient odbierze kod i wymieni go na
   `access_token` oraz `refresh_token`.

Zakres `read` wystarcza do odczytu udostępnionych danych. Zapytania redaktorskie
wymagają także odpowiednich uprawnień użytkownika. Jeśli integracja ma tworzyć
lub poprawiać publikacje, prosi o **`read write`**. Zapis działa tylko pod
`/api/v1/redakcja/`, wymaga konta redaktora i dodatkowego potwierdzenia na
ekranie zgody. Zakres `write` nie udostępnia pozostałych operacji zapisu API.

### Wywołanie API

Token dostępu wysyłaj w nagłówku `Authorization: Bearer`. W przykładach
`BPP_URL` oznacza adres serwisu bez końcowego ukośnika, a pozostałe zmienne
zawierają wartości odebrane przez klienta. Nie zapisuj tokenów w repozytorium
ani w adresach URL.

```shell
curl --fail-with-body \
  -H "Authorization: Bearer ${BPP_ACCESS_TOKEN}" \
  "${BPP_URL}/api/v1/whoami/"

curl --fail-with-body \
  -H "Authorization: Bearer ${BPP_ACCESS_TOKEN}" \
  "${BPP_URL}/api/v1/autor/"
```

`whoami/` pozwala sprawdzić, którego użytkownika reprezentuje token.
Nieważny albo wygasły token powoduje odpowiedź `401`. Brak odpowiednich
uprawnień lub zakresu może dać `403`, a wyłączenie części API przez
administratora — `404`.

### Odświeżanie bez ponownego wpisywania 2FA

Domyślnie token dostępu jest ważny 30 minut. Klient powinien uwzględniać
`expires_in` z odpowiedzi i odświeżać token przez formularz POST:

```shell
curl --fail-with-body \
  --data-urlencode 'grant_type=refresh_token' \
  --data-urlencode "client_id=${BPP_CLIENT_ID}" \
  --data-urlencode "refresh_token=${BPP_REFRESH_TOKEN}" \
  --data-urlencode "resource=${BPP_URL}/api/v1/" \
  "${BPP_URL}/o/token/"
```

Odświeżanie obraca tokeny: zapisz **nowy access token i nowy refresh token**
z odpowiedzi. Poprzedni refresh token przestaje działać. Dla jednego zestawu
tokenów wykonuj tylko jedno odświeżanie naraz. Domyślnie refresh token wygasa
7 dni po wygaśnięciu powiązanego access tokenu, czyli około 7 dni i 30 minut
od wydania pary. Po odświeżeniu termin liczy się dla nowej pary tokenów.
Po wygaśnięciu lub odwołaniu dostępu program ponownie otwiera logowanie
w przeglądarce.

### Odwołanie dostępu

Żeby zakończyć dostęp integracji, wyślij jej aktualny refresh token:

```shell
curl --fail-with-body \
  --data-urlencode "client_id=${BPP_CLIENT_ID}" \
  --data-urlencode "token=${BPP_REFRESH_TOKEN}" \
  --data-urlencode 'token_type_hint=refresh_token' \
  "${BPP_URL}/o/revoke_token/"
```

Unieważnia to refresh token i powiązany token dostępu. Następnie klient usuwa
zapisany zestaw tokenów. Wylogowanie z samej strony WWW nie odwołuje dostępu
OAuth. Zmiana hasła w BPP lub dezaktywacja konta unieważnia tokeny wszystkich
jego aplikacji.

## HTTP Basic i raporty slotów

Dotychczasowe integracje używające loginu i hasła przez HTTP Basic działają
dla kont bez 2FA, od których administrator nie wymaga drugiego składnika.
Konto z aktywnym lub wymaganym 2FA korzysta z OAuth; samo hasło w HTTP Basic
jest odrzucane.

**Wyjątek stanowią** `/api/v1/raport_slotow_uczelnia/` i
`/api/v1/raport_slotow_uczelnia_wiersz/`. Obecnie przyjmują wyłącznie HTTP
Basic — nie przyjmują sesji przeglądarki ani tokenów OAuth, również z zakresem
`write`. Konto z 2FA może korzystać z raportów przez interfejs WWW BPP;
programowa obsługa tych dwóch endpointów przez OAuth wymaga osobnego rozszerzenia.
Szczegóły dotychczasowej integracji opisuje
[API raportów slotów](index.md#api-dla-raportów-slotu---uczelnia).

[requests-oauthlib]:
  https://requests-oauthlib.readthedocs.io/en/latest/oauth2_workflow.html
