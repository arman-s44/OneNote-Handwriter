# Instructions for the AI

You are helping someone fill in maths (or other worked answers) on a OneNote page. A small tool called
`handwriter.py` writes your answers onto the page as real pen ink, in the user's own handwriting.
**You do the thinking and write a JSON plan. The tool does the writing.** Any AI can do this, as long as it can
read the page pictures and produce JSON.

There are two ways to work. Use the first if you can run commands, the second if you can only chat.

## Way 1: you can run commands in the project folder

1. `python handwriter.py pages word` lists pages whose name contains *word*. `current` means the page open in OneNote.
2. `python handwriter.py read "PAGE NAME"` saves pictures of the whole page to `work/view1.png`, `view2.png`, ...
   Look at every picture. They have a grid labelled in **page points**, the same units the plan uses.
   If the tool says positions are estimates, run it again with `--official` and use `work/onenote1.png`... instead.
3. Solve every question. Double-check each answer (substitute back, differentiate back, check numerically).
4. Write `work/plan.json` (format below): one block per answer, in blank space next to or under its question.
5. `python handwriter.py write work/plan.json --dry-run`, then look at `work/preview.png`. Fix anything that overlaps
   or is hard to read.
6. `python handwriter.py write work/plan.json` writes everything and checks that every stroke landed. Look at `work/check.png`.
7. Mistake? `python handwriter.py undo` removes only what the last write added. Then fix the plan and write again.

## Way 2: you can only chat (the user runs the commands)

1. The user runs `python handwriter.py read "PAGE NAME"` and uploads the pictures from the `work` folder to you.
2. You reply with **only the JSON plan** (one code block). Do not add commentary inside the block.
3. The user copies your reply and runs `python handwriter.py write clipboard`
   (add `--dry-run` first if they want a preview). Chat text around the JSON is ignored, as are ``` fences.
4. If something overlaps, the tool says so. Ask the user to send the message it printed, then send a corrected plan.

## The plan

```json
{"page": "PAGE NAME", "blocks": [
  {"x": 50, "y": 200, "size": 17, "width": 540, "lines": [
    "\\int x e^{-x} \\, dx",
    "= -e^{-x}(x + 1) + c"
  ]}
]}
```

- `page`: a page name (or part of "notebook / section / page"), or `current`.
- `x`, `y`: top-left corner of the block in page points, y downwards. Put the block in a **blank** area.
- `size`: height of a digit in points. 17 is normal, 22 large. Below 12 is hard to read.
- `width`: the room really available (up to the next column, picture or edge). A line longer than this is shrunk.
- `lines`: one string per line of working, in the maths notation below. A line starting with `=` lines up under the `=`
  above it. Use `{"tex": "...", "indent": 2}` to indent. Optional `"gap"` is the space between lines (default 0.5).
- On **ruled answer lines**, give each line `"base": y`, the y of the rule to sit on. A line with a fraction needs two rules of height.
- Optional `"seed": 4` makes the same plan give the same writing again.

### Notation

`^{}` `_{}` `\frac{a}{b}` `\sqrt{}` `\text{words}` `\circle{a}` (a letter in a circle), `\int` `\sum`,
functions `\sin \cos \tan \ln \log \exp` and similar, Greek `\theta \pi \alpha \beta \gamma \lambda \mu \phi \omega \Delta`, `\infty`,
`\times \cdot \pm \div \le \ge \ne \approx \to \Rightarrow \therefore \degree \tick`, `\quad` (wide gap), `\,` (small gap).
Brackets stretch by themselves. Write a power like -t as `^{-\,t}` so the minus does not join the t.
Only characters the user wrote on their practice sheet can be used. If the tool says one is missing, rewrite the line without it.

### Graphs and typed text

A graph is hand-drawn as pen strokes (axes, curve, dashed asymptotes, labels in the user's handwriting):

```json
{"graph": {"x": 150, "y": 1870, "w": 330, "h": 190, "xmin": -3.4, "xmax": 3.4, "ymin": -4, "ymax": 4,
  "curves": [{"fn": "tan(x)"}], "asymptotes": [-1.5708, 1.5708],
  "xticks": [{"at": 1.5708, "label": "\\frac{\\pi}{2}"}], "labels": [{"tex": "y = \\tan x", "x": 2.6, "y": 3.3}]}}
```

Used as a block (`{"graph": {...}}` inside `blocks`). Also available: `hlines` (dashed), `yticks`, `points` (`{"x":..,"y":..}`),
`xlabel`, `ylabel`, and curves with `from`/`to`. `fn` is a Python expression in `x` using the `math` functions.

Typed (not handwritten) OneNote text goes in a top-level `"texts"` list next to `"blocks"`:
`{"texts": [{"x": 150, "y": 2105, "width": 330, "size": 12, "text": "Any words. \n starts a new line."}]}`

## Rules

- Only add. The tool refuses to write over existing ink, text or printed questions. Move the block instead of forcing it.
- Never delete or change anything you did not write. Use `undo` (it only removes the last write).
- Ask before writing on a page the user did not name.
- It cannot draw diagrams other than the graph block. Say which parts of a question you could not do.
- Report what you wrote, the final answers, and anything you were unsure of.
