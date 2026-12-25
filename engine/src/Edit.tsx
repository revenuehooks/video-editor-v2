import React from 'react';
import {AbsoluteFill, Easing, Img, Sequence, interpolate, staticFile, useCurrentFrame} from 'remotion';
import sets from './sets.json';

/* Draws build.json, which scripts/render.py works out from plan.json + words.json. All positions, sizes and word
   times arrive ready-made; nothing here is specific to one video. */
type Word = [string, number]; // text, frame inside the scene when it is spoken
type Line = {words: Word[]; y: number; size: number};
export type Scene = {
  from: number; dur: number; first: boolean; last: boolean; kind: 'speaker' | 'photo' | 'card'; set: keyof typeof sets; backdrop: 'arches' | 'disc' | 'plain';
  discY?: number; lines: Line[]; big?: {text: string; at: number; end: number; y: number; size: number; action: 'slam' | 'strike' | 'plain'}; plaque?: Line;
  speaker?: {src0: number; srcMax: number; x: number; y: number; w: number};
  photo?: {src: string; x: number; y: number; w: number; table?: number; framed?: boolean};
};
export type Props = {job: string; frames: number; scenes: Scene[]};

const CREAM = '#FFF3DB', WINE = '#6E1F35';
const FONT = 'Futura, "Century Gothic", sans-serif';
const cl = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const out = Easing.out(Easing.cubic);

/* one continuous forward push: slow drift inside a scene, fast through each cut. IN_ZOOM is mirrored in render.py */
const IN_ZOOM = 0.86;
const useCam = (sc: Scene) => {
  const f = useCurrentFrame(), d = sc.dur, a = Math.min(9, d / 3), b = Math.min(5, d / 4);
  const inn = sc.first ? 1 : interpolate(f, [0, a], [IN_ZOOM, 1], {...cl, easing: Easing.out(Easing.exp)});
  const ext = sc.last ? 1 : interpolate(f, [d - b, d], [1, 1.32], {...cl, easing: Easing.in(Easing.cubic)});
  const blur = (sc.first ? 0 : interpolate(f, [0, 4], [9, 0], cl)) + (sc.last ? 0 : interpolate(f, [d - 4, d], [0, 9], cl));
  return {s: inn * ext * (1 + 0.06 * (f / d)), blur, drift: f / d};
};

const Backdrop: React.FC<{sc: Scene}> = ({sc}) => {
  const c = useCam(sc), f = useCurrentFrame(), P = sets[sc.set];
  if (sc.backdrop === 'plain') return null;
  if (sc.backdrop === 'disc') {
    const r = interpolate(f, [0, 9], [0.82, 1], {...cl, easing: out});
    return <>{[[1060, CREAM], [1024, P.ring], [964, P.disc]].map(([d, bg], k) => <div key={k} style={{position: 'absolute', left: 540 - Number(d) / 2, top: (sc.discY ?? 1010) - Number(d) / 2, width: Number(d), height: Number(d), borderRadius: '50%', background: String(bg), transform: `scale(${r})`}} />)}</>;
  }
  return <>{P.arches.map((col, k) => {
    const w = 1500 - k * 230;
    return <div key={k} style={{position: 'absolute', left: 540 - w / 2, top: 60 + k * 105, width: w, height: 2600, borderRadius: `${w / 2}px ${w / 2}px 0 0`, background: col, boxShadow: 'inset 0 0 0 5px rgba(255,243,219,.42)', transformOrigin: '50% 900px', transform: `scale(${1 + (P.arches.length - k) * 0.022 * c.drift})`}} />;
  })}</>;
};
const Small: React.FC<{line: Line; c: string}> = ({line, c}) => {
  const f = useCurrentFrame();
  return (
    <div style={{position: 'absolute', left: -100, right: -100, top: line.y, textAlign: 'center', font: `500 ${line.size}px ${FONT}`, letterSpacing: '0.08em', color: c, whiteSpace: 'pre', textTransform: 'uppercase'}}>
      {line.words.map(([w, at], k) => {
        const p = interpolate(f, [at - 1, at + 3], [0, 1], {...cl, easing: out});
        return <span key={k} style={{display: 'inline-block', opacity: p, transform: `translateY(${(1 - p) * 26}px)`, marginRight: k < line.words.length - 1 ? '0.3em' : 0}}>{w}</span>;
      })}
    </div>
  );
};
/* text over the lower part of a picture always sits on a cream label, so it reads on anything */
const Plaque: React.FC<{line: Line}> = ({line}) => {
  const f = useCurrentFrame(), at = line.words[0][1];
  const p = interpolate(f, [at - 3, at + 2], [0, 1], {...cl, easing: out});
  return (
    <div style={{position: 'absolute', left: 0, right: 0, top: line.y, display: 'flex', justifyContent: 'center', opacity: p, transform: `translateY(${(1 - p) * 40}px)`}}>
      <div style={{background: CREAM, boxShadow: `inset 0 0 0 5px ${CREAM}, inset 0 0 0 9px ${WINE}`, borderRadius: 14, padding: `${line.size * 0.32}px ${line.size * 0.6}px`, position: 'relative', height: line.size * 1.9, boxSizing: 'border-box'}}>
        <div style={{visibility: 'hidden', font: `500 ${line.size}px ${FONT}`, letterSpacing: '0.08em', whiteSpace: 'pre', textTransform: 'uppercase'}}>{line.words.map((w) => w[0]).join(' ')}</div>
        <Small line={{...line, y: line.size * 0.32}} c={WINE} />
      </div>
    </div>
  );
};
const Big: React.FC<{sc: Scene}> = ({sc}) => {
  const f = useCurrentFrame(), b = sc.big!, P = sets[sc.set], slam = b.action !== 'plain';
  const p = interpolate(f, [b.at - 1, b.at + (slam ? 4 : 2)], [0, 1], {...cl, easing: Easing.out(Easing.exp)});
  return <div style={{position: 'absolute', left: -600, right: -600, top: b.y, textAlign: 'center', whiteSpace: 'pre', font: `700 ${b.size}px ${FONT}`, lineHeight: 1, letterSpacing: '-0.01em', color: P.ink, textTransform: 'uppercase', textShadow: `0 ${b.size * 0.035}px 0 ${P.shade}`, opacity: Math.min(1, p * 1.4), transform: `scale(${slam ? 1.7 - 0.7 * p : 1})`, filter: slam && p < 0.97 ? `blur(${(1 - p) * 14}px)` : undefined}}>{b.text}</div>;
};
const Strike: React.FC<{sc: Scene}> = ({sc}) => {
  const f = useCurrentFrame(), b = sc.big!, h = Math.max(20, b.size * 0.17);
  const k = interpolate(f, [b.end, b.end + 5], [0, 1], {...cl, easing: Easing.inOut(Easing.cubic)});
  return k > 0 ? <div style={{position: 'absolute', left: 30, top: b.y + b.size * 0.6 - h / 2, width: 1020 * k, height: h, background: sets[sc.set].strike, boxShadow: `0 6px 0 ${WINE}`, transform: 'rotate(-2deg)', transformOrigin: '50% 50%'}} /> : null;
};
const SceneView: React.FC<{sc: Scene; job: string}> = ({sc, job}) => {
  const f = useCurrentFrame(), c = useCam(sc), P = sets[sc.set], sp = sc.speaker, ph = sc.photo;
  const t = sc.big && sc.big.action !== 'plain' ? f - sc.big.at - 1 : -1;
  const amp = t >= 0 ? 16 * Math.exp(-t / 2.6) : 0;
  return (
    <AbsoluteFill style={{background: P.wall, overflow: 'hidden'}}>
      <AbsoluteFill style={{transform: `translate(${amp * Math.sin(t * 2.4)}px, ${amp * Math.cos(t * 2.9)}px) scale(${c.s})`, filter: c.blur > 0.2 ? `blur(${c.blur}px)` : undefined}}>
        <Backdrop sc={sc} />
        {ph?.table !== undefined && <div style={{position: 'absolute', left: -400, right: -400, top: ph.table, height: 2600, background: '#7B2438'}} />}
        {/* words go behind the subject, except on it where they would be hidden */}
        {sc.lines.map((l, k) => <Small key={k} line={l} c={P.ink} />)}
        {sc.big && <Big sc={sc} />}
        {ph && (ph.framed
          ? <div style={{position: 'absolute', left: ph.x, top: ph.y, width: ph.w, padding: 26, boxSizing: 'border-box', background: CREAM, boxShadow: `inset 0 0 0 10px ${CREAM}, inset 0 0 0 15px ${P.strike}, 0 16px 0 rgba(58,15,27,.25)`}}><Img src={staticFile(`jobs/${job}/photos/${ph.src}`)} style={{width: '100%', display: 'block'}} /></div>
          : <Img src={staticFile(`jobs/${job}/photos/${ph.src}`)} style={{position: 'absolute', left: ph.x, top: ph.y, width: ph.w, maxWidth: 'none', transformOrigin: `${540 - ph.x}px ${960 - ph.y}px`, transform: `scale(${1 + 0.08 * c.drift})`}} />)}
        {sp && <Img src={staticFile(`jobs/${job}/speaker/${String(Math.min(sp.srcMax, sp.src0 + f)).padStart(5, '0')}.webp`)} style={{position: 'absolute', left: sp.x, top: sp.y, width: sp.w, maxWidth: 'none'}} />}
        {sc.big?.action === 'strike' && <Strike sc={sc} />}
        {sc.plaque && <Plaque line={sc.plaque} />}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
const Film: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <>
      <AbsoluteFill style={{background: '#FFE2B0', mixBlendMode: 'multiply', opacity: 0.22}} />
      <svg width={1080} height={1920} style={{position: 'absolute', mixBlendMode: 'soft-light', opacity: 0.22}}>
        <filter id="g"><feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves={2} seed={Math.floor(f / 2) % 97} /><feColorMatrix type="saturate" values="0" /></filter>
        <rect width={1080} height={1920} filter="url(#g)" />
      </svg>
    </>
  );
};
export const Edit: React.FC<Props> = ({job, scenes}) => (
  <AbsoluteFill style={{background: '#F3B6B5'}}>
    {scenes.map((sc, i) => <Sequence key={i} from={sc.from} durationInFrames={sc.dur}><SceneView sc={sc} job={job} /></Sequence>)}
    <Film />
  </AbsoluteFill>
);
