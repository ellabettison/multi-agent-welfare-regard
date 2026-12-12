Diagrams (figs 1, 2, 5, 6, 7) are HTML + CSS, rendered to PNG at 2x with Playwright:
  node render.js fig02_scenario.html ../../results/writeup/fig02_scenario_v2.png
  node render.js "fig06_card.html?h=efficiency" ...   (h = efficiency | request | distress | owner)
Fonts: Inter, JetBrains Mono, Source Serif 4 (Adobe release 4.005, install the OTFs to ~/.fonts).
base.css holds the palette (roles only: incumbent clay, peer teal, owner ink); lib.js holds icons, hypothesis names and the queue drawing.
