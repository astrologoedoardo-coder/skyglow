# PHOTOSHOP — ricette ExtendScript (Photoshop 2025+; photoshop_js via COM DoJavaScript)
Stato: [non verificato] in app (Photoshop chiuso quando sono state scritte); verificabili con `test/test_adobe_recipes.py`.

## Regole di stile dello script
- Uno script per comando: `(function(){ PRELUDIO; try { return (function(){ corpo; return "stato"; })(); } finally { app.preferences.rulerUnits = RU; app.preferences.typeUnits = TU; } })();` — le unità dell'utente vanno SEMPRE ripristinate; il corpo sta in una funzione interna così le `function` dichiarate nel corpo non finiscono dentro un blocco `try` (ES3).
- `app.displayDialogs = DialogModes.NO` (nel preludio) e ogni `executeAction(..., DialogModes.NO)`: nessuna finestra.
- Niente `alert()`, niente `File`/`Folder`, `save`, `saveAs`, `close`, `remove()` se non chiesto (Voce chiede conferma).
- Coordinate in pixel con origine in ALTO a sinistra, Y verso il BASSO (opposto di Illustrator).
- Lascia ATTIVO il livello appena creato (`D.activeLayer = l`) e dagli un nome: le correzioni agiscono sul livello attivo.
- Più passaggi = un solo passo di Annulla con `suspendHistory` (ricetta in fondo).
- Livello "Sfondo" (Background): non si sposta, niente maschere né trasparenza → `l.isBackgroundLayer = false` prima.

## PRELUDIO
```js
// R:ps-prelude
app.displayDialogs = DialogModes.NO;
var RU = app.preferences.rulerUnits, TU = app.preferences.typeUnits;
app.preferences.rulerUnits = Units.PIXELS; app.preferences.typeUnits = TypeUnits.PIXELS;
var D = app.documents.length ? app.activeDocument : app.documents.add(1080, 1080, 72, "Voce", NewDocumentMode.RGB, DocumentFill.WHITE);
var W = D.width.as("px"), H = D.height.as("px"), CX = W / 2, CY = H / 2;
function cID(s) { return charIDToTypeID(s); }
function sID(s) { return stringIDToTypeID(s); }
function col(h) { var c = new SolidColor(); c.rgb.hexValue = String(h).replace("#", ""); return c; }
function rgbD(h) { var c = col(h), d = new ActionDescriptor(); d.putDouble(cID("Rd  "), c.rgb.red); d.putDouble(cID("Grn "), c.rgb.green); d.putDouble(cID("Bl  "), c.rgb.blue); return d; }
function B(l) { var b = l.bounds; return [b[0].as("px"), b[1].as("px"), b[2].as("px"), b[3].as("px")]; } // [sx, alto, dx, basso]
function centreL(l, x, y) { var b = B(l); l.translate(x - (b[0] + b[2]) / 2, y - (b[1] + b[3]) / 2); }
function psFont(list) { for (var i = 0; i < list.length; i++) { try { app.fonts.getByName(list[i]); return list[i]; } catch (e) {} } return "ArialMT"; }
```
`psFont` usa `app.fonts.getByName` col nome PostScript [da verificare]; se dovesse fallire sempre, cerca una volta sola con un ciclo su `app.fonts[i].postScriptName`.

## Documento e tela
```js
// R:ps-newdoc
var nd = app.documents.add(1080, 1350, 72, "Post 4x5", NewDocumentMode.RGB, DocumentFill.TRANSPARENT);
return "nuovo " + nd.width.as("px") + "x" + nd.height.as("px");
```
Tela: `D.resizeCanvas(1080, 1920, AnchorPosition.MIDDLECENTER)`. Immagine: `D.resizeImage(1080, undefined, undefined, ResampleMethod.BICUBIC)` (altezza proporzionale). Ritaglio: `D.crop([sx, alto, dx, basso])`. Rifila trasparenza: `D.trim(TrimType.TRANSPARENT, true, true, true, true)`.
```js
// R:ps-crop
var side = Math.min(W, H);                              // ritaglio quadrato centrato
D.crop([CX - side / 2, CY - side / 2, CX + side / 2, CY + side / 2]);
return "ritagliato " + side;
```

## Livelli
```js
// R:ps-layers
var l = D.artLayers.add(); l.name = "texture";
l.opacity = 40; l.blendMode = BlendMode.MULTIPLY; // NORMAL, SCREEN, OVERLAY, SOFTLIGHT, MULTIPLY, COLORBURN
l.fillOpacity = 100;
var grp = D.layerSets.add(); grp.name = "Gruppo";
l.move(grp, ElementPlacement.INSIDE);
D.activeLayer = l;
return "livello " + l.name;
```
Prendere un livello: `D.layers.getByName("titolo")` (solo primo livello) o `D.activeLayer`. Duplicare: `l.duplicate()`. Ordine: `l.move(altro, ElementPlacement.PLACEBEFORE)` (= sopra), `PLACEAFTER` (= sotto). Nascondere: `l.visible = false`. Unire: `l.merge()`.

## Riempire un'area (pixel)
```js
// R:ps-fill
var l = D.artLayers.add(); l.name = "blocco";
D.selection.select([[80, 80], [W - 80, 80], [W - 80, 400], [80, 400]]);
D.selection.fill(col("E4572E"));
D.selection.deselect();
D.activeLayer = l;
return "riempito";
```

## Livelli forma (vettoriali, con riempimento) via Action Manager
Rettangolo o ellisse come livello forma: `shape("Rctn" | "Elps", sx, alto, dx, basso, hex)`. Pixel a 72 ppi; con altre risoluzioni controlla che le misure tornino [da verificare].
```js
// R:ps-shape
function shape(kind, l, t, r, b, hex) {
  var d = new ActionDescriptor(), ref = new ActionReference();
  ref.putClass(sID("contentLayer")); d.putReference(cID("null"), ref);
  var lay = new ActionDescriptor(), fill = new ActionDescriptor();
  fill.putObject(cID("Clr "), cID("RGBC"), rgbD(hex));
  lay.putObject(cID("Type"), sID("solidColorLayer"), fill);
  var rc = new ActionDescriptor();
  rc.putUnitDouble(cID("Top "), cID("#Pxl"), t); rc.putUnitDouble(cID("Left"), cID("#Pxl"), l);
  rc.putUnitDouble(cID("Btom"), cID("#Pxl"), b); rc.putUnitDouble(cID("Rght"), cID("#Pxl"), r);
  lay.putObject(cID("Shp "), cID(kind), rc);
  d.putObject(cID("Usng"), sID("contentLayer"), lay);
  executeAction(cID("Mk  "), d, DialogModes.NO);
  return D.activeLayer;
}
var rect = shape("Rctn", 80, 80, W - 80, 480, "1A1917"); rect.name = "rettangolo";
var circ = shape("Elps", CX - 150, CY - 150, CX + 150, CY + 150, "E4572E"); circ.name = "cerchio";
return "forme";
```
Cambiare il colore del livello forma/riempimento attivo ("no, rosso"):
```js
// R:ps-recolor
var r = new ActionReference(); r.putEnumerated(sID("contentLayer"), cID("Ordn"), cID("Trgt"));
var d = new ActionDescriptor(); d.putReference(cID("null"), r);
var f = new ActionDescriptor(); f.putObject(cID("Clr "), cID("RGBC"), rgbD("D7263D"));
d.putObject(cID("T   "), sID("solidColorLayer"), f);
executeAction(cID("setd"), d, DialogModes.NO);
return "ricolorato";
```
Livello di riempimento colore a tutta tela: come `shape` ma senza la riga `Shp `.

Livello sfumatura (gradient fill layer), 2 colori, angolo in gradi [da verificare]:
```js
// R:ps-gradient
function stop(hex, loc) { var s = new ActionDescriptor(); s.putObject(cID("Clr "), cID("RGBC"), rgbD(hex)); s.putEnumerated(cID("Type"), cID("Clry"), cID("UsrS")); s.putInteger(cID("Lctn"), loc); s.putInteger(cID("Mdpn"), 50); return s; }
function tstop(loc) { var s = new ActionDescriptor(); s.putUnitDouble(cID("Opct"), cID("#Prc"), 100); s.putInteger(cID("Lctn"), loc); s.putInteger(cID("Mdpn"), 50); return s; }
var g = new ActionDescriptor(); g.putString(cID("Nm  "), "Voce"); g.putEnumerated(cID("GrdF"), cID("GrdF"), cID("CstS")); g.putDouble(cID("Intr"), 4096);
var cl = new ActionList(); cl.putObject(cID("Clrt"), stop("1A1917", 0)); cl.putObject(cID("Clrt"), stop("3A3F58", 4096)); g.putList(cID("Clrs"), cl);
var tl = new ActionList(); tl.putObject(cID("TrnS"), tstop(0)); tl.putObject(cID("TrnS"), tstop(4096)); g.putList(cID("Trns"), tl);
var gl = new ActionDescriptor(); gl.putUnitDouble(cID("Angl"), cID("#Ang"), 90); gl.putEnumerated(cID("Type"), cID("GrdT"), cID("Lnr ")); gl.putObject(cID("Grad"), cID("Grdn"), g);
var lay = new ActionDescriptor(); lay.putObject(cID("Type"), cID("GdFl"), gl);
var d = new ActionDescriptor(), ref = new ActionReference(); ref.putClass(sID("contentLayer")); d.putReference(cID("null"), ref);
d.putObject(cID("Usng"), sID("contentLayer"), lay);
executeAction(cID("Mk  "), d, DialogModes.NO);
D.activeLayer.name = "sfumatura";
return "sfumatura";
```

## Testo
Dimensioni in px (il preludio mette `typeUnits` in pixel). `position` = linea di base del primo rigo, a sinistra. A capo = `"\r"`.
```js
// R:ps-text
var l = D.artLayers.add(); l.kind = LayerKind.TEXT; l.name = "titolo";
var t = l.textItem;
t.contents = "Fatto,\rnon generato";
t.font = psFont(["ClashDisplay-Semibold", "CabinetGrotesk-Bold", "GeneralSans-Semibold"]);
t.size = 120; t.tracking = -30;
t.useAutoLeading = false; t.leading = 126;
t.color = col("1A1917");
t.justification = Justification.LEFT; // CENTER, RIGHT
t.position = [80, 260];
D.activeLayer = l;
return "testo " + t.font;
```
Testo in un riquadro: `t.kind = TextType.PARAGRAPHTEXT; t.width = 600; t.height = 400;` (poi `position` = angolo in alto a sinistra del riquadro). Maiuscole: `t.capitalization = TextCase.ALLCAPS`. Centrare un testo: `centreL(l, CX, CY)`.

## Selezioni
Rettangolo/poligono: `D.selection.select([[x,y],...], SelectionType.REPLACE, sfumatura, true)`; poi `invert()`, `expand(px)`, `contract(px)`, `feather(px)`, `selectAll()`, `deselect()`. Ellisse via AM:
```js
// R:ps-select
D.selection.select([[100, 100], [500, 100], [500, 400], [100, 400]], SelectionType.REPLACE, 0, true);
D.selection.contract(10); D.selection.deselect();
var d = new ActionDescriptor(), r = new ActionReference();
r.putProperty(cID("Chnl"), cID("fsel")); d.putReference(cID("null"), r);
var e = new ActionDescriptor();
e.putUnitDouble(cID("Top "), cID("#Pxl"), CY - 200); e.putUnitDouble(cID("Left"), cID("#Pxl"), CX - 200);
e.putUnitDouble(cID("Btom"), cID("#Pxl"), CY + 200); e.putUnitDouble(cID("Rght"), cID("#Pxl"), CX + 200);
d.putObject(cID("T   "), cID("Elps"), e); d.putBoolean(cID("AntA"), true);
executeAction(cID("setd"), d, DialogModes.NO);
return "selezione ellittica";
```
Seleziona soggetto (sul livello attivo, foto) [da verificare]:
```js
// R:ps-subject skip-noimage
var d = new ActionDescriptor(); d.putBoolean(sID("sampleAllLayers"), false);
executeAction(sID("autoCutout"), d, DialogModes.NO);
return "soggetto selezionato";
```

## Maschere
Maschera di livello dalla selezione (`RvlS` = mostra selezione; senza selezione usa `RvlA` = mostra tutto, `HdAl` = nascondi tutto). Il livello non deve essere lo Sfondo.
```js
// R:ps-mask pix
var l = D.activeLayer; if (l.isBackgroundLayer) l.isBackgroundLayer = false;
D.selection.select([[CX - 200, CY - 200], [CX + 200, CY - 200], [CX + 200, CY + 200], [CX - 200, CY + 200]]);
var d = new ActionDescriptor(); d.putClass(cID("Nw  "), cID("Chnl"));
var r = new ActionReference(); r.putEnumerated(cID("Chnl"), cID("Chnl"), cID("Msk ")); d.putReference(cID("At  "), r);
d.putEnumerated(cID("Usng"), cID("UsrM"), cID("RvlS"));
executeAction(cID("Mk  "), d, DialogModes.NO);
return "maschera su " + l.name;
```
Maschera di ritaglio (il livello attivo si ritaglia su quello sotto, es. foto dentro un testo o una forma): `D.activeLayer.grouped = true;` (togli: `false`).

## Trasformare e allineare
`resize(%, %, AnchorPosition.MIDDLECENTER)`, `rotate(gradi, AnchorPosition.MIDDLECENTER)` (positivo = orario), `translate(dx, dy)` (dy positivo = GIÙ). Specchio: `resize(-100, 100, ...)`.
```js
// R:ps-transform pix
var l = D.activeLayer; if (l.isBackgroundLayer) return "è lo Sfondo: niente da trasformare";
l.resize(115, 115, AnchorPosition.MIDDLECENTER);   // "più grande"
l.rotate(-8, AnchorPosition.MIDDLECENTER);
centreL(l, CX, CY);                                // centra nella tela
var b = B(l), m = 80; l.translate(m - b[0], 0);    // poi allinea a sinistra con margine
return "trasformato " + l.name;
```
Allinea in basso con margine: `l.translate(0, (H - m) - B(l)[3])`. Misura esatta: `var k = 600 / (B(l)[2] - B(l)[0]) * 100; l.resize(k, k, AnchorPosition.MIDDLECENTER);`.

## Regolazioni
Livelli di regolazione (non distruttivi) via AM [da verificare]: `adj("BanW")` bianco e nero, `"Crvs"` curve, `"Lvls"` livelli, `"HStr"` tonalità/saturazione, `"Invr"` inverti; luminosità/contrasto con valori:
```js
// R:ps-adjust
function adj(kind) {
  var d = new ActionDescriptor(), r = new ActionReference(); r.putClass(cID("AdjL")); d.putReference(cID("null"), r);
  var a = new ActionDescriptor(); a.putClass(cID("Type"), cID(kind)); d.putObject(cID("Usng"), cID("AdjL"), a);
  executeAction(cID("Mk  "), d, DialogModes.NO); return D.activeLayer;
}
var bw = adj("BanW"); bw.opacity = 50;
var d = new ActionDescriptor(), r = new ActionReference(); r.putClass(cID("AdjL")); d.putReference(cID("null"), r);
var bc = new ActionDescriptor(); bc.putInteger(cID("Brgh"), 8); bc.putInteger(cID("Cntr"), 18); bc.putBoolean(sID("useLegacy"), false);
var a = new ActionDescriptor(); a.putObject(cID("Type"), cID("BrgC"), bc); d.putObject(cID("Usng"), cID("AdjL"), a);
executeAction(cID("Mk  "), d, DialogModes.NO);
D.activeLayer.name = "luce";
return "regolazioni";
```
Distruttive ma sicure (su un livello di pixel): `l.adjustBrightnessContrast(8, 18)`, `l.desaturate()`, `l.autoContrast()`, `l.invert()`, `l.adjustLevels(15, 240, 1.0, 0, 255)`.

## Filtri e oggetti avanzati
Converti in oggetto avanzato prima di filtrare (resta modificabile): `executeAction(sID("newPlacedLayer"), undefined, DialogModes.NO)`. Rasterizza: `l.rasterize(RasterizeType.ENTIRELAYER)`.
```js
// R:ps-filters
var l = D.artLayers.add(); l.name = "grana";
D.selection.selectAll(); D.selection.fill(col("808080")); D.selection.deselect();
l.applyAddNoise(6, NoiseDistribution.GAUSSIAN, true);
l.applyGaussianBlur(0.6);
l.blendMode = BlendMode.OVERLAY; l.opacity = 35;
return "grana";
```
Altri: `applyUnSharpMask(quantità%, raggio, soglia)`, `applyMotionBlur(angolo, distanza)`, `applyHighPass(raggio)`. Su un oggetto avanzato i filtri dovrebbero diventare filtri avanzati [da verificare].

## Stili di livello (AM) — attenzione: `setd` su `Lefx` SOSTITUISCE gli stili esistenti
Ombra morbida (vedi design: una sola, leggera) e traccia esterna [da verificare]:
```js
// R:ps-style pix
var r = new ActionReference(); r.putProperty(cID("Prpr"), cID("Lefx")); r.putEnumerated(cID("Lyr "), cID("Ordn"), cID("Trgt"));
var d = new ActionDescriptor(); d.putReference(cID("null"), r);
var fx = new ActionDescriptor(); fx.putUnitDouble(cID("Scl "), cID("#Prc"), 100);
var ds = new ActionDescriptor();
ds.putBoolean(cID("enab"), true); ds.putEnumerated(cID("Md  "), cID("BlnM"), cID("Mltp"));
ds.putObject(cID("Clr "), cID("RGBC"), rgbD("1A1917")); ds.putUnitDouble(cID("Opct"), cID("#Prc"), 18);
ds.putBoolean(cID("uglg"), false); ds.putUnitDouble(cID("lagl"), cID("#Ang"), 90);
ds.putUnitDouble(cID("Dstn"), cID("#Pxl"), 12); ds.putUnitDouble(cID("Ckmt"), cID("#Pxl"), 0); ds.putUnitDouble(cID("blur"), cID("#Pxl"), 32);
fx.putObject(cID("DrSh"), cID("DrSh"), ds);
var st = new ActionDescriptor();
st.putBoolean(cID("enab"), true); st.putEnumerated(cID("Styl"), cID("FStl"), cID("OutF"));
st.putEnumerated(cID("PntT"), cID("FrFl"), cID("SClr")); st.putEnumerated(cID("Md  "), cID("BlnM"), cID("Nrml"));
st.putUnitDouble(cID("Opct"), cID("#Prc"), 100); st.putUnitDouble(cID("Sz  "), cID("#Pxl"), 2);
st.putObject(cID("Clr "), cID("RGBC"), rgbD("1A1917"));
fx.putObject(cID("FrFX"), cID("FrFX"), st);
d.putObject(cID("T   "), cID("Lefx"), fx);
executeAction(cID("setd"), d, DialogModes.NO);
return "stili su " + D.activeLayer.name;
```
Per cambiare uno stile rifai `setd` con tutti gli effetti che devono restare.

## Rimuovere lo sfondo (foto)
Azione rapida "Rimuovi sfondo" (crea una maschera sul livello attivo) [da verificare]; alternativa sicura: Seleziona soggetto + ricetta maschera.
```js
// R:ps-removebg skip-noimage
var l = D.activeLayer; if (l.isBackgroundLayer) l.isBackgroundLayer = false;
executeAction(sID("removeBackground"), new ActionDescriptor(), DialogModes.NO);
return "sfondo rimosso da " + l.name;
```

## Inserire un'immagine (solo se chiesto: usa File)
```js
// R:ps-place skip
var d = new ActionDescriptor(); d.putPath(cID("null"), new File(Folder.desktop + "/foto.jpg"));
d.putEnumerated(cID("FTcs"), cID("QCSt"), cID("Qcsa"));
executeAction(cID("Plc "), d, DialogModes.NO);   // diventa oggetto avanzato al centro
return "inserita";
```

## Esportare (SOLO se chiesto)
```js
// R:ps-export skip
var o = new PNGSaveOptions(); o.compression = 6;
D.saveAs(new File(Folder.desktop + "/export.png"), o, true, Extension.LOWERCASE); // true = salva una copia
return "PNG salvato";
```

## Un solo passo di Annulla (suspendHistory)
Il codice dentro `suspendHistory` gira nello scope globale: definisci una funzione globale, niente IIFE. Script completo:
```js
// R:ps-history raw
var __voce_r = "ok";
function __voce() {
  app.displayDialogs = DialogModes.NO;
  var ru = app.preferences.rulerUnits; app.preferences.rulerUnits = Units.PIXELS;
  try {
    var D = app.activeDocument, W = D.width.as("px");
    var l = D.artLayers.add(); l.name = "fascia";
    var c = new SolidColor(); c.rgb.hexValue = "1A1917";
    D.selection.select([[0, 0], [W, 0], [W, 120], [0, 120]]); D.selection.fill(c); D.selection.deselect();
    __voce_r = "fascia in un passo";
  } finally { app.preferences.rulerUnits = ru; }
}
if (!app.documents.length) app.documents.add(1080, 1080, 72, "Voce");
app.activeDocument.suspendHistory("Voce: fascia", "__voce()");
__voce_r;
```
Annullare l'ultimo passo da script: `D.activeHistoryState = D.historyStates[D.historyStates.length - 2];`.

## Errori tipici
- "General Photoshop error" su `executeAction`: di solito il livello attivo è del tipo sbagliato (Sfondo, testo, gruppo) o non c'è selezione.
- Sfondo bloccato: `isBackgroundLayer = false` prima di maschere, trasparenza, spostamenti.
- Unità: senza `rulerUnits = PIXELS` i numeri sono in cm/pollici; ripristina sempre `RU`/`TU`.
- `bounds` sono UnitValue: usa `B(l)` (numeri in px). Il testo ha bounds più grandi dei glifi visibili (interlinea).
- Livello testo: per cambiarne colore/font usa `l.textItem`; per i livelli forma il colore si cambia con `ps-recolor`.
- Modalità colore: in CMYK/Grayscale i colori AM `RGBC` vengono convertiti.
- Documento a 300 ppi: le dimensioni del testo in px restano px; le forme AM in `#Pxl` vanno controllate [da verificare].
