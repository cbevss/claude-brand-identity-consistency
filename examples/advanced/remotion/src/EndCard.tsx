import {AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {colors, easing, scale, typography} from './theme';
import cut from './motion.json';

export type Layer = 'all' | 'logo' | 'others';

// Progress 0..1 of a named entry in motion.json, on the brand's own curve.
const useMotion = (name: string) => {
  const frame = useCurrentFrame();
  const m = cut.motion.find((item) => item.name === name)!;
  return interpolate(frame, [m.delay, m.delay + m.frames], [0, 1], {
    easing: easing(m.easing as Parameters<typeof easing>[0]),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
};

export const EndCard: React.FC<{layer: Layer}> = ({layer}) => {
  const {width, height} = useVideoConfig();
  const short = Math.min(width, height);
  const s = scale(width, height);
  const lamp = useMotion('lamp rise');
  const headline = useMotion('headline in');
  const accent = useMotion('accent wipe');
  const unit = short * 0.26;
  const top = height * 0.13;
  const logoHeight = Math.round(short * 0.09);
  const type = typography['type.headline'];
  const others = layer !== 'logo';

  return (
    <AbsoluteFill style={{backgroundColor: layer === 'all' ? colors['color.background'] : 'transparent'}}>
      {others && (
        <>
          <svg width={width} height={height} style={{position: 'absolute', opacity: lamp}}>
            <g transform={`translate(${width / 2}, ${top + (1 - lamp) * unit * 0.2})`}>
              <polygon
                points={`${-unit * 0.32},0 ${unit * 0.32},0 ${unit * 0.6},${unit * 0.55} ${-unit * 0.6},${unit * 0.55}`}
                fill={colors['color.tide']}
              />
              <rect x={-unit * 0.05} y={unit * 0.55} width={unit * 0.1} height={unit * 0.6} fill={colors['color.sand']} />
              <rect x={-unit * 0.35} y={unit * 1.15} width={unit * 0.7} height={unit * 0.13} fill={colors['color.sand']} />
            </g>
          </svg>
          <div
            style={{
              position: 'absolute', top: height * 0.62, width: '100%', textAlign: 'center',
              transform: `translateY(-50%) translateY(${(1 - headline) * 24 * s}px)`, opacity: headline,
              color: colors['color.text'], fontFamily: type.fontFamily, fontWeight: type.fontWeight,
              fontSize: type.fontSize * s * 0.75, lineHeight: type.lineHeight,
            }}
          >
            {cut.supers[0]}
          </div>
          <div
            style={{
              position: 'absolute', left: width / 2 - short * 0.09, top: height * 0.69,
              width: short * 0.18 * accent, height: short * 0.012, backgroundColor: colors['color.accent'],
            }}
          />
        </>
      )}
      {layer !== 'others' && (
        <Img
          src={staticFile('logo.png')}
          style={{
            position: 'absolute', height: logoHeight, width: logoHeight * 4,
            left: Math.round(width / 2 - logoHeight * 2), top: Math.round(height * 0.84 - logoHeight / 2),
          }}
        />
      )}
    </AbsoluteFill>
  );
};
