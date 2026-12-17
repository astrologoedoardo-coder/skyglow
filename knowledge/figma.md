# FIGMA — come si costruisce (regole da passare nel task del passo figma)

I progetti di design dell'utente si fanno DENTRO Figma come vettori modificabili, non come immagini. Quando scrivi il `task` per il passo figma, mettici le scelte di design (formato, font, colori, gerarchia) e queste regole quando servono.

## Struttura
- Frame veri e della misura giusta: iPhone 393×852 (iPhone 15/16), Android 412×917, desktop 1440×1024 (sezioni 1440 di larghezza), post IG 1080×1350 o 1080×1080, story 1080×1920, tavola brand/logo 1080×1080 o 1920×1080. Mai rettangoli al posto dei frame.
- Una pagina per fase (es. "Wireframe", "UI", "Concept", "Kit"); frame affiancati con 80–200 px di spazio, in riga, nominati.
- Nomi dei livelli parlanti, niente "Rectangle 12": `Header`, `Card/Prodotto`, `Button/Primary`, `Icon/Search`. Gruppi solo se servono; preferisci frame con auto-layout.

## Auto-layout e spazi
- Tutto ciò che è UI va in auto-layout (verticale per le pagine e le card, orizzontale per righe, bottoni, nav). Spaziature e padding sulla scala 8 pt: 4, 8, 12, 16, 24, 32, 40, 48, 64, 96.
- Ridimensionamento: contenitori "Fill container" in larghezza, testi "Hug" o "Fill", nessuna larghezza fissa casuale.
- Margini laterali mobile 16–24, desktop su griglia 12 colonne (gutter 24, margini 80–120). Target touch ≥ 44×44.
- Gerarchia e asimmetria come nel pack design: un protagonista per schermata, spazi variati (stretti dentro i gruppi, larghi tra i gruppi).

## Testo e colore come sistema
- Stili di testo nominati (`Display`, `H1`, `H2`, `Body`, `Caption`, `Label`) su una scala a rapporto (1.25 o 1.333); body mobile 16, mai sotto 12. Display con tracking −2/−4 %, label maiuscole +8/+12 %. Interlinea display 1.05–1.15, body 1.4–1.5.
- Colori come variabili/stili (`paper`, `ink`, `neutral/100…900`, `accent`), niente hex sparsi; un solo accento.
- Font: quelli scelti dal pack design (es. ClashDisplay + GeneralSans, Zodiak + Satoshi), niente Inter/Roboto di default.

## Componenti
- Elementi ripetuti = componenti con varianti (stato: default/hover/pressed/disabled; dimensione; tipo) e proprietà (testo, icona, booleani). Istanze nelle schermate, mai copie staccate.
- Icone da un solo set, stessa dimensione (20 o 24) e stesso spessore.
- Librerie già salvate nel suo account da sfruttare se adatte: Untitled UI, shadcn; plugin Noise & Texture (grana), MotionKit (animazioni).

## Contenuti e verifica
- Testi veri o plausibili in italiano/inglese, niente lorem ipsum e niente numeri inventati spacciati per veri.
- Niente finti telefoni disegnati a mano: per i mockup usa frame del dispositivo o mockup reali.
- Loghi: segno unico fuso (pack logo), costruito con forme + booleane e appiattito; prima in nero, poi colore.
- Prima di dire fatto: screenshot del risultato, controlla allineamenti, testi che non vanno a capo male, contrasto, coerenza tra schermate; correggi i problemi evidenti prima di mostrarlo. Mai aprire Figma a tutto schermo sul suo PC.
- Fasi nuove: prima fai domande all'utente (cosa vuole, riferimenti), poi costruisci.
