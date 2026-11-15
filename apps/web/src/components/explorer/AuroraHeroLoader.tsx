"use client";

import { useEffect, useRef, useState } from "react";
import styles from "./AuroraHeroLoader.module.css";

export const HERO_LOADER_DURATION_MS = 2500;
export const HERO_REDUCED_MOTION_DURATION_MS = 1200;

interface AuroraHeroLoaderProps {
  onComplete?: () => void;
  autoPlay?: boolean;
}

export function AuroraHeroLoader({ onComplete, autoPlay = true }: AuroraHeroLoaderProps) {
  const [state, setState] = useState<"playing" | "complete" | "hidden">(autoPlay ? "playing" : "hidden");
  const completedRef = useRef(false);

  const finish = () => {
    if (completedRef.current) return;
    completedRef.current = true;
    setState("complete");
    onComplete?.();
    // After fade-out transition (420ms), remove from layout entirely
    setTimeout(() => {
      setState("hidden");
    }, 450);
  };

  useEffect(() => {
    if (!autoPlay || completedRef.current) return;

    const isReduced = typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const duration = isReduced ? HERO_REDUCED_MOTION_DURATION_MS : HERO_LOADER_DURATION_MS;

    const timer = setTimeout(finish, duration);

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" || e.key === " " || e.key === "Enter") {
        finish();
      }
    };
    window.addEventListener("keydown", onKeyDown);

    return () => {
      clearTimeout(timer);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [autoPlay]);

  if (state === "hidden") return null;

  return (
    <div
      id="aurora-hero-loader"
      className={styles.auroraLoader}
      data-state={state}
      role="img"
      aria-label="Aurora mission symbol initialization"
      aria-hidden={state === "complete"}
      onClick={finish}
      tabIndex={0}
      title="Click or press Escape to skip"
    >
      <div className={styles.auroraSymbolStage}>
        <svg
          className={styles.auroraChoreographySvg}
          viewBox="0 0 484 369"
          width="484"
          height="369"
          aria-hidden="true"
          focusable="false"
        >
          <defs>
            <filter id="hero-filter-soft-halo" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="5.5" result="blur" />
            </filter>
            <filter id="hero-filter-cyan-glow" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="3.8" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
            <filter id="hero-filter-mask-feather" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="7" />
            </filter>

            <radialGradient id="hero-grad-star-halo" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.92" />
              <stop offset="38%" stopColor="#BDF8FF" stopOpacity="0.4" />
              <stop offset="100%" stopColor="#05070B" stopOpacity="0" />
            </radialGradient>

            <linearGradient id="hero-grad-orbital-highlight" x1="0%" y1="100%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#1CE6FF" stopOpacity="0.12" />
              <stop offset="55%" stopColor="#62F5FF" stopOpacity="0.88" />
              <stop offset="92%" stopColor="#FFFFFF" stopOpacity="0.98" />
              <stop offset="100%" stopColor="#62F5FF" stopOpacity="0" />
            </linearGradient>

            <linearGradient id="hero-grad-metallic-sheen" x1="15%" y1="95%" x2="75%" y2="5%">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0" />
              <stop offset="46%" stopColor="#E6F9FF" stopOpacity="0.24" />
              <stop offset="52%" stopColor="#FFFFFF" stopOpacity="0.4" />
              <stop offset="58%" stopColor="#E6F9FF" stopOpacity="0.2" />
              <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
            </linearGradient>

            <radialGradient id="hero-grad-amber-highlight" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#FFB347" stopOpacity="0.6" />
              <stop offset="48%" stopColor="#FF7B00" stopOpacity="0.24" />
              <stop offset="100%" stopColor="#05070B" stopOpacity="0" />
            </radialGradient>

            {/* 1. Exact clip for the 4-point star inside the A aperture (centroid 249.0, 147.8) */}
            <clipPath id="hero-clip-star-region">
              <polygon points="249.0,114 281,147.8 249.0,181 217,147.8" />
            </clipPath>

            {/* 2. Exact clip & progressive stroke mask for the cyan orbital sweep curve */}
            <clipPath id="hero-clip-orbital-ribbon">
              <path d="M 7 362 L 90 272 L 172 222 L 252 187 L 334 161 L 410 150 L 446 158 L 458 184 L 448 214 L 434 224 L 436 194 L 422 175 L 370 175 L 290 193 L 210 223 L 132 264 L 62 320 Z" />
            </clipPath>

            <mask id="hero-mask-orbital-progressive" maskUnits="userSpaceOnUse">
              <rect width="484" height="369" fill="#000000" />
              <path
                className={styles.animOrbitalMaskStroke}
                d="M 9 359 C 110 272, 210 208, 320 175 C 382 156, 438 156, 450 183 C 454 196, 446 210, 437 220"
                fill="none"
                stroke="#FFFFFF"
                strokeWidth="46"
                strokeLinecap="round"
                pathLength="1000"
              />
            </mask>

            {/* 3A. Directional stroke mask revealing the metallic letter A */}
            <clipPath id="hero-clip-letter-a-only">
              <path d="M 6 362 L 238 6 L 262 6 L 483 360 L 384 306 L 249 82 L 214 148 L 222 184 L 110 268 Z" />
            </clipPath>

            <mask id="hero-mask-letter-a-progressive" maskUnits="userSpaceOnUse">
              <rect width="484" height="369" fill="#000000" />
              <g filter="url(#hero-filter-mask-feather)">
                <path
                  className={styles.animLetterAMask}
                  d="M 128 246 L 249.0 8 L 470 354"
                  fill="none"
                  stroke="#FFFFFF"
                  strokeWidth="118"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  pathLength="1000"
                />
                <path
                  className={styles.animLetterAMask}
                  d="M 148 232 L 9 359"
                  fill="none"
                  stroke="#FFFFFF"
                  strokeWidth="110"
                  strokeLinecap="round"
                  pathLength="1000"
                />
              </g>
            </mask>

            {/* 3B. Progressive mask for the lunar surface dome and amber beacon */}
            <clipPath id="hero-clip-lunar-amber-region">
              <path d="M 22 362 Q 124 270 238 268 L 240 204 L 260 204 L 262 268 Q 380 272 482 362 Z" />
            </clipPath>

            <mask id="hero-mask-lunar-amber-progressive" maskUnits="userSpaceOnUse">
              <rect width="484" height="369" fill="#000000" />
              <g filter="url(#hero-filter-mask-feather)">
                <path
                  className={styles.animLunarAmberMask}
                  d="M 249.5 204 L 249.5 304 M 26 358 Q 249.5 268 478 358"
                  fill="none"
                  stroke="#FFFFFF"
                  strokeWidth="104"
                  strokeLinecap="round"
                  pathLength="1000"
                />
              </g>
            </mask>
          </defs>

          {/* STAGE 3A: Metallic Letter A */}
          <g
            className={styles.layerLetterA}
            clipPath="url(#hero-clip-letter-a-only)"
            mask="url(#hero-mask-letter-a-progressive)"
          >
            <image
              href="/public/aurora-symbol-transparent.svg"
              width="484"
              height="369"
              preserveAspectRatio="xMidYMid meet"
            />
            <rect
              className={styles.animMetallicSheen}
              x="-80"
              y="-40"
              width="640"
              height="450"
              fill="url(#hero-grad-metallic-sheen)"
              style={{ mixBlendMode: "screen" }}
            />
          </g>

          {/* STAGE 3B: Lunar Surface & Amber Marker */}
          <g
            className={styles.layerLunarAmber}
            clipPath="url(#hero-clip-lunar-amber-region)"
            mask="url(#hero-mask-lunar-amber-progressive)"
          >
            <image
              href="/public/aurora-symbol-transparent.svg"
              width="484"
              height="369"
              preserveAspectRatio="xMidYMid meet"
            />
          </g>

          {/* Warm Amber Highlight & Beacon Spire */}
          <g className={styles.animAmberGlow} pointerEvents="none">
            <ellipse
              cx="250"
              cy="290"
              rx="42"
              ry="18"
              fill="url(#hero-grad-amber-highlight)"
              filter="url(#hero-filter-soft-halo)"
            />
            <line
              x1="249.5"
              y1="290"
              x2="249.5"
              y2="208"
              stroke="#FFB84D"
              strokeWidth="2.2"
              strokeLinecap="round"
              opacity="0.72"
              filter="url(#hero-filter-cyan-glow)"
            />
          </g>

          {/* STAGE 2: Cyan Orbital Sweep */}
          <g
            className={styles.layerOrbitalSweep}
            clipPath="url(#hero-clip-orbital-ribbon)"
            mask="url(#hero-mask-orbital-progressive)"
          >
            <image
              href="/public/aurora-symbol-transparent.svg"
              width="484"
              height="369"
              preserveAspectRatio="xMidYMid meet"
            />
          </g>

          {/* Luminous cyan highlight traveling along the orbital curve */}
          <path
            className={styles.animOrbitalHighlightTrace}
            d="M 9 359 C 110 272, 210 208, 320 175 C 382 156, 438 156, 450 183 C 454 196, 446 210, 437 220"
            fill="none"
            stroke="url(#hero-grad-orbital-highlight)"
            strokeWidth="6.5"
            strokeLinecap="round"
            filter="url(#hero-filter-cyan-glow)"
            pathLength="1000"
          />

          {/* STAGE 1: Four-Point Star Ignition */}
          <g className={styles.layerStarArtwork} clipPath="url(#hero-clip-star-region)">
            <image
              href="/public/aurora-symbol-transparent.svg"
              width="484"
              height="369"
              preserveAspectRatio="xMidYMid meet"
            />
          </g>

          <g className={styles.animStarIgnition}>
            <circle cx="249.0" cy="147.8" r="24" fill="url(#hero-grad-star-halo)" />
            <path
              d="M 249.0 118.8 Q 249.0 147.8 277.0 147.8 Q 249.0 147.8 249.0 176.8 Q 249.0 147.8 221.0 147.8 Q 249.0 147.8 249.0 118.8 Z"
              fill="#FFFFFF"
              opacity="0.88"
            />
            <circle cx="249.0" cy="147.8" r="2.4" fill="#FFFFFF" />
          </g>

          {/* STAGE 4: Complete Official Symbol Lockup */}
          <image
            id="aurora-hero-symbol-img"
            className={styles.layerCompleteSymbol}
            href="/public/aurora-symbol-transparent.svg"
            width="484"
            height="369"
            preserveAspectRatio="xMidYMid meet"
          />
        </svg>
      </div>
      <div className={styles.skipHint}>Click or press Esc to enter</div>
    </div>
  );
}
