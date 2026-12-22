# ProtPCBMaker user manual

<!-- Each top-level section (##) is meant to become one page of the project wiki. -->

1. [Safety](#1-safety)
2. [Installation and first connection](#2-installation-and-first-connection)
3. [The main window](#3-the-main-window)
4. [Importing a board](#4-importing-a-board)
5. [Placing the board](#5-placing-the-board)
6. [Profiles and CAM: how the toolpaths are made](#6-profiles-and-cam-how-the-toolpaths-are-made)
7. [Running the laser](#7-running-the-laser)
8. [Calibration](#8-calibration)
9. [Camera](#9-camera)
10. [Settings](#10-settings)
11. [Double-sided boards](#11-double-sided-boards)
12. [Tips for copper ablation](#12-tips-for-copper-ablation)
13. [Troubleshooting](#13-troubleshooting)
14. [Glossary](#14-glossary)

---

## 1. Safety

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

---

## 2. Installation and first connection

### Requirements

- Windows 10 or 11, 64-bit (the source version also runs on Linux and macOS).
- A fiber galvo laser with a BJJCZ LMC controller, USB ID `9588:9899`.
- Optional: a USB camera looking at the work area.

### Release package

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

### Step 1: WinUSB driver

ProtPCBMaker talks to the board through libusb, which needs the **WinUSB** driver.

1. Close EzCad and LightBurn.
2. Run Zadig. Pick the device whose **USB ID is `9588 9899`**. Its name varies: "USBLMCV2", "LMC"
   or "Unknown Device". If the list is empty, use *Options → List All Devices*.
3. Choose **WinUSB** as the target driver and click **Replace Driver**.

Choose the device carefully. Replacing the driver of a mouse, keyboard or disk can disable it.

While WinUSB is installed, EzCad cannot see the board. To go back, run
`Przywroc_sterownik_EzCad.bat` as administrator, then unplug and replug the USB cable. It removes
WinUSB; Windows normally still has the vendor driver in its driver store. If not, the script asks
for the folder with `Lmcv2u.inf` from the driver package that came with your laser. ProtPCBMaker
does not ship the vendor driver.

### Step 2: connection test

Run the connection test. The red pointer draws a 20 × 20 mm square in the centre of the field.
Check that it is roughly centred and 20 mm wide.

### Step 3: lens settings from EzCad or LightBurn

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

### Step 4: start the program

Start `ProtPCBMaker.exe`. An icon appears in the system tray and the browser opens
`http://127.0.0.1:8765`. The tray menu reopens the page, stops the laser (**STOP laser**) and quits the program.

Log in with **user `pcb`, password `pcb`**, then change the password in **Settings → Server → Login**.

---

## 3. The main window

```
┌ File  View  [FR4-35um]  Settings ── camera ▬  board ▬ ── laser ● ── STOP ┐
│ profile  │                                                   │ Items | Laser │
│ panel    │          workspace (laser field)                  │               │
│(optional)│                                                   │  side panel   │
└──────────┴───────────────────────────────────────────────────┴───────────────┘
```

### Menu bar

| Menu / button | Contents                                                                  |
|---------------|---------------------------------------------------------------------------|
| **File**      | Import Gerber…, Import from path…, New, Open project…, Save project, Export toolpaths (DXF / SVG) |
| **View**      | Fit view (F), Show toolpaths, Profile panel, Camera preview window        |
| **Profile button** (shows the active profile, e.g. `FR4-35um`; ● = unsaved changes) | Opens or closes the profile panel on the left |
| **Settings**  | Interface, Laser, Camera, Server, Calibration                             |

The two sliders set the opacity of the camera picture and of the board drawing (the board slider
works in the stage 0 preview). The laser badge
shows the connection state. **STOP** is always visible.

### Workspace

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

### Side panel

- **Items**: the imported boards, the properties of the selected one, duplicate / panelize, and
  import details (which file got which role).
- **Laser**:
  - connection status and progress;
  - **Work on** (all visible items or the selected one);
  - framing buttons and the **profile** (quick switch);
  - **0. Preview**, the four stages and the **All stages…** button.

---

## 4. Importing a board

Use **File → Import Gerber…** to pick files or a zip, or **File → Import from path…** for a folder
or zip on the computer running the server.

Each file gets a role:

| Role          | Used for                              |
|---------------|---------------------------------------|
| top / bottom copper | clear and isolation (stage 2)   |
| outline       | outline cut (stage 3) and framing     |
| drills (Excellon, plated and non-plated) | holes (stage 1) |
| top / bottom solder mask | mask openings (stage 4)    |

Roles come from Gerber X2 attributes when present, then from the naming rules of KiCad, EasyEDA,
Altium and others, then from file extensions. **Items → Import details** shows the result.
Unrecognised files are listed and ignored.

The board is centred in the laser field after import. A bottom-side board is mirrored, so it reads
correctly when the board is turned over.

Projects (`.ppcb`) save the imported geometry, placement and settings: **File → Save project** and
**Open project…**.

---

## 5. Placing the board

1. Put the laminate under the laser.
2. Turn the camera on (Settings → Camera) to see the board under the design, or use framing.
3. Move and rotate the item so it lies on the laminate.
4. **Frame box** traces the bounding box with the red pointer, and **Frame outline** traces the
   board outline. Both run until STOP. Clicking another frame button replaces the running frame.

With several items, **Work on → Selected item** limits framing and marking to one of them.
**Duplicate / panelize** makes copies spaced by dx / dy.

---

## 6. Profiles and CAM: how the toolpaths are made

### Profiles

A **profile** is a named set of every CAM setting for one kind of laminate: copper thickness, spot
size, and all operations with their pens (clear, isolation, holes, outline, mask, heat map zones,
wobble). The program comes with:

| Profile                                     | Use                                               |
|---------------------------------------------|---------------------------------------------------|
| `FR4-12um`, `FR4-18um`, `FR4-35um`, `FR4-70um`, `FR4-105um` | FR4 with that copper foil thickness |
| `Custom`                                    | Scratch profile for experiments                   |

Their values are uncalibrated starting points. The copper test (chapter 8) replaces them with
values from a real burn and marks the profile as calibrated (✓).

Choose the profile in the **profile panel** or in the **Laser** panel. The profile panel opens
on the left from the profile button in the menu bar or **View → Profile panel**. Its top row:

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

The tabs below hold the settings: **General, Clear, Isolation, Holes, Outline, Mask**.

### Pens and the pulse view

Every operation has its own **pen**: speed (mm/s), power (%), frequency (kHz), pulse width (ns,
MOPA only) and passes. Under every pen a **pulse view** shows:

- **pulse spacing** = speed / frequency (µm between pulses);
- **spot overlap**: how much consecutive spots cover each other;
- **pulse energy** = power / frequency (mJ);
- **fluence**: pulse energy per spot area (J/cm²);
- **areal energy** per pass (J/mm²), which also depends on the line pitch.

Values outside the laser source limits (Settings → Laser → Source) are clamped in the forms, and a
job with such a pen is refused.

### General

- A summary of the clear and isolation passes and pens.
- **Spot size**: effective beam diameter on copper (default 0.03 mm). Every operation keeps the
  beam centre half a spot away from copper that must stay.
- **Laminate**: copper thickness (µm), **auto passes** and the extra depth (margin, so no copper
  film stays). With auto passes:

  ```
  passes = ceil(thickness × (1 + margin) / removal per pass)
  ```

- **Compute toolpaths** and the statistics (see below).

### Clear copper

Hatch-fills the copper to be removed.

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

### Isolation

Offset contours around the copper for crisp edges: number of contours, their overlap and their own
pen.

### Holes

- **Mark** burns a small ring in the centre of each hole, as a guide for drilling by hand.
- **Cut** cuts the hole out along its edge.
- **Wobble** (cut mode): the beam circles while it follows the path. The kerf gets wider
  (wobble diameter + spot), so material can leave the groove, while the path is shifted inwards by
  the wobble radius and the hole edge stays in place. **Step** is the advance per circle: smaller
  is denser and slower. A hole too small for the wobble is cut without it.

### Outline cut

Cuts the board free along the outline, shifted outwards by half a spot plus an optional offset.
Cutting through FR4 needs many passes (default 40 at full power). Wobble works the same as for
holes, with the path shifted outwards. Wobble makes cutting much slower: check the time estimate.

### Solder mask

Stage 4, after the solder mask is applied and cured: ablates the mask from the pads, from the
Gerber solder mask layer. **Offset** grows or shrinks the openings. It is off in *All stages*,
because the mask is not on the board yet at that point; it runs from its own stage button.

### Statistics and export

**Compute toolpaths** shows the path length and time estimate per operation. **View → Show
toolpaths** draws them on the workspace. **File → Export toolpaths** writes DXF (one layer and
colour per operation, for EzCad) or SVG.

---

## 7. Running the laser

1. **Connect** in the Laser panel. Settings → Laser → *Connect to the laser on start* does it automatically.
2. Choose the **profile** of the laminate.
3. Frame the board and check its position.
4. Run the stages in order. Each stage button asks for confirmation and shows the time estimate:

| Stage | Operations          | Why in this order                                                     |
|-------|---------------------|-----------------------------------------------------------------------|
| 1. Holes | drills            | At high power, while the copper still covers the board, so less charring. |
| 2. Copper (traces) | clear, isolation | The main ablation.                                    |
| 3. Cut the board out | outline | Last, so the board stays in place during the other stages.       |
| 4. Solder mask off the pads | mask | Only after the mask is applied.                           |

Clicking a stage shows only its toolpaths, highlights its layer and fades the rest. **0. Preview** at
the top of the list shows the boards alone again; only there the **Board** slider sets their opacity
(0-100 %), and moving it switches to the preview. Use it to check the placement
with the camera. Finished stages are ticked. If you start a stage while
an earlier one is not done in this session, the confirmation warns you. **All stages…** runs every enabled operation in
order.

**STOP** or **Esc** aborts marking or framing immediately.

Without hardware, the **mock** driver (Settings → Laser → Driver) simulates the laser, including
progress and timing.

---

## 8. Calibration

Calibration lives in **Settings → Calibration**, in three folding sections: *Copper test
(profile)*, *Scale and lens*, and *Camera calibration*. The open sections are remembered.

### Copper test

Finds the parameters for the active profile. Do it once for every laminate, with its profile
active, on a scrap of **the same laminate**.

1. Choose the operation (clear or isolation), the parameter that the rows vary (power, frequency,
   speed, line pitch or nothing), the row values, the pass counts (from, step, columns), the square
   size and the position.
2. **Preview** shows the matrix; **Mark test…** burns it. Columns are pass counts and rows are
   parameter values, with labels.
3. Click the **first square where the copper is completely gone** (FR4 visible, not burnt).

The row's value and the copper removed per pass (thickness / passes) are saved into the active
profile, which is marked as calibrated. Other unsaved changes of the profile are saved with them.

### Scale (Scale and lens)

1. **Frame square**: note where the red frame falls, for example with a marker.
2. **Mark square…** burns a square (default 20 mm) with the pen of the test square.
3. If the burned square is shifted from the red frame, correct **Pointer offset X/Y** in Settings →
   Laser. That setting moves only the framing, not the marking.
4. Measure the burned square with a caliper, enter **Measured X / Y** and **Apply correction**.
   The galvo scale is corrected. Repeat until it measures right.

### Lens calibration wizard (Scale and lens)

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

### Lens distortion grid (Scale and lens)

A grid over most of the field (default 140 mm, 14 cells). Lines that bow or lean show lens
distortion. Compare it with the same grid marked from EzCad, switch **Lens correction** in Settings
→ Laser, and mark again.

> The distortion model is ProtPCBMaker's own; JCZ does not publish EzCad's formulas. The factory
> values imported from EzCad can move the corners by several millimetres. **Check them with the
> grid before using the correction on boards.**

---

## 9. Camera

A USB camera above the work area shows the laminate under the design.

### Turning it on

**Settings → Camera**:

1. Pick the camera, click **Open**, and choose the resolution (**Check supported** lists the modes
   the camera accepts).
2. *Open at start* opens it automatically.

The opacity slider in the menu bar controls how strongly the picture shows.

### Without calibration

The whole camera picture is shown on the workspace with its aspect ratio kept. Set the rough view
rectangle (**Camera view on the workspace (mm)**), the **rotation** and the **mirror** in Settings →
Camera, so the picture lies like the table.

### Calibration with crosses (Settings → Calibration → Camera calibration)

1. Set the grid of crosses (default 3 × 2) and their pen.
2. **Frame crosses**, then **Mark crosses…** on a scrap or the laminate.
3. **Click the crosses…** opens a camera snapshot. Click the centre of each numbered cross in
   order; the wheel zooms. **Rotate 90°** and **Mirror** turn the picture like the table and are
   saved. *Skip this cross* is for a cross out of view; *New picture* takes a fresh snapshot.
4. **Calculate**. A perspective mapping (homography) from camera pixels to millimetres is saved,
   and the camera picture is then drawn in place, clipped to the laser field.

Do not move the camera after calibration. **Reset** returns to the rough rectangle.

### Camera preview window

**View → Camera preview window** shows the whole camera picture, uncropped, in a small window. It
uses the rotation and mirror from Settings → Camera. Click it, or the maximize button, for full
screen. Drag its corner to change its width.

---

## 10. Settings

### Interface

The language (`auto` follows the browser) and the display options.

### Laser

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

### Camera

The camera index, resolution, open at start, overlay opacity, the rough view rectangle, rotation
and mirror.

### Server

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

## 11. Double-sided boards

1. Import the board. Top and bottom copper become separate items; the bottom one is mirrored.
2. Drill or cut the holes (stage 1) and make the top copper (stage 2) with only the top item
   visible.
3. Turn the board over in a **flip jig** that mirrors it symmetrically about a known axis.
4. Make the bottom copper with only the bottom item visible.
5. Cut the outline (stage 3) only after both sides are done, while the board is still held in the
   jig. The Laser panel reminds you of this when the design has two copper layers.

---

## 12. Tips for copper ablation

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

## 13. Troubleshooting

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

## 14. Glossary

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
