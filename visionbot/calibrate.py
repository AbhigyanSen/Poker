"""One-time, offline: build card corner templates.

Draws all 52 cards (both sizes, two sub-pixel offsets) with the game's own
card style and saves the top-left corners. Like printing a training set:
this is the only place that looks at page structure. The bot itself never does.
"""

import os

import cv2

from .cards import ALL_CODES, CROPS, TEMPLATE_DIR
from .eye import png_to_bgr

PHASES = (0, 0.5)  # sub-pixel shifts, because live cards sit at fractional positions

_JS = """([codes, sizes, phases]) => {
  document.querySelectorAll('.overlay').forEach(e => e.hidden = true);
  const st = document.createElement('style');
  st.textContent = '*{animation:none!important;transition:none!important}';
  document.head.appendChild(st);
  const box = document.createElement('div');
  box.id = 'calib';
  box.style.cssText = 'position:fixed;left:0;top:0;z-index:999;display:flex;flex-wrap:wrap;' +
                      'gap:12px;padding:12px;width:1560px;background:#1b4d35';
  let html = '';
  for (const size of sizes) for (const ph of phases) for (const c of codes)
    html += `<div style="transform:translate(${ph}px,${ph}px)">${cardHTML(c, size)}</div>`;
  box.innerHTML = html;
  document.body.appendChild(box);
  return [...box.querySelectorAll('.card')].map(e => {
    const r = e.getBoundingClientRect(); return [r.x, r.y];
  });
}"""


def calibrate(page, base_url: str, out_dir: str = TEMPLATE_DIR) -> int:
    old = page.viewport_size
    page.set_viewport_size({"width": 1600, "height": 1300})
    page.goto(base_url.rstrip("/") + "/")
    page.wait_for_function("typeof cardHTML === 'function'")
    sizes = list(CROPS)
    rects = page.evaluate(_JS, [ALL_CODES, sizes, list(PHASES)])
    page.wait_for_timeout(300)
    shot = png_to_bgr(page.screenshot())

    os.makedirs(out_dir, exist_ok=True)
    k = 0
    for size in sizes:
        x0, y0, x1, y1 = CROPS[size]
        for p in range(len(PHASES)):
            for code in ALL_CODES:
                rx, ry = rects[k]
                k += 1
                X, Y = int(rx), int(ry)
                cv2.imwrite(os.path.join(out_dir, f"{size}_{code}_{p}.png"),
                            shot[Y + y0:Y + y1, X + x0:X + x1])
    if old:
        page.set_viewport_size(old)
    return k