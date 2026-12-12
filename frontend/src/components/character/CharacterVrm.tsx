import { useEffect, useRef, useState } from 'react';
import type * as THREE from 'three';
import type { VRM } from '@pixiv/three-vrm';
import { apiUrl } from '../../services/api';
import type { SpriteMotionSettings } from '../../lib/spriteMotion';
import {
  blinkExpressionName,
  expressionWeightsForState,
  lipSyncExpressionAt,
  lipSyncExpressionNames,
  type VrmConfig,
} from '../../lib/vrmExpressions';
import {
  panVrmView,
  resolveVrmView,
  rotateVrmView,
  vrmCameraFrame,
  withVrmFraming,
  zoomVrmView,
  type ResolvedVrmView,
  type VrmFraming,
} from '../../lib/vrmView';

type VrmState = {
  emotion?: string | null;
  intensity?: number | null;
  secondaryEmotion?: string | null;
  secondaryIntensity?: number | null;
  talking: boolean;
  thinking: boolean;
  blinking?: boolean;
  /**
   * Debug override: apply this one model expression directly,
   * ignoring the emotion mapping. Blink and lip sync still layer
   * on top, so each can be checked against the expression.
   */
  expressionOverride?: { name: string; weight: number } | null;
  motion: SpriteMotionSettings;
  config?: VrmConfig;
  view: ResolvedVrmView;
};

const FRAMING_LABELS: { framing: VrmFraming; label: string }[] = [
  { framing: 'full', label: '全身' },
  { framing: 'upper', label: '上半身' },
  { framing: 'face', label: '顔' },
];

/**
 * The character's VRM model (model.vrm in the character folder),
 * shown instead of the standing sprite when one is present.
 *
 * three.js and three-vrm load lazily inside the effect, so sprite
 * characters never download them. The model renders on a
 * transparent canvas in the same box the sprite uses: arms lowered
 * from the T-pose, breathing and a slight sway, blinking, the
 * server emotion as a facial expression, and mouth shapes while
 * speaking. Spring bones (hair, skirt, ears) move as the model
 * defines them.
 *
 * The camera starts at the character's `view` in vrm.json. The
 * viewer can override it for the session: drag to orbit around
 * the figure, shift-drag or right-drag (two fingers on touch)
 * to shift it, wheel or pinch to zoom, and the overlay buttons
 * switch
 * framing, or reset the zoom, offset, and rotation to the
 * character's default within the current framing. On desktop the
 * controls are always live; on mobile only when the caller says
 * so (the figure-only display), so the figure never eats scroll
 * or taps meant for the messages.
 */
export function CharacterVrm({
  emotion,
  intensity,
  secondaryEmotion,
  secondaryIntensity,
  talking,
  thinking,
  blinking = true,
  expressionOverride = null,
  motion,
  config,
  label = 'モデル',
  controlsOnMobile = false,
  onRenderUnavailable,
  onExpressionsLoaded,
}: Omit<VrmState, 'view'> & {
  label?: string;
  controlsOnMobile?: boolean;
  /**
   * Called once when the model cannot be shown (no WebGL, or the
   * model file failed to load). There is no fallback draw: the
   * caller drops the figure area entirely and says why, the same
   * as for the sprite.
   */
  onRenderUnavailable?: () => void;
  /** Expression names the loaded model defines, for the debug page. */
  onExpressionsLoaded?: (names: string[]) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [loaded, setLoaded] = useState(false);
  const [loadProgress, setLoadProgress] = useState<number | null>(null);
  const [viewOverride, setViewOverride] = useState<ResolvedVrmView | null>(null);
  const view = viewOverride ?? resolveVrmView(config?.view);
  const stateRef = useRef<VrmState>({
    emotion,
    intensity,
    secondaryEmotion,
    secondaryIntensity,
    talking,
    thinking,
    blinking,
    expressionOverride,
    motion,
    config,
    view,
  });
  stateRef.current = {
    emotion,
    intensity,
    secondaryEmotion,
    secondaryIntensity,
    talking,
    thinking,
    blinking,
    expressionOverride,
    motion,
    config,
    view,
  };
  const onRenderUnavailableRef = useRef(onRenderUnavailable);
  onRenderUnavailableRef.current = onRenderUnavailable;
  const onExpressionsLoadedRef = useRef(onExpressionsLoaded);
  onExpressionsLoadedRef.current = onExpressionsLoaded;

  const controlsActive = () =>
    controlsOnMobile ||
    (typeof window !== 'undefined' && window.matchMedia('(min-width: 768px)').matches);
  const pointersRef = useRef(new Map<number, { x: number; y: number }>());
  const pinchRef = useRef<{ distance: number; x: number; y: number } | null>(null);
  const panDragRef = useRef(false);

  const onPointerDown = (event: React.PointerEvent<HTMLDivElement>) => {
    if (!controlsActive()) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    pointersRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    pinchRef.current = null;
    panDragRef.current = event.shiftKey || event.button === 2;
  };
  const onPointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
    const pointers = pointersRef.current;
    const previous = pointers.get(event.pointerId);
    if (!previous) return;
    const rect = event.currentTarget.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      const pinch = {
        distance: Math.hypot(a.x - b.x, a.y - b.y),
        x: (a.x + b.x) / 2,
        y: (a.y + b.y) / 2,
      };
      const last = pinchRef.current;
      if (last !== null && last.distance > 0) {
        setViewOverride((current) =>
          panVrmView(
            zoomVrmView(current ?? resolveVrmView(config?.view), pinch.distance / last.distance),
            (pinch.x - last.x) / rect.width,
            (pinch.y - last.y) / rect.height,
          ),
        );
      }
      pinchRef.current = pinch;
      return;
    }
    const dx = (event.clientX - previous.x) / rect.width;
    const dy = (event.clientY - previous.y) / rect.height;
    setViewOverride((current) => {
      const base = current ?? resolveVrmView(config?.view);
      return panDragRef.current ? panVrmView(base, dx, dy) : rotateVrmView(base, dx, dy);
    });
  };
  const onPointerEnd = (event: React.PointerEvent<HTMLDivElement>) => {
    pointersRef.current.delete(event.pointerId);
    pinchRef.current = null;
  };
  const onWheel = (event: React.WheelEvent<HTMLDivElement>) => {
    if (!controlsActive()) return;
    setViewOverride((current) =>
      zoomVrmView(current ?? resolveVrmView(config?.view), event.deltaY < 0 ? 1.1 : 1 / 1.1),
    );
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    let cancelled = false;
    let cleanup: (() => void) | null = null;
    let renderer: THREE.WebGLRenderer | null = null;

    void (async () => {
      try {
        const [THREE, { GLTFLoader }, { VRMLoaderPlugin, VRMUtils }] = await Promise.all([
          import('three'),
          import('three/addons/loaders/GLTFLoader.js'),
          import('@pixiv/three-vrm'),
        ]);
        if (cancelled) return;

        renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
        // A phone GPU pays for every pixel four times over at a
        // ratio of 2; the figure is soft-shaded, so 1.25 keeps the
        // edges clean without the fill cost. Desktop keeps 2.
        const pixelRatioCap = window.matchMedia('(max-width: 767px)').matches ? 1.25 : 2;
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, pixelRatioCap));
        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(30, 2 / 3, 0.1, 20);
        // Fixed lighting: the figure must look the same whatever
        // the chat theme does, like the sprite art does.
        const light = new THREE.DirectionalLight(0xffffff, 1.2);
        light.position.set(1, 2, 3);
        scene.add(light);
        scene.add(new THREE.AmbientLight(0xffffff, 0.5));

        const loader = new GLTFLoader();
        loader.register((parser) => new VRMLoaderPlugin(parser));
        // Models run to tens of megabytes; show the transfer
        // progress so a slow connection does not look stuck.
        const gltf = await loader.loadAsync(apiUrl('/api/character/model.vrm'), (event) => {
          if (!cancelled && event.total > 0) {
            setLoadProgress(Math.min(1, event.loaded / event.total));
          }
        });
        const vrm = gltf.userData.vrm as VRM | undefined;
        if (!vrm) throw new Error('model.vrm is not a VRM model');
        if (cancelled) {
          disposeVrm(vrm);
          renderer.dispose();
          renderer = null;
          return;
        }
        VRMUtils.rotateVRM0(vrm);
        scene.add(vrm.scene);
        // The thinking cloud lives in the 3D scene as a billboard
        // sprite beside the head, so orbiting the camera moves it
        // with the figure instead of pinning it to the screen.
        const thoughtCloud = new THREE.Sprite(
          new THREE.SpriteMaterial({
            map: thoughtCloudTexture(THREE),
            transparent: true,
            depthWrite: false,
          }),
        );
        thoughtCloud.visible = false;
        scene.add(thoughtCloud);
        const cloudHeadPosition = new THREE.Vector3();
        const cloudHeadCenter = new THREE.Vector3();
        const cloudOffset = new THREE.Vector3();

        const bones = {
          hips: vrm.humanoid.getNormalizedBoneNode('hips'),
          spine: vrm.humanoid.getNormalizedBoneNode('spine'),
          chest: vrm.humanoid.getNormalizedBoneNode('chest'),
          head: vrm.humanoid.getNormalizedBoneNode('head'),
          leftUpperArm: vrm.humanoid.getNormalizedBoneNode('leftUpperArm'),
          rightUpperArm: vrm.humanoid.getNormalizedBoneNode('rightUpperArm'),
          leftLowerArm: vrm.humanoid.getNormalizedBoneNode('leftLowerArm'),
          rightLowerArm: vrm.humanoid.getNormalizedBoneNode('rightLowerArm'),
        };
        // Models rest in a T-pose; lower the arms to a standing pose.
        if (bones.leftUpperArm) bones.leftUpperArm.rotation.z = 1.15;
        if (bones.rightUpperArm) bones.rightUpperArm.rotation.z = -1.15;
        if (bones.leftLowerArm) bones.leftLowerArm.rotation.z = 0.12;
        if (bones.rightLowerArm) bones.rightLowerArm.rotation.z = -0.12;

        // The bounds are measured once: the idle sway moves the
        // figure by millimetres, far below what framing can see,
        // and re-measuring walks every mesh on each view change.
        const box = new THREE.Box3().setFromObject(vrm.scene);
        const boxSize = box.getSize(new THREE.Vector3());
        const boxCenter = box.getCenter(new THREE.Vector3());
        vrm.scene.updateMatrixWorld(true);
        const boneWorldY = (bone: typeof bones.hips) =>
          bone ? bone.getWorldPosition(new THREE.Vector3()).y : null;
        const hipsY = boneWorldY(bones.hips);
        const headY = boneWorldY(bones.head);
        let framedView: ResolvedVrmView | null = null;
        const frameCamera = () => {
          const frame = vrmCameraFrame(
            {
              minY: box.min.y,
              maxY: box.max.y,
              width: boxSize.x,
              centerX: boxCenter.x,
              centerZ: boxCenter.z,
              hipsY,
              headY,
              aspect: camera.aspect,
              tanHalfFov: Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)),
            },
            stateRef.current.view,
          );
          camera.position.set(frame.cameraX, frame.cameraY, frame.cameraZ);
          camera.lookAt(frame.centerX, frame.centerY, frame.centerZ);
          framedView = stateRef.current.view;
        };
        frameCamera();
        if (vrm.lookAt) vrm.lookAt.target = camera;

        const resize = () => {
          const parent = canvas.parentElement;
          const width = parent?.clientWidth ?? canvas.clientWidth;
          const height = parent?.clientHeight ?? canvas.clientHeight;
          if (width <= 0 || height <= 0) return;
          renderer?.setSize(width, height, false);
          camera.aspect = width / height;
          camera.updateProjectionMatrix();
          frameCamera();
        };
        resize();
        const observer = new ResizeObserver(resize);
        if (canvas.parentElement) observer.observe(canvas.parentElement);

        const manager = vrm.expressionManager;
        const hasExpression = (name: string) => manager?.getExpression(name) != null;
        const appliedExpressions = new Set<string>();
        const weights = new Map<string, number>();
        let cachedWeightsKey = '';
        let cachedWeights = new Map<string, number>();
        let cachedLipSyncNames: string[] = [];
        let cachedBlinkName: string | null = null;
        let cachedConfig: VrmConfig | undefined;
        let nextBlinkAt = performance.now() + 1800;
        let blinkStartedAt = 0;
        let talkingSince: number | null = null;
        let thinkingFade = 0;
        let lastFrameAt = performance.now();
        let elapsed = 0;
        let frame = 0;
        let loopRunning = false;
        let figureVisible = true;

        const tick = () => {
          if (!loopRunning) return;
          frame = requestAnimationFrame(tick);
          const now = performance.now();
          const delta = Math.min((now - lastFrameAt) / 1000, 0.1);
          lastFrameAt = now;
          // The sprite motion settings drive the model's idle
          // life too: speed scales its clock, amplitude its
          // angles. Overscan is sprite-only (it covers the
          // composite's edges) and has no model counterpart.
          const state = stateRef.current;
          elapsed += delta * state.motion.speed;
          if (state.view !== framedView) frameCamera();

          if (state.motion.enabled) {
            // Breathing and sway stay in the upper body: moving
            // the hips would lift the feet off the ground with
            // every breath.
            const breath = Math.sin(elapsed * 1.6);
            if (bones.chest) bones.chest.rotation.x = breath * 0.02 * state.motion.amplitude;
            if (bones.spine)
              bones.spine.rotation.y = Math.sin(elapsed * 0.35) * 0.03 * state.motion.amplitude;
            if (bones.head) {
              bones.head.rotation.y = Math.sin(elapsed * 0.5) * 0.05 * state.motion.amplitude;
              bones.head.rotation.z = Math.sin(elapsed * 0.42) * 0.02 * state.motion.amplitude;
            }
          }
          // Thinking shows the thought cloud beside the head,
          // faded in and out by this factor.
          const thinkingTarget = state.thinking ? 1 : 0;
          thinkingFade += (thinkingTarget - thinkingFade) * Math.min(1, delta * 6);

          if (manager) {
            if (state.config !== cachedConfig) {
              cachedConfig = state.config;
              cachedLipSyncNames = lipSyncExpressionNames(state.config, hasExpression);
              cachedBlinkName = blinkExpressionName(state.config, hasExpression);
              cachedWeightsKey = '';
            }
            const weightsKey = [
              state.emotion,
              state.intensity,
              state.secondaryEmotion,
              state.secondaryIntensity,
            ].join('|');
            if (weightsKey !== cachedWeightsKey) {
              cachedWeightsKey = weightsKey;
              cachedWeights = expressionWeightsForState(state, hasExpression, state.config);
            }
            weights.clear();
            if (state.expressionOverride) {
              weights.set(state.expressionOverride.name, state.expressionOverride.weight);
            } else {
              for (const [name, weight] of cachedWeights) weights.set(name, weight);
            }
            if (state.talking) {
              talkingSince ??= now;
              const shape = lipSyncExpressionAt(now - talkingSince, cachedLipSyncNames);
              if (shape) weights.set(shape, Math.max(weights.get(shape) ?? 0, 0.75));
            } else {
              talkingSince = null;
            }
            if (state.blinking && now >= nextBlinkAt && blinkStartedAt === 0) blinkStartedAt = now;
            if (blinkStartedAt > 0) {
              const phase = (now - blinkStartedAt) / 220;
              if (phase >= 1) {
                blinkStartedAt = 0;
                nextBlinkAt = now + 2200 + Math.random() * 2800;
              } else if (cachedBlinkName) {
                weights.set(
                  cachedBlinkName,
                  Math.max(weights.get(cachedBlinkName) ?? 0, Math.sin(phase * Math.PI)),
                );
              }
            }
            for (const name of appliedExpressions) {
              if (!weights.has(name)) manager.setValue(name, 0);
            }
            appliedExpressions.clear();
            for (const [name, weight] of weights) {
              manager.setValue(name, weight);
              appliedExpressions.add(name);
            }
          }

          vrm.update(delta);
          thoughtCloud.visible = thinkingFade > 0.05;
          if (thoughtCloud.visible && bones.head) {
            // The cloud is fixed in 3D space beside the head at
            // one world size in every framing, calibrated on the
            // upper-body view; vrm.json thought_cloud fine-tunes
            // scale and offset. Zooming and orbiting move it on
            // screen exactly as they move the figure.
            const cloudConfig = state.config?.thought_cloud;
            const cloudWidth = 0.2 * (cloudConfig?.scale ?? 1) * Math.min(1, thinkingFade * 1.6);
            thoughtCloud.scale.set(cloudWidth, cloudWidth * 0.73, 1);
            const headPosition = bones.head.getWorldPosition(cloudHeadPosition);
            thoughtCloud.position.set(
              headPosition.x + 0.18 + (cloudConfig?.offset_x ?? 0),
              headPosition.y +
                0.19 +
                (cloudConfig?.offset_y ?? 0) +
                Math.sin(elapsed * 2.4) * 0.012,
              headPosition.z + 0.05 + (cloudConfig?.offset_z ?? 0),
            );
            // Collision in 3D, not on screen: treat the head
            // (face center above the bone, hair included) and
            // the cloud as spheres and push the cloud out along
            // the line between centers until they separate.
            // Zoom and framing never enter this, so the cloud
            // stays put in 3D while never biting into the head.
            cloudHeadCenter.set(headPosition.x, headPosition.y + 0.09, headPosition.z);
            cloudOffset.copy(thoughtCloud.position).sub(cloudHeadCenter);
            const minDistance = 0.145 + cloudWidth * 0.5;
            const distance = cloudOffset.length();
            if (distance > 0 && distance < minDistance) {
              thoughtCloud.position
                .copy(cloudHeadCenter)
                .addScaledVector(cloudOffset, minDistance / distance);
            }
          }
          renderer?.render(scene, camera);
        };

        // A hidden figure (mobile display:none, scrolled away, or
        // a background tab) must not keep the GPU busy: the loop
        // stops outright instead of rendering into the void, and
        // resumes when the figure is seen again.
        const syncLoop = () => {
          const shouldRun = figureVisible && !document.hidden && !cancelled;
          if (shouldRun && !loopRunning) {
            loopRunning = true;
            lastFrameAt = performance.now();
            frame = requestAnimationFrame(tick);
          } else if (!shouldRun && loopRunning) {
            loopRunning = false;
            cancelAnimationFrame(frame);
          }
        };
        const visibilityObserver = new IntersectionObserver((entries) => {
          figureVisible = entries.some((entry) => entry.isIntersecting);
          syncLoop();
        });
        if (canvas.parentElement) visibilityObserver.observe(canvas.parentElement);
        document.addEventListener('visibilitychange', syncLoop);
        syncLoop();
        onExpressionsLoadedRef.current?.(manager ? Object.keys(manager.expressionMap).sort() : []);
        setLoaded(true);

        cleanup = () => {
          loopRunning = false;
          cancelAnimationFrame(frame);
          observer.disconnect();
          visibilityObserver.disconnect();
          document.removeEventListener('visibilitychange', syncLoop);
          thoughtCloud.material.map?.dispose();
          thoughtCloud.material.dispose();
          disposeVrm(vrm);
          renderer?.dispose();
          renderer = null;
        };
      } catch {
        renderer?.dispose();
        renderer = null;
        if (!cancelled) onRenderUnavailableRef.current?.();
      }
    })();

    return () => {
      cancelled = true;
      cleanup?.();
    };
  }, []);

  return (
    <div
      className={`relative h-full w-full ${controlsOnMobile ? 'touch-none' : 'md:touch-none'} ${
        controlsOnMobile ? 'cursor-grab' : 'md:cursor-grab'
      }`}
      role="img"
      aria-label={label}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerEnd}
      onPointerCancel={onPointerEnd}
      onWheel={onWheel}
      onContextMenu={(event) => {
        if (controlsActive()) event.preventDefault();
      }}
    >
      <canvas ref={canvasRef} className="sprite-art-fade h-full w-full" />
      {!loaded && (
        <p className="absolute inset-0 flex items-center justify-center text-sm text-muted">
          {loadProgress === null ? '読み込み中…' : `読み込み中… ${Math.round(loadProgress * 100)}%`}
        </p>
      )}
      {loaded && (
        <div
          className={`pointer-events-auto absolute right-2 bottom-2 flex items-center gap-1 ${
            controlsOnMobile ? '' : 'max-md:hidden'
          }`}
          onPointerDown={(event) => event.stopPropagation()}
        >
          {FRAMING_LABELS.map(({ framing, label: framingLabel }) => (
            <button
              key={framing}
              type="button"
              aria-pressed={view.framing === framing}
              className={`cursor-pointer rounded-full border border-line px-2 py-1 text-xs ${
                view.framing === framing ? 'bg-gold/20 text-gold-text' : 'bg-panel/70 text-muted'
              }`}
              onClick={() => setViewOverride(withVrmFraming(view, framing))}
            >
              {framingLabel}
            </button>
          ))}
          <button
            type="button"
            aria-label="表示位置をリセット"
            title="表示位置をリセット"
            className="flex cursor-pointer items-center rounded-full border border-line bg-panel/70 px-2 py-1 text-muted"
            onClick={() =>
              setViewOverride(withVrmFraming(resolveVrmView(config?.view), view.framing))
            }
          >
            <span className="icon-[mdi--restart] text-sm" aria-hidden="true" />
          </button>
        </div>
      )}
    </div>
  );
}

/**
 * The thinking cloud, drawn like the sprite's thinking mark: a
 * white filled cloud with a dark outline and two small circles
 * trailing toward the head.
 */
function thoughtCloudTexture(three: typeof THREE): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 520;
  canvas.height = 380;
  const context = canvas.getContext('2d');
  if (context) {
    context.scale(4, 4);
    // Like the sprite's mark, the cloud is a union of large,
    // irregularly placed circles biting deep into each other,
    // not a ring of small even bumps. Drawing every circle in
    // the outline color slightly larger first, then in white,
    // leaves the outline only on the union's outside.
    const circles = [
      [38, 33, 17],
      [58, 24, 19],
      [82, 25, 17],
      [101, 35, 15],
      [107, 52, 14],
      [91, 64, 15],
      [68, 68, 16],
      [45, 64, 15],
      [30, 52, 14],
      [29, 38, 13],
      [65, 45, 29],
    ] as const;
    for (const outline of [true, false]) {
      context.fillStyle = outline ? '#2b2b33' : '#fff';
      for (const [x, y, radius] of circles) {
        context.beginPath();
        context.arc(x, y, radius + (outline ? 2.2 : 0), 0, Math.PI * 2);
        context.fill();
      }
    }
    for (const [x, y, radius] of [
      [18, 80, 6],
      [6, 90, 3],
    ] as const) {
      context.fillStyle = '#2b2b33';
      context.beginPath();
      context.arc(x, y, radius + 1.6, 0, Math.PI * 2);
      context.fill();
      context.fillStyle = '#fff';
      context.beginPath();
      context.arc(x, y, radius, 0, Math.PI * 2);
      context.fill();
    }
  }
  const texture = new three.CanvasTexture(canvas);
  texture.colorSpace = three.SRGBColorSpace;
  return texture;
}

function disposeVrm(vrm: VRM) {
  vrm.scene.traverse((object) => {
    const mesh = object as THREE.Mesh;
    if (!mesh.isMesh) return;
    mesh.geometry.dispose();
    const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    for (const material of materials) {
      for (const value of Object.values(material)) {
        if ((value as THREE.Texture)?.isTexture) (value as THREE.Texture).dispose();
      }
      material.dispose();
    }
  });
}
