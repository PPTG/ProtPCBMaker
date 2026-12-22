# ProtPCBMaker — user manual / instrukcja obsługi

# 🌐 Language / Język

**[🇬🇧 English](#english)** | **[🇵🇱 Polski](#polish)**

<!-- Each numbered chapter (###) is meant to become one page of the project wiki, in both languages.
     Screenshots live in docs/img/ and are shared by both versions. -->

---

<a name="english"></a>
## 🇬🇧 ENGLISH VERSION

1. [Safety](#en-1)
2. [Installation and first connection](#en-2)
3. [The main window](#en-3)
4. [Importing a board](#en-4)
5. [Placing the board](#en-5)
6. [Profiles and CAM: how the toolpaths are made](#en-6)
7. [Running the laser](#en-7)
8. [Calibration](#en-8)
9. [Camera](#en-9)
10. [Settings](#en-10)
11. [Double-sided boards](#en-11)
12. [Tips for copper ablation](#en-12)
13. [Troubleshooting](#en-13)
14. [Glossary](#en-14)

<a name="en-1"></a>
### 1. Safety

- A fiber marking laser is a **Class 4** laser. The 1064 nm beam is invisible, and its
  reflections damage eyes. Wear goggles rated for 1064 nm with enough optical density.
- **Esc** or the red **STOP** button stops the laser at once. Keep the window in focus while
  marking.
- Never leave a running job alone. FR4 and solder mask can catch fire during an outline cut.
- Extract the fumes. Burning copper, epoxy and glass fibre gives off toxic smoke and dust.
- The red pointer (framing) is safe; the laser source is not fired while framing.
- Every marking run asks for confirmation (**Fire laser**) first.
- When the server listens on the network (`0.0.0.0`), keep the login on: anyone who can open the
  page can fire the laser.

> [!CAUTION]
> ProtPCBMaker is a hobby project: you use it at your own risk. The author accepts no liability for
> any damage or injury caused by using it, and the software comes without warranty.

---

<a name="en-2"></a>
### 2. Installation and first connection

#### Requirements

- Windows 10 or 11, 64-bit (the source version also runs on Linux and macOS).
- A fiber galvo laser with a BJJCZ LMC controller, USB ID `9588:9899`.
- Optional: a USB camera looking at the work area.

#### Release package

Unpack the whole zip to a folder, for example `C:\ProtPCBMaker`. Do not run the program from inside
the zip. The package holds numbered helper scripts:

| Script                               | What it does                                                         |
|--------------------------------------|----------------------------------------------------------------------|
| `0_Sprawdz_sterownik.bat`            | Shows which driver the laser board has now (vendor `Lmcv2u` or WinUSB). |
| `1_Zainstaluj_sterownik_WinUSB.bat`  | Opens Zadig to install WinUSB.                                       |
| `2_Test_polaczenia_z_laserem.bat`    | Connects, shows the serial number and draws a 20 mm square with the red pointer for 10 s. On success it switches the program to the `jcz` driver. |
| `3_Ustaw_parametry_z_EzCada.bat`     | Drag your EzCad `plug\markcfgN` (or LightBurn `.lbzip`) onto it: imports lens and pointer settings, then draws a square with the letter F. |
| `4_Kalibracja_skali.bat`             | Corrects the scale from a measured square, in a loop.                |
| `Przywroc_sterownik_EzCad.bat`       | Puts the vendor driver back so EzCad works again.                    |

#### Step 1: WinUSB driver

ProtPCBMaker talks to the board through libusb, which needs the **WinUSB** driver.

1. Close EzCad and LightBurn.
2. Run Zadig. Pick the device whose **USB ID is `9588 9899`**. Its name varies: "USBLMCV2", "LMC"
   or "Unknown Device". If the list is empty, use *Options → List All Devices*.

   ![Zadig: Options → List All Devices](img/zadig-list-all.png)

3. Choose **WinUSB** as the target driver and click **Replace Driver**.

![Zadig with the laser board selected](img/zadig.png)

Choose the device carefully. Replacing the driver of a mouse, keyboard or disk can disable it.

While WinUSB is installed, EzCad cannot see the board. To go back, run
`Przywroc_sterownik_EzCad.bat` as administrator, then unplug and replug the USB cable. It removes
WinUSB; Windows normally still has the vendor driver in its driver store. If not, the script asks
for the folder with `Lmcv2u.inf` from the driver package that came with your laser. ProtPCBMaker
does not ship the vendor driver.

#### Step 2: connection test

Run the connection test. The red pointer draws a 20 × 20 mm square in the centre of the field.
Check that it is roughly centred and 20 mm wide.

#### Step 3: lens settings from EzCad or LightBurn

If the laser came with EzCad, its lens settings live in `EzCad\plug\markcfgN`. LightBurn device
exports (`.lbzip`, `.lbdev`) hold the same values. Import either one:

```
ProtPCBMaker-console.exe import-ezcad "C:\EzCad2\plug\markcfg7"
```

The import sets:

- field size;
- galvo scale;
- the "Galvo2 = X" swap;
- axis reversal;
- the red pointer offset and scale;
- the lens distortion terms (bulge, skew, trapezoid).

The distortion correction itself stays off until you switch it on.

Without such a file, use `set-lens` with the values from the factory sheet, or enter them in
**Settings → Laser**.

The letter F must read normally, neither mirrored nor rotated, as you look at the work area. If it
does not, change **Swap X/Y**, **Flip X** or **Flip Y** in Settings → Laser.

#### Step 4: start the program

Start `ProtPCBMaker.exe`. An icon appears in the system tray and the browser opens
`http://127.0.0.1:8765`. The tray menu reopens the page, stops the laser (**STOP laser**) and quits the program.

Log in with **user `pcb`, password `pcb`**, then change the password in **Settings → Server → Login**.

![Login page](img/login.png)

---

<a name="en-3"></a>
### 3. The main window

![Main window with the profile panel on the left](img/main-window.png)

```
┌ File  View  [FR4-35um]  Settings ── camera ▬  board ▬ ── laser ● ── STOP ┐
│ profile  │                                                   │ Items | Laser │
│ panel    │          workspace (laser field)                  │               │
│(optional)│                                                   │  side panel   │
└──────────┴───────────────────────────────────────────────────┴───────────────┘
```

#### Menu bar

| Menu / button | Contents                                                                  |
|---------------|---------------------------------------------------------------------------|
| **File**      | Import Gerber…, Import from path…, New, Open project…, Save project, Export toolpaths (DXF / SVG) |
| **View**      | Fit view (F), Show toolpaths, Profile panel, Camera preview window        |
| **Profile button** (shows the active profile, e.g. `FR4-35um`; ● = unsaved changes) | Opens or closes the profile panel on the left |
| **Settings**  | Interface, Laser, Camera, Server, Calibration                             |

The two sliders set the opacity of the camera picture and of the board drawing (the board slider
works in the stage 0 preview). The laser badge
shows the connection state. **STOP** is always visible.

#### Workspace

The workspace shows the laser field to scale. Coordinates are millimetres with the origin in the
centre of the field and Y pointing up, the same as EzCad. The cursor position is shown in the
corner.

| Action                    | Input                                   |
|---------------------------|-----------------------------------------|
| Zoom                      | mouse wheel                             |
| Pan                       | middle or right mouse button drag       |
| Fit view                  | F                                       |
| Move item                 | drag; arrows nudge (Shift = ×10)        |
| Rotate item               | drag the ⟳ handle (Shift = 15° steps); R / Shift+R = 90° |
| Mirror                    | M                                       |
| Duplicate                 | Ctrl+D                                  |
| Delete                    | Del                                     |
| Stop the laser            | Esc                                     |

#### Side panel

- **Items**: the imported boards, the properties of the selected one, duplicate / panelize, and
  import details (which file got which role).
- **Laser**:
  - connection status and progress;
  - **Work on** (all visible items or the selected one);
  - framing buttons and the **profile** (quick switch);
  - **0. Preview**, the four stages and the **All stages…** button.

---

<a name="en-4"></a>
### 4. Importing a board

Use **File → Import Gerber…** to pick files or a zip, or **File → Import from path…** for a folder
or zip on the computer running the server.

Each file gets a role:

| Role          | Used for                              |
|---------------|---------------------------------------|
| top / bottom copper | copper removal and isolation (stage 2) |
| outline       | outline cut (stage 3) and framing     |
| drills (Excellon, plated and non-plated) | holes (stage 1) |
| top / bottom solder mask | mask openings (stage 4)    |

Roles come from Gerber X2 attributes when present, then from the naming rules of KiCad, EasyEDA,
Altium and others, then from file extensions. **Items → Import details** shows the result.
Unrecognised files are listed and ignored.

![Import details](img/import-details.png)

The board is centred in the laser field after import. A bottom-side board is mirrored, so it reads
correctly when the board is turned over.

Projects (`.ppcb`) save the imported geometry, placement and settings: **File → Save project** and
**Open project…**.

---

<a name="en-5"></a>
### 5. Placing the board

1. Put the laminate under the laser.
2. Turn the camera on (Settings → Camera) to see the board under the design, or use framing.
3. Move and rotate the item so it lies on the laminate, best in **0. Preview**, where the board
   slider lets you see the camera picture through the drawing.
4. **Frame box** traces the bounding box with the red pointer, and **Frame outline** traces the
   board outline. Both run until STOP. Clicking another frame button replaces the running frame.

With several items, **Work on → Selected item** limits framing and marking to one of them.
**Duplicate / panelize** makes copies spaced by dx / dy.

---

<a name="en-6"></a>
### 6. Profiles and CAM: how the toolpaths are made

#### Profiles

A **profile** is a named set of every CAM setting for one kind of laminate: copper thickness, spot
size, and all operations with their pens (copper removal, isolation, holes, outline, mask, heat map zones,
wobble). The program comes with:

| Profile                                     | Use                                               |
|---------------------------------------------|---------------------------------------------------|
| `FR4-12um`, `FR4-18um`, `FR4-35um`, `FR4-70um`, `FR4-105um` | FR4 with that copper foil thickness |
| `Custom`                                    | Scratch profile for experiments                   |

Their values are uncalibrated starting points. The copper test (chapter 8) replaces them with
values from a real burn and marks the profile as calibrated (✓).

Choose the profile in the **profile panel** or in the **Laser** panel. The profile panel opens
on the left from the profile button in the menu bar or **View → Profile panel**. Its top row:

![Profile panel](img/profile-panel.png)

| Button      | What it does                                                                  |
|-------------|-------------------------------------------------------------------------------|
| select      | Switches the profile. Unsaved changes are dropped after a question.           |
| **Save**    | Writes the changes into the active profile.                                   |
| Save as     | Saves the settings as a new profile with your own name, for example from `Custom`. An existing name is overwritten after a question. |
| Undo        | Drops the unsaved changes (reloads the profile).                              |
| Rename      | Renames the profile (not `Custom`).                                           |
| Delete      | Deletes the profile (not `Custom`); `Custom` is loaded instead.               |

Changes in the forms apply at once to the toolpaths, but they stay **unsaved** until you click
Save. The profile button and the select show `●` / `*`, and the status says *unsaved changes*. The
settings in use survive a restart even when they are not saved.

The tabs below hold the settings: **General, Copper removal, Isolation, Holes, Outline, Mask**.

The checkboxes of the operations decide what goes into a combined run:

- **Use in stage 2 (copper)** on copper removal and isolation: stage 2 can make both or only one,
  for example the isolation contours alone.
- **In "All stages"** on holes, outline and mask: only the *All stages…* button is affected. The
  stage's own button always runs its operation.

#### Pens and the pulse view

Every operation has its own **pen**: speed (mm/s), power (%), frequency (kHz), pulse width (ns,
MOPA only) and passes. Under every pen a **pulse view** shows:

- **pulse spacing** = speed / frequency (µm between pulses);
- **spot overlap**: how much consecutive spots cover each other;
- **pulse energy** = power / frequency (mJ);
- **fluence**: pulse energy per spot area (J/cm²);
- **areal energy** per pass (J/mm²), which also depends on the line pitch.

Values outside the laser source limits (Settings → Laser → Source) are clamped in the forms, and a
job with such a pen is refused.

#### General

- A summary of the copper removal and isolation passes and pens.
- **Spot size**: effective beam diameter on copper (default 0.03 mm). Every operation keeps the
  beam centre half a spot away from copper that must stay.
- **Laminate**: copper thickness (µm), **auto passes** and the extra depth (margin, so no copper
  film stays). With auto passes:

  ```
  passes = ceil(thickness × (1 + margin) / removal per pass)
  ```

- **Compute toolpaths** and the statistics (see below).

#### Copper removal

Hatch-fills the copper to be removed.

![Copper removal tab with stage 2 shown](img/copper-removal.png)

- **Mode**:
  - `full` removes every bit of copper that is not part of the design, an exact copy of the
    Gerber (default);
  - `band` clears only a ring of the given width around the copper, which is faster but leaves
    islands.
- **Line pitch**: distance between hatch lines.
- **Angle step**: rotates the hatch on every pass (for example 37°) for more even removal.
- **Cleaning pass every N passes**: one pass over the whole area with its own pen, for example at
  another frequency, to remove residue. 0 = off.
- **Heat map zones**: large open areas heat up and lose copper faster than narrow gaps between
  traces. With zones on, the area is split by local width into *narrow*, *medium* and *wide*.
  Each zone gets its own share of passes and power. All zones get the first passes, so the lines
  stay continuous; the extra passes go only where they are needed. The legend in the Laser panel
  shows the zones on the workspace.

![Heat map in stage 2](img/heat-map.png)

#### Isolation

Offset contours around the copper for crisp edges: number of contours, their overlap and their own
pen.

#### Holes

- **Mark** burns a small ring in the centre of each hole, as a guide for drilling by hand.
- **Cut** cuts the hole out along its edge.
- **Wobble** (cut mode): the beam circles while it follows the path. The kerf gets wider
  (wobble diameter + spot), so material can leave the groove, while the path is shifted inwards by
  the wobble radius and the hole edge stays in place. **Step** is the advance per circle: smaller
  is denser and slower. A hole too small for the wobble is cut without it.

#### Outline cut

Cuts the board free along the outline, shifted outwards by half a spot plus an optional offset.
Cutting through FR4 needs many passes (default 40 at full power). Wobble works the same as for
holes, with the path shifted outwards. Wobble makes cutting much slower: check the time estimate.

#### Solder mask

Stage 4, after the solder mask is applied and cured: ablates the mask from the pads, from the
Gerber solder mask layer. **Grow openings** grows or shrinks them. By default it is not in *All stages*,
because the mask is not on the board yet at that point; it runs from its own stage button.

#### Statistics and export

**Compute toolpaths** shows the path length and time estimate per operation. **View → Show
toolpaths** draws them on the workspace. **File → Export toolpaths** writes DXF (one layer and
colour per operation, for EzCad) or SVG.

---

<a name="en-7"></a>
### 7. Running the laser

1. **Connect** in the Laser panel. Settings → Laser → *Connect to the laser on start* does it automatically.
2. Choose the **profile** of the laminate.
3. Frame the board and check its position.
4. Run the stages in order. Each stage button asks for confirmation and shows the time estimate:

| Stage | Operations          | Why in this order                                                     |
|-------|---------------------|-----------------------------------------------------------------------|
| 1. Holes | drills            | At high power, while the copper still covers the board, so less charring. |
| 2. Copper (traces) | copper removal, isolation | The main ablation.                           |
| 3. Cut the board out | outline | Last, so the board stays in place during the other stages.       |
| 4. Solder mask off the pads | mask | Only after the mask is applied.                           |

![Laser panel with the stages](img/laser-panel.png)

Clicking a stage shows only its toolpaths, highlights its layer and fades the rest.
**0. Preview** at the top of the list shows the boards alone again; only there the **Board** slider
sets their opacity (0–100 %), and moving it switches to the preview. Use it to check the placement
with the camera. Finished stages are ticked. If you start a stage while an earlier one is not done
in this session, the confirmation warns you. **All stages…** runs every enabled operation in order.

**STOP** or **Esc** aborts marking or framing immediately.

Without hardware, the **mock** driver (Settings → Laser → Driver) simulates the laser, including
progress and timing.

---

<a name="en-8"></a>
### 8. Calibration

Calibration lives in **Settings → Calibration**, in three folding sections: *Copper test
(profile)*, *Scale and lens*, and *Camera calibration*. The open sections are remembered.

#### Copper test

Finds the parameters for the active profile. Do it once for every laminate, with its profile
active, on a scrap of **the same laminate**.

1. Choose the operation (copper removal or isolation), the parameter that the rows vary (power, frequency,
   speed, line pitch or nothing), the row values, the pass counts (from, step, columns), the square
   size and the position.
2. **Preview** shows the matrix; **Mark test…** burns it. Columns are pass counts and rows are
   parameter values, with labels.
3. Click the **first square where the copper is completely gone** (FR4 visible, not burnt).

The row's value and the copper removed per pass (thickness / passes) are saved into the active
profile, which is marked as calibrated. Other unsaved changes of the profile are saved with them.

![Copper test](img/calibration-copper.png)

#### Scale (Scale and lens)

1. **Frame square**: note where the red frame falls, for example with a marker.
2. **Mark square…** burns a square (default 20 mm) with the pen of the test square.
3. If the burned square is shifted from the red frame, correct **Pointer offset X/Y** in Settings →
   Laser. That setting moves only the framing, not the marking.
4. Measure the burned square with a caliper, enter **Measured X / Y** and **Apply correction**.
   The galvo scale is corrected. Repeat until it measures right.

#### Lens calibration wizard (Scale and lens)

> Experimental: checked in simulation, still to be confirmed on real burns.

An F-theta lens does not map the field perfectly. The edges bow (bulge), lean (skew) or form a
trapezoid. The wizard measures this and corrects it.

1. **Mark the pattern** on a flat scrap that shows the lines well (anodised aluminium, card,
   painted metal). The pattern is a square (default 100 mm) with a centre cross and arrows for +Y
   (up) and +X (right).
2. **Measure** eight distances with a caliper, from the centre of one line to the centre of the
   other, with the piece laid like the drawing in the program:

   | Letter | Distance                         |
   |--------|----------------------------------|
   | A      | top side                         |
   | B      | bottom side                      |
   | C      | left side                        |
   | D      | right side                       |
   | E      | diagonal top left – bottom right |
   | F      | diagonal top right – bottom left |
   | G      | middle line, horizontal          |
   | H      | middle line, vertical            |

   Distances you cannot reach may stay empty, but at least five are needed. Each must be within
   ±20 % of nominal.
3. **Calculate**. The table shows the error before and after the fit, and the old and new values
   of the scale and lens terms.
4. **Apply correction** switches the lens correction on with the new values.
5. Mark the pattern again and measure. Repeat until the error is small.

The fit uses the settings that were active when the pattern was marked. Mark again after you change
the lens settings by hand.

![Lens calibration wizard](img/lens-wizard.png)

#### Lens distortion grid (Scale and lens)

A grid over most of the field (default 140 mm, 14 cells). Lines that bow or lean show lens
distortion. Compare it with the same grid marked from EzCad, switch **Lens correction** in Settings
→ Laser, and mark again.

> The distortion model is ProtPCBMaker's own; JCZ does not publish EzCad's formulas. The factory
> values imported from EzCad can move the corners by several millimetres. **Check them with the
> grid before using the correction on boards.**

---

<a name="en-9"></a>
### 9. Camera

A USB camera above the work area shows the laminate under the design.

#### Turning it on

**Settings → Camera**:

1. Pick the camera, click **Open**, and choose the resolution (**Check supported** lists the modes
   the camera accepts).
2. *Open camera on start* opens it automatically.

The opacity slider in the menu bar controls how strongly the picture shows.

#### Without calibration

The whole camera picture is shown on the workspace with its aspect ratio kept. Set the rough view
rectangle (**Camera view on the workspace (mm)**), the **rotation** and the **mirror** in Settings →
Camera, so the picture lies like the table.

#### Calibration with crosses (Settings → Calibration → Camera calibration)

1. Set the grid of crosses (default 3 × 2) and their pen.
2. **Frame crosses**, then **Mark crosses…** on a scrap or the laminate.
3. **Click the crosses…** opens a camera snapshot. Click the centre of each numbered cross in
   order; the wheel zooms. **Rotate 90°** and **Mirror** turn the picture like the table and are
   saved. *Skip this cross* is for a cross out of view; *New picture* takes a fresh snapshot.
4. **Calculate**. A perspective mapping (homography) from camera pixels to millimetres is saved,
   and the camera picture is then drawn in place, clipped to the laser field.

<!-- TODO screenshot: ![Clicking the crosses](img/camera-crosses.png) -->

Do not move the camera after calibration. **Reset** returns to the rough rectangle.

#### Camera preview window

**View → Camera preview window** shows the whole camera picture, uncropped, in a small window. It
uses the rotation and mirror from Settings → Camera. Click it, or the maximize button, for full
screen. Drag its corner to change its width.

---

<a name="en-10"></a>
### 10. Settings

#### Interface

The language (`auto` follows the browser) and the display options.

#### Laser

![Laser settings](img/settings-laser.png)

**Connection**

- **Driver**: `mock` (simulator) or `jcz` (BJJCZ LMC over USB).
- **Connect to the laser on start**: connects when the program starts.
- **Board index**: which board to use when more than one is connected.
- **Simulator speed-up**: how fast the mock driver runs.

**Field and axes**

- **Field size (mm)**: the EzCad field size.
- **Scale X / Y**: the galvo scale, set by the scale calibration.
- **Offset X / Y** and **Rotation**: move and turn the whole job in the field.
- **Jump speed** and **Framing speed**.
- **Swap X/Y**, **Flip X**, **Flip Y**: change these until the test letter F reads normally.

**Lens correction**

**Lens distortion correction** is off by default. **Bulge**, **skew** and **trapezoid** for galvo 1 and galvo 2, in EzCad /
LightBurn values, where 1 means no correction.

**Correction file (.cor)**: the path to an EzCad correction file, loaded into the board by the
`jcz` driver. Leave it empty for a linear field.

**Red pointer**

**Pointer offset X/Y** and **pointer scale X/Y** apply to framing only.

**Source** (from the laser source datasheet)

| Field                | Meaning                                                             |
|----------------------|---------------------------------------------------------------------|
| Type                 | `qswitch` (fixed pulse width) or `mopa` (adjustable pulse width)    |
| Rated power (W)      | used for pulse energy and fluence in the pulse view                 |
| Frequency min / max  | every pen is limited to this range                                  |
| Pulse width min / max | MOPA only                                                          |

Q-switched sources can be damaged below their minimum frequency. Defaults: 30 W Q-switched,
40–80 kHz.

#### Camera

The camera index, resolution, open at start, overlay opacity, the rough view rectangle, rotation
and mirror.

#### Server

- **Host and port**. `127.0.0.1` allows this computer only; `0.0.0.0` opens the page to the
  network, laser control included.
- **Open browser on start**.
- Server changes apply after a restart; **Require login** applies at once.
- **Require login**: keep it on whenever the host is `0.0.0.0`.
- **Login**: change the user name and password; the current password is needed. Changing it logs
  out every other session. **Log out** ends this session.

The password is stored as a salted PBKDF2 hash in `auth.json`, never in `config.json`. If you
forget it, delete `%APPDATA%\ProtPCBMaker\auth.json`, and the login returns to `pcb` / `pcb`.

---

<a name="en-11"></a>
### 11. Double-sided boards

1. Import the board. Top and bottom copper become separate items; the bottom one is mirrored.
2. Drill or cut the holes (stage 1) and make the top copper (stage 2) with only the top item
   visible.
3. Turn the board over in a **flip jig** that mirrors it symmetrically about a known axis.
4. Make the bottom copper with only the bottom item visible.
5. Cut the outline (stage 3) only after both sides are done, while the board is still held in the
   jig. The Laser panel reminds you of this when the design has two copper layers.

---

<a name="en-12"></a>
### 12. Tips for copper ablation

- **Find your own parameters.** The built-in profiles are guesses. Run the copper test matrix for
  every laminate thickness.
- **Pulse energy matters.** A Q-switched source gives the strongest pulses at its lowest frequency.
  Some laminates show a threshold: they "catch" in spots, stop, and catch again. More energy per
  pulse (lower frequency) often helps more than more passes.
- **Pulse spacing and overlap.** Use the pulse view: spots that do not overlap leave copper
  between them.
- **Wide areas vs narrow gaps.** Large cleared areas heat up and ablate faster than narrow gaps,
  and straight gaps faster than diagonal ones. Use heat map zones to give narrow gaps more passes.
- **Angle step and cleaning passes** even out removal over many passes.
- **Laminates differ.** Two FR4 boards with the same copper thickness can need different settings.
- **Holes first.** Holes cut at high power char less while the copper still covers the board.

---

<a name="en-13"></a>
### 13. Troubleshooting

| Problem                                   | What to check                                                   |
|-------------------------------------------|-----------------------------------------------------------------|
| "LMC board not found" when connecting        | WinUSB installed on the device `9588:9899` (`0_Sprawdz_sterownik.bat`)? USB cable, laser power on? EzCad or LightBurn closed? |
| EzCad does not see the laser              | WinUSB is installed: run `Przywroc_sterownik_EzCad.bat`.        |
| Letter F mirrored or rotated              | Settings → Laser: Swap X/Y, Flip X, Flip Y.                     |
| Burned square not where the red frame was | Pointer offset X/Y (framing only).                             |
| Burned square has the wrong size          | Settings → Calibration → Scale and lens: measure and apply the correction. |
| Edges of the field bow or lean            | Lens wizard or test grid; check the lens correction.            |
| "Pen outside the source range"            | Settings → Laser → Source limits, or fix the pen in the profile.  |
| Copper film left in narrow gaps           | Heat map zones, more passes, a lower frequency.                 |
| Camera picture shifted                    | The camera was moved: calibrate the crosses again.              |
| Page asks for a login and nobody knows the password | Delete `auth.json` (chapter 10).                      |
| Anything else                             | The log: `%APPDATA%\ProtPCBMaker\protpcb.log`, or start with `-v`. |

Fallback without the WinUSB driver: **File → Export toolpaths (DXF)** and mark the layers in EzCad.

---

<a name="en-14"></a>
### 14. Glossary

| Term           | Meaning                                                                    |
|----------------|----------------------------------------------------------------------------|
| Ablation       | Removing copper by evaporating it with laser pulses.                       |
| Pen            | One set of laser parameters (EzCad term): speed, power, frequency, passes. |
| Hatch          | Parallel fill lines over an area.                                          |
| Line pitch     | Distance between hatch lines.                                              |
| Pulse spacing  | Distance between pulses along a line = speed / frequency.                  |
| Fluence        | Pulse energy per area of the spot (J/cm²).                                 |
| Q-switched     | A fiber source with a fixed pulse width; pulse energy falls as the frequency rises. |
| MOPA           | A fiber source with an adjustable pulse width.                             |
| Field          | The square area the galvo can reach (for example 150 × 150 mm).            |
| Framing        | Tracing a shape with the red pointer, without firing the laser.            |
| Wobble         | The beam circling along the path for a wider kerf.                         |
| Homography     | The perspective mapping from camera pixels to millimetres.                 |

---

<a name="polish"></a>
## 🇵🇱 WERSJA POLSKA

1. [Bezpieczeństwo](#pl-1)
2. [Instalacja i pierwsze połączenie](#pl-2)
3. [Okno główne](#pl-3)
4. [Import płytki](#pl-4)
5. [Ustawianie płytki](#pl-5)
6. [Profile i CAM: jak powstają ścieżki lasera](#pl-6)
7. [Praca z laserem](#pl-7)
8. [Kalibracja](#pl-8)
9. [Kamera](#pl-9)
10. [Ustawienia](#pl-10)
11. [Płytki dwustronne](#pl-11)
12. [Porady do ablacji miedzi](#pl-12)
13. [Rozwiązywanie problemów](#pl-13)
14. [Słowniczek](#pl-14)

<a name="pl-1"></a>
### 1. Bezpieczeństwo

- Laser światłowodowy do znakowania to laser **klasy 4**. Wiązka 1064 nm jest niewidoczna, a jej
  odbicia uszkadzają wzrok. Noś okulary na 1064 nm o odpowiedniej gęstości optycznej.
- **Esc** albo czerwony przycisk **STOP** zatrzymuje laser natychmiast. Podczas wypalania trzymaj
  okno programu na wierzchu.
- Nigdy nie zostawiaj pracującego lasera bez nadzoru. FR4 i soldermaska mogą się zapalić przy
  wycinaniu obrysu.
- Odciągaj dym. Palona miedź, żywica i włókno szklane dają toksyczny dym i pył.
- Czerwony wskaźnik (obrysowanie) jest bezpieczny: źródło lasera wtedy nie strzela.
- Każde wypalanie najpierw prosi o potwierdzenie (**Odpal laser**).
- Gdy serwer nasłuchuje w sieci (`0.0.0.0`), nie wyłączaj logowania: każdy, kto otworzy stronę,
  może odpalić laser.

> [!CAUTION]
> ProtPCBMaker to projekt hobbystyczny: używasz go na własną odpowiedzialność. Autor nie ponosi
> odpowiedzialności za szkody ani obrażenia wynikające z jego użycia, a program nie ma żadnej gwarancji.

---

<a name="pl-2"></a>
### 2. Instalacja i pierwsze połączenie

#### Wymagania

- Windows 10 lub 11, 64-bit (wersja ze źródeł działa też na Linuksie i macOS).
- Laser światłowodowy z galwo i sterownikiem BJJCZ LMC, USB ID `9588:9899`.
- Opcjonalnie: kamera USB patrząca na pole robocze.

#### Paczka z programem

Rozpakuj cały zip do folderu, np. `C:\ProtPCBMaker`. Nie uruchamiaj programu z wnętrza zipa.
W paczce są ponumerowane skrypty pomocnicze:

| Skrypt                               | Co robi                                                              |
|--------------------------------------|----------------------------------------------------------------------|
| `0_Sprawdz_sterownik.bat`            | Pokazuje, jaki sterownik ma teraz płyta lasera (producenta `Lmcv2u` czy WinUSB). |
| `1_Zainstaluj_sterownik_WinUSB.bat`  | Otwiera Zadiga do instalacji WinUSB.                                 |
| `2_Test_polaczenia_z_laserem.bat`    | Łączy się, pokazuje numer seryjny i przez 10 s rysuje czerwonym wskaźnikiem kwadrat 20 mm. Po sukcesie przełącza program na sterownik `jcz`. |
| `3_Ustaw_parametry_z_EzCada.bat`     | Przeciągnij na niego swój plik EzCada `plug\markcfgN` (albo `.lbzip` z LightBurna): wczytuje ustawienia soczewki i wskaźnika, potem rysuje kwadrat z literą F. |
| `4_Kalibracja_skali.bat`             | Poprawia skalę na podstawie zmierzonego kwadratu, w pętli.           |
| `Przywroc_sterownik_EzCad.bat`       | Przywraca sterownik producenta, żeby znów działał EzCad.             |

#### Krok 1: sterownik WinUSB

ProtPCBMaker rozmawia z płytą przez libusb, a ta potrzebuje sterownika **WinUSB**.

1. Zamknij EzCada i LightBurna.
2. Uruchom Zadiga. Wybierz urządzenie z **USB ID `9588 9899`**. Nazwa bywa różna: „USBLMCV2”,
   „LMC” albo „Unknown Device”. Jeśli lista jest pusta, użyj *Options → List All Devices*.

   ![Zadig: Options → List All Devices](img/zadig-list-all.png)

3. Jako sterownik docelowy wybierz **WinUSB** i kliknij **Replace Driver**.

![Zadig z wybraną płytą lasera](img/zadig.png)

Uważnie wybierz urządzenie. Zamiana sterownika myszy, klawiatury czy dysku może je wyłączyć.

Dopóki jest zainstalowany WinUSB, EzCad nie widzi płyty. Żeby wrócić, uruchom
`Przywroc_sterownik_EzCad.bat` jako administrator, a potem odłącz i podłącz kabel USB. Skrypt usuwa
WinUSB; Windows zwykle nadal ma sterownik producenta w swoim magazynie sterowników. Jeśli nie,
skrypt zapyta o folder z plikiem `Lmcv2u.inf` z paczki sterowników dołączonej do lasera.
ProtPCBMaker nie zawiera sterownika producenta.

#### Krok 2: test połączenia

Uruchom test połączenia. Czerwony wskaźnik rysuje kwadrat 20 × 20 mm na środku pola. Sprawdź, czy
jest mniej więcej na środku i ma około 20 mm.

#### Krok 3: ustawienia soczewki z EzCada albo LightBurna

Jeśli laser przyszedł z EzCadem, ustawienia soczewki są w `EzCad\plug\markcfgN`. Eksport urządzenia
z LightBurna (`.lbzip`, `.lbdev`) ma te same wartości. Wczytaj jedno albo drugie:

```
ProtPCBMaker-console.exe import-ezcad "C:\EzCad2\plug\markcfg7"
```

Import ustawia:

- rozmiar pola;
- skalę galwo;
- zamianę „Galvo2 = X”;
- odwrócenie osi;
- przesunięcie i skalę czerwonego wskaźnika;
- współczynniki zniekształceń soczewki (beczka, równoległobok, trapez).

Sama korekcja zniekształceń zostaje wyłączona, dopóki jej nie włączysz.

Bez takiego pliku użyj `set-lens` z wartościami z karty fabrycznej albo wpisz je w
**Ustawienia → Laser**.

Litera F ma się czytać normalnie, nie w lustrze i nie obrócona, tak jak patrzysz na pole robocze.
Jeśli nie, zmień **Zamień X/Y**, **Odwróć X** albo **Odwróć Y** w Ustawienia → Laser.

#### Krok 4: uruchomienie programu

Uruchom `ProtPCBMaker.exe`. W zasobniku obok zegara pojawi się ikona, a przeglądarka otworzy
`http://127.0.0.1:8765`. Menu ikony otwiera stronę ponownie, zatrzymuje laser (**STOP laser**)
i zamyka program.

Zaloguj się jako **użytkownik `pcb`, hasło `pcb`**, a potem zmień hasło w
**Ustawienia → Serwer → Logowanie**.

![Strona logowania](img/login.png)

---

<a name="pl-3"></a>
### 3. Okno główne

![Okno główne z panelem profilu po lewej](img/main-window.png)

```
┌ Plik  Widok  [FR4-35um]  Ustawienia ── kamera ▬  płytka ▬ ── laser ● ── STOP ┐
│ panel    │                                                │ Elementy | Laser │
│ profilu  │        obszar roboczy (pole lasera)            │                  │
│(opcja)   │                                                │  panel boczny    │
└──────────┴────────────────────────────────────────────────┴──────────────────┘
```

#### Pasek menu

| Menu / przycisk | Zawartość                                                               |
|-----------------|-------------------------------------------------------------------------|
| **Plik**        | Importuj Gerber…, Importuj ze ścieżki…, Nowy, Otwórz projekt…, Zapisz projekt, Eksportuj ścieżki (DXF / SVG) |
| **Widok**       | Dopasuj widok (F), Pokaż ścieżki, Panel profilu, Okienko podglądu kamery |
| **Przycisk profilu** (pokazuje aktywny profil, np. `FR4-35um`; ● = niezapisane zmiany) | Otwiera i zamyka panel profilu po lewej |
| **Ustawienia**  | Interfejs, Laser, Kamera, Serwer, Kalibracja                            |

Dwa suwaki ustawiają krycie obrazu z kamery i rysunku płytki (suwak płytki działa w podglądzie,
czyli etapie 0). Plakietka lasera pokazuje stan połączenia. **STOP** jest zawsze widoczny.

#### Obszar roboczy

Obszar roboczy pokazuje pole lasera w skali. Współrzędne są w milimetrach, początek układu jest na
środku pola, a oś Y idzie w górę, tak jak w EzCadzie. Pozycja kursora jest wyświetlana w rogu.

| Czynność                  | Jak                                     |
|---------------------------|-----------------------------------------|
| Powiększenie              | kółko myszy                             |
| Przesuwanie widoku        | przeciąganie środkowym lub prawym przyciskiem |
| Dopasuj widok             | F                                       |
| Przesunięcie elementu     | przeciąganie; strzałki (Shift = ×10)    |
| Obrót elementu            | przeciągnij uchwyt ⟳ (Shift = co 15°); R / Shift+R = 90° |
| Lustro                    | M                                       |
| Powielenie                | Ctrl+D                                  |
| Usunięcie                 | Del                                     |
| Zatrzymanie lasera        | Esc                                     |

#### Panel boczny

- **Elementy**: zaimportowane płytki, właściwości zaznaczonej, powielanie i panelizacja oraz
  szczegóły importu (który plik dostał jaką rolę).
- **Laser**:
  - stan połączenia i postęp;
  - **Zakres** (wszystkie widoczne elementy albo zaznaczony);
  - przyciski obrysowania i **profil** (szybka zmiana);
  - **0. Podgląd**, cztery etapy i przycisk **Wszystkie etapy…**.

---

<a name="pl-4"></a>
### 4. Import płytki

Użyj **Plik → Importuj Gerber…**, żeby wybrać pliki albo zip, albo **Plik → Importuj ze ścieżki…**
dla folderu lub zipa na komputerze, na którym działa serwer.

Każdy plik dostaje rolę:

| Rola          | Do czego służy                        |
|---------------|---------------------------------------|
| miedź góra / dół | usuwanie miedzi i izolacja (etap 2) |
| obrys         | wycięcie płytki (etap 3) i obrysowanie |
| wiercenia (Excellon, metalizowane i nie) | otwory (etap 1) |
| soldermaska góra / dół | otwarcia w masce (etap 4)    |

Role biorą się z atrybutów Gerber X2, jeśli są, potem z reguł nazewnictwa KiCada, EasyEDA,
Altium i innych, na końcu z rozszerzeń plików. Wynik pokazuje **Elementy → Szczegóły importu**.
Nierozpoznane pliki są wypisane i pominięte.

![Szczegóły importu](img/import-details.png)

Po imporcie płytka jest wyśrodkowana w polu lasera. Płytka strony dolnej jest odbita, żeby była
poprawna po odwróceniu laminatu.

Projekty (`.ppcb`) zapisują zaimportowaną geometrię, położenie i ustawienia: **Plik → Zapisz projekt**
i **Otwórz projekt…**.

---

<a name="pl-5"></a>
### 5. Ustawianie płytki

1. Połóż laminat pod laserem.
2. Włącz kamerę (Ustawienia → Kamera), żeby widzieć laminat pod projektem, albo użyj obrysowania.
3. Przesuń i obróć element tak, żeby leżał na laminacie. Najlepiej w **0. Podgląd**, gdzie suwak
   płytki pozwala patrzeć na obraz z kamery przez rysunek.
4. **Obrysuj prostokąt** rysuje czerwonym wskaźnikiem prostokąt otaczający, a **Obrysuj kontur**
   obrys płytki. Oba działają do STOP. Kliknięcie innego obrysowania zastępuje bieżące.

Przy kilku elementach **Zakres → Zaznaczony element** ogranicza obrysowanie i wypalanie do jednego
z nich. **Powiel / panelizuj** robi kopie co dx / dy.

---

<a name="pl-6"></a>
### 6. Profile i CAM: jak powstają ścieżki lasera

#### Profile

**Profil** to nazwany zestaw wszystkich ustawień CAM dla jednego rodzaju laminatu: grubość miedzi,
średnica plamki i wszystkie operacje z ich ustawieniami lasera (usuwanie miedzi, izolacja, otwory,
obrys, maska, strefy mapy cieplnej, wobble). Program ma wbudowane:

| Profil                                      | Zastosowanie                                      |
|---------------------------------------------|---------------------------------------------------|
| `FR4-12um`, `FR4-18um`, `FR4-35um`, `FR4-70um`, `FR4-105um` | FR4 z folią miedzianą tej grubości |
| `Custom`                                    | Profil roboczy do eksperymentów                   |

Ich wartości to nieskalibrowane punkty startowe. Test miedzi (rozdział 8) zastępuje je wartościami
z prawdziwego wypalenia i oznacza profil jako skalibrowany (✓).

Profil wybierasz w **panelu profilu** albo w panelu **Laser**. Panel profilu otwiera się po lewej
przyciskiem profilu w pasku menu albo przez **Widok → Panel profilu**. Jego górny rząd:

![Panel profilu](img/profile-panel.png)

| Przycisk    | Co robi                                                                       |
|-------------|-------------------------------------------------------------------------------|
| lista       | Zmienia profil. Niezapisane zmiany są porzucane po pytaniu.                   |
| **Zapisz**  | Zapisuje zmiany w aktywnym profilu.                                           |
| Zapisz jako | Zapisuje ustawienia jako nowy profil pod własną nazwą, np. z `Custom`. Istniejąca nazwa jest nadpisywana po pytaniu. |
| Cofnij      | Porzuca niezapisane zmiany (wczytuje profil ponownie).                        |
| Zmień nazwę | Zmienia nazwę profilu (nie `Custom`).                                         |
| Usuń        | Usuwa profil (nie `Custom`); w jego miejsce wczytuje się `Custom`.            |

Zmiany w formularzach od razu działają na ścieżki, ale zostają **niezapisane**, dopóki nie klikniesz
Zapisz. Przycisk profilu i lista pokazują `●` / `*`, a status mówi *niezapisane zmiany*. Ustawienia
w użyciu przetrwają restart, nawet niezapisane.

Ustawienia są w zakładkach: **Ogólne, Usuwanie miedzi, Izolacja, Otwory, Obrys, Maska**.

Pola wyboru przy operacjach decydują o tym, co wchodzi do wspólnego uruchomienia:

- **Używaj w etapie 2 (miedź)** przy usuwaniu miedzi i izolacji: etap 2 może robić obie rzeczy
  albo tylko jedną, np. same kontury izolacji.
- **We „Wszystkich etapach”** przy otworach, obrysie i masce: decyduje tylko o przycisku
  *Wszystkie etapy…*. Przycisk danego etapu zawsze wykonuje swoją operację.

#### Ustawienia lasera i widok impulsów

Każda operacja ma własne ustawienia lasera (w EzCadzie „pióro”): prędkość (mm/s), moc (%),
częstotliwość (kHz), szerokość impulsu (ns, tylko MOPA) i przejścia. Pod każdym zestawem
**widok impulsów** pokazuje:

- **odstęp impulsów** = prędkość / częstotliwość (µm między impulsami);
- **nakładanie plamek**: na ile kolejne plamki się pokrywają;
- **energię impulsu** = moc / częstotliwość (mJ);
- **gęstość energii**: energia impulsu na powierzchnię plamki (J/cm²);
- **energię na przejazd** (J/mm²), która zależy też od odstępu linii.

Wartości spoza zakresu źródła lasera (Ustawienia → Laser → Źródło) są przycinane w formularzach,
a zadanie z takimi ustawieniami jest odrzucane.

#### Ogólne

- Podsumowanie przejść i ustawień usuwania miedzi oraz izolacji.
- **Średnica plamki**: efektywna średnica wiązki na miedzi (domyślnie 0,03 mm). Każda operacja
  trzyma środek wiązki pół plamki od miedzi, która ma zostać.
- **Laminat**: grubość miedzi (µm), **automatyczne przejścia** i zapas głębokości (żeby nie
  została cienka warstewka miedzi). Przy automatycznych przejściach:

  ```
  przejścia = ceil(grubość × (1 + zapas) / usuwanie na przejście)
  ```

- **Oblicz ścieżki** i statystyki (niżej).

#### Usuwanie miedzi

Wypełnia szrafurą miedź do usunięcia.

![Zakładka Usuwanie miedzi z widokiem etapu 2](img/copper-removal.png)

- **Tryb**:
  - `full` usuwa całą miedź, która nie należy do projektu, czyli dokładna kopia Gerbera
    (domyślnie);
  - `band` czyści tylko pas zadanej szerokości wokół miedzi: szybciej, ale zostają wyspy.
- **Odstęp linii**: odległość między liniami szrafury.
- **Zmiana kąta / przejście**: obraca szrafurę przy każdym przejściu (np. o 37°), żeby miedź
  schodziła równiej.
- **Przejście czyszczące co N przejść**: jedno przejście po całym obszarze z własnymi
  ustawieniami, np. inną częstotliwością, żeby zdjąć resztki. 0 = wyłączone.
- **Mapa cieplna (strefy wg szerokości)**: duże otwarte obszary nagrzewają się i tracą miedź
  szybciej niż wąskie przerwy między ścieżkami. Po włączeniu stref obszar jest dzielony według
  lokalnej szerokości na *wąskie*, *średnie* i *duże*. Każda strefa ma własny udział przejść i mocy.
  Wszystkie strefy dostają pierwsze przejścia, więc linie są ciągłe; dodatkowe przejścia idą tylko
  tam, gdzie są potrzebne. Legenda w panelu Laser pokazuje strefy na obszarze roboczym.

![Mapa cieplna w etapie 2](img/heat-map.png)

#### Izolacja

Kontury odsunięte od miedzi, dla ostrych krawędzi: liczba konturów, ich zakładka i własne
ustawienia lasera.

#### Otwory

- **Zaznacz środki** wypala mały pierścień w środku każdego otworu, jako punkt do ręcznego
  wiercenia.
- **Wytnij otwory** wycina otwór po jego krawędzi.
- **Wobble** (tryb wycinania): wiązka krąży, idąc po ścieżce. Rowek robi się szerszy (średnica
  wobble + plamka), więc materiał ma gdzie uciec, a ścieżka jest przesunięta do środka o promień
  wobble, więc krawędź otworu zostaje na miejscu. **Krok** to posuw na jedno okrążenie: mniejszy
  jest gęstszy i wolniejszy. Otwór za mały na wobble jest wycinany bez niego.

#### Obrys

Wycina płytkę po obrysie, odsuniętym na zewnątrz o pół plamki plus opcjonalne odsunięcie.
Przecięcie FR4 wymaga wielu przejść (domyślnie 40 na pełnej mocy). Wobble działa tak samo jak przy
otworach, ze ścieżką przesuniętą na zewnątrz. Wobble mocno spowalnia cięcie: sprawdź szacowany czas.

#### Maska

Etap 4, po nałożeniu i utwardzeniu soldermaski: zdejmuje maskę z padów, według warstwy maski
z Gerbera. **Powiększ otwory** powiększa albo zmniejsza otwarcia. Domyślnie nie wchodzi do
*Wszystkich etapów*, bo w tym momencie maski jeszcze nie ma na płytce; uruchamiasz ją jej własnym
przyciskiem etapu.

#### Statystyki i eksport

**Oblicz ścieżki** pokazuje długość ścieżek i szacowany czas dla każdej operacji. **Widok → Pokaż
ścieżki** rysuje je na obszarze roboczym. **Plik → Eksportuj ścieżki** zapisuje DXF (jedna warstwa
i kolor na operację, dla EzCada) albo SVG.

---

<a name="pl-7"></a>
### 7. Praca z laserem

1. **Połącz** w panelu Laser. Ustawienia → Laser → *Łącz z laserem przy starcie programu* robi to
   automatycznie.
2. Wybierz **profil** laminatu.
3. Obrysuj płytkę i sprawdź jej położenie.
4. Uruchamiaj etapy po kolei. Każdy przycisk etapu prosi o potwierdzenie i pokazuje szacowany czas:

| Etap | Operacje            | Dlaczego w tej kolejności                                             |
|------|---------------------|-----------------------------------------------------------------------|
| 1. Otwory | wiercenia      | Na dużej mocy, póki miedź pokrywa płytkę, więc mniej przypaleń.        |
| 2. Miedź (ścieżki) | usuwanie miedzi, izolacja | Główna ablacja.                              |
| 3. Wycięcie płytki | obrys | Na końcu, żeby płytka nie ruszyła się podczas innych etapów.          |
| 4. Maska z padów | maska   | Dopiero po nałożeniu maski.                                           |

![Panel Laser z etapami](img/laser-panel.png)

Kliknięcie etapu pokazuje tylko jego ścieżki, wyróżnia jego warstwę i przyciemnia resztę.
**0. Podgląd** na górze listy znów pokazuje same płytki; tylko tam suwak **Płytka** ustawia ich
krycie (0–100 %), a ruszenie suwaka przełącza na podgląd. Używaj go do sprawdzania położenia
kamerą. Ukończone etapy dostają ✓. Jeśli uruchamiasz etap, gdy wcześniejszy nie jest zrobiony
w tej sesji, potwierdzenie ostrzega. **Wszystkie etapy…** wykonuje po kolei każdą włączoną operację.

**STOP** albo **Esc** przerywa wypalanie lub obrysowanie natychmiast.

Bez sprzętu sterownik **mock** (Ustawienia → Laser → Sterownik) symuluje laser, z postępem i czasem.

---

<a name="pl-8"></a>
### 8. Kalibracja

Kalibracja jest w **Ustawienia → Kalibracja**, w trzech zwijanych sekcjach: *Test miedzi (profil)*,
*Skala i soczewka* oraz *Kalibracja kamery*. Program pamięta, które sekcje są rozwinięte.

#### Test miedzi

Wyznacza parametry aktywnego profilu. Zrób go raz dla każdego laminatu, z jego profilem aktywnym,
na skrawku **tego samego laminatu**.

1. Wybierz operację (usuwanie miedzi albo izolacja), parametr zmieniany w wierszach (moc,
   częstotliwość, prędkość, odstęp linii albo nic), wartości wierszy, liczby przejść (od, krok,
   kolumny), rozmiar kwadratu i położenie.
2. **Podgląd** pokazuje macierz; **Wypal test…** ją wypala. Kolumny to liczby przejść, wiersze to
   wartości parametru, z opisami.
3. Kliknij **pierwszy kwadrat, w którym miedź zeszła w całości** (widać FR4, nie przypalone).

Wartość wiersza i miedź usuwana na przejście (grubość / przejścia) zapisują się w aktywnym profilu,
który dostaje oznaczenie skalibrowanego. Razem z nimi zapisują się inne niezapisane zmiany profilu.

![Test miedzi](img/calibration-copper.png)

#### Skala (Skala i soczewka)

1. **Obrysuj kwadrat**: zaznacz, gdzie wypada czerwona ramka, np. flamastrem.
2. **Wypal kwadrat…** wypala kwadrat (domyślnie 20 mm) ustawieniami kwadratu testowego.
3. Jeśli wypalony kwadrat jest przesunięty względem czerwonej ramki, popraw **Przesunięcie
   wskaźnika X/Y** w Ustawienia → Laser. To ustawienie przesuwa tylko obrysowanie, nie wypalanie.
4. Zmierz wypalony kwadrat suwmiarką, wpisz **Zmierzone X / Y** i kliknij **Zastosuj korektę**.
   Skala galwo zostaje poprawiona. Powtarzaj, aż wymiar się zgadza.

#### Kreator kalibracji soczewki (Skala i soczewka)

> Eksperymentalne: sprawdzone w symulacji, do potwierdzenia na prawdziwych wypaleniach.

Soczewka F-theta nie odwzorowuje pola idealnie. Krawędzie się wyginają (beczka), pochylają
(równoległobok) albo tworzą trapez. Kreator to mierzy i koryguje.

1. **Wypal wzór…** na płaskim skrawku, na którym dobrze widać linie (anodowane aluminium, karton,
   malowany metal). Wzór to kwadrat (domyślnie 100 mm) z krzyżem na środku i strzałkami +Y (w górę)
   i +X (w prawo).
2. **Zmierz** suwmiarką osiem odległości, od środka jednej linii do środka drugiej, z kawałkiem
   ułożonym tak jak rysunek w programie:

   | Litera | Odległość                              |
   |--------|----------------------------------------|
   | A      | bok górny                              |
   | B      | bok dolny                              |
   | C      | bok lewy                               |
   | D      | bok prawy                              |
   | E      | przekątna lewy górny – prawy dolny     |
   | F      | przekątna prawy górny – lewy dolny     |
   | G      | linia środkowa, pozioma                |
   | H      | linia środkowa, pionowa                |

   Odległości, których nie da się zmierzyć, mogą zostać puste, ale potrzeba co najmniej pięciu.
   Każda musi mieścić się w ±20 % wartości nominalnej.
3. **Oblicz**. Tabela pokazuje błąd przed i po dopasowaniu oraz stare i nowe wartości skali
   i współczynników soczewki.
4. **Zastosuj korektę** włącza korekcję soczewki z nowymi wartościami.
5. Wypal wzór ponownie i zmierz. Powtarzaj, aż błąd będzie mały.

Dopasowanie liczy się względem ustawień aktywnych w chwili wypalenia wzoru. Po ręcznej zmianie
ustawień soczewki wypal wzór od nowa.

![Kreator kalibracji soczewki](img/lens-wizard.png)

#### Siatka zniekształceń soczewki (Skala i soczewka)

Siatka na większości pola (domyślnie 140 mm, 14 pól). Linie, które się wyginają albo pochylają,
pokazują zniekształcenia soczewki. Porównaj ją z taką samą siatką wypaloną z EzCada, przełącz
**Korekcję zniekształceń soczewki** w Ustawienia → Laser i wypal ponownie.

> Model zniekształceń jest własny ProtPCBMakera; JCZ nie publikuje wzorów EzCada. Fabryczne
> wartości zaimportowane z EzCada potrafią przesunąć narożniki o kilka milimetrów. **Sprawdź je na
> siatce, zanim użyjesz korekcji na płytkach.**

---

<a name="pl-9"></a>
### 9. Kamera

Kamera USB nad polem roboczym pokazuje laminat pod projektem.

#### Włączenie

**Ustawienia → Kamera**:

1. Wybierz kamerę, kliknij **Otwórz** i wybierz rozdzielczość (**Sprawdź obsługiwane** wypisuje
   tryby, które kamera przyjmuje).
2. *Włączaj kamerę przy starcie programu* otwiera ją automatycznie.

Suwak krycia kamery w pasku menu ustawia, jak mocno widać obraz.

#### Bez kalibracji

Cały obraz z kamery jest pokazany na obszarze roboczym z zachowaniem proporcji. Ustaw przybliżony
prostokąt widoku (**Widok kamery na obszarze roboczym (mm)**), **obrót** i **lustro**
w Ustawienia → Kamera, żeby obraz leżał tak jak stół.

#### Kalibracja krzyżykami (Ustawienia → Kalibracja → Kalibracja kamery)

1. Ustaw siatkę krzyżyków (domyślnie 3 × 2) i ich ustawienia lasera.
2. **Obrysuj krzyżyki**, potem **Wypal krzyżyki…** na skrawku albo na laminacie.
3. **Zaznacz krzyżyki…** otwiera zdjęcie z kamery. Klikaj środek każdego ponumerowanego krzyżyka
   po kolei; kółko powiększa. **Obróć 90°** i **Lustro** obracają obraz tak jak stół i się
   zapisują. *Pomiń ten krzyżyk* służy do krzyżyka poza kadrem; *Nowe zdjęcie* robi świeże zdjęcie.
4. **Oblicz**. Zapisuje się odwzorowanie perspektywiczne (homografia) z pikseli kamery na
   milimetry, a obraz z kamery jest potem rysowany na swoim miejscu, przycięty do pola lasera.

<!-- TODO screenshot: ![Zaznaczanie krzyżyków](img/camera-crosses.png) -->

Nie ruszaj kamery po kalibracji. **Resetuj** wraca do przybliżonego prostokąta.

#### Okienko podglądu kamery

**Widok → Okienko podglądu kamery** pokazuje cały obraz z kamery, bez przycinania, w małym okienku.
Uwzględnia obrót i lustro z Ustawienia → Kamera. Kliknij je albo przycisk powiększenia, żeby
otworzyć na pełnym ekranie. Przeciągnij róg, żeby zmienić szerokość.

---

<a name="pl-10"></a>
### 10. Ustawienia

#### Interfejs

Język (`auto` idzie za przeglądarką) i opcje wyświetlania.

#### Laser

![Ustawienia lasera](img/settings-laser.png)

**Połączenie**

- **Sterownik**: `mock` (symulator) albo `jcz` (BJJCZ LMC przez USB).
- **Łącz z laserem przy starcie programu**: łączy się przy uruchomieniu.
- **Numer karty**: która płyta, gdy podłączonych jest kilka.
- **Przyspieszenie symulatora**: jak szybko działa sterownik mock.

**Pole i osie**

- **Rozmiar pola (mm)**: rozmiar pola z EzCada.
- **Skala X / Y**: skala galwo, ustawiana kalibracją skali.
- **Przesunięcie X / Y** i **Obrót**: przesuwają i obracają całe zadanie w polu.
- **Prędkość przeskoku** i **Prędkość obrysowania**.
- **Zamień X/Y**, **Odwróć X**, **Odwróć Y**: zmieniaj, aż testowa litera F czyta się normalnie.

**Korekcja soczewki**

**Korekcja zniekształceń soczewki** jest domyślnie wyłączona. **Beczka**, **równoległobok**
i **trapez** dla galwo 1 i galwo 2, w wartościach EzCada / LightBurna, gdzie 1 oznacza brak
korekcji.

**Plik korekcji (.cor)**: ścieżka do pliku korekcji EzCada, wgrywanego do płyty przez sterownik
`jcz`. Zostaw puste dla pola liniowego.

**Czerwony wskaźnik**

**Przesunięcie wskaźnika X/Y** i **skala wskaźnika X/Y** działają tylko przy obrysowaniu.

**Źródło** (z karty katalogowej źródła lasera)

| Pole                 | Znaczenie                                                            |
|----------------------|----------------------------------------------------------------------|
| Typ                  | `qswitch` (stała szerokość impulsu) albo `mopa` (regulowana)          |
| Moc znamionowa (W)   | do energii impulsu i gęstości energii w widoku impulsów              |
| Częstotliwość min. / maks. | każde ustawienie lasera jest ograniczone do tego zakresu       |
| Szerokość impulsu min. / maks. | tylko MOPA                                                 |

Źródła Q-switch mogą się uszkodzić poniżej minimalnej częstotliwości. Domyślnie: 30 W Q-switch,
40–80 kHz.

#### Kamera

Numer kamery, rozdzielczość, włączanie przy starcie, krycie nakładki, przybliżony prostokąt widoku,
obrót i lustro.

#### Serwer

- **Host i port**. `127.0.0.1` dopuszcza tylko ten komputer; `0.0.0.0` otwiera stronę w sieci,
  razem ze sterowaniem laserem.
- **Otwieraj przeglądarkę przy starcie**.
- Zmiany serwera działają po restarcie; **Wymagaj logowania** działa od razu.
- **Wymagaj logowania**: nie wyłączaj, gdy host to `0.0.0.0`.
- **Logowanie**: zmiana nazwy użytkownika i hasła; potrzebne jest obecne hasło. Zmiana wylogowuje
  wszystkie inne sesje. **Wyloguj** kończy tę sesję.

Hasło jest zapisane jako solony skrót PBKDF2 w `auth.json`, nigdy w `config.json`. Jeśli je
zapomnisz, usuń `%APPDATA%\ProtPCBMaker\auth.json`, a logowanie wróci do `pcb` / `pcb`.

---

<a name="pl-11"></a>
### 11. Płytki dwustronne

1. Zaimportuj płytkę. Miedź górna i dolna stają się osobnymi elementami; dolna jest odbita.
2. Wypal lub wytnij otwory (etap 1) i zrób miedź górną (etap 2), z widocznym tylko elementem górnym.
3. Odwróć płytkę w **przyrządzie do odwracania**, który odbija ją symetrycznie względem znanej osi.
4. Zrób miedź dolną, z widocznym tylko elementem dolnym.
5. Obrys (etap 3) wycinaj dopiero po obu stronach, gdy płytka nadal jest w przyrządzie. Panel Laser
   przypomina o tym, gdy projekt ma dwie warstwy miedzi.

---

<a name="pl-12"></a>
### 12. Porady do ablacji miedzi

- **Znajdź własne parametry.** Wbudowane profile to szacunki. Zrób macierz testu miedzi dla każdej
  grubości laminatu.
- **Liczy się energia impulsu.** Źródło Q-switch daje najmocniejsze impulsy przy najniższej
  częstotliwości. Niektóre laminaty mają próg: miedź „łapie” miejscami, przestaje i znów łapie.
  Więcej energii na impuls (niższa częstotliwość) często pomaga bardziej niż więcej przejść.
- **Odstęp i nakładanie impulsów.** Patrz w widok impulsów: plamki, które się nie nakładają,
  zostawiają między sobą miedź.
- **Duże obszary a wąskie przerwy.** Duże czyszczone obszary nagrzewają się i schodzą szybciej niż
  wąskie przerwy, a proste przerwy szybciej niż ukośne. Użyj stref mapy cieplnej, żeby dać wąskim
  przerwom więcej przejść.
- **Zmiana kąta i przejścia czyszczące** wyrównują usuwanie przy wielu przejściach.
- **Laminaty się różnią.** Dwa FR4 z tą samą grubością miedzi mogą potrzebować innych ustawień.
- **Otwory najpierw.** Otwory wycinane na dużej mocy mniej się przypalają, póki miedź pokrywa płytkę.

---

<a name="pl-13"></a>
### 13. Rozwiązywanie problemów

| Problem                                   | Co sprawdzić                                                    |
|-------------------------------------------|-----------------------------------------------------------------|
| „LMC board not found” przy łączeniu       | Czy WinUSB jest na urządzeniu `9588:9899` (`0_Sprawdz_sterownik.bat`)? Kabel USB, laser włączony? EzCad i LightBurn zamknięte? |
| EzCad nie widzi lasera                    | Zainstalowany jest WinUSB: uruchom `Przywroc_sterownik_EzCad.bat`. |
| Litera F w lustrze albo obrócona          | Ustawienia → Laser: Zamień X/Y, Odwróć X, Odwróć Y.             |
| Wypalony kwadrat nie tam, gdzie czerwona ramka | Przesunięcie wskaźnika X/Y (tylko obrysowanie).            |
| Wypalony kwadrat ma zły wymiar            | Ustawienia → Kalibracja → Skala i soczewka: zmierz i zastosuj korektę. |
| Krawędzie pola się wyginają lub pochylają | Kreator soczewki albo siatka testowa; sprawdź korekcję soczewki. |
| Ustawienia lasera poza zakresem źródła    | Ustawienia → Laser → Źródło albo popraw ustawienia w profilu.   |
| Cienka warstwa miedzi w wąskich przerwach | Strefy mapy cieplnej, więcej przejść, niższa częstotliwość.     |
| Obraz z kamery przesunięty                | Kamera się ruszyła: skalibruj krzyżyki od nowa.                 |
| Strona prosi o logowanie, nikt nie zna hasła | Usuń `auth.json` (rozdział 10).                              |
| Cokolwiek innego                          | Log: `%APPDATA%\ProtPCBMaker\protpcb.log` albo uruchomienie z `-v`. |

Tryb awaryjny bez sterownika WinUSB: **Plik → Eksportuj ścieżki (DXF)** i wypalanie warstw w EzCadzie.

---

<a name="pl-14"></a>
### 14. Słowniczek

| Pojęcie        | Znaczenie                                                                  |
|----------------|----------------------------------------------------------------------------|
| Ablacja        | Usuwanie miedzi przez odparowanie jej impulsami lasera.                    |
| Pióro (pen)    | Jeden zestaw parametrów lasera (pojęcie z EzCada): prędkość, moc, częstotliwość, przejścia. |
| Szrafura       | Równoległe linie wypełniające obszar.                                      |
| Odstęp linii   | Odległość między liniami szrafury.                                         |
| Odstęp impulsów | Odległość między impulsami wzdłuż linii = prędkość / częstotliwość.       |
| Gęstość energii (fluence) | Energia impulsu na powierzchnię plamki (J/cm²).                 |
| Q-switch       | Źródło światłowodowe ze stałą szerokością impulsu; energia impulsu spada, gdy rośnie częstotliwość. |
| MOPA           | Źródło światłowodowe z regulowaną szerokością impulsu.                     |
| Pole           | Kwadratowy obszar, do którego sięga galwo (np. 150 × 150 mm).              |
| Obrysowanie    | Rysowanie kształtu czerwonym wskaźnikiem, bez strzelania laserem.          |
| Wobble         | Krążenie wiązki wzdłuż ścieżki, dla szerszego rowka.                       |
| Homografia     | Odwzorowanie perspektywiczne z pikseli kamery na milimetry.                |
