<p align="center">
  <img src="protpcb/web/icons/logo.svg" width="96" alt="ProtPCBMaker logo">
</p>

<h1 align="center">ProtPCBMaker</h1>

<p align="center"><b>Prototype PCBs with a galvo fiber laser: Gerber in, copper ablation out.</b></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2563eb" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-38bdf8" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-2563eb" alt="Windows 10 / 11">
  <img src="https://img.shields.io/badge/laser-BJJCZ%20LMC%20(EzCad2)-38bdf8" alt="BJJCZ LMC">
  <img src="https://img.shields.io/badge/UI-English%20%7C%20Polski-2563eb" alt="English / Polski">
</p>

<p align="center">
  <img src="docs/img/main-window.png" width="900" alt="Main window: profile panel, imported board, laser stages">
</p>

<h3 align="center">🌐 Language / Język: <a href="#english">🇬🇧 English</a> | <a href="#polish">🇵🇱 Polski</a></h3>

---

<a name="english"></a>
## 🇬🇧 ENGLISH VERSION

ProtPCBMaker is an all-in-one tool for making prototype printed circuit boards on a fiber galvo
laser with a BJJCZ (JCZ / EzCad2) LMC controller. It imports Gerber and Excellon files from KiCad,
EasyEDA and other CAD tools, plans the ablation toolpaths, overlays a USB camera picture on the
workspace and drives the laser directly over USB. There is no EzCad round trip.

It runs as a small web server in the system tray, and the user interface opens in the browser.

> [!WARNING]
> **Laser safety.** A fiber marking laser is a Class 4 laser. Its 1064 nm beam is invisible, and
> even its reflections damage eyes. Wear goggles rated for 1064 nm, never leave a running job
> alone, keep something to put out a fire at hand, and extract the fumes: burning FR4 and solder
> mask gives off toxic smoke and dust.

> [!CAUTION]
> **Hobby project, use at your own risk.** ProtPCBMaker is a hobby project, not a certified
> industrial product. It drives the laser directly, and a bug in it, a wrong setting or a
> misunderstanding can burn the workpiece, damage the laser or its source, start a fire or hurt
> someone. The author accepts no liability for any damage or injury caused by using it. The
> software is provided "as is", without warranty of any kind (see [LICENSE](LICENSE)). It is not
> made, endorsed or supported by BJJCZ, EzCad or the makers of your laser.

### Features

- **Gerber import** from a folder, a zip or single files. Layer roles are detected from X2
  attributes, CAD naming rules (KiCad, EasyEDA, Altium...) and file extensions. Covers copper,
  outline, drills and solder mask.
- **Workspace editor**: move, rotate, mirror, centre in the laser field, duplicate into panels,
  top and bottom sides (bottom mirrored).
- **Four-stage workflow**:
  1. holes at high power, while the copper still protects the board from charring;
  2. copper: copper removal (hatch fill), isolation contours, heat map zones, cleaning passes;
  3. outline cut;
  4. solder mask opening, after the mask is applied.
- **Profiles**: named sets of every CAM setting, one per laminate (`FR4-12um` … `FR4-105um`,
  `Custom`), edited in a panel beside the workspace and saved explicitly. Automatic pass count from
  the copper thickness, plus a **calibration matrix** to find the right power, frequency, speed
  and line pitch.
- **Pulse view** under every pen: pulse spacing, spot overlap, pulse energy, fluence and areal
  energy per pass.
- **Wobble** for hole cutting and outline cutting: a wider kerf with the cut edge kept in place.
- **Laser source limits** for Q-switched and MOPA sources. Pens outside the source range are
  refused.
- **Calibration tools**:
  - scale from a measured square;
  - red pointer offset;
  - EzCad lens distortion terms (bulge, skew, trapezoid);
  - a guided **lens calibration wizard** where you mark a pattern, measure eight distances with
    a caliper, and the program fits the correction;
  - a test grid.
- **EzCad and LightBurn import** of lens and pointer settings (`plug/markcfgN`, `.lbzip`).
- **Camera overlay**: live USB camera picture under the design, calibrated with laser-marked
  crosses (homography), plus a preview window of the whole picture.
- **Laser control**: framing with the red pointer, per-stage runs, immediate STOP (button or Esc),
  and a simulator for working without hardware.
- **Export** of toolpaths to DXF (one layer per operation, for EzCad) and SVG.
- **Login page** (default `pcb` / `pcb`) so the laser is not open to everyone on the network.
- **Translations**: English and Polish; more languages can be added with one JSON file.

### Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/img/heat-map.png" alt="Heat map of the copper to clear"><br>
      <sub><b>Stage 2:</b> copper removal with heat map zones (narrow / medium / wide)</sub></td>
    <td width="50%"><img src="docs/img/calibration-copper.png" alt="Copper test matrix"><br>
      <sub><b>Copper test:</b> passes × power matrix, the result goes into the profile</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/lens-wizard.png" alt="Lens calibration wizard"><br>
      <sub><b>Lens calibration wizard:</b> mark a pattern, measure eight distances, fit the correction</sub></td>
    <td><img src="docs/img/import-details.png" alt="Import details"><br>
      <sub><b>Gerber import:</b> layer roles detected from KiCad / EasyEDA files</sub></td>
  </tr>
</table>

More in the [user manual](docs/MANUAL.md).

### Author's note

After burning more than 50 PCBs with the laser I came to the conclusion that I was missing a good
program: preparing the files for EzCad2 took a lot of time. That is where the idea came from, and
thanks to what AI can do today, ProtPCBMaker was born. It parses the Gerber files automatically and
takes heat maps into account, which speeds up the work, and the first prototype, enormously.

A laser can burn even fine traces cleanly, although it takes practice and a lot of calibration:
with EzCad it took me two weeks.

My process looks like this:

1. Burning the holes
2. Ablating the traces
3. Cutting the board out
4. Covering the copper with UV solder mask and curing it with a UV lamp
5. Burning the UV mask off the solder pads

\* Two-layer boards need a symmetric jig that lets you turn the board over, and a symmetric board
shape. Best turn the board over before the outline is cut.<br>
\*\* The parameters have to be found for your own equipment.<br>
\*\*\* My tests show that FR4 laminates differ too: a light green one ablates well, a darker one
hardly at all.<br>
\*\*\*\* Remember that FR4 is a toxic mix when you burn it. Do not do this if you are not aware of
the risks!

### Expected results

These photos show a board I made with EzCad, before ProtPCBMaker existed: isolation contours
burned around the traces. This is the quality to aim for. Under the microscope the grooves are
even along their whole length, and at their bottom the green FR4 laminate is intact: the copper is
gone, but the laminate is not burnt.

<p align="center">
  <img src="docs/img/results/board-ezcad.jpg" width="800" alt="Isolation contours burned with EzCad (phone photo)"><br>
  <sub>Isolation contours burned with EzCad (phone photo)</sub>
</p>

<table>
  <tr>
    <td width="33%" align="center"><img src="docs/img/results/micro-traces.jpg" alt="Microscope: traces, green laminate in the grooves"><br><sub>Microscope: traces, green laminate in the grooves</sub></td>
    <td width="33%" align="center"><img src="docs/img/results/micro-pads.jpg" alt="Microscope: pads"><br><sub>Microscope: pads</sub></td>
    <td width="33%" align="center"><img src="docs/img/results/micro-via.jpg" alt="Microscope: via between traces"><br><sub>Microscope: via between traces</sub></td>
  </tr>
</table>

### Hardware

Developed and tested on:

| Part        | Value                                                       |
|-------------|-------------------------------------------------------------|
| Laser       | 30 W Raycus Q-switched fiber, 40–80 kHz                     |
| Controller  | BJJCZ LMC board "USBLMCV2", USB `9588:9899`                 |
| Lens        | F-theta, 150 × 150 mm field, focal distance 184 mm          |
| PC          | Windows 10 / 11, 64-bit                                     |

My workstation around the laser:

- **Enclosure**: a closed chamber built from aluminium profiles and dark polycarbonate panels.
- **Work surface**: a 5 mm steel plate as the table top.
- **PCB holder**: a sliding table that holds the board in the right position.
- **Fume extraction**: an inline turbine fan with a 100 mm duct, keeping the chamber under negative
  pressure.
- **Eye protection**: I use the laser only with laser safety goggles on.

These are only defaults. Field size, galvo scale, axes, lens terms and the source type and limits
(Q-switched or MOPA, frequency and pulse-width range, rated power) are all set in
**Settings → Laser**.

#### USB driver

> [!NOTE]
> ProtPCBMaker does not ship or modify any vendor software. It talks to the board with the
> open-source [galvoplotter](https://github.com/meerk40t/galvoplotter) library (MIT) over libusb,
> through Microsoft's generic **WinUSB** driver. The board protocol was reverse-engineered by the
> Balor and MeerK40t projects. Changing the driver is your decision; the original one can be put
> back at any time.

The JCZ driver talks to the board through libusb using
[galvoplotter](https://github.com/meerk40t/galvoplotter). That needs the **WinUSB** driver on the
board instead of the vendor `LMCV2U` driver. Install it with [Zadig](https://zadig.akeo.ie): pick
the device with USB ID `9588 9899` and choose WinUSB. With WinUSB installed, EzCad cannot see the
board until the vendor driver is reinstalled. LightBurn uses the same approach.

If you cannot change the driver, export the toolpaths to DXF and mark them in EzCad.

### Installation

#### Windows release

1. Download `ProtPCBMaker-<version>.zip` and unpack the whole folder, for example to
   `C:\ProtPCBMaker`.
2. Follow `INSTRUKCJA.txt` in the zip. Its numbered `.bat` files check the driver, install WinUSB,
   test the connection, import EzCad settings and calibrate the scale.
3. Start `ProtPCBMaker\ProtPCBMaker.exe`. A tray icon appears and the browser opens
   `http://127.0.0.1:8765`.

Python is not needed. On first start Windows SmartScreen may warn about an unsigned program.

#### From source

Requires Python 3.11 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e .[dev]
.\.venv\Scripts\python -m protpcb            # tray + browser (same as: protpcb tray)
.\.venv\Scripts\python -m protpcb serve      # console server, http://127.0.0.1:8765
.\.venv\Scripts\python -m pytest
```

`start.bat` starts the tray without a console window.

#### Building the executable

```powershell
.\build.bat                                     # dist\ProtPCBMaker\ProtPCBMaker.exe (PyInstaller)
.\.venv\Scripts\python packaging\make_release.py  # release\ProtPCBMaker-<version>.zip
```

### Command line

```
protpcb [tray|serve|cam|laser-test|calibrate-scale|set-lens|import-ezcad] [-v]

  tray              system tray + browser (default)
  serve             web server in the console (--host, --port, --no-browser)
  cam SOURCE        gerbers -> DXF/SVG toolpaths (-o, --bottom, --rotate, --mode band|full)
  laser-test        check the USB connection, frame a square with the red pointer (--frame, --save)
  calibrate-scale   correct the galvo scale from a measured square (--size, --measured-x/-y)
  set-lens          enter EzCad lens parameters from the factory sheet
  import-ezcad FILE take lens and pointer settings from EzCad plug/markcfgN or a LightBurn .lbzip
```

### Files

| What      | Where                                          |
|-----------|------------------------------------------------|
| Settings  | `%APPDATA%\ProtPCBMaker\config.json`           |
| Login     | `%APPDATA%\ProtPCBMaker\auth.json` (PBKDF2 hash) |
| Log       | `%APPDATA%\ProtPCBMaker\protpcb.log`           |
| Projects  | `*.ppcb` (File → Save project)                 |

On Linux and macOS `%APPDATA%` becomes `~/.config`.

### Documentation

The user manual, in English and Polish, is in [docs/MANUAL.md](docs/MANUAL.md).

### Architecture

```
protpcb/
  core/        transform.py  2D affine, item placement (translate · rotate · mirror)
               geometry.py   shapely helpers, SVG path output, WKB (de)serialisation
               document.py   Document + Item: geometry in local mm, placement on top
  importers/   fileset.py    collect dir/zip/files, classify layer roles
               gerber.py     gerbonara primitives -> shapely polygons, outline, Excellon drills
  cam/         params.py     MarkParams (pen), per-operation settings, named profiles, wobble
               hatch.py      vectorised scanline hatch, serpentine order
               ordering.py   nearest-neighbour path order
               planner.py    clear / isolation / drills / outline / mask -> Job, heat map zones
               calibration.py copper test matrix
               toolpath.py   Toolpath, Job, length and time estimates
  exporters/   dxf.py, svg.py
  laser/       base.py       driver interface, FieldMapper (mm -> galvo units), lens distortion,
                             source limits, EzCad / LightBurn import
               lens.py       lens calibration wizard (pattern + Levenberg-Marquardt fit)
               jcz.py        BJJCZ LMC over USB via galvoplotter
               mock.py       simulator (the whole UI works without hardware)
  camera/      capture.py    threaded OpenCV capture -> MJPEG stream
               calibration.py camera homography from marked crosses
  server/      state.py      AppState: document, config, laser worker thread, event bus
               app.py        FastAPI REST + WebSocket + static UI, login middleware
               auth.py       login store and signed session cookie
  web/         index.html, app.js, workspace.js (SVG editor), forms.js, icons.js, login.*
  tray.py      pystray icon hosting uvicorn
  config.py    AppConfig (server, laser, camera, CAM) persisted as JSON
  i18n.py      translation catalogs and checks
```

Coordinates are millimetres with Y up and the origin at the centre of the laser field, the same as
EzCad. Items keep their geometry in local coordinates, and moving or rotating only changes their
placement.

### Translations

English is the source language: strings in the code are their own translation keys. Every other
language is one file `protpcb/web/i18n/<code>.json`, also used by the tray menu.

```powershell
python -m protpcb.i18n new de Deutsch    # template with every string to translate
python -m protpcb.i18n check             # missing / obsolete strings per language
```

In JavaScript wrap new text in `t("...")`, for example `t("Imported {name}", { name })`. Form
labels, titles and select options, and static text in the HTML pages, are picked up automatically.
Text with inline markup goes in an element with a `data-i18n` attribute. `tests/test_i18n.py`
fails when a catalog is missing a string.

### Contributing

Bug reports and pull requests are welcome. Please keep code, comments and docs in English, run
`pytest` and `python -m protpcb.i18n check` before sending changes, and add a test for new
behaviour. Machine-specific values belong in the configuration, not in the code.

### Acknowledgements

- [galvoplotter](https://github.com/meerk40t/galvoplotter) and the Balor project for the
  reverse-engineered LMC protocol.
- [gerbonara](https://gitlab.com/gerbolyze/gerbonara) for Gerber parsing,
  [shapely](https://shapely.readthedocs.io) for geometry.
- [Zadig / libwdi](https://zadig.akeo.ie) for the WinUSB installer.

### License

[MIT](LICENSE). Third-party components keep their own licenses.

---

<a name="polish"></a>
## 🇵🇱 WERSJA POLSKA

ProtPCBMaker to program „wszystko w jednym” do robienia prototypowych płytek drukowanych na
światłowodowym laserze galwo ze sterownikiem BJJCZ (JCZ / EzCad2) LMC. Importuje pliki Gerber
i Excellon z KiCada, EasyEDA i innych programów CAD, planuje ścieżki ablacji, nakłada obraz z kamery
USB na obszar roboczy i steruje laserem bezpośrednio przez USB. Bez przechodzenia przez EzCada.

Działa jako mały serwer WWW w zasobniku systemowym, a interfejs otwiera się w przeglądarce.

> [!WARNING]
> **Bezpieczeństwo lasera.** Laser światłowodowy do znakowania to laser klasy 4. Wiązka 1064 nm jest
> niewidoczna, a nawet jej odbicia uszkadzają wzrok. Noś okulary na 1064 nm, nigdy nie zostawiaj
> pracującego lasera bez nadzoru, miej pod ręką coś do gaszenia i odciągaj dym: palone FR4
> i soldermaska wydzielają toksyczny dym i pył.

> [!CAUTION]
> **Projekt hobbystyczny, używasz na własną odpowiedzialność.** ProtPCBMaker to projekt
> hobbystyczny, a nie certyfikowany produkt przemysłowy. Steruje laserem bezpośrednio, więc błąd
> w programie, złe ustawienie albo nieporozumienie może spalić materiał, uszkodzić laser lub jego
> źródło, wywołać pożar albo kogoś zranić. Autor nie ponosi odpowiedzialności za szkody ani
> obrażenia wynikające z używania programu. Program jest udostępniony „tak jak jest”, bez żadnej
> gwarancji (zobacz [LICENSE](LICENSE)). Nie jest tworzony, popierany ani wspierany przez BJJCZ,
> twórców EzCada ani producenta Twojego lasera.

### Możliwości

- **Import Gerberów** z folderu, zipa albo pojedynczych plików. Role warstw są wykrywane
  z atrybutów X2, reguł nazewnictwa programów CAD (KiCad, EasyEDA, Altium...) i rozszerzeń plików.
  Obsługuje miedź, obrys, wiercenia i soldermaskę.
- **Edytor obszaru roboczego**: przesuwanie, obracanie, lustro, środkowanie w polu lasera,
  powielanie w panele, strona górna i dolna (dolna odbita).
- **Praca w czterech etapach**:
  1. otwory na dużej mocy, póki miedź chroni płytkę przed przypaleniem;
  2. miedź: usuwanie miedzi (szrafura), kontury izolacji, strefy mapy cieplnej, przejścia
     czyszczące;
  3. wycięcie obrysu;
  4. otwarcie soldermaski, po jej nałożeniu.
- **Profile**: nazwane zestawy wszystkich ustawień CAM, jeden na laminat (`FR4-12um` …
  `FR4-105um`, `Custom`), edytowane w panelu obok obszaru roboczego i zapisywane świadomie.
  Automatyczna liczba przejść z grubości miedzi oraz **macierz kalibracyjna** do znalezienia
  właściwej mocy, częstotliwości, prędkości i odstępu linii.
- **Widok impulsów** pod każdymi ustawieniami lasera: odstęp impulsów, nakładanie plamek, energia
  impulsu, gęstość energii i energia na przejazd.
- **Wobble** przy wycinaniu otworów i obrysu: szerszy rowek, a krawędź cięcia zostaje na miejscu.
- **Ograniczenia źródła lasera** dla źródeł Q-switch i MOPA. Ustawienia spoza zakresu źródła są
  odrzucane.
- **Narzędzia kalibracji**:
  - skala ze zmierzonego kwadratu;
  - przesunięcie czerwonego wskaźnika;
  - współczynniki zniekształceń soczewki z EzCada (beczka, równoległobok, trapez);
  - **kreator kalibracji soczewki**: wypalasz wzór, mierzysz suwmiarką osiem odległości,
    a program dopasowuje korekcję;
  - siatka testowa.
- **Import z EzCada i LightBurna** ustawień soczewki i wskaźnika (`plug/markcfgN`, `.lbzip`).
- **Nakładka z kamery**: obraz na żywo z kamery USB pod projektem, kalibrowany krzyżykami
  wypalonymi laserem (homografia), plus okienko podglądu całego obrazu.
- **Sterowanie laserem**: obrysowanie czerwonym wskaźnikiem, uruchamianie etapami, natychmiastowy
  STOP (przycisk albo Esc) i symulator do pracy bez sprzętu.
- **Eksport** ścieżek do DXF (jedna warstwa na operację, dla EzCada) i SVG.
- **Strona logowania** (domyślnie `pcb` / `pcb`), żeby laser nie był dostępny dla każdego w sieci.
- **Tłumaczenia**: angielski i polski; kolejny język to jeden plik JSON.

### Zrzuty ekranu

<table>
  <tr>
    <td width="50%"><img src="docs/img/heat-map.png" alt="Mapa cieplna miedzi do usunięcia"><br>
      <sub><b>Etap 2:</b> usuwanie miedzi ze strefami mapy cieplnej (wąskie / średnie / duże)</sub></td>
    <td width="50%"><img src="docs/img/calibration-copper.png" alt="Macierz testu miedzi"><br>
      <sub><b>Test miedzi:</b> macierz przejścia × moc, wynik trafia do profilu</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/lens-wizard.png" alt="Kreator kalibracji soczewki"><br>
      <sub><b>Kreator kalibracji soczewki:</b> wypal wzór, zmierz osiem odległości, dopasuj korekcję</sub></td>
    <td><img src="docs/img/import-details.png" alt="Szczegóły importu"><br>
      <sub><b>Import Gerbera:</b> role warstw wykryte z plików KiCada / EasyEDA</sub></td>
  </tr>
</table>

Więcej w [instrukcji obsługi](docs/MANUAL.md#polish).

### Od autora

Po przepaleniu ponad 50 PCB laserem doszedłem do wniosku, że brakuje mi dobrego programu: proces
przygotowania plików dla EzCada2 był czasochłonny. Stąd przyszedł pomysł na oprogramowanie, a dzięki
dzisiejszym możliwościom AI powstał ProtPCBMaker. Uwzględnia mapy cieplne i automatycznie parsuje
Gerbery, a to niesamowicie przyspiesza pracę i pierwszy prototyp.

Laserem da się wypalić równo nawet drobne ścieżki, chociaż wymaga to wprawy i dużo kalibracji:
z EzCadem zabrało mi to 2 tygodnie.

W moim przypadku proces wygląda tak:

1. Wypalanie otworów
2. Ablacja ścieżek
3. Wycinanie płytki
4. Pokrywanie warstwy miedzi maską UV i utwardzanie lampą UV
5. Wypalanie maski UV z padów lutowniczych

\* Wypalanie płytek dwuwarstwowych wymaga symetrycznego „stolika” pozwalającego na obrót oraz
symetrycznego kształtu płytki PCB. Najlepiej wykonać obrót przed wypaleniem obrysu.<br>
\*\* Parametry trzeba dobrać według swojego sprzętu.<br>
\*\*\* Z moich testów wynika, że laminaty FR4 też się różnią: jasnozielony daje się wypalać,
ciemniejszy prawie w ogóle.<br>
\*\*\*\* Pamiętaj, że FR4 to toksyczna mieszanka przy takiej zabawie. Nie rób tego, jeśli nie jesteś
świadomy zagrożeń!

### Oczekiwane rezultaty

Zdjęcia pokazują płytkę, którą wypaliłem w EzCadzie, zanim powstał ProtPCBMaker: kontury izolacji
wokół ścieżek. To jest jakość, do której warto dążyć. Pod mikroskopem rowki są równe na całej
długości, a na ich dnie widać nienaruszony zielony laminat FR4: miedź zeszła, a laminat nie jest
przypalony.

<p align="center">
  <img src="docs/img/results/board-ezcad.jpg" width="800" alt="Kontury izolacji wypalone w EzCadzie (zdjęcie telefonem)"><br>
  <sub>Kontury izolacji wypalone w EzCadzie (zdjęcie telefonem)</sub>
</p>

<table>
  <tr>
    <td width="33%" align="center"><img src="docs/img/results/micro-traces.jpg" alt="Mikroskop: ścieżki, zielony laminat w rowkach"><br><sub>Mikroskop: ścieżki, zielony laminat w rowkach</sub></td>
    <td width="33%" align="center"><img src="docs/img/results/micro-pads.jpg" alt="Mikroskop: pady"><br><sub>Mikroskop: pady</sub></td>
    <td width="33%" align="center"><img src="docs/img/results/micro-via.jpg" alt="Mikroskop: przelotka między ścieżkami"><br><sub>Mikroskop: przelotka między ścieżkami</sub></td>
  </tr>
</table>

### Sprzęt

Program powstał i był testowany na:

| Część       | Wartość                                                     |
|-------------|-------------------------------------------------------------|
| Laser       | 30 W Raycus Q-switch, światłowodowy, 40–80 kHz              |
| Sterownik   | płyta BJJCZ LMC „USBLMCV2”, USB `9588:9899`                 |
| Soczewka    | F-theta, pole 150 × 150 mm, ogniskowa 184 mm                |
| Komputer    | Windows 10 / 11, 64-bit                                     |

Moje stanowisko wokół lasera:

- **Obudowa**: zamknięta komora z profili aluminiowych i ciemnego poliwęglanu.
- **Blat**: stalowa formatka o grubości 5 mm.
- **Uchwyt na PCB**: jeżdżący stolik, który utrzymuje płytkę w odpowiedniej pozycji.
- **Wyciąg**: wentylator turbinowy z rurą o przekroju 100 mm, zapewniający podciśnienie w komorze.
- **Ochrona oczu**: z lasera korzystam tylko w okularach ochronnych.

To tylko wartości domyślne. Rozmiar pola, skalę galwo, osie, współczynniki soczewki oraz typ
i zakresy źródła (Q-switch albo MOPA, zakres częstotliwości i szerokości impulsu, moc znamionowa)
ustawia się w **Ustawienia → Laser**.

#### Sterownik USB

> [!NOTE]
> ProtPCBMaker nie zawiera ani nie modyfikuje żadnego oprogramowania producenta. Rozmawia z płytą
> przez otwartą bibliotekę [galvoplotter](https://github.com/meerk40t/galvoplotter) (MIT) i libusb,
> za pomocą ogólnego sterownika Microsoftu **WinUSB**. Protokół płyty rozpracowały wsteczną
> inżynierią projekty Balor i MeerK40t. Zmiana sterownika to Twoja decyzja; oryginalny można
> przywrócić w każdej chwili.

Sterownik JCZ w programie komunikuje się z płytą przez libusb, za pomocą
[galvoplottera](https://github.com/meerk40t/galvoplotter). Do tego płyta potrzebuje sterownika
**WinUSB** zamiast sterownika producenta `LMCV2U`. Zainstalujesz go [Zadigiem](https://zadig.akeo.ie):
wybierz urządzenie z USB ID `9588 9899` i WinUSB. Z zainstalowanym WinUSB EzCad nie widzi płyty,
dopóki nie przywrócisz sterownika producenta. LightBurn działa tak samo.

Jeśli nie możesz zmienić sterownika, wyeksportuj ścieżki do DXF i wypal je w EzCadzie.

### Instalacja

#### Wersja dla Windows

1. Pobierz `ProtPCBMaker-<wersja>.zip` i rozpakuj cały folder, np. do `C:\ProtPCBMaker`.
2. Postępuj według `INSTRUKCJA.txt` z zipa. Ponumerowane pliki `.bat` sprawdzają sterownik,
   instalują WinUSB, testują połączenie, importują ustawienia z EzCada i kalibrują skalę.
3. Uruchom `ProtPCBMaker\ProtPCBMaker.exe`. W zasobniku pojawi się ikona, a przeglądarka otworzy
   `http://127.0.0.1:8765`.

Python nie jest potrzebny. Przy pierwszym uruchomieniu Windows SmartScreen może ostrzec przed
niepodpisanym programem.

#### Ze źródeł

Wymaga Pythona 3.11 lub nowszego.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e .[dev]
.\.venv\Scripts\python -m protpcb            # zasobnik + przeglądarka (to samo co: protpcb tray)
.\.venv\Scripts\python -m protpcb serve      # serwer w konsoli, http://127.0.0.1:8765
.\.venv\Scripts\python -m pytest
```

`start.bat` uruchamia program w zasobniku bez okna konsoli.

#### Budowanie exe

```powershell
.\build.bat                                     # dist\ProtPCBMaker\ProtPCBMaker.exe (PyInstaller)
.\.venv\Scripts\python packaging\make_release.py  # release\ProtPCBMaker-<wersja>.zip
```

### Wiersz poleceń

```
protpcb [tray|serve|cam|laser-test|calibrate-scale|set-lens|import-ezcad] [-v]

  tray              zasobnik + przeglądarka (domyślnie)
  serve             serwer WWW w konsoli (--host, --port, --no-browser)
  cam ŹRÓDŁO        gerbery -> ścieżki DXF/SVG (-o, --bottom, --rotate, --mode band|full)
  laser-test        sprawdza połączenie USB, obrysowuje kwadrat czerwonym wskaźnikiem (--frame, --save)
  calibrate-scale   poprawia skalę galwo ze zmierzonego kwadratu (--size, --measured-x/-y)
  set-lens          wpisanie parametrów soczewki z karty fabrycznej EzCada
  import-ezcad PLIK ustawienia soczewki i wskaźnika z EzCada plug/markcfgN albo z LightBurna .lbzip
```

### Pliki

| Co          | Gdzie                                          |
|-------------|------------------------------------------------|
| Ustawienia  | `%APPDATA%\ProtPCBMaker\config.json`           |
| Logowanie   | `%APPDATA%\ProtPCBMaker\auth.json` (skrót PBKDF2) |
| Log         | `%APPDATA%\ProtPCBMaker\protpcb.log`           |
| Projekty    | `*.ppcb` (Plik → Zapisz projekt)               |

Na Linuksie i macOS zamiast `%APPDATA%` jest `~/.config`.

### Dokumentacja

Instrukcja obsługi, po polsku i po angielsku, jest w [docs/MANUAL.md](docs/MANUAL.md#polish).

### Budowa programu

Opis modułów jest w [wersji angielskiej](#architecture) (nazwy w kodzie są po angielsku).

Współrzędne są w milimetrach, oś Y idzie w górę, a początek układu jest na środku pola lasera,
tak jak w EzCadzie. Elementy trzymają geometrię we własnych współrzędnych, a przesuwanie
i obracanie zmienia tylko ich położenie.

### Tłumaczenia

Językiem źródłowym jest angielski: teksty w kodzie są jednocześnie kluczami tłumaczeń. Każdy inny
język to jeden plik `protpcb/web/i18n/<kod>.json`, używany też przez menu w zasobniku.

```powershell
python -m protpcb.i18n new de Deutsch    # szablon ze wszystkimi tekstami do przetłumaczenia
python -m protpcb.i18n check             # brakujące / przestarzałe teksty w każdym języku
```

W JavaScripcie nowy tekst owiń w `t("...")`, np. `t("Imported {name}", { name })`. Etykiety
formularzy, tytuły, opcje list i statyczne teksty stron HTML są wyłapywane automatycznie. Tekst ze
znacznikami wewnątrz umieść w elemencie z atrybutem `data-i18n`. `tests/test_i18n.py` nie przejdzie,
gdy w katalogu brakuje tekstu.

### Współpraca

Zgłoszenia błędów i pull requesty są mile widziane. Kod, komentarze i dokumentację pisz po
angielsku, przed wysłaniem zmian uruchom `pytest` i `python -m protpcb.i18n check`, a do nowego
zachowania dodaj test. Wartości zależne od konkretnej maszyny należą do konfiguracji, nie do kodu.

### Podziękowania

- [galvoplotter](https://github.com/meerk40t/galvoplotter) i projekt Balor za rozpracowany
  protokół LMC.
- [gerbonara](https://gitlab.com/gerbolyze/gerbonara) za parsowanie Gerberów,
  [shapely](https://shapely.readthedocs.io) za geometrię.
- [Zadig / libwdi](https://zadig.akeo.ie) za instalator WinUSB.

### Licencja

[MIT](LICENSE). Komponenty zewnętrzne mają własne licencje.
