// Turns a lesson's walkthrough.html into walkthrough.webm, with a spoken voice, and poster.png.
// All lessons share this program. Tell it which lesson to record:
//
//   node tools/video/record.mjs --folder lessons/02_proper_project/video
//
// It also needs these settings, as an argument or as an environment variable:
//
//   --playwright <folder of the playwright-core package>       or PLAYWRIGHT_CORE
//   --chromium   <Chromium or Chrome program>                  or CHROMIUM
//   --ffmpeg     <ffmpeg program with the libvpx-vp9 encoder>  or FFMPEG
//   --voice      <folder for the spoken lines>                 or VOICE_FOLDER
//
// The voice folder holds one WAV file per caption: 01.wav, 02.wav and so on. Use a different
// folder for each lesson, and delete a file when its line changes, because files that exist are
// used as they are. Missing files are spoken by a free Windows voice (see speak.ps1). To use your
// own voice, record the lines yourself, save them under those names, and run this again.

import { spawn, spawnSync } from "node:child_process";
import { once } from "node:events";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parseArgs } from "node:util";

import { soundFile } from "./webm-sound.mjs";

const FRAMES_PER_SECOND = 12;
const PAUSE_BEFORE = 0.3; // silence before each spoken line, in seconds
const PAUSE_AFTER = 0.5; // silence after it, so that the lines do not run together
const toolsFolder = path.dirname(fileURLToPath(import.meta.url));

const text = { type: "string" };
const { values } = parseArgs({
  options: { folder: text, playwright: text, chromium: text, ffmpeg: text, voice: text },
});
if (!values.folder) throw new Error("Missing --folder. See the top of record.mjs.");
const folder = path.resolve(values.folder);
const tools = {
  playwright: values.playwright ?? process.env.PLAYWRIGHT_CORE,
  chromium: values.chromium ?? process.env.CHROMIUM,
  ffmpeg: values.ffmpeg ?? process.env.FFMPEG,
  voice: values.voice ?? process.env.VOICE_FOLDER,
};
for (const [name, location] of Object.entries(tools)) {
  if (!location) throw new Error(`Missing --${name}. See the top of record.mjs.`);
}

// --- Voice ------------------------------------------------------------------

// Make a WAV file for every line that does not have one yet.
function speakMissingLines(lines) {
  mkdirSync(tools.voice, { recursive: true });
  const missing = lines.filter((line) => !existsSync(line.file));
  if (missing.length === 0) return;
  if (process.platform !== "win32") throw new Error(`Please record ${missing[0].file} first.`);
  const list = path.join(tools.voice, "lines.json");
  writeFileSync(list, JSON.stringify(missing));
  const script = path.join(toolsFolder, "speak.ps1");
  const args = ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-Lines", list];
  const { status } = spawnSync("powershell", args, { stdio: "inherit" });
  if (status !== 0) throw new Error("Windows could not speak the lines.");
}

// Runs inside the browser: checks that every line fits, places them all on one sound track
// and compresses it.
async function mixVoice({ lines, duration, before, after }) {
  const sampleRate = 48000;
  const mixer = new OfflineAudioContext(1, Math.ceil(duration * sampleRate), sampleRate);
  const tooLong = [];
  for (const line of lines) {
    const bytes = Uint8Array.from(atob(line.sound), (letter) => letter.charCodeAt(0));
    const player = mixer.createBufferSource();
    player.buffer = await mixer.decodeAudioData(bytes.buffer);
    player.connect(mixer.destination);
    player.start(line.start + before);
    const needs = before + player.buffer.duration + after;
    if (needs > line.seconds) tooLong.push(`${needs.toFixed(2)} s for: ${line.say}`);
  }
  if (tooLong.length > 0) {
    throw new Error(`These lines need more time in walkthrough.html:\n${tooLong.join("\n")}`);
  }
  const samples = (await mixer.startRendering()).getChannelData(0);

  // Compress the track. Text is the only thing a page can hand back, so packets become text.
  const packets = [];
  let header, failure;
  const toText = (bytes) => btoa(String.fromCharCode(...bytes));
  const encoder = new AudioEncoder({
    output(packet, details) {
      const description = details?.decoderConfig?.description;
      if (description) header = toText(new Uint8Array(description.buffer ?? description));
      const bytes = new Uint8Array(packet.byteLength);
      packet.copyTo(bytes);
      packets.push({ time: Math.round(packet.timestamp / 1000), data: toText(bytes) });
    },
    error(problem) { failure = problem; },
  });
  encoder.configure({ codec: "opus", sampleRate, numberOfChannels: 1, bitrate: 96000 });
  for (let at = 0; at < samples.length; at += sampleRate) {
    const data = samples.slice(at, at + sampleRate); // one second at a time
    encoder.encode(new AudioData({
      format: "f32", sampleRate, numberOfFrames: data.length, numberOfChannels: 1,
      timestamp: (at / sampleRate) * 1e6, data,
    }));
  }
  await encoder.flush();
  if (failure) throw failure;
  return { packets, header, sampleRate, seconds: duration };
}

// --- Picture ----------------------------------------------------------------

// ffmpeg reads JPEG pictures from its input and writes the video.
function startEncoder(output) {
  const args = [
    "-y", "-loglevel", "error",
    "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", FRAMES_PER_SECOND, "-i", "pipe:0",
    "-vf", "scale=in_range=full:out_range=tv", "-pix_fmt", "yuv420p",
    // Constant quality (lower crf is sharper), tuned for screens full of text.
    "-c:v", "libvpx-vp9", "-crf", "18", "-b:v", "0", "-tune-content", "screen",
    "-cpu-used", "4", "-row-mt", "1", "-g", FRAMES_PER_SECOND * 10,
    output,
  ];
  return spawn(tools.ffmpeg, args.map(String), { stdio: ["pipe", "inherit", "inherit"] });
}

async function recordPicture(page, duration, output) {
  const frames = Math.round(duration * FRAMES_PER_SECOND);
  const encoder = startEncoder(output);
  const finished = once(encoder, "close");
  encoder.stdin.on("error", () => {}); // if ffmpeg stops early, the exit code below reports it
  let previous, picture;
  for (let frame = 0; frame < frames; frame++) {
    const current = await page.evaluate(`render(${frame / FRAMES_PER_SECOND})`);
    if (current !== previous) {
      picture = await page.screenshot({ type: "jpeg", quality: 97 });
      previous = current;
    } // else nothing moved, so the last picture is used again
    if (encoder.exitCode !== null) break;
    if (!encoder.stdin.write(picture)) await Promise.race([once(encoder.stdin, "drain"), finished]);
  }
  encoder.stdin.end();
  const [exitCode] = await finished;
  if (exitCode !== 0) throw new Error(`ffmpeg stopped with code ${exitCode}`);
}

// --- Put it together --------------------------------------------------------

const { chromium } = createRequire(import.meta.url)(path.resolve(tools.playwright));
const browser = await chromium.launch({ executablePath: tools.chromium });
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto(`${pathToFileURL(path.join(folder, "walkthrough.html"))}?record`);
  const duration = await page.evaluate("DURATION");

  // Read what to say, and when, from the page, so that the script lives in one place.
  const lines = await page.evaluate(`SCENES.flatMap((scene) => scene.captions.map((caption, i) =>
    ({ say: caption.say, seconds: caption.seconds, start: scene.start + scene.cues[i] })))`);
  lines.forEach((line, i) => {
    line.text = line.say;
    line.file = path.resolve(tools.voice, `${String(i + 1).padStart(2, "0")}.wav`);
  });
  speakMissingLines(lines);
  for (const line of lines) line.sound = readFileSync(line.file).toString("base64");

  // Make the sound first: it takes seconds, and stops early if a line does not fit.
  const soundPath = path.join(tools.voice, "voice.webm");
  const picturePath = path.join(tools.voice, "picture.webm");
  const details = { lines, duration, before: PAUSE_BEFORE, after: PAUSE_AFTER };
  const sound = await page.evaluate(mixVoice, details);
  sound.header = Buffer.from(sound.header, "base64");
  for (const packet of sound.packets) packet.data = Buffer.from(packet.data, "base64");
  writeFileSync(soundPath, soundFile(sound));
  await recordPicture(page, duration, picturePath);

  // Join both without changing either.
  const join = ["-y", "-loglevel", "error", "-i", picturePath, "-i", soundPath,
    "-map", "0:v", "-map", "1:a", "-c", "copy", path.join(folder, "walkthrough.webm")];
  if (spawnSync(tools.ffmpeg, join, { stdio: "inherit" }).status !== 0) {
    throw new Error("ffmpeg could not join the sound and the picture.");
  }
  rmSync(soundPath);
  rmSync(picturePath);

  await page.evaluate("showPoster()");
  await page.screenshot({ path: path.join(folder, "poster.png") });
  console.log(`Done: ${duration} seconds, ${lines.length} spoken lines`);
} finally {
  await browser.close();
}
