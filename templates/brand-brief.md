# Brand rule intake

Fill this from the brand's own guidelines before writing the token file. Where the
guidelines are silent, propose a value, mark it "proposed" and have the brand
owner confirm it. Each answer names the field it becomes.

## Colour
| Question | Answer | Token or rule |
|---|---|---|
| Master values of each brand colour, and the colour space they are defined in | | color.* |
| Which colour is background, text, accent | | aliases |
| Permitted tints and fades | | palette.mixes |
| Largest share of the judged (flat) area the accent may cover | | palette.maxShare |
| Is there a print-only value (CMYK, Pantone) that must not be used on screen | | $description |
| Acceptable colour difference on delivered video | | palette.tolerance, warn |

## Logo
| Question | Answer | Token or rule |
|---|---|---|
| Master artwork file and its width divided by height | | logo.aspectRatio |
| Clear space, and the part of the logo it is measured from | | logo.clearSpace (convert to logo heights) |
| Smallest permitted size on screen | | logo.minHeight |
| Permitted colour versions | | logo.colours |
| Permitted positions on an end card | | logo.positions |
| May it sit on photography, and on what contrast | | logo.minContrast |

## Type and motion
| Question | Answer | Token or rule |
|---|---|---|
| Families, weights, and the licence that covers video embedding | | font.*, type.* |
| Durations and curves for entering, exiting, moving | | motion.* |
| End-card hold | | consistency.endCardSeconds |

## Voice
| Question | Answer | Token or rule |
|---|---|---|
| Exact spelling and capitalisation of brand and product names | | voice.spelling |
| Words and claims that are never used | | voice.bannedTerms |
| Longest permitted on-screen line | | voice.maxWordsPerSuper |

## Scope
| Question | Answer |
|---|---|
| Deliverables: ratios, sizes, frame rate, durations | |
| Where photography or footage appears (excluded from palette checks) | |
| Who signs off an exception, and where exceptions are recorded | |
