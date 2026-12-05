# BasketReady - audyt konkursowy

## Stan po niezależnym przeglądzie

Zakres: zmiany ostatniego commita względem jego rodzica, kod powiązanych ścieżek,
testy Python i TypeScript, REST, dokumentacja oraz CI. Poprawiono:

- Scalone niedobory zachowują dokładne linie zamówień i mapę komponentów do
  magazynów. W regresji graf dopisywał niezwiązane zamówienie i odległą dostawę,
  pokazując 1200 USD zamiast 800 USD. Teraz pokazuje oba właściwe komponenty,
  tylko powiązane linie i pełną sumę ilości wspólnej dostawy. Wyszukiwanie po
  drugim komponencie scalonej decyzji nie zwraca już błędnego 404. Wartości
  komponentów i koszyków wynikają z ich własnych powiązanych linii.
- Ekspozycja po scaleniu jest unią linii. Wcześniej dwa rozłączne niedobory
  zachowywały 400 USD zamiast 800 USD. Dla 52 linii należących do 51 zamówień
  licznik spadał do 49, ponieważ deduplikacja gubiła różne linie tego samego
  zamówienia, a podsumowanie liczyło wyłącznie skróconą listę szczegółów.
- Odczyt zapasu pojedynczego produktu ogranicza również zapytania o strefy,
  klasyfikację, wilgotność, zgłoszenia i rozchody. Pusty zapas kończy odczyt
  przed tymi zapytaniami. Test wykonuje SQL na bazie SQLite w pamięci, sprawdza
  zgodność odczytu filtrowanego z pełnym oraz parametryzację identyfikatora.
- API FEFO i alokator budują zbiór zwolnień z blokady raz na obliczenie.
  Lokalny pomiar 4000 partii i 4000 polityk: 0,670 s przed zmianą, 0,015 s po,
  identyczne odpowiedzi. Jest to pojedynczy pomiar bez działającej bazy SCO.
- Pełne indeksy linii pozostają wewnętrzne, również w szczegółach i paginacji.
  Wersja obliczeń 7 unieważnia wcześniejsze wyniki cache.
- Dodano przypadki FEFO dla pustego zapasu, zwolnionych partii bez daty lub
  po rozchodzie oraz kolejności godzin. Testy interfejsu pokrywają wspólne błędy
  odświeżeń, kolejny zapis podczas odczytu i blokadę podczas renderowania.

Weryfikacja: 222 testy Python i 25 testów Node, kontrola TypeScript, build Vite
oraz `git diff --check`. Zapisany pakiet statyczny nie wymagał zmian.
Stan wejściowy przechodził 210 testów Python i 22 testy Node. Błędy scalania
odtworzono na kodzie z `HEAD`, a regresje grafu uruchomiono również z dawnymi
funkcjami. Nie potwierdzono nowej luki bezpieczeństwa w sprawdzonych zmianach.
Nie uruchamiano GUI, kontenerów ani integracji z IRIS/SCO; SQLite nie potwierdza
zgodności nowych zapytań z rzeczywistą instancją IRIS. Nie wykonano publikacji.

Zmienione pliki w przeglądzie:

- `src/python/basketready/{packdata,packplan,packpresentation,packprojection,
  packservice,runtime}.py`.
- `tests/{test_lot_api,test_packdecisions,test_packplan_integrity}.py`
  i `web/tests/plan-refresh.test.mjs`.
- `docs/api-contract.md`, `docs/engine.md` i `KONKURS_AUDIT.md`.

## Historia poprzedniej weryfikacji

Przejrzano README, opis reguł i API, silnik Python, integrację SCO, interfejs
TypeScript oraz testy. Katalog `../analizy` nie istnieje w tym środowisku.
Poniższe priorytety są oceną techniczną, nie oficjalną punktacją jury.

[Ogłoszenie konkursu](https://community.intersystems.com/post/intersystems-programming-contest-holiday-rush-supply-chain)
potwierdza pulę 12 000 USD, start 7 grudnia 2026, termin kodu 20 grudnia i koniec
głosowania 27 grudnia. Wymaga rozwiązania problemów dostaw, trwałości zapasu
oraz wilgotności, działającego wdrożenia i angielskiego README z TL;DR.

## Pięć zamkniętych luk

| Luka i znaczenie dla jury | Zmiana | Dowód regresji |
| --- | --- | --- |
| Niewykonalne rekomendacje podważają wpływ biznesowy | Zamiennik używa własnej ilości BOM i kosztu; lokalny niedobór, działania i graf nie korzystają z odległego zapasu. Połączone decyzje zachowują lokalizacje. | 8 sztuk zamiennika przy 3 szt./koszyk daje 2 koszyki zamiast 4. Zapas 100 sztuk w innym magazynie nie ukrywa lokalnego niedoboru 40 USD. 20 nowych przypadków w `tests/test_packplan_integrity.py`. |
| Symulacja zawyża wynik, więc porównanie polityk traci wiarygodność | Zamówienia poza oknem nadal konsumują prognozę swojego okresu. Przychód wymaga kompletnego zamówienia, również jego późniejszych pozycji. | Prognoza 14 sztuk pokryta późniejszym zamówieniem dawała 7 fikcyjnych koszyków w krótszym oknie; teraz 0. Niekompletne zamówienie nie otrzymuje częściowego przychodu. 12 przypadków w `tests/test_simulation.py`. |
| API FEFO wskazuje partię zablokowaną przez plan | Wspólny odczyt zapasu w `packdata.inventory()`, uwzględniający strefy, wilgotność, rezerwacje i rozchody. API stosuje zwolnienia po inspekcji. Brak klasyfikacji oznacza wrażliwość. | Przed zmianą API wybierało zablokowaną partię i zwracało 200 zamiast 404 przy samych blokadach. 18 przypadków w `tests/test_lot_api.py`, w tym daty natywne, filtr magazynu, granica 21 dni oraz zgodność dostępności z alokacją. |
| Po utracie odpowiedzi użytkownik może ponowić decyzję na starym planie | Trwała blokada zapisu do udanego świeżego odczytu. Zamknięcie panelu nie resetuje blokady. Odczyt po zapisie czeka na wcześniejsze żądanie, a potem pobiera nowy stan. | 22 testy Node obejmują wersje planu, błędy, wspólne oczekiwanie i kolejność żądań. Dodano regresje przeglądarkowe, lecz ich nie uruchomiono. |
| README ukrywa główną wartość produktu i opisuje nieaktualny start | TL;DR i pierwsza ścieżka prowadzą do gotowego planu, decyzji, listy pobrań i porównania polityk. Poprawiono daty, zachowanie setupu i błędów pogody. | Odnośniki i etykiety porównano ze źródłami `Clock`, `Setup`, `WebUI` i ekranem. `docs/judges-script.md` prowadzi przez aktualne funkcje bez niepotwierdzonych obietnic wyniku. |

## Weryfikacja

- Stan wyjściowy: 160 testów Python przechodziło mimo opisanych błędów.
- Pierwsze 12 regresji wykonalności, 6 regresji symulacji i 2 regresje blokad
  FEFO odtworzyły błędy przed poprawkami.
- Końcowe polecenia: `python -m pytest -q -p no:cacheprovider tests`,
  `cd web && npm run test:unit`, `npm run build`, `git diff --check`.
- Python: 210 testów; Node: 22 testy; kontrola TypeScript i produkcyjny build.
- Zwiększono wersję obliczeń z 5 do 6, aby stare wyniki cache nie udawały nowych.
- CI obejmuje teraz także testy jednostkowe interfejsu i jego build.
- Pakiet `web/static/` został odbudowany; instalacja demo nie wymaga Node.

## Granice potwierdzenia

Nie uruchamiano SCO, kontenerów, przeglądarki ani testów piszących do działającej
bazy. Testy API używają kontrolowanego odczytu SQL; nie dowodzą poprawności
kompilacji ObjectScript ani konfiguracji konkretnej instancji. Test smoke został
zaktualizowany do pełnych reguł FEFO, ale wymaga wykonania na instancji demo.

Pobranie zależności npm zablokowało DNS, a próba rozszerzenia uprawnień nie została
przyjęta. Build wykonano offline, korzystając z istniejących pakietów tylko do
odczytu: TypeScript 5.9.3, Vite 7.3.6 i typy Node 24.19.2. Lockfile nadal wskazuje
Vite 7.3.8 i typy Node 22.20.7; nie potwierdzono lokalnego `npm ci` według lockfile.
CI używa tego lockfile. Nie wykonano publikacji ani zmian poza worktree.

Pozostają realne ograniczenia produktu: brak limitów pracy magazynu, transferów,
popytu po styczniu i potwierdzonych warunków przyjęcia darowizn. Korzyści decyzji
nakładają się i nie można ich sumować; porównanie polityk nie jest zyskiem księgowym.
Publikacja, hosting demo i materiały bonusowe pozostają poza tym zakresem.

## Pliki zmian

- Silnik i dane: `src/python/basketready/{packplan,packprojection,packservice,
  simulation,packdata,runtime,packbootstrap}.py`.
- REST: `src/cls/BasketReady/API/REST.cls`; testy: `tests/test_lot_api.py`,
  `tests/test_packplan_integrity.py`, `tests/test_simulation.py`, `tests/smoke.py`.
- Interfejs: `web/src/{main,decision-gate,plan-refresh}.ts`, `web/tests/`,
  `web/package.json`, `web/static/`, `web/README.md`.
- Dokumentacja i CI: `README.md`, `docs/{engine,api-contract,judges-script}.md`,
  `.github/workflows/ci.yml`, ten dokument.
