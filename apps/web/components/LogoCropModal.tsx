"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  FlipHorizontal2,
  Maximize2,
  Minimize2,
  RotateCcw,
  RotateCw,
  Scissors,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

type Bounds = { sx: number; sy: number; sw: number; sh: number };
type BgMode = "transparent" | "white" | "accent";
export type CropVariant = "logo" | "launcher";

const CROP_STAGE_SIZE = 280;
const PREVIEW_AVATAR_SIZE = 44;
const LAUNCHER_PREVIEW_SIZE = 54;
const OUTPUT_SIZE = 512;

/** Detect non-background bounding box so icons or logos with wide padding can be trimmed cleanly. */
function detectTrimBounds(img: HTMLImageElement): Bounds {
  const sw = img.naturalWidth;
  const sh = img.naturalHeight;
  const fallback = { sx: 0, sy: 0, sw, sh };
  if (!sw || !sh || sw * sh > 4096 * 4096) return fallback;

  const canvas = document.createElement("canvas");
  canvas.width = sw;
  canvas.height = sh;
  const ctx = canvas.getContext("2d");
  if (!ctx) return fallback;
  ctx.drawImage(img, 0, 0);

  let data: Uint8ClampedArray;
  try {
    data = ctx.getImageData(0, 0, sw, sh).data;
  } catch {
    return fallback;
  }

  const cornerAlpha = data[3];
  const r0 = data[0];
  const g0 = data[1];
  const b0 = data[2];
  const isBg = (idx: number) => {
    const a = data[idx + 3];
    if (cornerAlpha < 20) return a < 20;
    if (a < 20) return true;
    return Math.abs(data[idx] - r0) + Math.abs(data[idx + 1] - g0) + Math.abs(data[idx + 2] - b0) < 36;
  };

  let minX = sw;
  let minY = sh;
  let maxX = -1;
  let maxY = -1;
  for (let y = 0; y < sh; y++) {
    for (let x = 0; x < sw; x++) {
      if (!isBg((y * sw + x) * 4)) {
        if (x < minX) minX = x;
        if (y < minY) minY = y;
        if (x > maxX) maxX = x;
        if (y > maxY) maxY = y;
      }
    }
  }
  if (maxX <= minX || maxY <= minY) return fallback;

  const pad = Math.max(2, Math.round(Math.max(maxX - minX, maxY - minY) * 0.03));
  const sx = Math.max(0, minX - pad);
  const sy = Math.max(0, minY - pad);
  return {
    sx,
    sy,
    sw: Math.min(sw - sx, maxX - minX + 1 + pad * 2),
    sh: Math.min(sh - sy, maxY - minY + 1 + pad * 2),
  };
}

export default function LogoCropModal({
  file,
  variant = "logo",
  accentColor = "#d6ff63",
  uploading = false,
  error = "",
  onCancel,
  onConfirm,
}: {
  file: File;
  variant?: CropVariant;
  accentColor?: string;
  uploading?: boolean;
  error?: string;
  onCancel: () => void;
  onConfirm: (croppedBlob: Blob) => Promise<void> | void;
}) {
  const stageCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const squarePreviewRef = useRef<HTMLCanvasElement | null>(null);
  const circlePreviewRef = useRef<HTMLCanvasElement | null>(null);
  const dragRef = useRef<{ pointerId: number; startX: number; startY: number; origX: number; origY: number } | null>(null);

  const [img, setImg] = useState<HTMLImageElement | null>(null);
  const [loadError, setLoadError] = useState("");
  const [trimBounds, setTrimBounds] = useState<Bounds | null>(null);
  const [trimmed, setTrimmed] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [flipX, setFlipX] = useState(false);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [bgMode, setBgMode] = useState<BgMode>("transparent");
  const [circleClip, setCircleClip] = useState(variant === "launcher");
  const [processing, setProcessing] = useState(false);

  const isLauncher = variant === "launcher";
  const safeAccent = /^#[0-9a-f]{6}$/i.test(accentColor) ? accentColor : "#d6ff63";

  useEffect(() => {
    setCircleClip(variant === "launcher");
  }, [variant]);

  useEffect(() => {
    let active = true;
    const objectUrl = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => {
      if (!active) return;
      const detected = detectTrimBounds(image);
      const hasNoticeableMargins =
        detected.sw < image.naturalWidth * 0.92 || detected.sh < image.naturalHeight * 0.92;
      const initialBounds = hasNoticeableMargins
        ? detected
        : { sx: 0, sy: 0, sw: image.naturalWidth, sh: image.naturalHeight };
      const ratio = Math.max(initialBounds.sw / initialBounds.sh, initialBounds.sh / initialBounds.sw);
      const fitScale = Math.min(CROP_STAGE_SIZE / initialBounds.sw, CROP_STAGE_SIZE / initialBounds.sh);
      const fillScale = Math.max(CROP_STAGE_SIZE / initialBounds.sw, CROP_STAGE_SIZE / initialBounds.sh);
      const initialZoom = ratio <= 1.25 ? fillScale / fitScale : 1;

      setImg(image);
      setTrimBounds(detected);
      setTrimmed(hasNoticeableMargins);
      setZoom(Number(initialZoom.toFixed(3)));
      setRotation(0);
      setFlipX(false);
      setOffset({ x: 0, y: 0 });
      setLoadError("");
    };
    image.onerror = () => {
      if (!active) return;
      setLoadError("Could not read this image file. Choose a PNG, JPG, WEBP, or GIF image.");
    };
    image.src = objectUrl;
    return () => {
      active = false;
      URL.revokeObjectURL(objectUrl);
    };
  }, [file]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !uploading && !processing) onCancel();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onCancel, uploading, processing]);

  const activeBounds = useMemo<Bounds>(() => {
    if (!img) return { sx: 0, sy: 0, sw: 1, sh: 1 };
    if (trimmed && trimBounds) return trimBounds;
    return { sx: 0, sy: 0, sw: img.naturalWidth, sh: img.naturalHeight };
  }, [img, trimmed, trimBounds]);

  const fitScale = useMemo(
    () => Math.min(CROP_STAGE_SIZE / activeBounds.sw, CROP_STAGE_SIZE / activeBounds.sh),
    [activeBounds],
  );
  const fillZoom = useMemo(() => {
    const fillScale = Math.max(CROP_STAGE_SIZE / activeBounds.sw, CROP_STAGE_SIZE / activeBounds.sh);
    return Number((fillScale / fitScale).toFixed(3));
  }, [activeBounds, fitScale]);
  const maxZoom = Math.max(5, Number((fillZoom * 3.5).toFixed(2)));
  const minZoom = 0.5;

  const clampOffset = useCallback(
    (nextX: number, nextY: number, nextZoom: number) => {
      const span = Math.max(activeBounds.sw, activeBounds.sh) * fitScale * nextZoom;
      const limit = Math.max(CROP_STAGE_SIZE * 0.45, span * 0.55);
      return {
        x: Math.max(-limit, Math.min(limit, nextX)),
        y: Math.max(-limit, Math.min(limit, nextY)),
      };
    },
    [activeBounds, fitScale],
  );

  const drawCropped = useCallback(
    (canvas: HTMLCanvasElement | null, pixelSize: number, opts?: { clipToCircle?: boolean }) => {
      const clipToCircle = Boolean(opts?.clipToCircle);
      if (!canvas || !img) return;
      if (canvas.width !== pixelSize || canvas.height !== pixelSize) {
        canvas.width = pixelSize;
        canvas.height = pixelSize;
      }
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const factor = pixelSize / CROP_STAGE_SIZE;
      const pxScale = fitScale * zoom;
      const drawW = activeBounds.sw * pxScale * factor;
      const drawH = activeBounds.sh * pxScale * factor;
      const centerX = pixelSize / 2 + offset.x * factor;
      const centerY = pixelSize / 2 + offset.y * factor;

      ctx.clearRect(0, 0, pixelSize, pixelSize);
      ctx.save();
      if (clipToCircle) {
        ctx.beginPath();
        ctx.arc(pixelSize / 2, pixelSize / 2, pixelSize / 2, 0, Math.PI * 2);
        ctx.closePath();
        ctx.clip();
      }

      if (bgMode === "white") {
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, pixelSize, pixelSize);
      } else if (bgMode === "accent") {
        ctx.fillStyle = safeAccent;
        ctx.fillRect(0, 0, pixelSize, pixelSize);
      }

      ctx.translate(centerX, centerY);
      if (rotation) {
        ctx.rotate((rotation * Math.PI) / 180);
      }
      if (flipX) {
        ctx.scale(-1, 1);
      }
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(
        img,
        activeBounds.sx,
        activeBounds.sy,
        activeBounds.sw,
        activeBounds.sh,
        -drawW / 2,
        -drawH / 2,
        drawW,
        drawH,
      );
      ctx.restore();
    },
    [img, activeBounds, fitScale, zoom, rotation, flipX, offset, bgMode, safeAccent],
  );

  useEffect(() => {
    if (!img) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    drawCropped(stageCanvasRef.current, Math.round(CROP_STAGE_SIZE * dpr));
    const thumbSize = isLauncher ? LAUNCHER_PREVIEW_SIZE : PREVIEW_AVATAR_SIZE;
    drawCropped(squarePreviewRef.current, Math.round(thumbSize * dpr), { clipToCircle: isLauncher && circleClip });
    drawCropped(circlePreviewRef.current, Math.round(thumbSize * dpr), { clipToCircle: true });
  }, [img, drawCropped, isLauncher, circleClip]);

  function applyZoom(nextZoom: number) {
    const clampedZoom = Math.max(minZoom, Math.min(maxZoom, Number(nextZoom.toFixed(3))));
    setZoom(clampedZoom);
    setOffset((prev) => clampOffset(prev.x, prev.y, clampedZoom));
  }

  function resetFraming() {
    setZoom(fillZoom <= 1.25 ? fillZoom : 1);
    setRotation(0);
    setFlipX(false);
    setOffset({ x: 0, y: 0 });
  }

  function toggleTrim() {
    if (!img || !trimBounds) return;
    const nextTrimmed = !trimmed;
    const nextBounds = nextTrimmed
      ? trimBounds
      : { sx: 0, sy: 0, sw: img.naturalWidth, sh: img.naturalHeight };
    const nextFit = Math.min(CROP_STAGE_SIZE / nextBounds.sw, CROP_STAGE_SIZE / nextBounds.sh);
    const nextFill = Math.max(CROP_STAGE_SIZE / nextBounds.sw, CROP_STAGE_SIZE / nextBounds.sh);
    const ratio = Math.max(nextBounds.sw / nextBounds.sh, nextBounds.sh / nextBounds.sw);
    setTrimmed(nextTrimmed);
    setZoom(ratio <= 1.25 ? Number((nextFill / nextFit).toFixed(3)) : 1);
    setOffset({ x: 0, y: 0 });
  }

  async function handleConfirm() {
    if (!img || processing || uploading) return;
    setProcessing(true);
    try {
      const out = document.createElement("canvas");
      drawCropped(out, OUTPUT_SIZE, { clipToCircle: isLauncher && circleClip });
      const blob = await new Promise<Blob>((resolve, reject) => {
        out.toBlob(
          (result) => (result ? resolve(result) : reject(new Error("Could not create the cropped PNG image."))),
          "image/png",
        );
      });
      await onConfirm(blob);
    } finally {
      setProcessing(false);
    }
  }

  const busy = uploading || processing;
  const canTrim =
    Boolean(img && trimBounds) &&
    (trimBounds!.sw < img!.naturalWidth * 0.98 || trimBounds!.sh < img!.naturalHeight * 0.98);

  return (
    <div
      className="app-dialog-backdrop logo-crop-backdrop"
      role="presentation"
      onClick={() => {
        if (!busy) onCancel();
      }}
    >
      <section
        className="app-dialog logo-crop-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="logo-crop-title"
        onClick={(event) => event.stopPropagation()}
      >
        <button
          type="button"
          className="app-dialog-close"
          onClick={onCancel}
          disabled={busy}
          aria-label="Close image cropper"
        >
          <X size={17} />
        </button>

        <div className="logo-crop-header">
          <div>
            <span className="eyebrow">{isLauncher ? "CHAT LAUNCHER ICON" : "AGENT LOGO"}</span>
            <h2 id="logo-crop-title">{isLauncher ? "Crop & frame launcher icon" : "Crop & frame your logo"}</h2>
            <p>
              {isLauncher
                ? "Drag, zoom, or rotate to fit perfectly inside the circular floating chat launcher button."
                : "Drag, zoom, or rotate to fit cleanly inside the 1:1 chat header avatar."}
            </p>
          </div>
        </div>

        {loadError ? (
          <div className="error" role="alert">
            {loadError}
          </div>
        ) : (
          <>
            <div className="logo-crop-workspace">
              <div
                className="logo-crop-stage"
                onPointerDown={(event) => {
                  if (!img || busy) return;
                  event.currentTarget.setPointerCapture(event.pointerId);
                  dragRef.current = {
                    pointerId: event.pointerId,
                    startX: event.clientX,
                    startY: event.clientY,
                    origX: offset.x,
                    origY: offset.y,
                  };
                }}
                onPointerMove={(event) => {
                  const drag = dragRef.current;
                  if (!drag || drag.pointerId !== event.pointerId) return;
                  const next = clampOffset(
                    drag.origX + (event.clientX - drag.startX),
                    drag.origY + (event.clientY - drag.startY),
                    zoom,
                  );
                  setOffset(next);
                }}
                onPointerUp={(event) => {
                  if (dragRef.current?.pointerId === event.pointerId) {
                    dragRef.current = null;
                  }
                }}
                onPointerCancel={() => {
                  dragRef.current = null;
                }}
                onWheel={(event) => {
                  if (!img || busy) return;
                  event.preventDefault();
                  const delta = event.deltaY < 0 ? 0.12 : -0.12;
                  applyZoom(zoom + delta);
                }}
              >
                <canvas ref={stageCanvasRef} className="logo-crop-canvas" />
                <div className="logo-crop-overlay" aria-hidden="true">
                  <div className="logo-crop-grid" />
                  <div className={`logo-crop-circle-guide${isLauncher && circleClip ? " is-masked" : ""}`} />
                </div>
              </div>

              <aside className="logo-crop-sidebar">
                <div className="logo-crop-previews">
                  <span>{isLauncher ? "FLOATING LAUNCHER PREVIEW" : "CHAT HEADER PREVIEW"}</span>
                  {isLauncher ? (
                    <div className="logo-crop-preview-row">
                      <div className="launcher-preview-chip-wrap">
                        <div className="launcher-preview-btn" style={{ background: safeAccent }}>
                          <canvas ref={circlePreviewRef} className="logo-crop-thumb circle is-launcher" />
                        </div>
                        <small>On widget bubble</small>
                      </div>
                      <div className="launcher-preview-chip-wrap">
                        <div className="launcher-preview-btn is-dark">
                          <canvas ref={squarePreviewRef} className={`logo-crop-thumb is-launcher ${circleClip ? "circle" : "rounded"}`} />
                        </div>
                        <small>Dark surface</small>
                      </div>
                    </div>
                  ) : (
                    <div className="logo-crop-preview-row">
                      <div>
                        <canvas ref={squarePreviewRef} className="logo-crop-thumb rounded" />
                        <small>Rounded</small>
                      </div>
                      <div>
                        <canvas ref={circlePreviewRef} className="logo-crop-thumb circle" />
                        <small>Circle</small>
                      </div>
                    </div>
                  )}
                </div>

                <div className="logo-crop-quick-actions">
                  <span>FRAMING &amp; ROTATE</span>
                  <div className="logo-crop-chip-group">
                    <button
                      type="button"
                      className="secondary"
                      disabled={busy || !img}
                      onClick={() => {
                        setZoom(1);
                        setOffset({ x: 0, y: 0 });
                      }}
                    >
                      <Minimize2 size={13} /> Fit
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      disabled={busy || !img}
                      onClick={() => {
                        setZoom(fillZoom);
                        setOffset({ x: 0, y: 0 });
                      }}
                    >
                      <Maximize2 size={13} /> Fill
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      disabled={busy || !img}
                      title="Rotate 90° left"
                      onClick={() => setRotation((r) => (r - 90 + 360) % 360)}
                    >
                      <RotateCcw size={13} /> -90°
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      disabled={busy || !img}
                      title="Rotate 90° right"
                      onClick={() => setRotation((r) => (r + 90) % 360)}
                    >
                      <RotateCw size={13} /> +90°
                    </button>
                    <button
                      type="button"
                      className={`secondary${flipX ? " active" : ""}`}
                      disabled={busy || !img}
                      onClick={() => setFlipX((v) => !v)}
                    >
                      <FlipHorizontal2 size={13} /> Flip
                    </button>
                    {canTrim && (
                      <button
                        type="button"
                        className={`secondary${trimmed ? " active" : ""}`}
                        disabled={busy || !img}
                        onClick={toggleTrim}
                      >
                        <Scissors size={13} /> {trimmed ? "Original" : "Trim margins"}
                      </button>
                    )}
                    <button
                      type="button"
                      className="secondary"
                      disabled={busy || !img}
                      onClick={resetFraming}
                    >
                      Reset
                    </button>
                  </div>
                </div>

                <div className="logo-crop-quick-actions">
                  <span>BACKGROUND {isLauncher ? "& SHAPE" : ""}</span>
                  <div className="logo-crop-chip-group">
                    <button
                      type="button"
                      className={`secondary${bgMode === "transparent" ? " active" : ""}`}
                      disabled={busy}
                      onClick={() => setBgMode("transparent")}
                    >
                      Transparent
                    </button>
                    <button
                      type="button"
                      className={`secondary${bgMode === "white" ? " active" : ""}`}
                      disabled={busy}
                      onClick={() => setBgMode("white")}
                    >
                      White
                    </button>
                    <button
                      type="button"
                      className={`secondary${bgMode === "accent" ? " active" : ""}`}
                      disabled={busy}
                      onClick={() => setBgMode("accent")}
                    >
                      <span className="crop-swatch-dot" style={{ background: safeAccent }} /> Accent
                    </button>
                    {isLauncher && (
                      <button
                        type="button"
                        className={`secondary${circleClip ? " active" : ""}`}
                        disabled={busy}
                        onClick={() => setCircleClip((v) => !v)}
                      >
                        Circle cutout
                      </button>
                    )}
                  </div>
                </div>
              </aside>
            </div>

            <div className="logo-crop-sliders">
              <div className="logo-crop-zoom-bar">
                <button
                  type="button"
                  className="icon-button"
                  aria-label="Zoom out"
                  disabled={busy || zoom <= minZoom}
                  onClick={() => applyZoom(zoom - 0.15)}
                >
                  <ZoomOut size={15} />
                </button>
                <input
                  type="range"
                  aria-label="Image zoom"
                  min={minZoom}
                  max={maxZoom}
                  step={0.02}
                  value={zoom}
                  disabled={busy || !img}
                  onChange={(event) => applyZoom(Number(event.target.value))}
                />
                <button
                  type="button"
                  className="icon-button"
                  aria-label="Zoom in"
                  disabled={busy || zoom >= maxZoom}
                  onClick={() => applyZoom(zoom + 0.15)}
                >
                  <ZoomIn size={15} />
                </button>
                <span className="logo-crop-zoom-value">{Math.round(zoom * 100)}%</span>
              </div>

              <div className="logo-crop-zoom-bar">
                <span className="logo-crop-slider-label">Angle</span>
                <input
                  type="range"
                  aria-label="Image rotation"
                  min={-180}
                  max={180}
                  step={1}
                  value={rotation > 180 ? rotation - 360 : rotation}
                  disabled={busy || !img}
                  onChange={(event) => setRotation(Number(event.target.value))}
                />
                <span className="logo-crop-zoom-value">{rotation > 180 ? rotation - 360 : rotation}°</span>
              </div>
            </div>
          </>
        )}

        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}

        <div className="app-dialog-actions">
          <button type="button" className="app-dialog-cancel" disabled={busy} onClick={onCancel}>
            Cancel
          </button>
          {!loadError && (
            <button
              type="button"
              className="primary"
              disabled={busy || !img}
              onClick={() => void handleConfirm()}
            >
              {busy ? "Saving cropped image…" : isLauncher ? "Crop & apply launcher icon" : "Crop & save logo"} <Check size={14} />
            </button>
          )}
        </div>
      </section>
    </div>
  );
}
