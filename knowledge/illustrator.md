# ILLUSTRATOR — ricette ExtendScript (Illustrator 2025+; illustrator_js via COM DoJavaScript)
Stato: [non verificato] in app (Illustrator chiuso quando sono state scritte); verificabili con `test/test_adobe_recipes.py`.

## Regole di stile dello script
- Un solo script per comando, autosufficiente: `(function(){ ...preludio usato... corpo... return "stato breve"; })();` — il valore restituito è l'ultima espressione, quindi l'IIFE con `return` dà lo stato a Voce.
- Copia dal PRELUDIO solo le funzioni che usi. Niente `alert()`, `prompt()`, `confirm()`, `$.sleep` lunghi. Niente `File`/`Folder`, `save`, `exportFile`, `close`, `remove()` se l'utente non lo chiede (Voce chiede conferma per questi).
- Lavora sul documento attivo; se non c'è, crealo (fa già il preludio). Non toccare altri documenti.
- Lascia SELEZIONATO l'oggetto appena creato (`sel([obj])`) e dagli un nome (`obj.name = "titolo"`): le correzioni ("più grande", "no, rosso", "più a sinistra") agiscono su `D.selection`.
- Unità: SEMPRE punti. In un documento RGB/web 1 px = 1 pt. 1 mm = 2.834645 pt. A4 = 595.28×841.89.
- Asse Y verso l'ALTO: `artboardRect = [sinistra, alto, destra, basso]` con alto > basso; `translate(dx, dy)` con dy positivo = su. Centra nella tavola attiva se non viene detto altro.
- Prima di disegnare scegli da designer (vedi pack design): font, colori e misure curate, mai i default.

## PRELUDIO (copia le parti che servono)
```js
// R:il-prelude
app.coordinateSystem = CoordinateSystem.DOCUMENTCOORDINATESYSTEM;
var D = app.documents.length ? app.activeDocument : app.documents.add(DocumentColorSpace.RGB, 1080, 1080);
var AB = D.artboards[D.artboards.getActiveArtboardIndex()].artboardRect; // [L, T, R, B]
var CX = (AB[0] + AB[2]) / 2, CY = (AB[1] + AB[3]) / 2, W = AB[2] - AB[0], H = AB[1] - AB[3];
if (D.activeLayer.locked || !D.activeLayer.visible) { D.activeLayer.locked = false; D.activeLayer.visible = true; }
function hex(h) { h = String(h).replace("#", ""); var c = new RGBColor(); c.red = parseInt(h.substr(0, 2), 16); c.green = parseInt(h.substr(2, 2), 16); c.blue = parseInt(h.substr(4, 2), 16); return c; }
function font(list) { for (var i = 0; i < list.length; i++) { try { return app.textFonts.getByName(list[i]); } catch (e) {} } return app.textFonts.getByName("ArialMT"); }
function centre(it, x, y) { var b = it.visibleBounds; it.translate(x - (b[0] + b[2]) / 2, y - (b[1] + b[3]) / 2); }
function sel(items) { D.selection = null; for (var i = 0; i < items.length; i++) items[i].selected = true; }
function S() { var s = D.selection; return (s && s.length && !s.typename) ? s : []; }
function paint(it, c) {
  if (it.typename == "GroupItem") { for (var i = 0; i < it.pageItems.length; i++) paint(it.pageItems[i], c); }
  else if (it.typename == "CompoundPathItem") { for (var j = 0; j < it.pathItems.length; j++) { it.pathItems[j].filled = true; it.pathItems[j].fillColor = c; } }
  else if (it.typename == "TextFrame") { it.textRange.characterAttributes.fillColor = c; }
  else if (it.typename == "PathItem") { it.filled = true; it.fillColor = c; }
}
function bounds(items) { var b = items[0].visibleBounds.slice(0); for (var i = 1; i < items.length; i++) { var v = items[i].visibleBounds; b[0] = Math.min(b[0], v[0]); b[1] = Math.max(b[1], v[1]); b[2] = Math.max(b[2], v[2]); b[3] = Math.min(b[3], v[3]); } return b; }
```

## Documenti e tavole
Nuovo documento di misura data (pt; px a 72 ppi). CMYK per la stampa: `DocumentColorSpace.CMYK`.
```js
// R:il-newdoc
var nd = app.documents.add(DocumentColorSpace.RGB, 1080, 1350);
return "nuovo documento " + nd.width + "x" + nd.height;
```
Aggiungi una tavola a destra della attiva e attivala; adatta una tavola alla selezione.
```js
// R:il-artboard
var nb = D.artboards.add([AB[2] + 80, AB[1], AB[2] + 80 + W, AB[3]]);
nb.name = "Variante";
D.artboards.setActiveArtboardIndex(D.artboards.length - 1);
// adatta la tavola attiva alla selezione: D.artboards[D.artboards.getActiveArtboardIndex()].artboardRect = bounds(S());
return "tavole: " + D.artboards.length;
```
Sfondo a tutta tavola (bloccato, in fondo): utile per poster/social.
```js
// R:il-background
var bg = D.pathItems.rectangle(AB[1], AB[0], W, H);
bg.stroked = false; bg.fillColor = hex("F2EFE8"); bg.name = "sfondo";
bg.zOrder(ZOrderMethod.SENDTOBACK); bg.locked = true;
return "sfondo";
```
Guide: `var g = D.pathItems.rectangle(...); g.guides = true;` (un path diventa guida).

## Forme
Primitive: `rectangle(top, left, w, h)`, `roundedRectangle(top, left, w, h, rx, ry)`, `ellipse(top, left, w, h)`, `polygon(cx, cy, r, lati)`, `star(cx, cy, r, rInterno, punte)`. Il colore di default non conta: impostalo sempre.
```js
// R:il-shapes
var r = D.pathItems.roundedRectangle(CY + 150, CX - 200, 400, 300, 24, 24);
var e = D.pathItems.ellipse(CY + 90, CX - 90, 180, 180);
var p = D.pathItems.polygon(CX, CY, 80, 6);
var s = D.pathItems.star(CX, CY, 90, 38, 5);
var all = [r, e, p, s];
for (var i = 0; i < all.length; i++) { all[i].stroked = false; all[i].fillColor = hex(["1A1917", "E4572E", "3A5BFF", "C8FF3D"][i]); }
sel([s]); s.name = "stella";
return "forme";
```
Cerchio centrato di diametro d: `D.pathItems.ellipse(CY + d/2, CX - d/2, d, d)`. Linea: path aperto da 2 punti.

## Tracciati di Bézier
`setEntirePath` per poligoni/linee; per le curve aggiungi punti con maniglie: `anchor`, `leftDirection` (maniglia entrante), `rightDirection` (uscente). Arco di cerchio a 90°: maniglia lunga r×0.5523.
```js
// R:il-path
var t = D.pathItems.add();
t.setEntirePath([[CX - 200, CY - 120], [CX, CY + 160], [CX + 200, CY - 120]]);
t.closed = true; t.stroked = false; t.fillColor = hex("1A1917");
var q = D.pathItems.add();
function pt(path, a, l, r, smooth) { var p = path.pathPoints.add(); p.anchor = a; p.leftDirection = l; p.rightDirection = r; p.pointType = smooth ? PointType.SMOOTH : PointType.CORNER; return p; }
pt(q, [CX - 150, CY], [CX - 150, CY], [CX - 150, CY + 120], false);
pt(q, [CX + 150, CY], [CX + 150, CY + 120], [CX + 150, CY], false);
q.closed = false; q.filled = false; q.stroked = true; q.strokeWidth = 6; q.strokeColor = hex("E4572E");
q.strokeCap = StrokeCap.ROUNDENDCAP;
sel([q]); q.name = "curva";
return "tracciati";
```

## Riempimento, traccia, tratteggio
Su un oggetto `it` (o su ogni elemento di `S()` per una correzione). Per gruppi/compound/testo usa `paint(it, colore)`.
```js
// R:il-style sel
var s = S();
for (var i = 0; i < s.length; i++) {
  var it = s[i];
  if (it.typename != "PathItem") { paint(it, hex("E4572E")); continue; }
  it.filled = true; it.fillColor = hex("E4572E");
  it.stroked = true; it.strokeColor = hex("1A1917"); it.strokeWidth = 3;
  it.strokeDashes = [12, 6];            // [] = linea continua
  it.strokeCap = StrokeCap.ROUNDENDCAP; // BUTTENDCAP, PROJECTINGENDCAP
  it.strokeJoin = StrokeJoin.ROUNDENDJOIN; // MITERENDJOIN, BEVELENDJOIN
}
return "stile su " + s.length;
```
Nessun colore: `it.filled = false` / `it.stroked = false` (oppure `new NoColor()`). Stampa esatta: `var k = new CMYKColor(); k.cyan = 0; k.magenta = 80; k.yellow = 95; k.black = 0;`. Grigio: `var g = new GrayColor(); g.gray = 85;` (0 = bianco, 100 = nero).

## Gradienti (solo 2 stop, vedi design)
```js
// R:il-gradient
var g = D.gradients.add();
g.name = "voce-grad-" + D.gradients.length; g.type = GradientType.LINEAR; // RADIAL
g.gradientStops[0].rampPoint = 0;   g.gradientStops[0].color = hex("1A1917");
g.gradientStops[1].rampPoint = 100; g.gradientStops[1].color = hex("3A3F58");
var gc = new GradientColor(); gc.gradient = g;
var r = D.pathItems.rectangle(CY + 200, CX - 300, 600, 400);
r.stroked = false; r.fillColor = gc;
r.rotate(90, false, false, true, false, Transformation.CENTER); // ruota SOLO il gradiente (verticale) [da verificare]
sel([r]); r.name = "gradiente";
return "gradiente";
```

## Testo
Font per nome PostScript con `font([...])` (prova in ordine, `getByName` è istantaneo; mai ciclare su `app.textFonts` salvo che non serva cercare una famiglia: è lento). `tracking` in 1/1000 em; `leading` in pt con `autoLeading = false`. A capo = `"\r"`.
```js
// R:il-text
var t = D.textFrames.pointText([AB[0] + 80, AB[1] - 260]); // ancora = linea di base, a sinistra
t.contents = "Fatto,\rnon generato";
var ca = t.textRange.characterAttributes;
ca.textFont = font(["ClashDisplay-Semibold", "CabinetGrotesk-Bold", "GeneralSans-Semibold"]);
ca.size = 120; ca.tracking = -30; ca.autoLeading = false; ca.leading = 126;
ca.fillColor = hex("1A1917");
t.textRange.paragraphAttributes.justification = Justification.LEFT; // CENTER, RIGHT, FULLJUSTIFYLASTLINELEFT
t.paragraphs[1].characterAttributes.fillColor = hex("E4572E");     // stile su una parte
sel([t]); t.name = "titolo";
return "testo " + ca.textFont.name;
```
Parti del testo: `t.paragraphs[i]`, `t.words[i]`, `t.characters[i]`, `t.lines[i]` → `.characterAttributes`. Maiuscole: `ca.capitalization = FontCapsOption.ALLCAPS`. Crenatura ottica: `ca.kerningMethod = AutoKernType.OPTICAL` [da verificare]; coppia manuale: `t.characters[2].kerning = -40` [da verificare]. Centrare un testo: `centre(t, CX, CY)` dopo averlo stilizzato.

Testo in area (colonna) e testo su tracciato:
```js
// R:il-areatext
var box = D.pathItems.rectangle(CY + 150, AB[0] + 80, 420, 300);
var a = D.textFrames.areaText(box);
a.contents = "Testo di prova in colonna, 45-75 caratteri per riga, interlinea 1.5 volte il corpo.";
var c = a.textRange.characterAttributes;
c.textFont = font(["Switzer-Regular", "GeneralSans-Regular", "Satoshi-Regular"]);
c.size = 18; c.autoLeading = false; c.leading = 27; c.fillColor = hex("1A1917");
var circ = D.pathItems.ellipse(CY + 200, CX - 200, 400, 400);
var p = D.textFrames.pathText(circ);
p.contents = "TESTO SU CERCHIO - TESTO SU CERCHIO - ";
p.textRange.characterAttributes.size = 28; p.textRange.characterAttributes.tracking = 120;
p.textRange.characterAttributes.textFont = font(["SpaceGrotesk-Medium", "JetBrainsMono-Medium"]);
sel([a]); a.name = "colonna";
return "area + tracciato";
```
Converti in tracciati (per loghi, pathfinder, consegna): restituisce un GroupItem.
```js
// R:il-outline sel
var s = S(), out = [];
for (var i = 0; i < s.length; i++) { if (s[i].typename == "TextFrame") out.push(s[i].createOutline()); else out.push(s[i]); }
sel(out);
return "contorni: " + out.length;
```

## Trasformazioni (sul centro)
`resize(sx%, sy%, posizioni, pattern, gradienti, tratteggi, spessoreTraccia%, Transformation.CENTER)`; `rotate(gradi, posizioni, pattern, gradienti, tratteggi, Transformation.CENTER)` (positivo = antiorario); `translate(dx, dy)`. Specchio: `resize(-100, 100, ...)`.
```js
// R:il-transform sel
var s = S();
for (var i = 0; i < s.length; i++) {
  s[i].resize(115, 115, true, true, true, true, 115, Transformation.CENTER); // "più grande": 115 %; "più piccolo": 87 %
  s[i].rotate(-12, true, true, true, true, Transformation.CENTER);
  s[i].translate(-40, 0); // "più a sinistra"
}
return "trasformati " + s.length;
```
Misura esatta mantenendo il centro: `var k = 300 / it.width * 100; it.resize(k, k, true, true, true, true, k, Transformation.CENTER);`. Le correzioni piccole: ±10–15 % o 8–24 pt alla volta.

## Allineare e distribuire sulla tavola
```js
// R:il-align sel
var s = S(), b = bounds(s), m = 80;               // m = margine
var dx = CX - (b[0] + b[2]) / 2, dy = CY - (b[1] + b[3]) / 2; // centro tavola
// a sinistra con margine: dx = AB[0] + m - b[0]; in alto: dy = AB[1] - m - b[1]; in basso: dy = AB[3] + m - b[3]
for (var i = 0; i < s.length; i++) s[i].translate(dx, dy);
return "allineati";
```
Distribuisci in orizzontale con spazi uguali (selezione ≥ 3):
```js
// R:il-distribute sel3
var s = S().slice(0);
s.sort(function (a, b) { return a.visibleBounds[0] - b.visibleBounds[0]; });
var tot = 0; for (var i = 0; i < s.length; i++) tot += s[i].visibleBounds[2] - s[i].visibleBounds[0];
var x0 = s[0].visibleBounds[0], x1 = s[s.length - 1].visibleBounds[2], gap = (x1 - x0 - tot) / (s.length - 1), x = x0;
for (var j = 0; j < s.length; j++) { var v = s[j].visibleBounds; s[j].translate(x - v[0], 0); x += (v[2] - v[0]) + gap; }
return "distribuiti, spazio " + Math.round(gap);
```

## Ordine, gruppi, maschere, tracciati composti
Ordine: `it.zOrder(ZOrderMethod.BRINGTOFRONT)` (SENDTOBACK, BRINGFORWARD, SENDBACKWARD). `S()[0]` è l'oggetto più in alto.
```js
// R:il-group sel2
var s = S(), g = D.groupItems.add();
for (var i = 0; i < s.length; i++) s[i].move(g, ElementPlacement.PLACEATEND); // mantiene l'ordine
sel([g]); g.name = "gruppo";
return "gruppo di " + s.length;
```
Maschera di ritaglio: la forma più in alto ritaglia le altre (come Ctrl+7).
```js
// R:il-clip sel2
var s = S(), mask = s[0], g = D.groupItems.add();
for (var i = s.length - 1; i >= 1; i--) s[i].move(g, ElementPlacement.PLACEATBEGINNING);
mask.move(g, ElementPlacement.PLACEATBEGINNING);
g.clipped = true;
sel([g]); g.name = "maschera";
return "maschera";
```
Tracciato composto con foro (anello): il path interno con `reversed = true` (ultimo argomento) fa il buco. Per la selezione: `app.executeMenuCommand("compoundPath")`.
```js
// R:il-compound
var cp = D.compoundPathItems.add();
var o = D.pathItems.ellipse(CY + 150, CX - 150, 300, 300, false);
var i2 = D.pathItems.ellipse(CY + 75, CX - 75, 150, 150, true);
o.move(cp, ElementPlacement.PLACEATEND); i2.move(cp, ElementPlacement.PLACEATEND);
cp.pathItems[0].stroked = false; cp.pathItems[0].fillColor = hex("1A1917");
sel([cp]); cp.name = "anello";
return "composto";
```
Pathfinder (unisci/sottrai/interseca/escludi) sulla selezione, poi espandi: è un effetto "Live", va applicato a un gruppo. [da verificare]
```js
// R:il-pathfinder sel2
app.executeMenuCommand("group");
app.executeMenuCommand("Live Pathfinder Add"); // "Live Pathfinder Subtract" (meno davanti), "Live Pathfinder Intersect", "Live Pathfinder Exclude", "Live Pathfinder Minus Back", "Live Pathfinder Divide", "Live Pathfinder Trim", "Live Pathfinder Merge", "Live Pathfinder Crop"
app.executeMenuCommand("expandStyle");          // Oggetto > Espandi aspetto
return "pathfinder: " + S().length + " oggetto";
```
Menu sicuri (`app.executeMenuCommand("...")`, agiscono sulla selezione): `group`, `ungroup`, `makeMask`, `releaseMask`, `compoundPath`, `noCompoundPath`, `selectall`, `deselectall`, `expandStyle`, `copy`, `paste`, `pasteFront`, `pasteBack`, `pasteInPlace`, `lock`, `unlockAll`, `hide`, `showAll`, `join`, `average`. Annulla: `app.undo()` / `app.redo()`. Incerti, non usarli senza verifica: `OffsetPath v22` (Traccia contorno) [da verificare], `OffsetPath v23` (Scostamento tracciato) [da verificare], `outline` (Crea profili: usa `createOutline()`). Shape Builder non è scriptabile: usa il pathfinder.

## Ripetizioni
Passo e ripeti (riga, griglia) dall'oggetto selezionato:
```js
// R:il-repeat sel
var it = S()[0], made = [it], w = it.width, h = it.height, gap = 24, cols = 4, rows = 3;
for (var r = 0; r < rows; r++) for (var c = 0; c < cols; c++) {
  if (!r && !c) continue;
  var d = it.duplicate(); d.translate(c * (w + gap), -r * (h + gap)); made.push(d); // -y = in giù
}
sel(made);
return "griglia " + cols + "x" + rows;
```
Ripetizione radiale attorno al centro della tavola (gli elementi guardano verso l'esterno):
```js
// R:il-radial sel
var it = S()[0], n = 12, R = 260, made = [], g = D.groupItems.add();
for (var i = 0; i < n; i++) {
  var d = i ? it.duplicate() : it, a = 2 * Math.PI * i / n;
  centre(d, CX + R * Math.sin(a), CY + R * Math.cos(a));
  d.rotate(-360 * i / n, true, true, true, true, Transformation.CENTER);
  made.push(d);
}
for (var j = 0; j < made.length; j++) made[j].move(g, ElementPlacement.PLACEATEND);
sel([g]); g.name = "radiale";
return "radiale x" + n;
```

## Opacità e fusione
```js
// R:il-opacity sel
var s = S();
for (var i = 0; i < s.length; i++) { s[i].opacity = 60; s[i].blendingMode = BlendModes.MULTIPLY; } // NORMAL, SCREEN, OVERLAY, SOFTLIGHT, DARKEN, LIGHTEN, COLORBURN
return "opacità 60";
```

## Campioni (palette del progetto)
```js
// R:il-swatches
var pal = { "Paper": "F2EFE8", "Ink": "1A1917", "Accent": "E4572E" }, n = 0;
for (var k in pal) {
  var sw; try { sw = D.swatches.getByName(k); } catch (e) { sw = D.swatches.add(); sw.name = k; }
  sw.color = hex(pal[k]); n++;
}
// uso: it.fillColor = D.swatches.getByName("Accent").color;
return "campioni " + n;
```

## Livelli
I nuovi oggetti finiscono nel livello attivo: se è bloccato o nascosto lo script fallisce (il preludio lo sblocca).
```js
// R:il-layers
function layer(name) { var L; try { L = D.layers.getByName(name); } catch (e) { L = D.layers.add(); L.name = name; } L.locked = false; L.visible = true; return L; }
var guide = layer("Costruzione"), logo = layer("Logo");
logo.zOrder(ZOrderMethod.BRINGTOFRONT);   // Logo sopra a tutto
D.activeLayer = logo;
var c = D.pathItems.ellipse(CY + 50, CX - 50, 100, 100); c.stroked = false; c.fillColor = hex("1A1917");
var g = D.pathItems.ellipse(CY + 150, CX - 150, 300, 300); g.filled = false; g.stroked = true; g.strokeWidth = 0.5; g.strokeColor = hex("9A9690"); g.strokeDashes = [4, 4];
g.move(guide, ElementPlacement.PLACEATBEGINNING);
sel([c]);
return "livelli";
```
Spostare un oggetto in un livello: `it.move(L, ElementPlacement.PLACEATBEGINNING)`. Bloccare: `L.locked = true` (dopo averci messo le cose).

## Selezione e nomi
- Correzioni: lavora su `S()`; se è vuota usa l'ultimo oggetto con nome noto: `D.pageItems.getByName("titolo")` (in try/catch).
- Selezionare tutto ciò che sta in un livello: `D.selection = null; L.hasSelectedArtwork = true;`
- `D.selection` può essere un TextRange mentre si scrive: `S()` lo scarta.

## Immagini (solo se chiesto, usa File: Voce chiede conferma)
```js
// R:il-place skip
var pi = D.placedItems.add();
pi.file = new File(Folder.desktop + "/foto.jpg");
centre(pi, CX, CY); sel([pi]);
return "immagine";
```
Incorporare: `pi.embed()`. Ritagliare l'immagine in una forma: forma sopra + ricetta maschera.

## Esportare / salvare (SOLO se l'utente lo chiede)
```js
// R:il-export skip
var o = new ExportOptionsPNG24();
o.antiAliasing = true; o.transparency = true; o.artBoardClipping = true;
o.horizontalScale = 200; o.verticalScale = 200; // 2x
D.exportFile(new File(Folder.desktop + "/export.png"), ExportType.PNG24, o);
return "PNG esportato";
```
SVG: `ExportType.SVG`; PDF: `D.saveAs(new File(".../x.pdf"), new PDFSaveOptions())`.

## Cancellare (solo se chiesto: `remove()` fa chiedere conferma)
```js
// R:il-delete skip
var s = S(); for (var i = s.length - 1; i >= 0; i--) s[i].remove();
return "eliminati " + s.length;
```

## Errori tipici
- "Target layer cannot be modified": livello bloccato/nascosto → sbloccalo (preludio) o cambia `D.activeLayer`.
- Font mancante: `getByName` lancia errore → sempre `font([...])` con alternative.
- Y al contrario: in Illustrator su = +y (in Photoshop è il contrario).
- `position`/`width` includono o no la traccia a seconda dei casi: per centrare usa `visibleBounds` + `translate` (`centre`).
- `executeMenuCommand` non dà errore se non fa niente: controlla dopo (`S().length`). Gli effetti Pathfinder vanno su gruppi.
- Finestre di dialogo bloccanti: `app.userInteractionLevel = UserInteractionLevel.DONTDISPLAYALERTS;` all'inizio e `UserInteractionLevel.DISPLAYALERTS` alla fine.
- Documenti CMYK: `RGBColor` viene convertito; per colori di stampa esatti usa `CMYKColor`.
- Effetti (ombra, sfocatura) non sono affidabili da script: fai la forma pulita e suggerisci l'effetto, oppure usa Photoshop.
- Documenti grandi: evita cicli su `D.pageItems` o `app.textFonts`; usa `getByName`.
