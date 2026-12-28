// Plays a lesson's walkthrough.html: timing, captions, poster and playing by itself.
//
// The page loads this file last, after it has defined two things:
//
//   POSTER   the words on the still picture: { lesson, title, line }
//   SCENES   the script of the video: the scenes in order, each with
//              id        the id of its element, which has the class "scene"
//              step      optional: which label at the top right lights up, counting from 1
//              captions  a list of { show, say, seconds }: the text to show, the words to say,
//                        and how long it stays on screen. The recorder checks that the words fit.
//
// render(t) draws the picture at second t, so every frame can be reproduced.
// Elements in a scene are timed against its captions:
//
//   data-in="1:0.5"    fade in 0.5 s after caption 1 of this scene starts (captions count from 0)
//   data-out="2:0"     fade out when caption 2 starts
//   data-dim="2:0"     fade to nearly invisible
//   data-on="1:0.5"    get the class "on" (used for highlights)
//   data-until="2:0"   lose the class "on" again
//   data-from="-40"    start 40 px higher and slide into place at the data-move time
//   data-move="1:0"

// Add the parts that look the same in every lesson.
document.body.insertAdjacentHTML("beforeend", `
  <div id="poster">
    <div class="lesson">${POSTER.lesson}</div>
    <div class="title">${POSTER.title}</div>
    <svg width="220" height="220" viewBox="0 0 220 220"><circle cx="110" cy="110" r="106" fill="#fff"/><path d="M84 60 L164 110 L84 160 Z" fill="#0b7a63"/></svg>
    <div class="line">${POSTER.line}</div>
    <div class="length"></div>
  </div>
  <div id="caption"><span></span></div>`);

// Work out when every scene and caption starts.
let clock = 0;
for (const scene of SCENES) {
  scene.start = clock;
  scene.cues = scene.captions.map(({ seconds }) => { const at = clock - scene.start; clock += seconds; return at; });
  scene.end = clock;
  scene.element = document.getElementById(scene.id);
  scene.timed = [...scene.element.querySelectorAll("[data-in],[data-out],[data-dim],[data-on],[data-move]")];
}
const DURATION = clock;
const FADE = 0.4;
const fade = (now, start, length = FADE) => Math.min(1, Math.max(0, (now - start) / length));
const smooth = (x) => x * x * (3 - 2 * x);
const captionText = document.querySelector("#caption span");

// Draw second t. Returns a text that describes the picture: same text, same picture.
function render(t) {
  let picture = "";
  t = Math.min(Math.max(t, 0), DURATION);
  for (const scene of SCENES) {
    const last = scene.end === DURATION;
    const active = t >= scene.start && (t < scene.end || last);
    scene.element.style.display = active ? "block" : "none";
    if (!active) continue;

    const now = t - scene.start;
    const at = (cue) => { const [index, offset] = cue.split(":").map(Number); return scene.cues[index] + offset; };
    const fadeIn = scene.start === 0 ? 1 : fade(now, 0);
    const fadeOut = last ? 1 : 1 - fade(t, scene.end - FADE);
    scene.element.style.opacity = Math.min(fadeIn, fadeOut).toFixed(2);
    picture += scene.id + scene.element.style.opacity;

    for (const element of scene.timed) {
      const data = element.dataset;
      let opacity = 1;
      if (data.in) opacity *= fade(now, at(data.in));
      if (data.out) opacity *= 1 - fade(now, at(data.out));
      if (data.dim) opacity *= 1 - 0.88 * fade(now, at(data.dim));
      element.style.opacity = opacity.toFixed(2);
      if (data.on) element.classList.toggle("on", now >= at(data.on) && !(data.until && now >= at(data.until)));
      if (data.move) element.style.transform = `translateY(${(data.from * (1 - smooth(fade(now, at(data.move), 1)))).toFixed(1)}px)`;
      picture += [element.style.opacity, element.classList.contains("on"), element.style.transform];
    }

    const index = scene.cues.findLastIndex((cue) => now >= cue);
    const begins = scene.cues[index];
    captionText.textContent = scene.captions[index].show;
    captionText.style.opacity = t < FADE ? 1 : fade(now, begins, 0.25).toFixed(2);
    picture += index + captionText.style.opacity;
    document.querySelectorAll("#steps span").forEach((step, i) => step.classList.toggle("on", i + 1 === scene.step));
  }
  return picture;
}

function showPoster() {
  document.querySelector("#poster .length").textContent = `With voice and captions. About ${Math.round(DURATION / 30) / 2} minutes.`;
  document.getElementById("poster").style.display = "block";
  document.getElementById("caption").style.display = "none";
}

// Play by itself for a person. The recorder adds "?record" and calls render(t) instead.
render(0);
if (!location.search.includes("record")) {
  let time = 0, before = performance.now(), paused = false;
  addEventListener("keydown", (event) => { if (event.key === " ") paused = !paused; });
  requestAnimationFrame(function tick(now) {
    if (!paused) render(time = (time + (now - before) / 1000) % DURATION);
    before = now;
    requestAnimationFrame(tick);
  });
}
