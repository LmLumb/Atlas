from __future__ import annotations

from html import escape
from pathlib import Path

from knight_moves_7_solver import CLUES, N, REGION, neighbor_sum_answer, solve_for_k


OUT = Path(__file__).with_name("knight_moves_7_visual.html")


def main() -> None:
    path = solve_for_k(7)
    if path is None:
        raise RuntimeError("No solution found for K = 7")

    answer, unvisited = neighbor_sum_answer(path)
    path_by_pos = {state.pos: state for state in path}
    order_by_pos = {state.pos: state.move for state in path}
    unvisited_by_pos = dict(unvisited)

    cell = 78
    margin = 34
    board = cell * N
    width = board + margin * 2
    height = board + margin * 2

    region_colors = [
        "#f7fbff",
        "#fff7df",
        "#f2f9e8",
        "#fff0f0",
        "#eef4ff",
        "#f7efff",
        "#e9fbf8",
        "#fff5eb",
        "#f0f7f4",
        "#f6f2ea",
        "#eef7fb",
        "#fbf0f7",
        "#eff6ea",
    ]

    rects = []
    labels = []
    for row in range(N):
        for col in range(N):
            x = margin + col * cell
            y = margin + row * cell
            pos = (row, col)
            state = path_by_pos.get(pos)
            is_unvisited = pos in unvisited_by_pos
            fill = "#f3f3f0" if is_unvisited else region_colors[REGION[row][col]]
            classes = ["cell"]
            if state:
                classes.append("visited")
            if is_unvisited:
                classes.append("unvisited")
            if pos in CLUES:
                classes.append("clue")

            rects.append(
                f'<rect class="{" ".join(classes)}" data-step="{order_by_pos.get(pos, -1)}" '
                f'x="{x}" y="{y}" width="{cell}" height="{cell}" fill="{fill}" />'
            )

            if state:
                labels.append(
                    f'<text class="order" x="{x + 8}" y="{y + 18}">{state.move}</text>'
                    f'<text class="score" x="{x + cell / 2}" y="{y + cell / 2 + 8}">'
                    f'{state.score}</text>'
                    f'<text class="height" x="{x + cell - 9}" y="{y + cell - 8}">'
                    f'h{state.height}</text>'
                )
            else:
                labels.append(
                    f'<text class="miss" x="{x + cell / 2}" y="{y + cell / 2 - 3}">open</text>'
                    f'<text class="neighbor" x="{x + cell / 2}" y="{y + cell / 2 + 18}">'
                    f'+{unvisited_by_pos[pos]}</text>'
                )

    points = [
        (margin + state.pos[1] * cell + cell / 2, margin + state.pos[0] * cell + cell / 2)
        for state in path
    ]
    poly_points = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    point_nodes = [
        f'<circle class="path-dot" data-step="{step}" cx="{x:.1f}" cy="{y:.1f}" r="5" />'
        for step, (x, y) in enumerate(points)
    ]

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Knight Moves 7 Solver Visual</title>
<style>
  :root {{
    --ink: #1e2329;
    --muted: #66717c;
    --line: #2b2f33;
    --accent: #d1462f;
    --blue: #2364aa;
    --paper: #faf9f4;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Segoe UI", Arial, sans-serif;
    color: var(--ink);
    background: var(--paper);
  }}
  main {{
    max-width: 980px;
    margin: 0 auto;
    padding: 28px 18px 40px;
  }}
  h1 {{
    margin: 0 0 6px;
    font-size: 28px;
    font-weight: 750;
    letter-spacing: 0;
  }}
  .summary {{
    margin: 0 0 18px;
    color: var(--muted);
    font-size: 15px;
  }}
  .layout {{
    display: grid;
    grid-template-columns: minmax(0, 1fr) 250px;
    gap: 18px;
    align-items: start;
  }}
  .board-wrap {{
    overflow: auto;
    background: white;
    border: 1px solid #ddd8cc;
    border-radius: 8px;
    padding: 10px;
  }}
  svg {{ display: block; width: 100%; min-width: 680px; height: auto; }}
  .cell {{
    stroke: #63676b;
    stroke-width: 1;
  }}
  .cell.clue {{
    stroke: #111;
    stroke-width: 2.5;
  }}
  .cell.unvisited {{
    stroke-dasharray: 5 4;
  }}
  .cell.dim {{
    opacity: .24;
  }}
  .cell.current {{
    stroke: var(--accent);
    stroke-width: 4;
  }}
  .order {{
    font-size: 14px;
    fill: var(--muted);
    font-weight: 700;
  }}
  .score {{
    font-size: 18px;
    fill: var(--ink);
    text-anchor: middle;
    font-weight: 720;
  }}
  .height {{
    font-size: 13px;
    fill: var(--blue);
    text-anchor: end;
    font-weight: 800;
  }}
  .miss {{
    font-size: 13px;
    fill: #777;
    text-anchor: middle;
    font-weight: 700;
  }}
  .neighbor {{
    font-size: 16px;
    fill: #8a4a18;
    text-anchor: middle;
    font-weight: 800;
  }}
  .path-line {{
    fill: none;
    stroke: var(--accent);
    stroke-width: 4;
    stroke-linecap: round;
    stroke-linejoin: round;
    opacity: .84;
  }}
  .path-dot {{
    fill: white;
    stroke: var(--accent);
    stroke-width: 3;
  }}
  .path-dot.future {{
    opacity: .12;
  }}
  .controls {{
    background: white;
    border: 1px solid #ddd8cc;
    border-radius: 8px;
    padding: 14px;
  }}
  .metric {{
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 8px;
    padding: 8px 0;
    border-bottom: 1px solid #eee8dc;
    font-size: 14px;
  }}
  .metric:last-child {{ border-bottom: 0; }}
  .metric b {{ font-size: 16px; }}
  label {{
    display: block;
    margin-top: 14px;
    color: var(--muted);
    font-size: 13px;
    font-weight: 700;
  }}
  input[type="range"] {{ width: 100%; margin: 8px 0 10px; }}
  button {{
    width: 100%;
    height: 38px;
    border: 1px solid #bbb3a3;
    border-radius: 6px;
    background: #f7f4ed;
    color: var(--ink);
    font-weight: 750;
    cursor: pointer;
  }}
  .legend {{
    margin-top: 12px;
    display: grid;
    gap: 8px;
    color: var(--muted);
    font-size: 13px;
  }}
  .key {{
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .swatch {{
    width: 18px;
    height: 18px;
    border: 1px solid #777;
    border-radius: 3px;
    background: #f3f3f0;
  }}
  .swatch.path {{ border: 3px solid var(--accent); background: white; }}
  .swatch.tower {{ color: var(--blue); font-weight: 800; text-align: center; line-height: 16px; }}
  @media (max-width: 860px) {{
    .layout {{ grid-template-columns: 1fr; }}
    .controls {{ max-width: none; }}
  }}
</style>
</head>
<body>
<main>
  <h1>Knight Moves 7 Solver</h1>
  <p class="summary">K = 7, path length = {len(path) - 1} moves, final answer = {answer}</p>
  <div class="layout">
    <div class="board-wrap">
      <svg viewBox="0 0 {width} {height}" aria-label="Solved knight path board">
        <g id="cells">
          {"".join(rects)}
        </g>
        <polyline id="pathLine" class="path-line" points="{escape(poly_points)}" />
        <g id="dots">
          {"".join(point_nodes)}
        </g>
        <g id="labels">
          {"".join(labels)}
        </g>
      </svg>
    </div>
    <aside class="controls">
      <div class="metric"><span>Move</span><b id="moveNum">54</b></div>
      <div class="metric"><span>Score</span><b id="scoreNum">{path[-1].score}</b></div>
      <div class="metric"><span>Height</span><b id="heightNum">{path[-1].height}</b></div>
      <div class="metric"><span>Position</span><b id="posNum">{path[-1].pos}</b></div>
      <label for="step">Step through the path</label>
      <input id="step" type="range" min="0" max="{len(path) - 1}" value="{len(path) - 1}" />
      <button id="play" type="button">Play</button>
      <div class="legend">
        <div class="key"><span class="swatch path"></span><span>red path is the reconstructed move order</span></div>
        <div class="key"><span class="swatch tower">h2</span><span>h2 means the tower is on that visited square</span></div>
        <div class="key"><span class="swatch"></span><span>gray cells are unvisited; their +value is the neighbor sum</span></div>
      </div>
    </aside>
  </div>
</main>
<script>
const path = {[
    {"move": s.move, "row": s.pos[0], "col": s.pos[1], "height": s.height, "score": s.score}
    for s in path
]};
const slider = document.getElementById("step");
const play = document.getElementById("play");
const line = document.getElementById("pathLine");
const fullLength = line.getTotalLength();
let timer = null;
line.style.strokeDasharray = fullLength;

function setStep(step) {{
  step = Number(step);
  const current = path[step];
  slider.value = step;
  document.getElementById("moveNum").textContent = current.move;
  document.getElementById("scoreNum").textContent = current.score;
  document.getElementById("heightNum").textContent = current.height;
  document.getElementById("posNum").textContent = `(${{current.row}}, ${{current.col}})`;
  line.style.strokeDashoffset = fullLength * (1 - step / (path.length - 1));

  document.querySelectorAll(".cell").forEach(cell => {{
    const cellStep = Number(cell.dataset.step);
    cell.classList.toggle("dim", cellStep > step);
    cell.classList.toggle("current", cellStep === step);
  }});
  document.querySelectorAll(".path-dot").forEach(dot => {{
    dot.classList.toggle("future", Number(dot.dataset.step) > step);
  }});
}}

slider.addEventListener("input", () => setStep(slider.value));
play.addEventListener("click", () => {{
  if (timer) {{
    clearInterval(timer);
    timer = null;
    play.textContent = "Play";
    return;
  }}
  if (Number(slider.value) >= path.length - 1) setStep(0);
  play.textContent = "Pause";
  timer = setInterval(() => {{
    const next = Number(slider.value) + 1;
    setStep(next);
    if (next >= path.length - 1) {{
      clearInterval(timer);
      timer = null;
      play.textContent = "Play";
    }}
  }}, 220);
}});

setStep(slider.value);
</script>
</body>
</html>
"""
    OUT.write_text(html, encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
