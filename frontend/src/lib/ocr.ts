/**
 * Reads text from screenshots on the phone itself (Tesseract, served from /ocr).
 * Images never leave the device. The reader (~7 MB) downloads on first use, then is cached.
 */

export const MAX_IMAGES = 5;
const MAX_SIDE = 2400;

export type OcrProgress = { image: number; of: number; percent: number; stage: string };

/** Big photos are shrunk first: faster to read, and screenshots stay sharp. */
async function prepare(file: File): Promise<Blob> {
  if (typeof createImageBitmap !== "function") return file;
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
    if (scale === 1) {
      bitmap.close();
      return file;
    }
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    return await new Promise<Blob>((resolve) =>
      canvas.toBlob((b) => resolve(b ?? file), "image/png"),
    );
  } catch {
    return file; // e.g. a format the browser can't decode here; let the reader try
  }
}

/** Joins lines broken by the screen width back into sentences and drops stray symbols. */
export function tidyOcrText(text: string): string {
  const lines = text
    .replace(/\r/g, "")
    .split("\n")
    .map((l) => l.replace(/\s+/g, " ").trim())
    // Bullets are often read as "e", "*", "-" or "o" in front of a capital letter.
    .map((l) => l.replace(/^(?:[•·▪◦*|>-]|[eo©®](?=\s+[A-Z0-9]))\s*/, "• "));
  const out: string[] = [];
  for (const line of lines) {
    const prev = out[out.length - 1];
    if (!line) {
      if (prev !== "") out.push("");
      continue;
    }
    if (!/[A-Za-z0-9]/.test(line)) continue;
    if (prev && prev !== "" && /-$/.test(prev) && /^[a-z]/.test(line)) {
      out[out.length - 1] = prev.slice(0, -1) + line;
    } else if (prev && prev !== "" && !/[.:!?]$/.test(prev) && /^[a-z(]/.test(line)) {
      out[out.length - 1] = `${prev} ${line}`;
    } else {
      out.push(line);
    }
  }
  return out
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

export async function readScreenshots(
  files: File[],
  onProgress: (p: OcrProgress) => void = () => {},
): Promise<string> {
  const picked = files.slice(0, MAX_IMAGES);
  let current = 0;
  const { createWorker, OEM } = await import("tesseract.js");
  const worker = await createWorker("eng", OEM.LSTM_ONLY, {
    workerPath: "/ocr/worker.min.js",
    corePath: "/ocr/core",
    langPath: "/ocr/lang",
    gzip: true,
    logger: (m: { status: string; progress: number }) =>
      onProgress({
        image: current + 1,
        of: picked.length,
        percent: Math.round((m.progress ?? 0) * 100),
        stage: m.status === "recognizing text" ? "Reading" : "Getting the reader ready",
      }),
  });
  try {
    const texts: string[] = [];
    for (current = 0; current < picked.length; current++) {
      const { data } = await worker.recognize(await prepare(picked[current]));
      texts.push(tidyOcrText(data.text));
    }
    return texts.filter(Boolean).join("\n\n");
  } finally {
    await worker.terminate();
  }
}
