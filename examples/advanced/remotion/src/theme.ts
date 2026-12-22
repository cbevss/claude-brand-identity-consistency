// Generated from the brand token file by export_tokens.py. Edit the tokens, not this file.
import {Easing} from 'remotion';

export const colors = {
  "color.ink": "#14222b",
  "color.paper": "#f4efe6",
  "color.tide": "#1f6f8b",
  "color.ember": "#e2574c",
  "color.sand": "#d9c7a3",
  "color.background": "#14222b",
  "color.text": "#f4efe6",
  "color.accent": "#e2574c"
} as const;

export const dimensions = {} as const;

export const fonts = {
  "font.family.display": "\"Georgia\", \"Times New Roman\", serif",
  "font.family.body": "\"Arial\", \"Helvetica\", sans-serif"
} as const;

export const fontWeights = {
  "font.weight.regular": 400,
  "font.weight.strong": 700
} as const;

export const numbers = {} as const;

export const durationsMs = {
  "motion.duration.quick": 200,
  "motion.duration.base": 400,
  "motion.duration.slow": 800
} as const;

export const beziers = {
  "motion.ease.enter": [
    0.16,
    1,
    0.3,
    1
  ],
  "motion.ease.exit": [
    0.7,
    0,
    0.84,
    0
  ],
  "motion.ease.move": [
    0.65,
    0,
    0.35,
    1
  ]
} as const;

export const typography = {
  "type.headline": {
    "fontFamily": "\"Georgia\", \"Times New Roman\", serif",
    "fontSize": 96,
    "fontWeight": 700,
    "letterSpacing": 0,
    "lineHeight": 1.1
  },
  "type.super": {
    "fontFamily": "\"Arial\", \"Helvetica\", sans-serif",
    "fontSize": 54,
    "fontWeight": 400,
    "letterSpacing": 0,
    "lineHeight": 1.25
  },
  "type.legal": {
    "fontFamily": "\"Arial\", \"Helvetica\", sans-serif",
    "fontSize": 28,
    "fontWeight": 400,
    "letterSpacing": 0,
    "lineHeight": 1.3
  }
} as const;

export const rules = {
  "name": "Nimbrel",
  "palette": {
    "colours": [
      "{color.ink}",
      "{color.paper}",
      "{color.tide}",
      "{color.ember}",
      "{color.sand}"
    ],
    "mixes": [
      [
        "{color.ink}",
        "{color.paper}"
      ],
      [
        "{color.ink}",
        "{color.tide}"
      ],
      [
        "{color.ink}",
        "{color.ember}"
      ],
      [
        "{color.ink}",
        "{color.sand}"
      ],
      [
        "{color.tide}",
        "{color.paper}"
      ],
      [
        "{color.ember}",
        "{color.paper}"
      ]
    ],
    "tolerance": 2.0,
    "warn": 5.0,
    "maxOffShare": 0.01,
    "maxShare": {
      "{color.ember}": 0.15
    }
  },
  "contrastPairs": [
    {
      "foreground": "{color.text}",
      "background": "{color.background}",
      "min": 7
    },
    {
      "foreground": "{color.paper}",
      "background": "{color.tide}",
      "min": 4.5
    },
    {
      "foreground": "{color.ink}",
      "background": "{color.sand}",
      "min": 7
    }
  ],
  "logo": {
    "aspectRatio": 4.0,
    "aspectTolerance": 0.02,
    "clearSpace": {
      "ofLogoHeight": 0.5
    },
    "minHeight": {
      "pixels": 48,
      "ofShortEdge": 0.05
    },
    "safeMargin": 0.05,
    "minContrast": 3.0,
    "colours": [
      "{color.paper}",
      "{color.ink}"
    ],
    "positions": [
      "bottom-centre",
      "centre",
      "top-left"
    ]
  },
  "motion": {
    "durations": [
      "{motion.duration.quick}",
      "{motion.duration.base}",
      "{motion.duration.slow}"
    ],
    "easings": [
      "{motion.ease.enter}",
      "{motion.ease.exit}",
      "{motion.ease.move}"
    ],
    "durationToleranceMs": 34
  },
  "voice": {
    "bannedTerms": [
      "best ever",
      "revolutionary",
      "guaranteed",
      "cheap"
    ],
    "spelling": [
      "Nimbrel"
    ],
    "maxWordsPerSuper": 7,
    "maxExclamations": 0,
    "allowAllCaps": false
  },
  "consistency": {
    "endCardSeconds": {
      "min": 1.5,
      "max": 3.0
    },
    "logoHeightSpread": 0.25,
    "maxColourDrift": 2.0
  }
} as const;

export const easing = (name: keyof typeof beziers) => {
  const [x1, y1, x2, y2] = beziers[name];
  return Easing.bezier(x1, y1, x2, y2);
};

export const frames = (name: keyof typeof durationsMs, fps: number) =>
  Math.max(1, Math.round((durationsMs[name] / 1000) * fps));

/** Token sizes assume a 1080 px short edge. */
export const scale = (width: number, height: number) => Math.min(width, height) / 1080;
