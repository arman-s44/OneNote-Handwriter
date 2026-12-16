# OneNote Handwriter

Lets an AI write worked answers onto your OneNote pages **as real pen ink, in your own handwriting**.
You show the AI a page of questions, it solves them, and a few seconds later the working appears on the page in
your pen, written differently every time (no two 2s look alike). It takes about 10 seconds for a whole page, instead of
minutes of clicking and dragging, because it talks to OneNote directly. It never moves your mouse or reads your screen.

It only **adds** ink. It refuses to write over anything already on the page, and `undo` removes exactly what it added.

## What you need

- **Windows 10 or 11** with the **desktop OneNote app** (the one that comes with Microsoft 365 / Office, with the ribbon at the top).
  The plain "OneNote for Windows 10" Store app and the Mac, web and phone versions do **not** work, because they do not allow this.
  If you get an error like "Class not registered", you do not have the desktop app.
- **Python 3** from <https://www.python.org/downloads/>. During install, tick **"Add python.exe to PATH"**.
- **Any AI** that can look at pictures and write JSON (Claude, ChatGPT, Gemini, and so on). See step 4.
- A pen (touch screen, tablet, or a mouse will do for the practice sheet, but a pen gives much nicer writing).

## Step 1: Download and install

1. Download this folder (on GitHub: the green **Code** button, then **Download ZIP**) and unzip it somewhere easy, such as your Documents folder.
2. Open the folder in File Explorer, click the address bar at the top, type `powershell` and press Enter. A blue window opens, already in the right folder.
3. Type this and press Enter (it installs the one extra piece Python needs):

```powershell
pip install -r requirements.txt
```

## Step 2: Check it can talk to OneNote

Open OneNote and any notebook. In the blue window type:

```powershell
python handwriter.py pages
```

You should see a list of your pages. If you do, it works.

## Step 3: Teach it your handwriting (once, about 15 minutes)

The tool needs samples of **your** writing. It builds them from pen strokes you write in OneNote, with several versions of every
character, so the result looks human and not like a font.

1. In OneNote make a **new empty page** and leave it open on screen.
2. In the blue window:

```powershell
python setup_handwriting.py sheet
```

A practice sheet appears on that page: a label on the left (`0`, `1`, ... `a`, `b`, ... `+`, `-`, ...) and a row of boxes. Each box has a
grey line.
3. With your pen, write **each character once in every box, sitting on the grey line**. Write the way you really write maths, at
   the size you really write it, and let each one come out slightly different. Don't trace, and leave the grey lines alone.
   If you make a mistake in a box, use OneNote's eraser on just that box and rewrite it.
4. Then:

```powershell
python setup_handwriting.py build
```

It tells you how many characters it built and shows a picture of your alphabet (`work\alphabet.png`). If it lists characters
with fewer than 3 versions, write a few more in the empty boxes and run `build` again. You can run it as often as you like.

**Want more?** `python setup_handwriting.py sheet --level 2` makes a second sheet with capital letters, Greek letters
(π, θ, Σ, α ...), brackets and more maths symbols. Write those, then run `build`. (Level 1 is enough for most algebra and calculus.
Capitals O, S, V, X, Y and Z are made from your small letters and digits.)

The result is saved in `glyphs.json` and `style.json` (your pen colour and thickness), and stays on your computer.

### Try it

On a blank OneNote page, with that page open:

```powershell
python handwriter.py write examples\hello.json --dry-run
```

The `--dry-run` doesn't touch OneNote. It saves a picture to `work\preview.png`, so you can check the handwriting looks right.
Without `--dry-run` it writes it onto the open page. `python handwriter.py undo` takes it off again.

## Step 4: Use it with an AI

Read [AI_INSTRUCTIONS.md](AI_INSTRUCTIONS.md). The idea is simple: the AI looks at pictures of your page and sends back a
small **JSON plan** (what to write and where). The tool does the writing.

- **An AI that can run commands in the folder** (Claude Code, Codex, Gemini CLI and similar): tell it
  *"Read AI_INSTRUCTIONS.md, then solve the questions on my OneNote page called X"*. It does everything.
- **A normal chat AI** (a website or phone app): paste the contents of `AI_INSTRUCTIONS.md` into the chat once, then:
  1. Run `python handwriter.py read "page name"`, and upload the pictures it saves in the `work` folder.
  2. Copy the AI's reply (the JSON) and run `python handwriter.py write clipboard`.

## Things to know

- **Always check the answers.** The AI does the maths, and AIs make mistakes. Use this to save writing time, not to switch your brain off.

- It can't draw diagrams. It can draw simple graphs (like y = tan x) with axes, curves and labels, and add typed text.
- Graphs and text are written on a blank part of the page. If the tool says something overlaps, it hasn't written
  anything; move the block.
- A **plan** can be reused: the same file with the same `seed` gives the same writing.
- Everything the tool makes lives in the `work` folder, which you can delete any time.
- Nothing is sent anywhere by this tool. Your pages only leave your computer if you send pictures of them to an AI yourself.

## Files

| File | What it is |
| --- | --- |
| `handwriter.py` | the tool the AI runs: read pages, write plans, undo |
| `setup_handwriting.py` | builds your own handwriting (steps above) |
| `onenote_bridge.ps1` | the bit that talks to OneNote |
| `AI_INSTRUCTIONS.md` | what to tell the AI, and the plan format |
| `examples/` | small example plans |
| `glyphs.json`, `style.json` | **your** handwriting (created in step 3; never upload these) |

## Troubleshooting

- **"python is not recognised"**: reinstall Python and tick "Add python.exe to PATH".
- **"Class not registered" / OneNote error**: you need the desktop OneNote, and it must be installed (open it once).
- **"Your handwriting has no sample for ..."**: write that character on the sheet (level 2 has many extras), then `build`.
- **Letters look cramped or too big**: that depends on how you wrote the sheet. Write at your normal size and rebuild.
- **Writing looks wrong on one line**: `python handwriter.py undo`, fix the plan, write again.
