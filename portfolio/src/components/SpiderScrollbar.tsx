import { useEffect, useId, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import { useMediaQuery } from '../hooks/useMediaQuery';
import './SpiderScrollbar.css';

const TOP_PAD = 10;
const BOTTOM_PAD = 10;
const DIRECTION_HYSTERESIS_PX = 8;
const CLIMB_FREQ = 0.018;

/**
 * Custom Spider-Man scrollbar fixed to the extreme right edge.
 *
 * - Scrolling down: hangs upside down from his silver web line with subtle velocity sway.
 * - Scrolling up: transitions into a 3/4 wall-crawling pose with a scroll-driven limb gait.
 * - Idle: holds current position and pose cleanly with zero idle animation loops.
 * - Desktop: supports dragging the hero and clicking along the rail.
 * - Mobile/touch: scales down (~20px sprite on 14px rail) and stays strictly decorative (`pointer-events: none`).
 */
export function SpiderScrollbar() {
  const uid = useId().replace(/:/g, '');
  const { pathname } = useLocation();
  const isDesktopInteractive = useMediaQuery('(pointer: fine) and (min-width: 769px)');
  const reducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)');

  const rootRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const heroRef = useRef<HTMLDivElement>(null);
  const swayRef = useRef<HTMLDivElement>(null);
  const webRef = useRef<HTMLDivElement>(null);

  const armLRef = useRef<SVGGElement>(null);
  const armRRef = useRef<SVGGElement>(null);
  const legLRef = useRef<SVGGElement>(null);
  const legRRef = useRef<SVGGElement>(null);
  const torsoRef = useRef<SVGGElement>(null);

  const isDesktopRef = useRef(isDesktopInteractive);
  const reducedRef = useRef(reducedMotion);
  isDesktopRef.current = isDesktopInteractive;
  reducedRef.current = reducedMotion;

  useEffect(() => {
    const root = rootRef.current;
    const hero = heroRef.current;
    const swayEl = swayRef.current;
    const webEl = webRef.current;
    if (!root || !hero || !swayEl || !webEl) return;

    let rafId = 0;
    let lastScrollY = window.scrollY;
    let directionAccum = 0;
    let pose: 'down' | 'up' = 'down';
    let swayDeg = 0;
    let swayVelocity = 0;
    let lastFrameTime = performance.now();

    let metrics = {
      maxScroll: 0,
      viewportH: window.innerHeight,
      spriteH: 48,
      travelRange: 0,
    };

    const measure = () => {
      const doc = document.documentElement;
      const viewportH = window.innerHeight;
      const maxScroll = Math.max(0, doc.scrollHeight - viewportH);
      const spriteH = hero.offsetHeight || (isDesktopRef.current ? 48 : 27);
      const travelRange = Math.max(0, viewportH - spriteH - TOP_PAD - BOTTOM_PAD);
      metrics = { maxScroll, viewportH, spriteH, travelRange };

      const scrollable = maxScroll > 2;
      root.dataset.scrollable = scrollable ? 'true' : 'false';
      return scrollable;
    };

    const applyLimbs = (scrollY: number) => {
      const armL = armLRef.current;
      const armR = armRRef.current;
      const legL = legLRef.current;
      const legR = legRRef.current;
      const torso = torsoRef.current;
      if (!armL || !armR || !legL || !legR || !torso) return;

      if (reducedRef.current) {
        armL.style.transform = '';
        armR.style.transform = '';
        legL.style.transform = '';
        legR.style.transform = '';
        torso.style.transform = '';
        return;
      }

      const phase = scrollY * CLIMB_FREQ + 1.0;
      const wave = Math.sin(phase);
      const counter = Math.cos(phase);

      armL.style.transform = `translate3d(0, ${(-wave * 3.4).toFixed(2)}px, 0) rotate(${(wave * 15).toFixed(2)}deg)`;
      armR.style.transform = `translate3d(0, ${(wave * 3.4).toFixed(2)}px, 0) rotate(${(-wave * 15).toFixed(2)}deg)`;
      legL.style.transform = `translate3d(0, ${(wave * 2.8).toFixed(2)}px, 0) rotate(${(-wave * 12).toFixed(2)}deg)`;
      legR.style.transform = `translate3d(0, ${(-wave * 2.8).toFixed(2)}px, 0) rotate(${(wave * 12).toFixed(2)}deg)`;
      torso.style.transform = `rotate(${(counter * 2.5).toFixed(2)}deg)`;
    };

    const syncPosition = () => {
      const scrollY = window.scrollY;
      const delta = scrollY - lastScrollY;
      lastScrollY = scrollY;

      if (Math.abs(delta) > 0.1) {
        if ((delta > 0 && directionAccum < 0) || (delta < 0 && directionAccum > 0)) {
          directionAccum = 0;
        }
        directionAccum += delta;

        if (directionAccum >= DIRECTION_HYSTERESIS_PX && pose !== 'down') {
          pose = 'down';
          root.dataset.pose = 'down';
        } else if (directionAccum <= -DIRECTION_HYSTERESIS_PX && pose !== 'up') {
          pose = 'up';
          root.dataset.pose = 'up';
        }

        // Subtle pendulum impulse only when hanging upside down and motion is enabled
        if (pose === 'down' && !reducedRef.current) {
          const impulse = Math.max(-7, Math.min(7, delta * 0.085));
          swayVelocity += impulse;
        }
      }

      // Position along track
      const progress = metrics.maxScroll > 0 ? Math.min(1, Math.max(0, scrollY / metrics.maxScroll)) : 0;
      const y = TOP_PAD + progress * metrics.travelRange;

      hero.style.transform = `translate3d(0, ${y.toFixed(2)}px, 0)`;
      hero.setAttribute('aria-valuenow', String(Math.round(progress * 100)));

      // Web thread stretches from top anchor (top: 9px) down to Spider-Man's attachment point
      const attachOffset = pose === 'down' ? metrics.spriteH * 0.14 : metrics.spriteH * 0.45;
      const webLength = Math.max(0, y + attachOffset - 9);
      webEl.style.transform = `scaleY(${webLength.toFixed(2)})`;

      // Update climbing limb gait when in climb pose
      if (pose === 'up') {
        applyLimbs(scrollY);
      }
    };

    const tickSway = (now: number) => {
      rafId = 0;
      const dt = Math.min(0.05, Math.max(0.001, (now - lastFrameTime) / 1000));
      lastFrameTime = now;

      // Damped spring settles sway smoothly back to vertical once scrolling stops
      if (!reducedRef.current && (Math.abs(swayDeg) > 0.03 || Math.abs(swayVelocity) > 0.03)) {
        const stiffness = 120;
        const damping = 14;
        const accel = -stiffness * swayDeg - damping * swayVelocity;
        swayVelocity += accel * dt;
        swayDeg += swayVelocity * dt;
        swayDeg = Math.max(-9, Math.min(9, swayDeg));
        swayEl.style.transform = `rotate(${swayDeg.toFixed(2)}deg)`;
        rafId = requestAnimationFrame(tickSway);
      } else if (swayDeg !== 0 || swayVelocity !== 0) {
        swayDeg = 0;
        swayVelocity = 0;
        swayEl.style.transform = 'rotate(0deg)';
      }
    };

    const scheduleSway = () => {
      if (!rafId && !reducedRef.current && (Math.abs(swayDeg) > 0.03 || Math.abs(swayVelocity) > 0.03)) {
        lastFrameTime = performance.now();
        rafId = requestAnimationFrame(tickSway);
      }
    };

    const onScroll = () => {
      syncPosition();
      scheduleSway();
    };

    const onResize = () => {
      measure();
      syncPosition();
      scheduleSway();
    };

    root.dataset.pose = pose;
    measure();
    syncPosition();

    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onResize, { passive: true });

    const ro = new ResizeObserver(() => {
      measure();
      syncPosition();
    });
    ro.observe(document.documentElement);
    ro.observe(document.body);

    // Desktop drag & click-on-track interaction
    let dragging = false;
    let grabOffsetY = 0;

    const scrollToPointerY = (clientY: number, grabOffset: number, instant: boolean) => {
      if (metrics.maxScroll <= 0 || metrics.travelRange <= 0) return;
      const targetHeroY = clientY - grabOffset;
      const progress = Math.min(1, Math.max(0, (targetHeroY - TOP_PAD) / metrics.travelRange));
      const targetScroll = progress * metrics.maxScroll;
      window.scrollTo({
        top: targetScroll,
        behavior: instant || reducedRef.current ? 'instant' : 'smooth',
      });
    };

    const onHeroPointerDown = (e: PointerEvent) => {
      if (!isDesktopRef.current || e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();

      const rect = hero.getBoundingClientRect();
      grabOffsetY = e.clientY - rect.top;
      dragging = true;
      root.dataset.dragging = 'true';
      document.documentElement.style.userSelect = 'none';
      hero.setPointerCapture(e.pointerId);
    };

    const onHeroPointerMove = (e: PointerEvent) => {
      if (!dragging) return;
      scrollToPointerY(e.clientY, grabOffsetY, true);
    };

    const stopDragging = (e: PointerEvent) => {
      if (!dragging) return;
      dragging = false;
      root.dataset.dragging = 'false';
      document.documentElement.style.userSelect = '';
      if (hero.hasPointerCapture(e.pointerId)) {
        hero.releasePointerCapture(e.pointerId);
      }
    };

    const track = trackRef.current;
    const onTrackPointerDown = (e: PointerEvent) => {
      if (!isDesktopRef.current || e.button !== 0) return;
      if (e.target === hero || hero.contains(e.target as Node)) return;
      scrollToPointerY(e.clientY, metrics.spriteH / 2, false);
    };

    hero.addEventListener('pointerdown', onHeroPointerDown);
    hero.addEventListener('pointermove', onHeroPointerMove);
    hero.addEventListener('pointerup', stopDragging);
    hero.addEventListener('pointercancel', stopDragging);
    track?.addEventListener('pointerdown', onTrackPointerDown);

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onResize);
      ro.disconnect();
      hero.removeEventListener('pointerdown', onHeroPointerDown);
      hero.removeEventListener('pointermove', onHeroPointerMove);
      hero.removeEventListener('pointerup', stopDragging);
      hero.removeEventListener('pointercancel', stopDragging);
      track?.removeEventListener('pointerdown', onTrackPointerDown);
      document.documentElement.style.userSelect = '';
    };
  }, [pathname]);

  const redGradId = `${uid}-red`;
  const blueGradId = `${uid}-blue`;
  const eyeGradId = `${uid}-eye`;
  const clipDownMaskId = `${uid}-clip-dm`;
  const clipDownChestId = `${uid}-clip-dc`;
  const clipUpMaskId = `${uid}-clip-um`;
  const clipUpTorsoId = `${uid}-clip-ut`;

  return (
    <div
      ref={rootRef}
      className="spider-scrollbar"
      data-scrollable="false"
      data-pose="down"
      data-dragging="false"
      aria-hidden={!isDesktopInteractive}
    >
      <div
        ref={trackRef}
        className="spider-scrollbar__track"
        data-cursor={isDesktopInteractive ? 'Scroll' : undefined}
      >
        <div className="spider-scrollbar__rail" />
        <div className="spider-scrollbar__anchor" />
        <div ref={webRef} className="spider-scrollbar__web" />
      </div>

      <div
        ref={heroRef}
        className="spider-scrollbar__hero"
        role={isDesktopInteractive ? 'scrollbar' : undefined}
        aria-controls={isDesktopInteractive ? 'main' : undefined}
        aria-orientation={isDesktopInteractive ? 'vertical' : undefined}
        aria-valuemin={isDesktopInteractive ? 0 : undefined}
        aria-valuemax={isDesktopInteractive ? 100 : undefined}
        aria-valuenow={isDesktopInteractive ? 0 : undefined}
        aria-label={isDesktopInteractive ? 'Page scroll position' : undefined}
        data-cursor={isDesktopInteractive ? 'Drag' : undefined}
      >
        <div ref={swayRef} className="spider-scrollbar__sway">
          <svg
            className="spider-scrollbar__svg"
            viewBox="0 0 72 96"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
          >
            <defs>
              <linearGradient id={redGradId} x1="20%" y1="0%" x2="80%" y2="100%">
                <stop offset="0%" stopColor="#ef4444" />
                <stop offset="55%" stopColor="#dc2626" />
                <stop offset="100%" stopColor="#991b1b" />
              </linearGradient>
              <linearGradient id={blueGradId} x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#3b6bff" />
                <stop offset="55%" stopColor="#254edb" />
                <stop offset="100%" stopColor="#162e8a" />
              </linearGradient>
              <linearGradient id={eyeGradId} x1="0%" y1="0%" x2="0%" y2="100%">
                <stop offset="0%" stopColor="#ffffff" />
                <stop offset="100%" stopColor="#dbe4f0" />
              </linearGradient>

              <clipPath id={clipDownMaskId}>
                <path d="M36 66 C44 66 47 72 45 79 C43 85 39 89 36 90 C33 89 29 85 27 79 C25 72 28 66 36 66 Z" />
              </clipPath>
              <clipPath id={clipDownChestId}>
                <path d="M30 41 L42 41 L40 46 L47 56 L43 65 L29 65 L25 56 L32 46 Z" />
              </clipPath>

              <clipPath id={clipUpMaskId}>
                <path d="M36 35 C40 34 43 30 45 24 C47 17 44 11 36 11 C28 11 25 17 27 24 C29 30 32 34 36 35 Z" />
              </clipPath>
              <clipPath id={clipUpTorsoId}>
                <path d="M25 35 L47 35 L40 46 L42 58 L30 58 L32 46 Z" />
              </clipPath>
            </defs>

            {/* POSE 1: HANGING UPSIDE DOWN FROM WEB (Scrolling Down) */}
            <g className="spider-scrollbar__pose spider-scrollbar__pose--down">
              {/* Left (back) leg & boot hooked onto web */}
              <path
                d="M33 44 C26 40 20 32 20 23 C20 20 24 19 27 21 C27 28 31 35 35 39 Z"
                fill={`url(#${blueGradId})`}
                stroke="#090a0f"
                strokeWidth="1.2"
                strokeLinejoin="round"
              />
              <path
                d="M20 23 C20 17 26 11 35 7 C37 6.5 37 10.5 35 11.5 C29 14.5 26 18 26.5 22.5 C24 23.5 21.5 23.5 20 23 Z"
                fill={`url(#${redGradId})`}
                stroke="#090a0f"
                strokeWidth="1.2"
                strokeLinejoin="round"
              />
              <path d="M22 19 L27 20.5 M25 14 L29.5 16" stroke="#090a0f" strokeWidth="0.7" opacity="0.8" />

              {/* Right (front) leg & boot hooked across web */}
              <path
                d="M39 44 C46 40 52 31 52 22 C52 19 48 18 45 20 C45 27 41 35 37 39 Z"
                fill={`url(#${blueGradId})`}
                stroke="#090a0f"
                strokeWidth="1.2"
                strokeLinejoin="round"
              />
              <path
                d="M52 22 C52 16 46 10 36 6 C34 5.5 34 9.5 36 10.5 C42 13.5 45.5 17 45 21.5 C47.5 22.5 50 22.5 52 22 Z"
                fill={`url(#${redGradId})`}
                stroke="#090a0f"
                strokeWidth="1.2"
                strokeLinejoin="round"
              />
              <path d="M50 18 L45 19.5 M47 13 L42.5 15" stroke="#090a0f" strokeWidth="0.7" opacity="0.8" />

              {/* Left arm reaching up to steady onto the web line */}
              <path
                d="M25 58 C17 55 13 48 15 41 C17 39 20.5 40 21.5 42.5 C21 46 24 50.5 28 53.5 Z"
                fill={`url(#${blueGradId})`}
                stroke="#090a0f"
                strokeWidth="1.2"
                strokeLinejoin="round"
              />
              <path
                d="M15 42 C16.5 35.5 25 32.5 33.5 32.5 C35 33 35 36 33 36.8 C27 37 22 39 21 43 Z"
                fill={`url(#${redGradId})`}
                stroke="#090a0f"
                strokeWidth="1.15"
                strokeLinejoin="round"
              />
              <path d="M18 39 L22 40 M23 35 L26 37" stroke="#090a0f" strokeWidth="0.65" opacity="0.75" />

              {/* Right arm hanging outward in relaxed web-slinger pose */}
              <path
                d="M47 58 C53.5 62 56.5 68 55 73 C53 74.5 50 73.5 49.5 71 C49.5 68 47 64 44 62 Z"
                fill={`url(#${blueGradId})`}
                stroke="#090a0f"
                strokeWidth="1.2"
                strokeLinejoin="round"
              />
              <path
                d="M55 72 C55.5 77 53 82.5 49 84 C47.5 84 47 82 48 80.5 C48.5 79 48 78 47 78.5 C46 79 45.5 77.5 46.5 76 C48 74 49.5 72 50 70.5 Z"
                fill={`url(#${redGradId})`}
                stroke="#090a0f"
                strokeWidth="1.15"
                strokeLinejoin="round"
              />
              <path d="M51 75 L54 76 M50 79.5 L53 80.5" stroke="#090a0f" strokeWidth="0.65" opacity="0.75" />

              {/* Inverted Muscular Torso */}
              <path
                d="M29 41 C26 48 23 56 25 63 C28 66 44 66 47 63 C49 56 46 48 43 41 Z"
                fill={`url(#${blueGradId})`}
                stroke="#090a0f"
                strokeWidth="1.25"
                strokeLinejoin="round"
              />
              {/* Crimson chest V-panel & belt */}
              <path
                d="M30 41 L42 41 L40 46 L47 56 L43 65 L29 65 L25 56 L32 46 Z"
                fill={`url(#${redGradId})`}
                stroke="#090a0f"
                strokeWidth="1"
                strokeLinejoin="round"
              />
              <g clipPath={`url(#${clipDownChestId})`} stroke="#090a0f" strokeWidth="0.65" opacity="0.72">
                <path d="M36 41 L36 65 M31 41 L28 65 M41 41 L44 65" />
                <path d="M25 46 Q36 48 47 46 M24 52 Q36 55 48 52 M25 58 Q36 61 47 58" />
              </g>
              {/* Chest spider emblem */}
              <g fill="#090a0f" stroke="#090a0f" strokeWidth="0.6" strokeLinecap="round">
                <ellipse cx="36" cy="54" rx="1.6" ry="2.5" />
                <path d="M34.5 53 L31.5 50.5 M34.5 54 L31 54.5 M34.5 55 L32 58 M37.5 53 L40.5 50.5 M37.5 54 L41 54.5 M37.5 55 L40 58" />
              </g>

              {/* Inverted Mask / Head */}
              <path
                d="M36 66 C44 66 47 72 45 79 C43 85 39 89 36 90 C33 89 29 85 27 79 C25 72 28 66 36 66 Z"
                fill={`url(#${redGradId})`}
                stroke="#090a0f"
                strokeWidth="1.3"
                strokeLinejoin="round"
              />
              {/* Mask web mesh */}
              <g clipPath={`url(#${clipDownMaskId})`} stroke="#090a0f" strokeWidth="0.65" opacity="0.72">
                <path d="M36 66 L36 90 M36 78 L26 70 M36 78 L46 70 M36 79 L25 80 M36 79 L47 80 M36 80 L30 89 M36 80 L42 89" />
                <circle cx="36" cy="78" r="5" fill="none" />
                <circle cx="36" cy="78" r="9.5" fill="none" />
              </g>
              {/* Expressive Inverted White Eyes */}
              <path
                d="M34.6 79.2 C31.8 79.6 27.6 77.2 27.2 72.4 C30.6 72.8 33.6 75.6 34.6 79.2 Z"
                fill="#090a0f"
              />
              <path
                d="M33.6 78.3 C31.4 78.4 28.7 76.6 28.4 73.6 C30.9 74 32.8 75.8 33.6 78.3 Z"
                fill={`url(#${eyeGradId})`}
              />
              <path
                d="M37.4 79.2 C40.2 79.6 44.4 77.2 44.8 72.4 C41.4 72.8 38.4 75.6 37.4 79.2 Z"
                fill="#090a0f"
              />
              <path
                d="M38.4 78.3 C40.6 78.4 43.3 76.6 43.6 73.6 C41.1 74 39.2 75.8 38.4 78.3 Z"
                fill={`url(#${eyeGradId})`}
              />
            </g>

            {/* POSE 2: 3/4 DORSAL WALL-CRAWL (Scrolling Up) */}
            <g className="spider-scrollbar__pose spider-scrollbar__pose--up">
              {/* Left Leg (pivoted at hip 30,59) */}
              <g ref={legLRef} className="spider-limb spider-limb--leg-l">
                <path
                  d="M34 56 C26 58 17 63 16 69 C16 72 20 73 23 71 C25 68 30 64 35 61 Z"
                  fill={`url(#${blueGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.2"
                  strokeLinejoin="round"
                />
                <path
                  d="M16 69 C16 75 21 81 28 84 C30 84 31 81.5 29 80 C25 77.5 22.5 74 23 70.5 C20.5 70 18 69.5 16 69 Z"
                  fill={`url(#${redGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.2"
                  strokeLinejoin="round"
                />
                <path d="M17.5 73 L23 73 M21 78 L26 77.5" stroke="#090a0f" strokeWidth="0.65" opacity="0.78" />
              </g>

              {/* Right Leg (pivoted at hip 42,59) */}
              <g ref={legRRef} className="spider-limb spider-limb--leg-r">
                <path
                  d="M38 56 C46 58 55 61 56 66 C56 69 52 70 49 68 C47 65 42 63 37 61 Z"
                  fill={`url(#${blueGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.2"
                  strokeLinejoin="round"
                />
                <path
                  d="M56 66 C56 72 51 77 45 80 C43 80 42 77.5 44 76 C47.5 74 49.5 71 49 67.5 C51.5 67 54 66.5 56 66 Z"
                  fill={`url(#${redGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.2"
                  strokeLinejoin="round"
                />
                <path d="M54.5 70 L49 70 M51 75 L46 74.5" stroke="#090a0f" strokeWidth="0.65" opacity="0.78" />
              </g>

              {/* Left Arm (pivoted at shoulder 25,35) */}
              <g ref={armLRef} className="spider-limb spider-limb--arm-l">
                <path
                  d="M29 36 C21 35 15 30 14 25 C15 22.5 19 22 21 24.5 C21.5 27.5 25 30.5 30 32.5 Z"
                  fill={`url(#${blueGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.2"
                  strokeLinejoin="round"
                />
                <path
                  d="M14 25 C14.5 19.5 19 14 25 11 C27 11 27.5 13.5 25.5 15 C22 17.5 20.5 20.5 21 24.5 Z"
                  fill={`url(#${redGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.15"
                  strokeLinejoin="round"
                />
                <path d="M16 20 L21 21 M19.5 15.5 L23.5 17.5" stroke="#090a0f" strokeWidth="0.65" opacity="0.78" />
              </g>

              {/* Right Arm (pivoted at shoulder 47,35) */}
              <g ref={armRRef} className="spider-limb spider-limb--arm-r">
                <path
                  d="M43 36 C51 35 57 32 58 27 C57 24.5 53 24 51 26.5 C50.5 29 47 31 42 32.5 Z"
                  fill={`url(#${blueGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.2"
                  strokeLinejoin="round"
                />
                <path
                  d="M58 27 C57.5 22 54 17 48.5 15 C46.5 15 46.5 17.5 48.5 18.5 C51.5 20.5 52 23.5 51 26.5 Z"
                  fill={`url(#${redGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.15"
                  strokeLinejoin="round"
                />
                <path d="M56 22.5 L51.5 23 M53 18.5 L49.5 20" stroke="#090a0f" strokeWidth="0.65" opacity="0.78" />
              </g>

              {/* Upright Torso + Consistent Two-Eyed Mask */}
              <g ref={torsoRef} className="spider-torso-rock">
                {/* Back/chest silhouette matching Pose 1 proportions */}
                <path
                  d="M25 34 C23 41 26 49 29 58 C31 60 41 60 43 58 C46 49 49 41 47 34 C44 31 28 31 25 34 Z"
                  fill={`url(#${blueGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.25"
                  strokeLinejoin="round"
                />
                {/* Red V-panel & belt matching Pose 1 */}
                <path
                  d="M25 35 L47 35 L40 46 L42 58 L30 58 L32 46 Z"
                  fill={`url(#${redGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1"
                  strokeLinejoin="round"
                />
                <path
                  d="M29.2 55.5 Q36 58.2 42.8 55.5 L42.3 59 Q36 61.5 29.7 59 Z"
                  fill={`url(#${redGradId})`}
                  stroke="#090a0f"
                  strokeWidth="0.9"
                />
                <g clipPath={`url(#${clipUpTorsoId})`} stroke="#090a0f" strokeWidth="0.65" opacity="0.72">
                  <path d="M36 33 L36 58 M28 34 L31 58 M44 34 L41 58" />
                  <path d="M25 39 Q36 36 47 39 M24 45 Q36 42 48 45 M25 51 Q36 48 47 51" />
                </g>
                {/* Spider emblem matching Pose 1 */}
                <g fill="#090a0f" stroke="#090a0f" strokeWidth="0.6" strokeLinecap="round">
                  <ellipse cx="36" cy="44" rx="1.6" ry="2.5" />
                  <path d="M34.5 43 L31.5 40.5 M34.5 44 L31 44.5 M34.5 45 L32 48 M37.5 43 L40.5 40.5 M37.5 44 L41 44.5 M37.5 45 L40 48" />
                </g>

                {/* Mask Head matching Pose 1 shape, webbing, and two angled white eyes */}
                <path
                  d="M36 35 C40 34 43 30 45 24 C47 17 44 11 36 11 C28 11 25 17 27 24 C29 30 32 34 36 35 Z"
                  fill={`url(#${redGradId})`}
                  stroke="#090a0f"
                  strokeWidth="1.3"
                  strokeLinejoin="round"
                />
                <g clipPath={`url(#${clipUpMaskId})`} stroke="#090a0f" strokeWidth="0.65" opacity="0.72">
                  <path d="M36 11 L36 35 M36 22 L26 14 M36 22 L46 14 M36 21.5 L25 22 M36 21.5 L47 22 M36 22 L30 33 M36 22 L42 33" />
                  <circle cx="36" cy="22" r="5" fill="none" />
                  <circle cx="36" cy="22" r="9.5" fill="none" />
                </g>
                {/* Matching expressive white eyes (tilted slightly upward as he climbs) */}
                <path
                  d="M34.6 22.2 C31.8 22.6 27.6 20.2 27.2 15.4 C30.6 15.8 33.6 18.6 34.6 22.2 Z"
                  fill="#090a0f"
                />
                <path
                  d="M33.6 21.3 C31.4 21.4 28.7 19.6 28.4 16.6 C30.9 17 32.8 18.8 33.6 21.3 Z"
                  fill={`url(#${eyeGradId})`}
                />
                <path
                  d="M37.4 22.2 C40.2 22.6 44.4 20.2 44.8 15.4 C41.4 15.8 38.4 18.6 37.4 22.2 Z"
                  fill="#090a0f"
                />
                <path
                  d="M38.4 21.3 C40.6 21.4 43.3 19.6 43.6 16.6 C41.1 17 39.2 18.8 38.4 21.3 Z"
                  fill={`url(#${eyeGradId})`}
                />
              </g>
            </g>
          </svg>
        </div>
      </div>
    </div>
  );
}
