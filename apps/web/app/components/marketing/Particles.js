'use client';

import { useEffect, useRef } from 'react';
import { reduced } from './Chrome';

/**
 * A light particle field behind the hero.
 *
 * Bounded on purpose: 2000 points maximum, additive points with no textures, no
 * post-processing, and the loop stops entirely when the canvas scrolls out of
 * view or the tab is hidden. A hero that keeps a GPU busy while the visitor is
 * reading the pricing table is a bug, not an effect.
 *
 * Nothing renders at all under prefers-reduced-motion.
 */
export default function Particles({ count = 2000, className, onFps }) {
  const hostRef = useRef(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || reduced()) return;

    let renderer, scene, camera, points, raf = 0, disposed = false;
    let visible = true;
    let frames = 0, last = performance.now();

    (async () => {
      const THREE = await import('three');
      if (disposed) return;

      const w = host.clientWidth || 640;
      const h = host.clientHeight || 520;

      scene = new THREE.Scene();
      camera = new THREE.PerspectiveCamera(60, w / h, 0.1, 100);
      camera.position.z = 14;

      const pos = new Float32Array(count * 3);
      const seed = new Float32Array(count);
      for (let i = 0; i < count; i++) {
        // A shell rather than a cube: the eye reads a cube's corners as a box.
        const r = 7 + Math.random() * 5;
        const t = Math.random() * Math.PI * 2;
        const p = Math.acos(2 * Math.random() - 1);
        pos[i * 3] = r * Math.sin(p) * Math.cos(t);
        pos[i * 3 + 1] = r * Math.sin(p) * Math.sin(t) * 0.6;
        pos[i * 3 + 2] = r * Math.cos(p);
        seed[i] = Math.random();
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));

      const mat = new THREE.PointsMaterial({
        size: 0.055, color: 0x22d3ee, transparent: true, opacity: 0.55,
        blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true,
      });
      points = new THREE.Points(geo, mat);
      scene.add(points);

      renderer = new THREE.WebGLRenderer({ antialias: false, alpha: true, powerPreference: 'low-power' });
      // Capped at 1.5: this is a decorative field, and a 3x retina buffer of it
      // costs more than it shows.
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
      renderer.setSize(w, h, false);
      renderer.setClearColor(0x000000, 0);
      host.appendChild(renderer.domElement);
      Object.assign(renderer.domElement.style,
        { position: 'absolute', inset: '0', width: '100%', height: '100%' });

      const io = new IntersectionObserver(([e]) => {
        visible = e.isIntersecting;
        if (visible) tick(); else cancelAnimationFrame(raf);
      }, { threshold: 0 });
      io.observe(host);

      const onVis = () => {
        if (document.hidden) cancelAnimationFrame(raf);
        else if (visible) tick();
      };
      document.addEventListener('visibilitychange', onVis);

      const onResize = () => {
        if (!renderer) return;
        const nw = host.clientWidth, nh = host.clientHeight;
        camera.aspect = nw / nh; camera.updateProjectionMatrix();
        renderer.setSize(nw, nh, false);
      };
      window.addEventListener('resize', onResize);

      function tick() {
        cancelAnimationFrame(raf);
        raf = requestAnimationFrame(tick);
        const t = performance.now();
        points.rotation.y = t * 0.000045;
        points.rotation.x = Math.sin(t * 0.00003) * 0.12;
        renderer.render(scene, camera);

        frames++;
        if (onFps && t - last >= 1000) {
          onFps(Math.round((frames * 1000) / (t - last)));
          frames = 0; last = t;
        }
      }
      tick();

      host._cleanup = () => {
        io.disconnect();
        document.removeEventListener('visibilitychange', onVis);
        window.removeEventListener('resize', onResize);
      };
    })();

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      host._cleanup?.();
      if (renderer) {
        renderer.domElement.remove();
        renderer.dispose();
      }
      points?.geometry?.dispose();
      points?.material?.dispose();
    };
  }, [count, onFps]);

  return <div ref={hostRef} className={className} style={{ position: 'absolute', inset: 0 }} aria-hidden="true" />;
}
