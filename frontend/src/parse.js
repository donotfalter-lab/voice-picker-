// Turn what the speech recognizer heard into answers the pick flow understands.
// Pure functions, no browser APIs: unit-tested in parse.test.js.
//
// Rules:
//  - Never guess. If the words hold more than one separate number, or a
//    check digit isn't exactly 3 digits, return null so Nova asks again.
//  - Sound-alikes ("for", "to", "too", "won", "ate", "oh", "o") only count as
//    digits when EVERY word in the phrase is number-like. In "I got 3 for
//    you" or "I need to check", they're just ordinary words and are ignored.

const DIGIT = {
  zero: 0, one: 1, two: 2, three: 3, four: 4,
  five: 5, six: 6, seven: 7, eight: 8, nine: 9,
}
const DIGIT_NAME = Object.keys(DIGIT) // 4 -> 'four'
// Words the recognizer often writes instead of a digit.
const SOUND_ALIKE = {
  oh: 0, o: 0,
  won: 1,
  to: 2, too: 2,
  for: 4,
  ate: 8,
}
const TEEN = {
  ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14,
  fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19,
}
const TENS = {
  twenty: 20, thirty: 30, forty: 40, fifty: 50,
  sixty: 60, seventy: 70, eighty: 80, ninety: 90,
}
const NOTHING = new Set(['none', 'nothing'])

function words(text) {
  return String(text)
    .toLowerCase()
    .replace(/-/g, ' ')
    .replace(/[^a-z0-9\s]/g, ' ')
    .split(/\s+/)
    .filter(Boolean)
}

const isRealNumberWord = (w) =>
  /^\d+$/.test(w) || w in DIGIT || w in TEEN || w in TENS || w === 'hundred' || NOTHING.has(w)

// Split the words into runs of number words. Filler words ("it", "says",
// "I", "got") separate runs. "and" inside "four hundred and two" is kept.
// Sound-alikes become digits only if the whole phrase is number-like.
function numberGroups(text) {
  const groups = []
  let current = []
  let ws = words(text)
  const allNumberLike = ws.every((w) => isRealNumberWord(w) || w in SOUND_ALIKE)
  if (allNumberLike) ws = ws.map((w) => (w in SOUND_ALIKE ? DIGIT_NAME[SOUND_ALIKE[w]] : w))
  const isNumberWord = isRealNumberWord // sound-alikes left over are just filler
  ws.forEach((w, i) => {
    const andInsideHundred = w === 'and' && current.at(-1) === 'hundred' && isNumberWord(ws[i + 1] ?? '')
    if (isNumberWord(w)) current.push(w)
    else if (andInsideHundred) return
    else if (current.length) {
      groups.push(current)
      current = []
    }
  })
  if (current.length) groups.push(current)
  return groups
}

// Read one value under 100 at position i: "eighty two", "fifteen", "seven".
// Returns [value, nextIndex] or null.
function underHundred(group, i) {
  const w = group[i]
  if (w in TENS) {
    const next = group[i + 1]
    if (next in DIGIT && DIGIT[next] > 0 && group[i + 2] !== 'hundred') return [TENS[w] + DIGIT[next], i + 2]
    return [TENS[w], i + 1]
  }
  if (w in TEEN) return [TEEN[w], i + 1]
  if (w in DIGIT) return [DIGIT[w], i + 1]
  return null
}

// Read "four hundred [eighty two]" at position i. Returns [value, nextIndex] or null.
function hundreds(group, i) {
  if (!(group[i] in DIGIT) || group[i + 1] !== 'hundred' || DIGIT[group[i]] === 0) return null
  const rest = i + 2 < group.length ? underHundred(group, i + 2) : null
  return rest ? [DIGIT[group[i]] * 100 + rest[0], rest[1]] : [DIGIT[group[i]] * 100, i + 2]
}

/**
 * A 3-digit check digit, as a string ("482"), or null.
 * "four eight two", "482", "four hundred eighty two", "four eighty two",
 * "it says four eight two" -> "482". "go to four eight two" -> null (2482).
 */
export function toDigits(text) {
  const groups = numberGroups(text)
  if (groups.length !== 1) return null // none, or more than one separate number

  const group = groups[0]
  let out = ''
  let i = 0
  while (i < group.length) {
    const w = group[i]
    if (/^\d+$/.test(w)) {
      out += w
      i += 1
      continue
    }
    const read = hundreds(group, i) ?? underHundred(group, i)
    if (!read) return null // "hundred" on its own, "none", ...
    out += String(read[0])
    i = read[1]
  }
  return /^\d{3}$/.test(out) ? out : null
}

/**
 * A quantity as a whole number, or null.
 * "three" / "I got 3" -> 3, "twenty four" -> 24, "none" -> 0.
 * "I got 3 for you" (3 and 4) and "three four" -> null: two numbers, don't guess.
 */
export function toQuantity(text) {
  const groups = numberGroups(text)
  if (groups.length !== 1) return null

  const group = groups[0]
  if (group.length === 1 && NOTHING.has(group[0])) return 0
  if (group.length === 1 && /^\d+$/.test(group[0])) return Number(group[0])

  // Must be ONE number from start to end of the group.
  const read = hundreds(group, 0) ?? underHundred(group, 0)
  if (!read || read[1] !== group.length) return null
  return read[0]
}

// 'y' / 'n' so typing behaves exactly as in the typed-only flow.
const YES = new Set(['yes', 'yeah', 'yep', 'yup', 'correct', 'short', 'y'])
const NO = new Set(['no', 'nope', 'nah', 'n'])

/** 'yes', 'no', or null (neither, or both). */
export function toYesNo(text) {
  const ws = words(text)
  const yes = ws.some((w) => YES.has(w))
  const no = ws.some((w) => NO.has(w))
  if (yes === no) return null
  return yes ? 'yes' : 'no'
}

/** Commands that work at any step: 'stop', 'repeat', 'short', or null. */
export function toCommand(text) {
  const ws = words(text)
  const said = (w) => ws.includes(w)
  if (said('stop')) return 'stop'
  if (said('repeat') || /\bsay (that |it )?again\b/.test(ws.join(' '))) return 'repeat'
  if (said('short')) return 'short'
  return null
}
