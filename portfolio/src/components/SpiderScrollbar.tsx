import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import spiderCrawlUrl from '../assets/spider/spider-crawl.webp';
import spiderDownUrl from '../assets/spider/spider-down.webp';
import { useMediaQuery } from '../hooks/useMediaQuery';
import './SpiderScrollbar.css';

const TOP_PAD = 10;
const BOTTOM_PAD = 10;
const DIRECTION_HYSTERESIS_PX = 8;
const CRAWL_FRAMES = 24;
const CRAWL_COLS = 6;
const CRAWL_ROWS = 4;
const CRAWL_PX_PER_CYCLE = 290;

/**
 * Custom 3D-rendered Spider-Man scrollbar anchored to the right viewport edge.
 *
 * - Scrolling down: hangs upside down from his silver web line with boots pinching
 *   the thread, hands gripping the line, damped pendulum swing, and subtle web bounce.
 * - Scrolling up: transitions into a 24-frame dorsal wall-crawling climb loop with
 *   smooth velocity-interpolated frame stepping and zero idle animation loops.
 * - Desktop: supports dragging the hero and clicking along the rail.
 * - Mobile/touch: scales down (18×24px sprite on 14px rail) and stays decorative (`pointer-events: none`).
 */
export function SpiderScrollbar() {
  const { pathname } = useLocation();
  const isDesktopInteractive = useMediaQuery('(pointer: fine) and (min-width: 769px)');
  const reducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)');

  const rootRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const heroRef = useRef<HTMLDivElement>(null);
  const swayRef = useRef<HTMLDivElement>(null);
  const webRef = useRef<HTMLDivElement>(null);
  const crawlStripRef = useRef<HTMLImageElement>(null);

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
    let bounceY = 0;
    let bounceVelocity = 0;
    let targetClimbPhase = Math.max(0, -window.scrollY) / CRAWL_PX_PER_CYCLE;
    let currentClimbPhase = targetClimbPhase;
    let lastFrameTime = performance.now();
    let lastCrawlFrame = -1;
    let currentY = TOP_PAD;

    let metrics = {
      maxScroll: 0,
      viewportH: window.innerHeight,
      spriteH: 64,
      travelRange: 0,
    };

    const measure = () => {
      const doc = document.documentElement;
      const viewportH = window.innerHeight;
      const maxScroll = Math.max(0, doc.scrollHeight - viewportH);
      const spriteH = hero.offsetHeight || (isDesktopRef.current ? 64 : 24);
      const travelRange = Math.max(0, viewportH - spriteH - TOP_PAD - BOTTOM_PAD);
      metrics = { maxScroll, viewportH, spriteH, travelRange };

      const scrollable = maxScroll > 2;
      root.dataset.scrollable = scrollable ? 'true' : 'false';
      return scrollable;
    };

    const renderClimbFrame = (phaseValue: number) => {
      const strip = crawlStripRef.current;
      if (!strip) return;

      const wrapped = ((phaseValue % 1) + 1) % 1;
      const frameIndex = reducedRef.current ? 0 : Math.floor(wrapped * CRAWL_FRAMES) % CRAWL_FRAMES;
      if (frameIndex !== lastCrawlFrame) {
        lastCrawlFrame = frameIndex;
        const col = frameIndex % CRAWL_COLS;
        const row = Math.floor(frameIndex / CRAWL_COLS);
        const xPct = (col * 100) / CRAWL_COLS;
        const yPct = (row * 100) / CRAWL_ROWS;
        strip.style.transform = `translate3d(-${xPct.toFixed(4)}%, -${yPct.toFixed(4)}%, 0)`;
      }
    };

    const updateWebLength = (y: number, extraBounce: number) => {
      // Attach right where his clamped red boots pinch the thread (or center torso while climbing)
      const attachOffset = pose === 'down' ? metrics.spriteH * 0.09 : metrics.spriteH * 0.45;
      const webLength = Math.max(0, y + extraBounce + attachOffset - 9);
      webEl.style.transform = `scaleY(${webLength.toFixed(2)})`;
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
          // Snap climb phase immediately to current scrollY so direction reversal never plays backward
          targetClimbPhase = -scrollY / CRAWL_PX_PER_CYCLE;
          currentClimbPhase = targetClimbPhase;
          renderClimbFrame(currentClimbPhase);
        }

        if (!reducedRef.current) {
          if (pose === 'down') {
            const impulse = Math.max(-7.5, Math.min(7.5, delta * 0.09));
            swayVelocity += impulse;
            bounceVelocity += Math.max(-28, Math.min(28, delta * 0.35));
          } else {
            // Subtle body momentum while climbing rapidly
            const leanImpulse = Math.max(-3.5, Math.min(3.5, delta * 0.04));
            swayVelocity += leanImpulse;
          }
        }
      }

      const progress = metrics.maxScroll > 0 ? Math.min(1, Math.max(0, scrollY / metrics.maxScroll)) : 0;
      currentY = TOP_PAD + progress * metrics.travelRange;

      hero.style.transform = `translate3d(0, ${currentY.toFixed(2)}px, 0)`;
      hero.setAttribute('aria-valuenow', String(Math.round(progress * 100)));

      if (pose === 'up') {
        targetClimbPhase = -scrollY / CRAWL_PX_PER_CYCLE;
        if (reducedRef.current) {
          currentClimbPhase = targetClimbPhase;
          renderClimbFrame(currentClimbPhase);
        }
      }

      updateWebLength(currentY, pose === 'down' ? bounceY : 0);
    };

    const tickMotion = (now: number) => {
      rafId = 0;
      const dt = Math.min(0.05, Math.max(0.001, (now - lastFrameTime) / 1000));
      lastFrameTime = now;

      let active = false;

      if (!reducedRef.current) {
        // 1. Damped pendulum & elastic web silk bounce
        if (Math.abs(swayDeg) > 0.03 || Math.abs(swayVelocity) > 0.03) {
          const stiffness = pose === 'down' ? 95 : 140;
          const damping = pose === 'down' ? 11 : 16;
          swayVelocity += (-stiffness * swayDeg - damping * swayVelocity) * dt;
          swayDeg = Math.max(-9, Math.min(9, swayDeg + swayVelocity * dt));
          active = true;
        } else {
          swayDeg = 0;
          swayVelocity = 0;
        }

        const targetBounce = pose === 'down' ? bounceY : 0;
        if (pose === 'down' && (Math.abs(bounceY) > 0.04 || Math.abs(bounceVelocity) > 0.04)) {
          bounceVelocity += (-180 * bounceY - 14 * bounceVelocity) * dt;
          bounceY = Math.max(-4, Math.min(4, bounceY + bounceVelocity * dt));
          active = true;
        } else {
          bounceY = 0;
          bounceVelocity = 0;
        }

        swayEl.style.transform = `translate3d(0, ${(pose === 'down' ? bounceY : 0).toFixed(2)}px, 0) rotate(${swayDeg.toFixed(2)}deg)`;
        if (targetBounce !== 0 || bounceY !== 0) {
          updateWebLength(currentY, pose === 'down' ? bounceY : 0);
        }

        // 2. Smooth 24-frame climbing interpolation when scrolling up
        const phaseDiff = targetClimbPhase - currentClimbPhase;
        if (pose === 'up' && Math.abs(phaseDiff) > 0.004) {
          // Smooth exponential catch-up so stepped mouse wheels glide cleanly through intermediate frames
          const blend = 1 - Math.exp(-22 * dt);
          currentClimbPhase += phaseDiff * blend;
          renderClimbFrame(currentClimbPhase);
          active = true;
        } else if (pose === 'up' && currentClimbPhase !== targetClimbPhase) {
          currentClimbPhase = targetClimbPhase;
          renderClimbFrame(currentClimbPhase);
        }
      }

      if (active) {
        rafId = requestAnimationFrame(tickMotion);
      }
    };

    const scheduleMotion = () => {
      if (rafId || reducedRef.current) return;
      const needsSway = Math.abs(swayDeg) > 0.03 || Math.abs(swayVelocity) > 0.03;
      const needsBounce = pose === 'down' && (Math.abs(bounceY) > 0.04 || Math.abs(bounceVelocity) > 0.04);
      const needsClimb = pose === 'up' && Math.abs(targetClimbPhase - currentClimbPhase) > 0.004;
      if (needsSway || needsBounce || needsClimb) {
        lastFrameTime = performance.now();
        rafId = requestAnimationFrame(tickMotion);
      }
    };

    const onScroll = () => {
      syncPosition();
      scheduleMotion();
    };

    const onResize = () => {
      measure();
      syncPosition();
      scheduleMotion();
    };

    root.dataset.pose = pose;
    measure();
    renderClimbFrame(currentClimbPhase);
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
          <div className="spider-scrollbar__pose spider-scrollbar__pose--down">
            <img
              className="spider-scrollbar__img"
              src={spiderDownUrl}
              alt=""
              width={144}
              height={192}
              draggable={false}
              decoding="async"
            />
          </div>
          <div className="spider-scrollbar__pose spider-scrollbar__pose--up">
            <img
              ref={crawlStripRef}
              className="spider-scrollbar__strip"
              src={spiderCrawlUrl}
              alt=""
              width={864}
              height={768}
              draggable={false}
              decoding="async"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
