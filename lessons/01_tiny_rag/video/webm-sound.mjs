// Writes compressed sound (Opus) into a small WebM file, so that ffmpeg can add it to the video.
//
// A WebM file is made of nested boxes. Every box is: a name, its length, its content.
// Only the few boxes that a sound track needs are written here.

const box = (name, ...content) => {
  const body = Buffer.concat(content.map((part) => (Buffer.isBuffer(part) ? part : number(part))));
  const length = Buffer.alloc(8);
  length.writeBigUInt64BE(BigInt(body.length));
  length[0] = 0x01; // says that the length itself takes 8 bytes
  return Buffer.concat([Buffer.from(name, "hex"), length, body]);
};

// A whole number, using as few bytes as possible.
function number(value) {
  const hex = value.toString(16);
  return Buffer.from(hex.length % 2 ? `0${hex}` : hex, "hex");
}

function decimal(value) {
  const bytes = Buffer.alloc(8);
  bytes.writeDoubleBE(value);
  return bytes;
}

// packets: [{ time: milliseconds, data: Buffer }], header: the Opus header from the encoder
export function soundFile({ packets, header, sampleRate, seconds }) {
  const start = box("1a45dfa3", // file type
    box("4286", 1), box("42f7", 1), box("42f2", 4), box("42f3", 8),
    box("4282", Buffer.from("webm")), box("4287", 4), box("4285", 2));
  const info = box("1549a966", // times are in milliseconds
    box("2ad7b1", 1_000_000), box("4489", decimal(seconds * 1000)),
    box("4d80", Buffer.from("record.mjs")), box("5741", Buffer.from("record.mjs")));
  const skip = header.readUInt16LE(10); // samples the player must drop at the start
  const track = box("1654ae6b", box("ae",
    box("d7", 1), box("73c5", 1), box("83", 2), box("86", Buffer.from("A_OPUS")),
    box("63a2", header), box("56aa", Math.round((skip / 48000) * 1e9)), box("56bb", 80_000_000),
    box("e1", box("b5", decimal(sampleRate)), box("9f", 1))));

  // Sound is stored in groups of at most 5 seconds, each with its own start time.
  const groups = [];
  for (const packet of packets) {
    if (groups.length === 0 || packet.time - groups.at(-1).time >= 5000) {
      groups.push({ time: packet.time, blocks: [] });
    }
    const group = groups.at(-1);
    const head = Buffer.from([0x81, 0, 0, 0x80]); // track 1, time in the group, can start here
    head.writeInt16BE(packet.time - group.time, 1);
    group.blocks.push(box("a3", head, packet.data));
  }
  const clusters = groups.map((group) => box("1f43b675", box("e7", group.time), ...group.blocks));
  return Buffer.concat([start, box("18538067", info, track, ...clusters)]);
}
