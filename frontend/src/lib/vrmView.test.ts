import { describe, expect, it } from 'vitest';
import {
  panVrmView,
  resolveVrmView,
  rotateVrmView,
  vrmCameraFrame,
  withVrmFraming,
  zoomVrmView,
  type VrmFrameInput,
} from './vrmView';

const input: VrmFrameInput = {
  minY: 0,
  maxY: 1.6,
  width: 0.8,
  centerX: 0,
  centerZ: 0,
  hipsY: 0.85,
  headY: 1.45,
  aspect: 2 / 3,
  tanHalfFov: Math.tan((15 * Math.PI) / 180),
};

describe('resolveVrmView', () => {
  it('defaults to the full body with no shift or rotation', () => {
    const expected = {
      framing: 'full',
      zoom: 1,
      offsetX: 0,
      offsetY: 0,
      rotationX: 0,
      rotationY: 0,
    };
    expect(resolveVrmView()).toEqual(expected);
    expect(resolveVrmView(null)).toEqual(expected);
  });

  it('ignores an unknown framing and clamps the numbers', () => {
    expect(
      resolveVrmView({
        framing: 'bust',
        zoom: 99,
        offset_x: -5,
        offset_y: 0.2,
        rotation_x: 90,
        rotation_y: -270,
      }),
    ).toEqual({
      framing: 'full',
      zoom: 4,
      offsetX: -1,
      offsetY: 0.2,
      rotationX: 60,
      rotationY: -180,
    });
  });
});

describe('vrmCameraFrame', () => {
  it('frames the whole model by default, camera in front', () => {
    const frame = vrmCameraFrame(input, resolveVrmView());
    expect(frame.centerY).toBeCloseTo(0.8);
    expect(frame.distance).toBeGreaterThan(1.6 / 2 / input.tanHalfFov);
    expect(frame.cameraX).toBeCloseTo(frame.centerX);
    expect(frame.cameraY).toBeCloseTo(frame.centerY);
    expect(frame.cameraZ).toBeCloseTo(frame.centerZ + frame.distance);
  });

  it('frames the upper body from the hips up, closer than full', () => {
    const full = vrmCameraFrame(input, resolveVrmView());
    const upper = vrmCameraFrame(input, resolveVrmView({ framing: 'upper' }));
    expect(upper.centerY).toBeCloseTo((1.6 + 0.85) / 2);
    expect(upper.distance).toBeLessThan(full.distance);
  });

  it('frames the face around the head', () => {
    const face = vrmCameraFrame(input, resolveVrmView({ framing: 'face' }));
    expect(face.centerY).toBeCloseTo(1.45);
    expect(face.distance).toBeLessThan(
      vrmCameraFrame(input, resolveVrmView({ framing: 'upper' })).distance,
    );
  });

  it('falls back to height fractions without hips and head bones', () => {
    const bare = { ...input, hipsY: null, headY: null };
    expect(vrmCameraFrame(bare, resolveVrmView({ framing: 'upper' })).centerY).toBeCloseTo(
      (1.6 + 1.6 * 0.45) / 2,
    );
    expect(vrmCameraFrame(bare, resolveVrmView({ framing: 'face' })).centerY).toBeCloseTo(
      1.6 * 0.88,
    );
  });

  it('zoom moves the camera closer', () => {
    const base = vrmCameraFrame(input, resolveVrmView());
    const zoomed = vrmCameraFrame(input, resolveVrmView({ zoom: 2 }));
    expect(zoomed.distance).toBeCloseTo(base.distance / 2);
  });

  it('a positive offset moves the figure right and up in the frame', () => {
    const base = vrmCameraFrame(input, resolveVrmView());
    const shifted = vrmCameraFrame(input, resolveVrmView({ offset_x: 0.1, offset_y: 0.1 }));
    expect(shifted.centerX).toBeLessThan(base.centerX);
    expect(shifted.centerY).toBeLessThan(base.centerY);
    expect(shifted.distance).toBeCloseTo(base.distance);
  });

  it('rotationY orbits the camera to the side at the same distance', () => {
    const side = vrmCameraFrame(input, resolveVrmView({ rotation_y: 90 }));
    expect(side.cameraX).toBeCloseTo(side.centerX + side.distance);
    expect(side.cameraZ).toBeCloseTo(side.centerZ);
    expect(side.cameraY).toBeCloseTo(side.centerY);
  });

  it('rotationX raises the camera above the figure', () => {
    const above = vrmCameraFrame(input, resolveVrmView({ rotation_x: 30 }));
    expect(above.cameraY).toBeGreaterThan(above.centerY);
    const orbit = Math.hypot(
      above.cameraX - above.centerX,
      above.cameraY - above.centerY,
      above.cameraZ - above.centerZ,
    );
    expect(orbit).toBeCloseTo(above.distance);
  });
});

describe('pan, rotate, and zoom', () => {
  it('dragging right and down moves the figure right and down', () => {
    const panned = panVrmView(resolveVrmView(), 0.1, 0.2);
    expect(panned.offsetX).toBeCloseTo(0.1);
    expect(panned.offsetY).toBeCloseTo(-0.2);
  });

  it('dragging right turns the figure, dragging down raises the camera', () => {
    const rotated = rotateVrmView(resolveVrmView(), 0.25, 0.5);
    expect(rotated.rotationY).toBeCloseTo(-45);
    expect(rotated.rotationX).toBeCloseTo(45);
    expect(rotateVrmView(resolveVrmView(), 0, 10).rotationX).toBe(60);
  });

  it('zoom clamps and ignores a broken factor', () => {
    expect(zoomVrmView(resolveVrmView(), 100).zoom).toBe(4);
    expect(zoomVrmView(resolveVrmView(), Number.NaN).zoom).toBe(1);
  });

  it('zoom caps tighten with the framing so the camera stays out of the model', () => {
    expect(zoomVrmView(resolveVrmView({ framing: 'upper' }), 100).zoom).toBe(2.2);
    expect(zoomVrmView(resolveVrmView({ framing: 'face' }), 100).zoom).toBe(1.4);
    expect(resolveVrmView({ framing: 'face', zoom: 4 }).zoom).toBe(1.4);
    expect(withVrmFraming(resolveVrmView({ zoom: 4 }), 'face').zoom).toBe(1.4);
    expect(withVrmFraming(resolveVrmView({ framing: 'face', zoom: 1.4 }), 'full').zoom).toBe(1.4);
  });
});
