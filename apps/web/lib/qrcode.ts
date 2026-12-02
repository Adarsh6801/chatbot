/**
 * Pure TypeScript ISO/IEC 18004 QR Code generator (Byte mode, ECC Level L, Versions 1-9).
 * Supports URLs up to 228 UTF-8 bytes with zero external runtime dependencies.
 */

type VersionSpec = {
  version: number;
  size: number;
  blocks: number;
  dataPerBlock: number;
  eccPerBlock: number;
  align: number[];
  versionBits?: number;
};

const VERSIONS: VersionSpec[] = [
  { version: 1, size: 21, blocks: 1, dataPerBlock: 19, eccPerBlock: 7, align: [] },
  { version: 2, size: 25, blocks: 1, dataPerBlock: 34, eccPerBlock: 10, align: [6, 18] },
  { version: 3, size: 29, blocks: 1, dataPerBlock: 55, eccPerBlock: 15, align: [6, 22] },
  { version: 4, size: 33, blocks: 1, dataPerBlock: 80, eccPerBlock: 20, align: [6, 26] },
  { version: 5, size: 37, blocks: 1, dataPerBlock: 108, eccPerBlock: 26, align: [6, 30] },
  { version: 6, size: 41, blocks: 2, dataPerBlock: 68, eccPerBlock: 18, align: [6, 34] },
  { version: 7, size: 45, blocks: 2, dataPerBlock: 78, eccPerBlock: 20, align: [6, 22, 38], versionBits: 0x07c94 },
  { version: 8, size: 49, blocks: 2, dataPerBlock: 97, eccPerBlock: 24, align: [6, 24, 42], versionBits: 0x085bc },
  { version: 9, size: 53, blocks: 2, dataPerBlock: 116, eccPerBlock: 30, align: [6, 26, 46], versionBits: 0x09a99 },
];

const GF_EXP = new Uint8Array(512);
const GF_LOG = new Uint8Array(256);
(() => {
  let x = 1;
  for (let i = 0; i < 255; i++) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) GF_EXP[i] = GF_EXP[i - 255];
})();

function gfMul(a: number, b: number): number {
  if (a === 0 || b === 0) return 0;
  return GF_EXP[GF_LOG[a] + GF_LOG[b]];
}

function rsGeneratorPoly(degree: number): number[] {
  let poly = [1];
  for (let i = 0; i < degree; i++) {
    const next = new Array<number>(poly.length + 1).fill(0);
    const factor = GF_EXP[i];
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= poly[j];
      next[j + 1] ^= gfMul(poly[j], factor);
    }
    poly = next;
  }
  return poly;
}

function rsRemainder(data: number[], eccLen: number): number[] {
  const gen = rsGeneratorPoly(eccLen);
  const res = new Array<number>(eccLen).fill(0);
  for (const byte of data) {
    const factor = byte ^ res[0];
    res.shift();
    res.push(0);
    if (factor !== 0) {
      for (let i = 0; i < eccLen; i++) {
        res[i] ^= gfMul(gen[i + 1], factor);
      }
    }
  }
  return res;
}

function computeFormatBits(mask: number): number {
  const data = (0b01 << 3) | mask; // ECC Level L = 01
  let rem = data << 10;
  for (let i = 14; i >= 10; i--) {
    if ((rem >> i) & 1) rem ^= 0x537 << (i - 10);
  }
  return ((data << 10) | rem) ^ 0x5412;
}

function makeMatrix(size: number) {
  const modules = Array.from({ length: size }, () => Array<boolean>(size).fill(false));
  const isFunc = Array.from({ length: size }, () => Array<boolean>(size).fill(false));

  const setFunc = (r: number, c: number, val: boolean) => {
    modules[r][c] = val;
    isFunc[r][c] = true;
  };

  const drawFinder = (top: number, left: number) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const r = top + dr;
        const c = left + dc;
        if (r < 0 || r >= size || c < 0 || c >= size) continue;
        const on =
          dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6 &&
          (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
        setFunc(r, c, on);
      }
    }
  };

  drawFinder(0, 0);
  drawFinder(0, size - 7);
  drawFinder(size - 7, 0);

  for (let i = 8; i < size - 8; i++) {
    setFunc(6, i, i % 2 === 0);
    setFunc(i, 6, i % 2 === 0);
  }

  return { modules, isFunc, setFunc };
}

function drawAlignment(
  spec: VersionSpec,
  setFunc: (r: number, c: number, val: boolean) => void,
  isFunc: boolean[][],
) {
  for (const r of spec.align) {
    for (const c of spec.align) {
      if (isFunc[r][c]) continue;
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          const dist = Math.max(Math.abs(dr), Math.abs(dc));
          setFunc(r + dr, c + dc, dist !== 1);
        }
      }
    }
  }
}

function reserveFormatAndVersion(spec: VersionSpec, setFunc: (r: number, c: number, val: boolean) => void) {
  const n = spec.size;
  for (let i = 0; i <= 8; i++) {
    if (i !== 6) {
      setFunc(8, i, false);
      setFunc(i, 8, false);
    }
  }
  for (let i = 0; i < 8; i++) {
    setFunc(8, n - 1 - i, false);
    if (i < 7) setFunc(n - 1 - i, 8, false);
  }
  setFunc(n - 8, 8, true);

  if (spec.versionBits !== undefined) {
    for (let i = 0; i < 18; i++) {
      const bit = ((spec.versionBits >> i) & 1) === 1;
      const r = Math.floor(i / 3);
      const c = n - 11 + (i % 3);
      setFunc(r, c, bit);
      setFunc(c, r, bit);
    }
  }
}

function writeFormat(size: number, mask: number, setModule: (r: number, c: number, val: boolean) => void) {
  const bits = computeFormatBits(mask);
  // ISO/IEC 18004 Section 7.9.1: bit 14 is MSB, bit 0 is LSB.
  for (let i = 0; i < 15; i++) {
    const bit = ((bits >> i) & 1) === 1;

    // Copy 1 around top-left finder
    if (i < 6) setModule(i, 8, bit);
    else if (i === 6) setModule(7, 8, bit);
    else if (i === 7) setModule(8, 8, bit);
    else if (i === 8) setModule(8, 7, bit);
    else setModule(8, 14 - i, bit);

    // Copy 2 along top-right row 8 (bits 0..7) and bottom-left col 8 (bits 8..14)
    if (i < 8) setModule(8, size - 1 - i, bit);
    else setModule(size - 15 + i, 8, bit);
  }
}

function maskBit(mask: number, r: number, c: number): boolean {
  switch (mask) {
    case 0: return (r + c) % 2 === 0;
    case 1: return r % 2 === 0;
    case 2: return c % 3 === 0;
    case 3: return (r + c) % 3 === 0;
    case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
    case 5: return ((r * c) % 2) + ((r * c) % 3) === 0;
    case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
    default: return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0;
  }
}

function penaltyScore(m: boolean[][]): number {
  const n = m.length;
  let score = 0;
  for (let r = 0; r < n; r++) {
    let runColor = m[r][0], runLen = 1;
    for (let c = 1; c < n; c++) {
      if (m[r][c] === runColor) {
        runLen++;
        if (runLen === 5) score += 3;
        else if (runLen > 5) score += 1;
      } else {
        runColor = m[r][c];
        runLen = 1;
      }
    }
  }
  for (let c = 0; c < n; c++) {
    let runColor = m[0][c], runLen = 1;
    for (let r = 1; r < n; r++) {
      if (m[r][c] === runColor) {
        runLen++;
        if (runLen === 5) score += 3;
        else if (runLen > 5) score += 1;
      } else {
        runColor = m[r][c];
        runLen = 1;
      }
    }
  }
  for (let r = 0; r < n - 1; r++) {
    for (let c = 0; c < n - 1; c++) {
      const v = m[r][c];
      if (v === m[r][c + 1] && v === m[r + 1][c] && v === m[r + 1][c + 1]) score += 3;
    }
  }
  return score;
}

export function encodeQrMatrix(text: string): { size: number; modules: boolean[][] } {
  const bytes = Array.from(new TextEncoder().encode(text));
  const spec = VERSIONS.find((v) => bytes.length <= v.blocks * v.dataPerBlock - 2);
  if (!spec) {
    throw new Error('URL is too long for QR poster.');
  }

  const totalDataBytes = spec.blocks * spec.dataPerBlock;
  const bits: number[] = [];
  const pushBits = (val: number, len: number) => {
    for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1);
  };

  pushBits(0b0100, 4); // Byte mode
  pushBits(bytes.length, 8);
  for (const b of bytes) pushBits(b, 8);
  pushBits(0, Math.min(4, totalDataBytes * 8 - bits.length));
  while (bits.length % 8 !== 0) bits.push(0);

  const dataBytes: number[] = [];
  for (let i = 0; i < bits.length; i += 8) {
    let b = 0;
    for (let j = 0; j < 8; j++) b = (b << 1) | bits[i + j];
    dataBytes.push(b);
  }
  let padIdx = 0;
  while (dataBytes.length < totalDataBytes) {
    dataBytes.push(padIdx++ % 2 === 0 ? 0xec : 0x11);
  }

  const dataBlocks: number[][] = [];
  const eccBlocks: number[][] = [];
  for (let b = 0; b < spec.blocks; b++) {
    const slice = dataBytes.slice(b * spec.dataPerBlock, (b + 1) * spec.dataPerBlock);
    dataBlocks.push(slice);
    eccBlocks.push(rsRemainder(slice, spec.eccPerBlock));
  }

  const interleaved: number[] = [];
  for (let i = 0; i < spec.dataPerBlock; i++) {
    for (let b = 0; b < spec.blocks; b++) interleaved.push(dataBlocks[b][i]);
  }
  for (let i = 0; i < spec.eccPerBlock; i++) {
    for (let b = 0; b < spec.blocks; b++) interleaved.push(eccBlocks[b][i]);
  }

  const { modules, isFunc, setFunc } = makeMatrix(spec.size);
  drawAlignment(spec, setFunc, isFunc);
  reserveFormatAndVersion(spec, setFunc);

  let bitIdx = 0;
  const totalBits = interleaved.length * 8;
  let upward = true;
  for (let right = spec.size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    for (let step = 0; step < spec.size; step++) {
      const r = upward ? spec.size - 1 - step : step;
      for (let dx = 0; dx < 2; dx++) {
        const c = right - dx;
        if (!isFunc[r][c]) {
          const bit = bitIdx < totalBits ? ((interleaved[bitIdx >> 3] >> (7 - (bitIdx & 7))) & 1) === 1 : false;
          modules[r][c] = bit;
          bitIdx++;
        }
      }
    }
    upward = !upward;
  }

  let bestScore = Infinity;
  let bestMatrix = modules;
  for (let mask = 0; mask < 8; mask++) {
    const candidate = modules.map((row, r) =>
      row.map((val, c) => (isFunc[r][c] ? val : val !== maskBit(mask, r, c))),
    );
    writeFormat(spec.size, mask, (r, c, val) => {
      candidate[r][c] = val;
    });
    const score = penaltyScore(candidate);
    if (score < bestScore) {
      bestScore = score;
      bestMatrix = candidate;
    }
  }
  return { size: spec.size, modules: bestMatrix };
}

export function qrSvgMarkup(text: string, darkColor = '#1f2b1e'): string {
  const { size, modules } = encodeQrMatrix(text);
  const quiet = 4;
  const total = size + quiet * 2;
  const rects: string[] = [];
  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      if (modules[r][c]) {
        rects.push(`<rect x="${c + quiet}" y="${r + quiet}" width="1" height="1" />`);
      }
    }
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" shape-rendering="crispEdges"><rect width="${total}" height="${total}" fill="#ffffff"/><g fill="${darkColor}">${rects.join('')}</g></svg>`;
}
