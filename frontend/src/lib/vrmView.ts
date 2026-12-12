/**
 * Where a character's VRM model sits in its box: how much of the
 * body the camera frames, how far the figure shifts inside the
 * frame, and from which angle it is seen. Like the emotion
 * mapping, this is character data (`view` in vrm.json), because
 * the right framing depends on the model's proportions.
 */

export type VrmFraming = 'full' | 'upper' | 'face';

export type VrmViewConfig = {
  framing?: string;
  zoom?: number;
  offset_x?: number;
  offset_y?: number;
  rotation_x?: number;
  rotation_y?: number;
};

export type ResolvedVrmView = {
  framing: VrmFraming;
  zoom: number;
  offsetX: number;
  offsetY: number;
  rotationX: number;
  rotationY: number;
};

function clamped(value: number | undefined, fallback: number, min: number, max: number): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) return fallback;
  return Math.min(max, Math.max(min, value));
}

/**
 * Zoom is relative to the framing's fit distance, so a shared
 * cap lets the camera enter the model in the tighter framings.
 * The caps keep the closest distance about the same in every
 * framing: `upper` fits roughly 0.55 of the height and `face`
 * 0.32, against the full-height fit `full` zooms from.
 */
const ZOOM_MAX: Record<VrmFraming, number> = { full: 4, upper: 2.2, face: 1.4 };

function clampedZoom(framing: VrmFraming, zoom: number | undefined, fallback: number): number {
  return clamped(zoom, fallback, 0.25, ZOOM_MAX[framing]);
}

export function resolveVrmView(config?: VrmViewConfig | null): ResolvedVrmView {
  const framing =
    config?.framing === 'upper' || config?.framing === 'face' ? config.framing : 'full';
  return {
    framing,
    zoom: clampedZoom(framing, config?.zoom, 1),
    offsetX: clamped(config?.offset_x, 0, -1, 1),
    offsetY: clamped(config?.offset_y, 0, -1, 1),
    rotationX: clamped(config?.rotation_x, 0, -60, 60),
    rotationY: clamped(config?.rotation_y, 0, -180, 180),
  };
}

export type VrmFrameInput = {
  minY: number;
  maxY: number;
  width: number;
  centerX: number;
  centerZ: number;
  hipsY?: number | null;
  headY?: number | null;
  aspect: number;
  tanHalfFov: number;
};

export type VrmCameraFrame = {
  centerX: number;
  centerY: number;
  centerZ: number;
  cameraX: number;
  cameraY: number;
  cameraZ: number;
  distance: number;
};

/**
 * The point the camera looks at and where it sits. `full` fits
 * the whole model, width included. `upper` frames from the hips
 * up and `face` around the head; those fit by height only, so
 * the sides may crop instead of zooming out. A positive offset
 * moves the figure right / up inside the frame, as a fraction of
 * the visible width / height. Rotation orbits the camera around
 * the figure: rotationY in degrees around the vertical axis
 * (positive sees the figure's left side), rotationX raises the
 * camera above the figure.
 */
export function vrmCameraFrame(input: VrmFrameInput, view: ResolvedVrmView): VrmCameraFrame {
  const height = Math.max(input.maxY - input.minY, 0.01);
  let targetHeight = height;
  let centerY = (input.minY + input.maxY) / 2;
  if (view.framing === 'upper') {
    const bottom = Math.min(
      Math.max(input.hipsY ?? input.minY + height * 0.45, input.minY),
      input.maxY - height * 0.2,
    );
    targetHeight = input.maxY - bottom;
    centerY = (input.maxY + bottom) / 2;
  } else if (view.framing === 'face') {
    targetHeight = height * 0.32;
    centerY = input.headY ?? input.minY + height * 0.88;
  }
  const fitHeight = targetHeight / 2 / input.tanHalfFov;
  const fitWidth =
    view.framing === 'full' ? input.width / 2 / (input.tanHalfFov * input.aspect) : 0;
  const distance = (Math.max(fitHeight, fitWidth) * 1.04) / view.zoom;
  const visibleHeight = 2 * distance * input.tanHalfFov;
  const visibleWidth = visibleHeight * input.aspect;
  const yaw = (view.rotationY * Math.PI) / 180;
  const pitch = (view.rotationX * Math.PI) / 180;
  const right = { x: Math.cos(yaw), y: 0, z: -Math.sin(yaw) };
  const up = {
    x: -Math.sin(yaw) * Math.sin(pitch),
    y: Math.cos(pitch),
    z: -Math.cos(yaw) * Math.sin(pitch),
  };
  const shiftX = view.offsetX * visibleWidth;
  const shiftY = view.offsetY * visibleHeight;
  const centerX = input.centerX - right.x * shiftX - up.x * shiftY;
  const shiftedCenterY = centerY - right.y * shiftX - up.y * shiftY;
  const centerZ = input.centerZ - right.z * shiftX - up.z * shiftY;
  return {
    centerX,
    centerY: shiftedCenterY,
    centerZ,
    cameraX: centerX + distance * Math.sin(yaw) * Math.cos(pitch),
    cameraY: shiftedCenterY + distance * Math.sin(pitch),
    cameraZ: centerZ + distance * Math.cos(yaw) * Math.cos(pitch),
    distance,
  };
}

/** Shift the figure by a drag, as fractions of the frame size. */
export function panVrmView(view: ResolvedVrmView, dx: number, dy: number): ResolvedVrmView {
  return {
    ...view,
    offsetX: clamped(view.offsetX + dx, view.offsetX, -1, 1),
    offsetY: clamped(view.offsetY - dy, view.offsetY, -1, 1),
  };
}

/**
 * Orbit by a drag, as fractions of the frame size. Dragging
 * right turns the figure's front toward the right; dragging
 * down raises the camera, so the figure is seen from above.
 */
export function rotateVrmView(view: ResolvedVrmView, dx: number, dy: number): ResolvedVrmView {
  return {
    ...view,
    rotationY: clamped(view.rotationY - dx * 180, view.rotationY, -180, 180),
    rotationX: clamped(view.rotationX + dy * 90, view.rotationX, -60, 60),
  };
}

export function zoomVrmView(view: ResolvedVrmView, factor: number): ResolvedVrmView {
  if (!Number.isFinite(factor) || factor <= 0) return view;
  return { ...view, zoom: clampedZoom(view.framing, view.zoom * factor, view.zoom) };
}

/** Switch framing, pulling the zoom back inside its cap. */
export function withVrmFraming(view: ResolvedVrmView, framing: VrmFraming): ResolvedVrmView {
  return { ...view, framing, zoom: clampedZoom(framing, view.zoom, view.zoom) };
}
