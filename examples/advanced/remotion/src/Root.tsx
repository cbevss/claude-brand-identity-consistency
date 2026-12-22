import {Composition} from 'remotion';
import {EndCard, Layer} from './EndCard';
import cut from './motion.json';

export const sizes = {
  '16x9': [1280, 720],
  '1x1': [1080, 1080],
  '4x5': [1080, 1350],
  '9x16': [1080, 1920],
} as const;

export const Root: React.FC = () => (
  <>
    {Object.entries(sizes).map(([id, [width, height]]) => (
      <Composition
        key={id} id={`end-${id}`} component={EndCard} width={width} height={height}
        fps={cut.fps} durationInFrames={60} defaultProps={{layer: 'all' as Layer}}
      />
    ))}
  </>
);
