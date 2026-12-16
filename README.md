# OneNote Handwriter

Write maths into OneNote as real pen ink, in your own handwriting.

You type the working (or let an AI solve the questions on your page), and this tool writes it onto the OneNote page as pen strokes built from samples of your own writing. It picks between several versions of each character, so the result looks hand-written rather than like a font.

It only adds ink. It will not write over anything already on the page, and `undo` removes only what the last write added.

## What you need

- **Windows 10 or 11.**
- **The desktop OneNote app** (the one that comes with Microsoft 365 / Office, with the ribbon at the top). The "OneNote for Windows 10" Store app and the Mac, web and phone versions will not work, because the tool talks to OneNote through the desktop app's own interface.
- **Python 3** from [python.org](https://www.python.org/downloads/). When installing, tick **"Add python.exe to PATH"**.
- **Pillow**, a Python image library (installed in step 1).
- A pen or touch screen for recording your handwriting. A mouse works, but a pen looks much better.
- Optional: an AI that can read pictures and write JSON (Claude, ChatGPT, Gemini and so on), if you want it to solve the questions for you.

## 1. Download and install

1. On this page click the green **Code** button, then **Download ZIP**, and unzip it somewhere easy such as Documents.
2. Open the unzipped folder in File Explorer, click the address bar, type `powershell` and press Enter. A PowerShell window opens in that folder.
3. Install Pillow:

```powershell
pip install -r requirements.txt
```

## 2. Check it can see OneNote

Open OneNote and any notebook, then run:

```powershell
python handwriter.py pages
```

You should see a list of your pages. If you do, everything is connected.

## 3. Record your handwriting (once, about 15 minutes)

1. In OneNote, make a new empty page and keep it open.
2. Run:

```powershell
python setup_handwriting.py sheet
```

   A practice sheet appears on the page: a label for each character (`0`, `1`, `a`, `b`, `+`, `-` ...) followed by a row of boxes, each with a grey line.
3. With your pen, write the character once in every box, sitting on the grey line. Write at your normal size and let each one come out a little different. If you make a mistake, erase just that box in OneNote and write it again.
4. Run:

```powershell
python setup_handwriting.py build
```

   This saves your handwriting to `glyphs.json` and your pen colour and thickness to `style.json`, and shows a picture of your alphabet at `work\alphabet.png`. If it lists characters with fewer than 3 versions, fill in more boxes and run `build` again. You can rebuild as often as you like.

**Need more characters?** `python setup_handwriting.py sheet --level 2` adds a second sheet with capital letters, Greek letters (π, θ, Σ, α ...), brackets and more maths symbols. Write those, then run `build` again. Level 1 (digits, a to z and basic symbols) covers most algebra and calculus. Capitals O, S, V, X, Y and Z are borrowed from your digits and small letters.

Other `sheet` options: `--page NAME` to use a page other than the open one, and `--y 60` to start the sheet lower down. If you made a sheet by mistake, `python handwriter.py undo` removes it.

## 4. Try it

With a blank OneNote page open:

```powershell
python handwriter.py write examples\hello.json --dry-run
```

`--dry-run` does not touch OneNote. It saves a preview to `work\preview.png` so you can check the writing. Run the same command without `--dry-run` to write it onto the page, and `python handwriter.py undo` to take it off again.

## 5. Write your own maths

The tool writes from a small JSON file called a **plan**. It says what to write and where:

```json
{"page": "current", "blocks": [
  {"x": 60, "y": 120, "size": 17, "width": 480, "lines": [
    "x^2 + 3x - 4 = 0",
    "(x + 4)(x - 1) = 0",
    "x = -4 \\quad \\text{or} \\quad x = 1"
  ]}
]}
```

- `x` and `y` are the top-left corner in page points (1/72 inch), measured down from the top.
- `size` is the height of a digit. 17 is normal, 22 is large.
- `lines` uses LaTeX-style maths: `^{}`, `_{}`, `\frac{a}{b}`, `\sqrt{}`, `\int`, `\sin`, `\pi` and so on.
- A block can also be a simple hand-drawn graph, and a plan can add typed text boxes.

The full plan format and list of symbols are in [AI_INSTRUCTIONS.md](AI_INSTRUCTIONS.md). You can only use characters you wrote on your practice sheet; the tool tells you if one is missing.

## Using it with an AI

[AI_INSTRUCTIONS.md](AI_INSTRUCTIONS.md) tells an AI how to read your page and write a plan.

- **An AI that can run commands** (Claude Code, Codex, Gemini CLI and similar): open it in this folder and say *"Read AI_INSTRUCTIONS.md, then solve the questions on my OneNote page called X"*.
- **A chat AI** (website or phone app): paste in `AI_INSTRUCTIONS.md` once, then:
  1. Run `python handwriter.py read "page name"` and upload the pictures it saves in the `work` folder.
  2. Copy the AI's reply and run `python handwriter.py write clipboard`.

Always check the answers. AIs make mistakes.

## Commands

| Command | What it does |
| --- | --- |
| `python handwriter.py pages [word]` | lists your pages, optionally only those whose name contains *word* |
| `python handwriter.py read "PAGE"` | saves pictures of a page, with a grid in page points, to the `work` folder (add `--official` for OneNote's own render) |
| `python handwriter.py write plan.json` | writes a plan onto the page (`clipboard` reads the plan from the clipboard; `--dry-run` only makes a preview) |
| `python handwriter.py undo` | removes what the last write added |
| `python setup_handwriting.py sheet` | makes a practice sheet (`--level 2` for extra characters) |
| `python setup_handwriting.py build` | builds your handwriting from the sheet |

`PAGE` can be a page name, part of "notebook / section / page", or `current` for the page that is open.

## Good to know

- If a block would overlap something already on the page, nothing is written and the tool tells you. Move the block and try again.
- Adding `"seed": 4` (any number) to a plan gives the same writing every time.
- Everything the tool makes goes in the `work` folder, which you can delete at any time.
- The tool makes no internet connections. Your pages only leave your computer if you send pictures of them to an AI yourself.
- `glyphs.json` and `style.json` are your personal handwriting. They are listed in `.gitignore` so they are not uploaded by accident.

## Files

| File | What it is |
| --- | --- |
| `handwriter.py` | reads pages, writes plans, undoes |
| `setup_handwriting.py` | records and builds your handwriting |
| `onenote_bridge.ps1` | talks to OneNote (called by the other scripts, not run by hand) |
| `AI_INSTRUCTIONS.md` | instructions for an AI, and the full plan format |
| `examples/` | example plans |
| `requirements.txt` | the Python package needed (Pillow) |

## Troubleshooting

- **"python is not recognised"**: reinstall Python and tick "Add python.exe to PATH".
- **"OneNote error" or "Class not registered"**: you need the desktop OneNote app, installed and opened at least once.
- **"Your handwriting has no sample for ..."**: write that character on a practice sheet (level 2 has many extras), then run `build`.
- **Letters look too big or cramped**: this follows how you wrote the sheet. Write at your normal size and rebuild.
- **One line came out wrong**: run `python handwriter.py undo`, fix the plan, and write again.
